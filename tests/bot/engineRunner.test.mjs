import assert from 'node:assert/strict';
import { EventEmitter } from 'node:events';
import test from 'node:test';
import { createEngineRunner } from '../../bot/services/engineRunner.js';
import { createLogger } from '../../bot/services/logger.js';

const paths = { DATA_DIR: '/tmp/data', DB_PATH: '/tmp/test.db', MIGRATION_DIR: '/tmp/sql' };
const env = {
  ...paths, ENGINE_BIN: '/tmp/engine with spaces',
  DISCORD_TOKEN: 'fake-token', ADMIN_WEBHOOK_URL: 'fake-webhook', OTHER: 'private-value',
};
const request = { action: 'inventory', user_id: '9007199254740993123', page: 1, page_size: 1 };
const empty = {
  ...request, protocol_version: 1, ok: true, total_items: 0, total_pages: 0, cards: [],
};
const dbError = {
  action: request.action, protocol_version: 1, ok: false, error_code: 'DB_ERROR',
  message: '内部诊断',
};
const processError = { ok: false, error_code: 'ENGINE_PROCESS_ERROR' };
const protocolError = { ok: false, error_code: 'ENGINE_PROTOCOL_ERROR' };
const epipe = Object.assign(new Error('private-value'), { code: 'EPIPE' });

function setup(t, onWrite) {
  t.mock.timers.enable({ apis: ['setTimeout'] });
  const children = [];
  const logs = [];
  // Like index.js, only the Discord token is a known secret.
  const logger = createLogger(line => logs.push(JSON.parse(line)), [env.DISCORD_TOKEN]);
  const spawn = t.mock.fn(() => {
    const child = new EventEmitter();
    children.push(child);
    child.pid = children.length;
    child.kill = t.mock.fn(() => true);
    child.stdin = new EventEmitter();
    child.stdin.end = t.mock.fn((body, encoding, callback) => onWrite?.(child, callback));
    child.stdout = new EventEmitter();
    child.stderr = new EventEmitter();
    child.output = (body = empty) => child.stdout.emit('data', Buffer.from(JSON.stringify(body)));
    child.finish = (code = 0, signal = null) => {
      child.emit('exit', code, signal);
      child.emit('close', code, signal);
    };
    return child;
  });
  const run = createEngineRunner(env, { spawn, logger });
  return { run, spawn, children, logs };
}

test('AC1 one direct process per player request, path allowlist and one UTF-8 JSON write', async t => {
  const { run, spawn, children, logs } = setup(t);
  for (const action of ['health', 'migrate', 'unknown']) {
    assert.deepEqual(await run({ action }), protocolError);
  }
  assert.equal(spawn.mock.callCount(), 0);
  for (const action of ['draw', 'profile', 'inventory']) {
    const params = action === 'inventory' ? { ...request, series: 'sample-1' } : { action, user_id: request.user_id };
    const result = run({ ...params, protocol_version: 42 });
    assert.deepEqual(spawn.mock.calls.at(-1).arguments, [
      env.ENGINE_BIN, [], { shell: false, stdio: ['pipe', 'pipe', 'pipe'], env: paths },
    ]);
    const child = children.at(-1);
    assert.equal(child.stdin.end.mock.callCount(), 1);
    const [body, encoding] = child.stdin.end.mock.calls[0].arguments;
    assert.equal(encoding, 'utf8');
    assert.deepEqual(JSON.parse(body), { ...params, protocol_version: 1 });
    child.output({ ...dbError, action });
    child.finish();
    assert.deepEqual(await result, { ...dbError, action });
  }
  assert.equal(children.length, 3);
  assert.doesNotMatch(JSON.stringify(logs), /fake-token|fake-webhook|private-value/);
});

test('AC2 AC7 exit precedes the last UTF-8 bytes, only close permits validation', async t => {
  const { run, children, logs } = setup(t);
  const result = run(request);
  const [child] = children;
  const body = Buffer.from(JSON.stringify(dbError));
  const cut = body.indexOf('内') + 1;
  child.stdout.emit('data', body.subarray(0, cut));
  child.emit('exit', 0, null);
  await Promise.resolve();
  assert.equal(logs.length, 0);
  child.stderr.emit('data', Buffer.from('fake-token'));
  child.stdout.emit('data', body.subarray(cut));
  child.emit('close', 0, null);
  assert.deepEqual(await result, dbError);
  assert.equal(logs.length, 1);
  assert.equal(logs[0].source, 'engine');
  assert.equal(logs[0].exit_code, 0);
  assert.equal(logs[0].error_code, 'DB_ERROR');
  assert.equal(logs[0].detail, '内部诊断\n[redacted]');
  assert.doesNotMatch(JSON.stringify(logs), /fake-token/);
});

