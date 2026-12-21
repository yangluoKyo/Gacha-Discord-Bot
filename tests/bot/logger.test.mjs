import assert from 'node:assert/strict';
import test from 'node:test';
import { createLogger, diagnosticExcerpt } from '../../bot/services/logger.js';
import { parseEngineResponse } from '../../bot/services/engineProtocol.js';

const token = 'fixture-token';
const webhook = 'https://example.invalid/fixture-hook';
const privateData = {
  env: { DISCORD_TOKEN: token, ADMIN_WEBHOOK_URL: webhook },
  config: { apiKey: 'secret' }, stdout: 'raw output', stderr: 'raw error',
  message: 'DISCORD_TOKEN=' + token + '\nADMIN_WEBHOOK_URL=' + webhook,
  stack: 'Error at /private/file.js:23',
};

function capture() {
  const entries = [];
  const logger = createLogger(line => {
    // Variable names may appear in a redacted excerpt. Values never do.
    assert.doesNotMatch(line, /fixture|secret|raw |private|\n/);
    const { timestamp, ...fields } = JSON.parse(line);
    assert.equal(new Date(timestamp).toISOString(), timestamp);
    entries.push(fields);
  }, [token, webhook]);
  return { entries, logger };
}

test('AC6 log only request metadata on success, summarize all four Bot failures', () => {
  const { entries, logger } = capture();
  const request = { action: 'inventory', duration_ms: 12.5 };
  logger.request({ ...request, ...privateData, ok: true });
  assert.deepEqual(entries.shift(), { ...request, ok: true });
  for (const [error_code, diagnostic, reason] of [
    ['ENGINE_PROCESS_ERROR', 'process_failure', 'EPIPE'],
    ['ENGINE_BUSY', 'queue_full'],
    ['ENGINE_TIMEOUT', 'execution_timeout'],
    ['ENGINE_PROTOCOL_ERROR', 'invalid_response', 'protocol_version'],
  ]) {
    const error = { ...request, ok: false, source: 'bot', error_code };
    if (reason) error.reason = reason;
    if (error_code === 'ENGINE_PROCESS_ERROR') error.exit_code = 2;
    // Excerpts of message and stderr are covered by the B§9.2 test below.
    const { message, stderr, ...unlogged } = privateData;
    assert.ok(message && stderr);
    logger.request({ ...error, ...unlogged });
    assert.deepEqual(entries.shift(), { ...error, diagnostic });
  }
});

test('AC6 engine errors retain source, code and available exit status without raw responses', () => {
  const { entries, logger } = capture();
  for (const [error_code, diagnostic] of [
    ['DB_ERROR', 'database_operation_failed'], ['INTERNAL_ERROR', 'internal_engine_error'],
    ['NEW_CODE', 'engine_error'],
  ]) {
    const response = { ...privateData, protocol_version: 1, action: 'draw', ok: false, error_code };
    parseEngineResponse(JSON.stringify(response), 'draw', { logger });
    const { duration_ms, ...entry } = entries.shift();
    assert.ok(duration_ms >= 0);
    const expected = { action: 'draw', ok: false, error_code, source: 'engine', exit_code: 0, diagnostic };
    if (error_code !== 'NEW_CODE') {
      expected.detail = 'DISCORD_TOKEN=[redacted]\nADMIN_WEBHOOK_URL=[redacted]';
    }
    assert.deepEqual(entry, expected);
  }
});

test('AC6 B§9.2 excerpts only for diagnosable failures, redacted and capped at 2048 bytes', () => {
  const { entries, logger } = capture();
  const message = 'open /var/lib/inudoge/db/inudoge.db failed';
  const stderr = Buffer.from(
    'at C:\\Users\\dev\\engine.cpp:12 \\\\host\\share see https://example.invalid/x ' +
    'api_key: abc123 password=hunter2 ' + token + '\u0007'
  );
  const expected = 'open [path] failed\nat [path] [path] see [url] ' +
    'api_key: [redacted] password=[redacted] [redacted]';
  for (const error_code of [
    'ENGINE_TIMEOUT', 'ENGINE_PROCESS_ERROR', 'ENGINE_PROTOCOL_ERROR', 'DB_ERROR', 'INTERNAL_ERROR',
  ]) {
    logger.request({ action: 'draw', ok: false, error_code, message, stderr });
    assert.equal(entries.shift().detail, expected);
  }
  for (const error_code of ['ENGINE_BUSY', 'ALREADY_DREW_TODAY', 'CONFIG_ERROR', 'NEW_CODE']) {
    logger.request({ action: 'draw', ok: false, error_code, message, stderr });
    assert.ok(!('detail' in entries.shift()));
  }
  logger.request({ action: 'draw', ok: true, message, stderr });
  assert.ok(!('detail' in entries.shift()));
  logger.request({ action: 'draw', ok: false, error_code: 'DB_ERROR', message: '  ', stderr: Buffer.alloc(0) });
  assert.ok(!('detail' in entries.shift()));

  for (const text of ['a'.repeat(4000), '星'.repeat(1000), '🐕'.repeat(1000)]) {
    const detail = diagnosticExcerpt([text]);
    assert.ok(Buffer.byteLength(detail) <= 2048);
    assert.ok(detail.endsWith('…'));
    assert.doesNotMatch(detail, /\uFFFD/);
  }
  assert.equal(diagnosticExcerpt(['x'.repeat(2048)]), 'x'.repeat(2048));
});

test('AC6 malformed JSON, injected fields and credentials stay out of diagnostic logs', () => {
  const { entries, logger } = capture();
  parseEngineResponse(privateData.message, 'draw', { logger });
  assert.equal(entries.shift().reason, 'json');
  for (const error_code of [privateData.message, webhook, token, 'prefix-' + token, privateData.config]) {
    logger.request({
      action: token, source: webhook, ok: false, duration_ms: privateData.env,
      exit_code: privateData.stack, error_code, reason: privateData.message,
    });
    assert.deepEqual(entries.shift(), {
      action: 'unknown', source: 'bot', ok: false, duration_ms: null,
      error_code: '[redacted]', diagnostic: 'engine_error',
    });
  }
});

test('AC6 image fallback logs only the card ID, cause and applicable byte counts', () => {
  const { entries, logger } = capture();
  for (const reason of ['missing', 'unreadable', 'too_large']) {
    const event = { event: 'card_image_unavailable', card_id: '1001', reason };
    const sizes = { size: 4097, limit: 4096 };
    logger.warn({ ...event, ...sizes, ...privateData });
    assert.deepEqual(entries.shift(), reason === 'too_large' ? { ...event, ...sizes } : event);
  }
  logger.warn({ event: 'card_image_unavailable', card_id: '1001', reason: token });
  logger.warn({ event: 'card_image_unavailable', card_id: token, reason: 'missing' });
  assert.equal(entries.length, 0);
});
