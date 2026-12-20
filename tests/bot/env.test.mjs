import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { fileURLToPath } from 'node:url';

import { loadEnv, loadRegistrationEnv } from '../../bot/config/env.js';
import { startBot } from '../../bot/index.js';

test('AC1 package pins Node 24, locks runtime dependencies and exposes all four scripts', () => {
  const pkg = JSON.parse(readFileSync(new URL('../../bot/package.json', import.meta.url)));
  const lock = JSON.parse(readFileSync(new URL('../../bot/package-lock.json', import.meta.url)));
  assert.equal(pkg.engines.node, '^24.2.0');
  for (const name of ['discord.js', 'dotenv']) {
    assert.ok(pkg.dependencies[name]);
    assert.ok(lock.packages[`node_modules/${name}`].version);
  }
  assert.equal(pkg.scripts.start, 'node index.js');
  assert.equal(pkg.scripts['deploy-commands'], 'node deploy-commands.js');
  assert.match(pkg.scripts.test, /node --test .*\.\.\/tests\/bot\//);
  assert.match(pkg.scripts.lint, /eslint .*eslint\.config\.js/);
});

function fixture(t) {
  const root = mkdtempSync(join(tmpdir(), 'inudoge-bot-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  mkdirSync(join(root, 'local'));
  return {
    file: join(root, 'local', '.env'),
    env: {
      NODE_ENV: 'production',
      DISCORD_TOKEN: 'mock-token',
      DISCORD_CLIENT_ID: '123456789012345678',
      GUILD_ID: '123456789012345679',
      DATA_DIR: join(root, 'data'),
      DB_PATH: join(root, 'db', 'test.db'),
      LOG_DIR: join(root, 'logs'),
      MIGRATION_DIR: join(root, 'sql'),
      ENGINE_BIN: process.execPath,
    },
  };
}

test('AC2 local dotenv stays private, injected values win and configuration is a snapshot', t => {
  const { file, env } = fixture(t);
  env.NODE_ENV = 'development';
  const lines = Object.entries(env).map(([key, value]) => `${key}='${value}'`);
  writeFileSync(file, [...lines, 'ADMIN_WEBHOOK_URL=mock-webhook', 'OTHER=ignored'].join('\n'));
  const source = { GUILD_ID: '123456789012345680' };
  const config = loadEnv(source, file);
  assert.deepEqual(config, { ...env, ...source });
  assert.deepEqual(Object.keys(source), ['GUILD_ID']);
  source.GUILD_ID = '999';
  assert.equal(config.GUILD_ID, '123456789012345680');
  assert.ok(Object.isFrozen(config));
});

test('AC2 production ignores local file and rejects injected operations credentials without reading them', t => {
  const { file, env } = fixture(t);
  writeFileSync(file, 'NODE_ENV=production\nDISCORD_TOKEN=local-only');
  assert.deepEqual(loadEnv({ ...env, OTHER: 'ignored' }, file), env);
  assert.throws(() => loadEnv({ ...env, DISCORD_TOKEN: undefined }, file), /DISCORD_TOKEN/);
  Object.defineProperty(env, 'ADMIN_WEBHOOK_URL', {
    get() { throw new Error('accessed operations secret'); },
  });
  for (const load of [loadEnv, loadRegistrationEnv]) {
    assert.throws(() => load(env, file), /Unexpected operations credential/);
  }
});

test('AC2 all nine settings are required and invalid values fail before login', t => {
  const { file, env } = fixture(t);
  for (const key of Object.keys(env)) {
    for (const value of [undefined, '', '  ']) {
      assert.throws(() => loadEnv({ ...env, [key]: value }, file), new RegExp(key));
    }
  }
  const bad = {
    NODE_ENV: ['unknown'],
    GUILD_ID: [123, '-123', '1e2'],
    DISCORD_CLIENT_ID: [123, '123x'],
    DISCORD_TOKEN: ['mock token'],
    DATA_DIR: ['relative'],
    DB_PATH: ['test.db'],
    LOG_DIR: ['./logs'],
    MIGRATION_DIR: ['../sql'],
    ENGINE_BIN: ['engine', file, tmpdir()],
  };
  for (const [key, values] of Object.entries(bad)) {
    for (const value of values) {
      assert.throws(() => loadEnv({ ...env, [key]: value }, file), new RegExp(key));
    }
  }
  if (process.platform !== 'win32') {
    writeFileSync(file, 'not executable', { mode: 0o600 });
    assert.throws(() => loadEnv({ ...env, ENGINE_BIN: file }, file), /ENGINE_BIN/);
  }
});

test('AC1 AC2 startup exits unsuccessfully without exposing configuration', t => {
  const { env } = fixture(t);
  const result = spawnSync(process.execPath, [fileURLToPath(new URL('../../bot/index.js', import.meta.url))], {
    env: { ...env, GUILD_ID: 'invalid' },
    encoding: 'utf8',
    timeout: 10000,
  });
  assert.ifError(result.error);
  assert.equal(result.status, 1);
  assert.equal(result.stdout, '');
  assert.equal(result.stderr.trim(), 'Bot 启动失败。');
});

test('AC1 AC2 AC5 startup logs in once and gates commands and buttons before dispatch', async t => {
  const { env } = fixture(t);
  const calls = [];
  const client = {
    on(event, handler) {
      calls.push(event);
      this.receive = handler;
    },
    async login(token) {
      assert.equal(token, env.DISCORD_TOKEN);
      calls.push('login');
    },
  };
  const engine = t.mock.fn();
  await startBot({ env: loadEnv(env), client, onInteraction: engine });
  assert.deepEqual(calls, ['interactionCreate', 'login']);
  for (const kind of ['command', 'button']) {
    for (const guildId of [null, undefined, '123456789012345678', 123]) {
      await client.receive({ kind, guildId });
    }
  }
  assert.equal(engine.mock.callCount(), 0);
  for (const kind of ['command', 'button']) {
    await client.receive({ kind, guildId: env.GUILD_ID });
  }
  assert.deepEqual(engine.mock.calls.map(call => call.arguments[0].kind), ['command', 'button']);
});