test('AC7 process failures keep a redacted stderr excerpt of at most 2048 bytes', async t => {
  const { run, children, logs } = setup(t);
  const crash = run(request);
  children[0].stderr.emit('data', Buffer.from('sqlite open failed: /tmp/test.db TOKEN=abc fake-token'));
  children[0].finish(3);
  assert.deepEqual(await crash, processError);
  assert.equal(logs[0].reason, 'exit');
  assert.equal(logs[0].detail, 'sqlite open failed: [path] TOKEN=[redacted] [redacted]');

  const flood = run(request);
  children[1].stderr.emit('data', Buffer.from('星'.repeat(5000)));
  children[1].finish(4);
  assert.deepEqual(await flood, processError);
  assert.ok(Buffer.byteLength(logs[1].detail) <= 2048);
  assert.ok(logs[1].detail.endsWith('…'));
  assert.doesNotMatch(logs[1].detail, /\uFFFD/);

  const quiet = run(request);
  children[2].output();
  children[2].finish();
  await quiet;
  assert.equal(logs[2].ok, true);
  assert.ok(!('detail' in logs[2]));
});

test('AC3 AC6 synchronous launch failure leaves all slots available', async t => {
  const { run, spawn, children, logs } = setup(t);
  spawn.mock.mockImplementationOnce(() => { throw new Error('fake-token'); });
  assert.deepEqual(await run(request), processError);
  assert.equal(logs[0].reason, 'spawn');
  assert.doesNotMatch(JSON.stringify(logs), /fake-token/);
  const next = Array.from({ length: 4 }, () => run(request));
  assert.equal(children.length, 4);
  for (const child of children) {
    child.output();
    child.finish();
  }
  assert.deepEqual(await Promise.all(next), Array(4).fill(empty));
});

test('AC3 AC6 startup without pipes waits for close and reports a single failure', async t => {
  const { run, spawn, logs } = setup(t);
  const child = new EventEmitter();
  spawn.mock.mockImplementationOnce(() => child);
  const result = run(request);
  child.emit('error', new Error('private-value'));
  await Promise.resolve();
  assert.equal(logs.length, 0);
  child.emit('close', -1, null);
  assert.deepEqual(await result, processError);
  assert.equal(logs.length, 1);
  assert.equal(logs[0].reason, 'spawn');
});

test('AC3 AC6 EPIPE during end is handled before exit, close and the next request', async t => {
  const { run, children, logs } = setup(t, (child, callback) => {
    if (child.pid === 1) child.stdin.emit('error', epipe);
    if (child.pid === 2) throw new Error('private-value');
    if (child.pid === 3) callback(epipe);
  });
  for (const reason of ['EPIPE', 'stdin', 'EPIPE']) {
    const result = run(request);
    const child = children.at(-1);
    assert.equal(child.kill.mock.callCount(), 1);
    child.output();
    child.finish();
    assert.deepEqual(await result, processError);
    assert.equal(logs.at(-1).reason, reason);
  }
  const next = run(request);
  children[3].output();
  children[3].finish();
  assert.deepEqual(await next, empty);
  assert.equal(logs.length, 4);
});

test('AC4 AC6 timeout is per process, terminal, and holds the slot until close', async t => {
  const { run, children, logs } = setup(t);
  const first = run(request);
  const [child] = children;
  t.mock.timers.tick(7999);
  assert.equal(child.kill.mock.callCount(), 0);
  const rest = Array.from({ length: 4 }, () => run(request));
  t.mock.timers.tick(1);
  assert.equal(child.kill.mock.callCount(), 1);
  child.output();
  child.stdin.emit('error', epipe);
  child.emit('exit', null, 'SIGKILL');
  await Promise.resolve();
  assert.equal(children.length, 4);
  assert.equal(logs.length, 0);
  child.emit('close', null, 'SIGKILL');
  assert.deepEqual(await first, { ok: false, error_code: 'ENGINE_TIMEOUT' });
  assert.equal(children.length, 5);
  assert.equal(child.kill.mock.callCount(), 1);
  assert.equal(logs[0].diagnostic, 'execution_timeout');
  for (const other of children.slice(1, 4)) {
    other.output();
    other.finish();
  }
  t.mock.timers.tick(7999);
  const queued = children[4];
  assert.equal(queued.kill.mock.callCount(), 0);
  queued.output();
  queued.finish();
  assert.deepEqual(await Promise.all(rest), Array(4).fill(empty));
  assert.equal(logs.length, 5);
});

