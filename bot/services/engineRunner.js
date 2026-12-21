import { spawn as spawnProcess } from 'node:child_process';
import {
  COMMAND, ENGINE_TIMEOUT_MS, MAX_ENGINE_PROCESSES, MAX_ENGINE_QUEUE,
  MAX_ENGINE_STDERR_BYTES, MAX_ENGINE_STDOUT_BYTES, PROTOCOL_VERSION,
} from '../config/constants.js';
import { parseEngineResponse } from './engineProtocol.js';
import { logger as defaultLogger } from './logger.js';

function exchange(child, request) {
  return new Promise(resolve => {
    const chunks = [];
    const errors = [];
    let stdoutBytes = 0;
    let stderrBytes = 0;
    let failure;
    let exited = false;
    let closed = false;

    // The first failure wins. Sending a signal does not free the slot.
    function fail(reason, error_code = 'ENGINE_PROCESS_ERROR') {
      if (failure || closed) return;
      failure = { reason, error_code };
      chunks.length = 0;
      if (!exited && child.pid != null) child.kill('SIGKILL');
    }

    function checkStatus(code, signal) {
      exited = true;
      if (signal || code !== 0) fail(signal ? 'signal' : 'exit');
    }

    const timer = setTimeout(() => fail(undefined, 'ENGINE_TIMEOUT'), ENGINE_TIMEOUT_MS);
    child.on('error', () => fail('spawn'));
    child.once('exit', checkStatus);
    child.once('close', (code, signal) => {
      // A failed spawn can close without an exit event.
      checkStatus(code, signal);
      closed = true;
      clearTimeout(timer);
      // stderr is bounded by its limit and is only ever logged as an excerpt.
      const stderr = Buffer.concat(errors);
      if (failure) resolve({ ...failure, exit_code: code, stderr });
      else resolve({ stdout: Buffer.concat(chunks, stdoutBytes), stderr });
    });

    // A startup failure may leave the pipes unavailable before error/close.
    if (!child.stdin || !child.stdout || !child.stderr) {
      fail('spawn');
      return;
    }
    child.stdout.on('error', () => fail('stdout'));
    child.stderr.on('error', () => fail('stderr'));
    child.stdout.on('data', chunk => {
      if (failure || closed) return;
      stdoutBytes += chunk.length;
      if (stdoutBytes > MAX_ENGINE_STDOUT_BYTES) fail('stdout_limit');
      else chunks.push(chunk);
    });
    // Keep diagnostics within the limit. The logger redacts and truncates them.
    child.stderr.on('data', chunk => {
      if (failure || closed) return;
      stderrBytes += chunk.length;
      if (stderrBytes > MAX_ENGINE_STDERR_BYTES) fail('stderr_limit');
      else errors.push(chunk);
    });

    function inputError(error) {
      fail(error.code === 'EPIPE' ? 'EPIPE' : 'stdin');
    }
    child.stdin.on('error', inputError);
    try {
      child.stdin.end(JSON.stringify(request), 'utf8', error => {
        if (error) inputError(error);
      });
    } catch (error) {
      inputError(error);
    }
  });
}

// Share one runner across commands and buttons for the lifetime of the Bot.
export function createEngineRunner(env, { spawn = spawnProcess, logger = defaultLogger } = {}) {
  const queue = [];
  let running = 0;

  return async function runEngine({ action, ...params }) {
    const startedAt = performance.now();
    function rejectCall(error_code, reason, exit_code, stderr) {
      logger.request({
        action, ok: false, error_code, source: 'bot', reason, exit_code, stderr,
        duration_ms: performance.now() - startedAt,
      });
      return { ok: false, error_code };
    }

    if (![COMMAND.DRAW, COMMAND.PROFILE, COMMAND.INVENTORY].includes(action)) {
      return rejectCall('ENGINE_PROTOCOL_ERROR', 'action');
    }
    const request = { ...params, action, protocol_version: PROTOCOL_VERSION };
    if (running < MAX_ENGINE_PROCESSES) running++;
    else if (queue.length >= MAX_ENGINE_QUEUE) return rejectCall('ENGINE_BUSY');
    else await new Promise(resolve => queue.push(resolve));

    try {
      let child;
      try {
        child = spawn(env.ENGINE_BIN, [], {
          shell: false,
          stdio: ['pipe', 'pipe', 'pipe'],
          env: { DATA_DIR: env.DATA_DIR, DB_PATH: env.DB_PATH, MIGRATION_DIR: env.MIGRATION_DIR },
        });
      } catch {
        return rejectCall('ENGINE_PROCESS_ERROR', 'spawn');
      }
      const result = await exchange(child, request);
      if (result.error_code) {
        return rejectCall(result.error_code, result.reason, result.exit_code, result.stderr);
      }
      return parseEngineResponse(result.stdout, action, { startedAt, logger, stderr: result.stderr });
    } finally {
      // Transfer the reserved slot directly so a new arrival cannot take it.
      if (queue.length) queue.shift()();
      else running--;
    }
  };
}
