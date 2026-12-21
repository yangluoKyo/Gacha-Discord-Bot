import assert from 'node:assert/strict';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { handleDraw } from '../../bot/commands/draw.js';
import { parseEngineResponse } from '../../bot/services/engineProtocol.js';
import { createLogger } from '../../bot/services/logger.js';

const guildId = '1234';
const userId = '9007199254740993123';
const bytes = Buffer.from([1, 2, 3]);
const fallback = '系统暂时无法完成操作，请稍后再试。';
const reset = '你今天已经抽过了。\n下次可抽卡时间为 <t:1786870800:F>（<t:1786870800:R>）。';

async function fixture(t) {
  const dir = await mkdtemp(join(tmpdir(), 'inudoge-draw-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const image_path = join(dir, '[SR]示例 卡.jpg');
  await writeFile(image_path, bytes);
  return { id: '1001', name: '示例 卡', rarity: 'SR', series: 'sample', image_path };
}

function success(card, is_new = true) {
  return {
    protocol_version: 1, action: 'draw', user_id: userId, ok: true, card,
    draw: { is_new, ur_rate_bp: 200, next_ur_rate_bp: 250 },
    stats: { total_draws: 73, non_ur_streak: 5 },
  };
}

function today(today_card) {
  return {
    protocol_version: 1, action: 'draw', ok: false, error_code: 'ALREADY_DREW_TODAY',
    message: 'private diagnostic', today_card, next_draw_at: '2026-08-16T09:00:00.999Z',
  };
}

function mockDraw(result, overrides = {}) {
  const calls = [];
  const logs = [];
  const logger = createLogger(line => logs.push(JSON.parse(line)));
  const interaction = {
    guildId, user: { id: userId }, attachmentSizeLimit: bytes.length,
    async deferReply(...args) { calls.push(['defer', ...args]); },
    async editReply(message) { calls.push(['edit', message]); },
    ...overrides,
  };
  async function engineRunner(request) {
    calls.push(['engine', request]);
    return result;
  }
  return { calls, logs, run: () => handleDraw(interaction, { guildId, engineRunner, logger }) };
}

// Every allowed path must publicly acknowledge, request once and edit once.
async function reply(result, overrides) {
  const { calls, logs, run } = mockDraw(result, overrides);
  await run();
  assert.deepEqual(calls.map(call => call[0]), ['defer', 'engine', 'edit']);
  assert.deepEqual(calls[0], ['defer']);
  assert.deepEqual(calls[1][1], { action: 'draw', user_id: userId });
  const message = calls[2][1];
  assert.ok(!('flags' in message) && !('ephemeral' in message));
  return { message, logs };
}

test('an unreadable maintenance path fails closed after acknowledgement', async t => {
  const card = await fixture(t);
  const calls = [];
  const interaction = {
    guildId, user: { id: userId },
    async deferReply() { calls.push('defer'); },
    async editReply({ content }) { calls.push(content); },
  };
  // A regular file cannot be traversed as a directory.
  await handleDraw(interaction, {
    guildId, updateMarker: join(card.image_path, 'marker'),
    engineRunner: () => assert.fail('maintenance must not dispatch a draw'),
  });
  assert.deepEqual(calls, ['defer', '系统正在维护，请稍后再试。']);
});

test('AC1 foreign guilds and DMs never reach the runner', async () => {
  for (const other of ['5678', null, undefined]) {
    const { calls, run } = mockDraw(null, { guildId: other });
    await run();
    assert.deepEqual(calls, []);
  }
});

test('AC1 draw waits for public acknowledgement and preserves the invoking user ID', async () => {
  const ack = Promise.withResolvers();
  const { calls, run } = mockDraw({ ok: false, error_code: 'ENGINE_BUSY' }, {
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
    ['engine', { action: 'draw', user_id: userId }], ['edit', { content: fallback }],
  ]);
});

test('AC1 rejected acknowledgement prevents a draw', async () => {
  const { calls, run } = mockDraw(null, {
    async deferReply() { throw new Error('ack failed'); },
  });
  await assert.rejects(run, /ack failed/);
  assert.deepEqual(calls, []);
});

test('AC2 new and duplicate draws show engine totals and a safe attachment at the limit', async t => {
  const card = await fixture(t);
  for (const isNew of [true, false]) {
    const drawn = isNew ? { ...card, display_name: '展示名' } : card;
    const { message } = await reply(success(drawn, isNew));
    const embed = message.embeds[0].toJSON();
    assert.equal(embed.title, isNew ? '[SR] 展示名' : '[SR] 示例 卡');
    assert.equal(embed.color, 0xe6e6fa);
    assert.equal(embed.description, isNew ? 'New Card!' : 'Duplicate');
    assert.deepEqual(embed.fields, [
      { name: '系列', value: 'sample' }, { name: 'Total Draws', value: '73' },
    ]);
    assert.equal(embed.image.url, 'attachment://card_1001.jpg');
    assert.equal(message.files[0].name, 'card_1001.jpg');
    assert.deepEqual(message.files[0].attachment, bytes);
  }
});

test('AC3 a saved draw survives a broken pool without another request or inferred stats', async t => {
  // E§4.1 returns the saved card without consulting the current pool.
  const { message } = await reply(today(await fixture(t)));
  const embed = message.embeds[0].toJSON();
  assert.equal(embed.title, '[SR] 示例 卡');
  assert.equal(embed.description, reset);
  assert.deepEqual(embed.fields, [{ name: '系列', value: 'sample' }]);
  assert.equal(embed.image.url, 'attachment://card_1001.jpg');
  assert.equal(message.files[0].name, 'card_1001.jpg');
  assert.doesNotMatch(JSON.stringify(message), /private diagnostic|New Card|Duplicate|Total Draws/);
});

test('AC4 unavailable images keep the draw or reset information without retrying', async t => {
  const base = await fixture(t);
  const directory = base.image_path + '.jpg';
  await mkdir(directory);
  for (const [reason, image_path, limit] of [
    ['missing', base.image_path + '.png', 3], ['unreadable', directory, 3],
    ['too_large', base.image_path, 2],
  ]) {
    const card = { ...base, image_path };
    for (const result of [success(card), today(card)]) {
      const { message, logs } = await reply(result, { attachmentSizeLimit: limit });
      const embed = message.embeds[0].toJSON();
      assert.equal(embed.title, '[SR] 示例 卡');
      assert.equal(embed.description, result.ok ? 'New Card!' : reset);
      assert.equal(embed.image, undefined);
      assert.deepEqual(message.files, []);
      assert.ok(embed.fields.some(field => field.name === '卡图' &&
        field.value === '卡图暂时无法显示，请联系管理员。'));
      if (result.ok) assert.ok(embed.fields.some(field => field.value === '73'));
      assert.equal(logs.length, 1);
      assert.equal(logs[0].reason, reason);
      assert.equal(logs[0].card_id, '1001');
      assert.doesNotMatch(JSON.stringify(message), /missing|unreadable|too_large/);
    }
  }
});

test('AC4 invalid image metadata is a logged protocol error and never uploaded', async t => {
  const card = await fixture(t);
  for (const result of [
    success({ ...card, id: '0' }), today({ ...card, image_path: card.image_path + '.JPG' }),
  ]) {
    const { message, logs } = await reply(result);
    assert.deepEqual(message, { content: fallback });
    assert.equal(logs[0].error_code, 'ENGINE_PROTOCOL_ERROR');
    assert.equal(logs[0].reason, result.ok ? 'card' : 'today_card');
  }
});

test('AC5 protocol validation prevents partial saved draws from reaching the player', async t => {
  const saved = today(await fixture(t));
  for (const change of [
    { today_card: undefined }, { today_card: {} },
    { next_draw_at: undefined }, { next_draw_at: 'invalid' },
  ]) {
    const result = parseEngineResponse(JSON.stringify({ ...saved, ...change }), 'draw',
      { logger: createLogger(() => {}) });
    assert.equal(result.error_code, 'ENGINE_PROTOCOL_ERROR');
    assert.deepEqual((await reply(result)).message, { content: fallback });
  }
});

test('AC5 engine, runner and unknown errors use public copy without diagnostics', async () => {
  for (const code of [
    'CONFIG_ERROR', 'POOL_EMPTY', 'POOL_INVALID', 'CARD_NOT_FOUND', 'INVALID_USER_ID',
    'INVALID_ARGUMENT', 'DB_ERROR', 'INTERNAL_ERROR', 'ENGINE_TIMEOUT', 'ENGINE_PROCESS_ERROR',
    'ENGINE_BUSY', 'ENGINE_PROTOCOL_ERROR', 'FUTURE_ERROR',
  ]) {
    const { message } = await reply({
      ok: false, error_code: code, message: 'private diagnostic /internal/path',
    });
    let content = fallback;
    if (['CONFIG_ERROR', 'POOL_EMPTY', 'POOL_INVALID'].includes(code)) {
      content = '当前抽卡系统配置异常，请联系管理员。';
    }
    if (code === 'CARD_NOT_FOUND') content = '暂时无法找到这张卡片，请联系管理员。';
    assert.deepEqual(message, { content }, code);
  }
});