for (const [stream, limit] of [['stdout', 1048576], ['stderr', 262144]]) {
  test('AC5 ' + stream + ' counts bytes across chunks, accepts limit and rejects one extra', async t => {
    const { run, children, logs } = setup(t);
    for (const extra of [0, 1]) {
      const result = run(request);
      const child = children.at(-1);
      const body = Buffer.from(JSON.stringify(dbError));
      child.stdout.emit('data', body);
      if (stream === 'stderr') child.stderr.emit('data', body);
      child[stream].emit('data', Buffer.alloc(limit - body.length, 0x20));
      assert.equal(child.kill.mock.callCount(), 0);
      if (extra) child[stream].emit('data', Buffer.from(' '));
      assert.equal(child.kill.mock.callCount(), extra);
      child.finish();
      assert.deepEqual(await result, extra ? processError : dbError);
      assert.equal(logs.at(-1).reason, extra ? stream + '_limit' : undefined);
    }
  });
}

test('AC2 AC3 AC6 AC7 full queue rejects without spawning, each outcome frees exactly one slot', async t => {
  const { run, children, logs } = setup(t);
  const cancel = t.mock.method(globalThis, 'clearTimeout');
  const pending = Array.from({ length: 36 }, () => run(request));
  assert.equal(children.length, 4);
  assert.deepEqual(await run(request), { ok: false, error_code: 'ENGINE_BUSY' });
  assert.equal(children.length, 4);
  assert.equal(logs[0].diagnostic, 'queue_full');

  const cases = [
    [empty, child => { child.output(); child.finish(); }],
    [dbError, child => { child.output(dbError); child.finish(); }],
    [protocolError, child => { child.stdout.emit('data', Buffer.from('fake-token')); child.finish(); }, 'json'],
    [protocolError, child => { child.output({ ...empty, action: 'profile' }); child.finish(); }, 'action'],
    [processError, child => {
      child.pid = undefined;
      child.emit('error', new Error('fake-webhook'));
      child.emit('close', -2, null);
    }, 'spawn'],
    [processError, child => { child.output(); child.finish(2); }, 'exit'],
    [processError, child => { child.output(); child.finish(null, 'SIGTERM'); }, 'signal'],
    [processError, child => {
      child.stdin.emit('error', epipe);
      child.emit('error', new Error('private-value'));
      child.finish(1);
    }, 'EPIPE'],
    [processError, child => {
      child.stderr.emit('data', Buffer.alloc(262145));
      child.finish(null, 'SIGKILL');
    }, 'stderr_limit'],
  ];
  for (const [i, result] of pending.entries()) {
    const [expected, finish, reason] = cases[i % cases.length];
    const child = children[i];
    finish(child);
    assert.deepEqual(await result, expected);
    child.emit('close', 0, null);
    child.stdin.emit('error', epipe);
    await Promise.resolve();
    assert.equal(children.length, Math.min(5 + i, 36));
    assert.equal(cancel.mock.callCount(), i + 1);
    assert.equal(logs.length, i + 2);
    assert.equal(logs.at(-1).reason, reason);
    if (reason === 'exit') assert.equal(logs.at(-1).exit_code, 2);
  }
  t.mock.timers.tick(16000);
  assert.equal(logs.length, 37);
  for (const log of logs) {
    assert.ok(Number.isFinite(Date.parse(log.timestamp)));
    assert.equal(log.action, request.action);
    assert.equal(typeof log.ok, 'boolean');
    assert.ok(Number.isFinite(log.duration_ms) && log.duration_ms >= 0);
    if (!log.ok) assert.ok(log.error_code && log.diagnostic);
  }
  for (const log of logs) {
    if (log.error_code === 'DB_ERROR') assert.equal(log.detail, '内部诊断');
    else assert.ok(!('detail' in log));
  }
  assert.doesNotMatch(JSON.stringify(logs), /fake-token|fake-webhook|private-value|user_id/);
});
