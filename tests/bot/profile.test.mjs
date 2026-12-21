import assert from 'node:assert/strict';
import test from 'node:test';
import { handleInudoge } from '../../bot/commands/inudoge.js';
import { parseEngineResponse } from '../../bot/services/engineProtocol.js';
import { createLogger } from '../../bot/services/logger.js';

const guildId = '1234';
const callerId = '9007199254740993123';
const otherId = '9007199254740993124';
const fallback = '系统暂时无法完成操作，请稍后再试。';
const stats = {
  total_draws: 73, unique_cards: 29, unique_ur_cards: 3,
  non_ur_streak: 11, current_ur_rate_bp: 375, drew_today: true,
};

function profile(user_id, changes = {}) {
  return { protocol_version: 1, action: 'profile', ok: true, user_id, stats: { ...stats, ...changes } };
}

function mockProfile(result, target = null, overrides = {}) {
  const calls = [];
  const interaction = {
    guildId, user: { id: callerId },
    options: {
      getSubcommand: () => 'profile',
      getUser(name, required = false) {
        assert.equal(name, 'user');
        assert.equal(required, false);
        return target;
      },
    },
    async deferReply(...args) { calls.push(['defer', ...args]); },
    async editReply(message) { calls.push(['edit', message]); },
    ...overrides,
  };
  async function engineRunner(request) {
    calls.push(['engine', request]);
    return result;
  }
  return { calls, interaction, run: () => handleInudoge(interaction, { guildId, engineRunner }) };
}

async function reply(result, target) {
  const { calls, interaction, run } = mockProfile(result, target);
  await run();
  assert.deepEqual(calls.map(call => call[0]), ['defer', 'engine', 'edit']);
  assert.deepEqual(calls[0], ['defer']);
  assert.deepEqual(calls[1][1], { action: 'profile', user_id: target?.id ?? callerId });
  assert.equal(interaction.user.id, callerId);
  const message = calls[2][1];
  assert.ok(!('flags' in message) && !('ephemeral' in message));
  return message;
}

test('AC1 other guilds and DMs are ignored before reading command options', async () => {
  for (const other of ['5678', null, undefined]) {
    const { calls, run } = mockProfile(null, null, { guildId: other, options: undefined });
    await run();
    assert.deepEqual(calls, []);
  }
});

test('AC1 profile waits for public acknowledgement before querying', async () => {
  const ack = Promise.withResolvers();
  const { calls, run } = mockProfile({ ok: false, error_code: 'ENGINE_BUSY' }, null, {
    deferReply(...args) {
      assert.deepEqual(args, []);
      return ack.promise;
    },
  });
  const pending = run();
  await Promise.resolve();
  assert.deepEqual(calls, []);
  ack.resolve();
  await pending;
  assert.deepEqual(calls, [
    ['engine', { action: 'profile', user_id: callerId }], ['edit', { content: fallback }],
  ]);
});

test('AC1 failed acknowledgement prevents the query and edit', async () => {
  const { calls, run } = mockProfile(null, null, {
    async deferReply() { throw new Error('ack failed'); },
  });
  await assert.rejects(run, /ack failed/);
  assert.deepEqual(calls, []);
});

function fields(message, id) {
  assert.equal(message.embeds.length, 1);
  const embed = message.embeds[0].toJSON();
  assert.equal(embed.description, `<@${id}>`);
  return Object.fromEntries(embed.fields.map(field => [field.name, field.value]));
}

test('AC2 AC3 default profile displays all six engine statistics for the caller', async () => {
  const message = await reply(profile(callerId));
  assert.deepEqual(fields(message, callerId), {
    总抽数: '73', 不同卡片数量: '29', '不同 UR 卡片数量': '3',
    '连续未获得 UR 的次数': '11', '当前 UR 概率': '3.75%', 今日是否已抽: '是',
  });
});

test('AC2 AC3 selecting another player only changes the query target', async () => {
  const result = profile(otherId, { drew_today: false });
  const message = await reply(result, { id: otherId });
  assert.equal(fields(message, otherId).今日是否已抽, '否');
});

test('AC3 AC4 unregistered players retain the configured base rate with zero counts', async () => {
  const result = profile(otherId, {
    total_draws: 0, unique_cards: 0, unique_ur_cards: 0,
    non_ur_streak: 0, current_ur_rate_bp: 250, drew_today: false,
  });
  const message = await reply(result, { id: otherId });
  assert.deepEqual(fields(message, otherId), {
    总抽数: '0', 不同卡片数量: '0', '不同 UR 卡片数量': '0',
    '连续未获得 UR 的次数': '0', '当前 UR 概率': '2.5%', 今日是否已抽: '否',
  });
});

test('AC4 the same streak displays each supplied rate without trailing zeros', async () => {
  for (const [bp, expected] of [[0, '0%'], [1, '0.01%'], [200, '2%'], [250, '2.5%'], [10000, '100%']]) {
    const message = await reply(profile(callerId, { current_ur_rate_bp: bp }));
    assert.equal(fields(message, callerId)['当前 UR 概率'], expected);
  }
});

test('AC5 rejected statistics never become partial profiles', async () => {
  const logger = createLogger(() => {});
  for (const changes of [
    { unique_cards: undefined }, { drew_today: 0 },
    ...[undefined, 1.5, '250', -1, 10001].map(current_ur_rate_bp => ({ current_ur_rate_bp })),
  ]) {
    const result = parseEngineResponse(JSON.stringify(profile(callerId, changes)), 'profile', { logger });
    assert.equal(result.error_code, 'ENGINE_PROTOCOL_ERROR');
    assert.deepEqual(await reply(result), { content: fallback });
  }
});

test('AC5 engine, runner and unknown errors expose only the public prompt', async () => {
  for (const code of [
    'INVALID_JSON', 'UNSUPPORTED_PROTOCOL_VERSION', 'INVALID_ACTION', 'INVALID_USER_ID',
    'INVALID_ARGUMENT', 'DB_ERROR', 'INTERNAL_ERROR', 'SCHEMA_OUTDATED', 'SCHEMA_TOO_NEW',
    'CONFIG_ERROR', 'ENGINE_TIMEOUT', 'ENGINE_BUSY', 'ENGINE_PROTOCOL_ERROR',
    'ENGINE_PROCESS_ERROR', 'FUTURE_ERROR',
  ]) {
    const message = await reply({ ok: false, error_code: code, message: 'private /internal/path' });
    const content = code === 'CONFIG_ERROR' ? '当前抽卡系统配置异常，请联系管理员。' : fallback;
    assert.deepEqual(message, { content }, code);
  }
});
