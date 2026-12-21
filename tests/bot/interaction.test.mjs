import assert from 'node:assert/strict';
import childProcess from 'node:child_process';
import { EventEmitter } from 'node:events';
import { mkdtemp, rm, writeFile } from 'node:fs/promises';
import { syncBuiltinESMExports } from 'node:module';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { setImmediate } from 'node:timers/promises';
import { startBot } from '../../bot/index.js';

const owner = '9007199254740993123';
const other = '9007199254740993124';
const guildId = '1000';
const next = `inv:next:${owner}:2:SR:sample:id:asc`;
const fallback = '系统暂时无法完成操作，请稍后再试。';
const inventory = {
  action: 'inventory', user_id: owner, page: 1, page_size: 1,
  rarity: 'SR', series: 'sample', sort: 'id', order: 'asc',
};

// Exercise the default listener and real runner. Only the Discord client and
// spawn boundary are simulated, including the runner's named ESM import.
async function setup(t, production = false) {
  const dir = await mkdtemp(join(tmpdir(), 'inudoge-interaction-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const env = {
    GUILD_ID: guildId, DISCORD_TOKEN: 'mock-token', ENGINE_BIN: join(dir, 'engine'),
    DATA_DIR: dir, DB_PATH: join(dir, 'test.db'), MIGRATION_DIR: join(dir, 'sql'),
  };
  if (production) {
    env.NODE_ENV = 'production';
    env.DATA_DIR = join(dir, 'data');
  }
  const logs = [];
  t.mock.method(console, 'log', line => logs.push(JSON.parse(line)));
  const jobs = [];
  const spawn = t.mock.method(childProcess, 'spawn', () => {
    const child = new EventEmitter();
    child.stdin = new EventEmitter();
    child.stdout = new EventEmitter();
    child.stderr = new EventEmitter();
    child.stdin.end = body => {
      const request = JSON.parse(body);
      jobs.push({
        request,
        finish(result) {
          const response = { protocol_version: 1, action: request.action, user_id: request.user_id, ...result };
          child.stdout.emit('data', Buffer.from(JSON.stringify(response)));
          child.emit('exit', 0, null);
          child.emit('close', 0, null);
        },
      });
    };
    return child;
  });
  syncBuiltinESMExports();
  t.after(() => {
    spawn.mock.restore();
    syncBuiltinESMExports();
  });

  async function start() {
    const client = new EventEmitter();
    client.login = async token => assert.equal(token, env.DISCORD_TOKEN);
    await startBot({ client, env });
    const listeners = client.listeners('interactionCreate');
    assert.equal(listeners.length, 1);
    return listeners[0];
  }

  const card = {
    id: '1001', name: 'sample', display_name: '示例', rarity: 'SR', series: 'sample',
    first_obtained_at: '2026-08-10T15:24:11Z', image_path: join(dir, 'image.jpg'),
  };
  await writeFile(card.image_path, 'image');
  return { receive: await start(), start, jobs, logs, card, dir };
}

function interaction(commandName, subcommand, overrides = {}) {
  const calls = [];
  const record = name => async (...args) => { calls.push([name, ...args]); };
  return {
    guildId, user: { id: owner }, attachmentSizeLimit: 100, calls,
    isChatInputCommand: () => !!commandName, commandName,
    options: {
      getSubcommand: () => subcommand, getUser: () => ({ id: other }),
      getString: key => inventory[key],
    },
    isButton: () => !commandName, customId: next, message: { id: 'message' },
    deferReply: record('deferReply'), deferUpdate: record('deferUpdate'),
    editReply: record('editReply'), followUp: record('followUp'), reply: record('reply'),
    ...overrides,
  };
}

async function exchange({ receive, jobs }, input, request, result, method = 'editReply') {
  const ack = input.isButton() ? 'deferUpdate' : 'deferReply';
  const gate = Promise.withResolvers();
  input[ack] = (...args) => {
    input.calls.push([ack, ...args]);
    return gate.promise;
  };
  const before = jobs.length;
  const pending = receive(input);
  await setImmediate();
  assert.deepEqual(input.calls, [[ack]]);
  assert.equal(jobs.length, before);
  gate.resolve();
  await setImmediate();
  assert.equal(jobs.length, before + 1);
  assert.deepEqual(jobs[before].request, { protocol_version: 1, ...request });
  assert.deepEqual(input.calls, [[ack]]);
  jobs[before].finish(result);
  await pending;
  assert.equal(jobs.length, before + 1);
  assert.deepEqual(input.calls.map(([name]) => name), [ack, method]);
  const message = input.calls[1][1];
  assert.ok(!('flags' in message) && !('ephemeral' in message));
  return message;
}

test('update and rollback block concurrent draws across restart until final health', async t => {
  const bot = await setup(t, true);
  const marker = join(bot.dir, 'update-in-progress');
  await writeFile(marker, '');
  for (const receive of [bot.receive, await bot.start()]) {
    await Promise.all(Array.from({ length: 4 }, async () => {
      const input = interaction('draw');
      await receive(input);
      assert.deepEqual(input.calls, [['deferReply'], ['editReply', { content: '系统正在维护，请稍后再试。' }]]);
    }));
    assert.equal(bot.jobs.length, 0);
  }
  await rm(marker);
  await exchange(bot, interaction('draw'), { action: 'draw', user_id: owner },
    { ok: false, error_code: 'DB_ERROR', message: 'mock' });
});

test('AC1 only player commands and buttons in the configured guild reach handlers', async t => {
  const { receive, jobs, logs } = await setup(t);
  const ignored = [interaction('profile'), interaction('inventory'),
    interaction('draw', null, { isChatInputCommand: () => false })];
  for (const name of ['health', 'migrate', 'admin', 'shop', 'upgrade', 'unknown']) {
    ignored.push(interaction(name), interaction('inudoge', name));
  }
  for (const guildId of [null, undefined, '1001']) {
    ignored.push(interaction('draw', null, { guildId }), interaction('inudoge', 'profile', { guildId }),
      interaction('inudoge', 'inventory', { guildId }), interaction(null, null, { guildId }));
  }
  for (const input of ignored) {
    await receive(input);
    assert.deepEqual(input.calls, []);
  }
  assert.deepEqual(jobs, []);
  assert.deepEqual(logs, []);
});

test('AC2 AC4 draw and today each use one public request and display the returned card', async t => {
  const bot = await setup(t);
  const request = { action: 'draw', user_id: owner };
  const draw = await exchange(bot, interaction('draw'), request, {
    ok: true, card: bot.card, draw: { is_new: false, ur_rate_bp: 200, next_ur_rate_bp: 250 },
    stats: { total_draws: 57, non_ur_streak: 3 },
  });
  assert.equal(draw.embeds[0].data.description, 'Duplicate');
  assert.equal(draw.embeds[0].data.fields.at(-1).value, '57');
  const today = await exchange(bot, interaction('draw'), request, {
    ok: false, error_code: 'ALREADY_DREW_TODAY', message: 'private',
    today_card: { ...bot.card, display_name: '今日' }, next_draw_at: '2026-08-16T09:00:00.999Z',
  });
  assert.equal(today.embeds[0].data.title, '[SR] 今日');
  assert.equal(today.embeds[0].data.description,
    '你今天已经抽过了。\n下次可抽卡时间为 <t:1786870800:F>（<t:1786870800:R>）。');
});

test('AC2 AC3 AC4 profile target cannot turn the caller’s inventory page after restart', async t => {
  const bot = await setup(t);
  const profile = await exchange(bot, interaction('inudoge', 'profile'), {
    action: 'profile', user_id: other,
  }, {
    ok: true, stats: { total_draws: 61, unique_cards: 41, unique_ur_cards: 7,
      non_ur_streak: 9, current_ur_rate_bp: 321, drew_today: true },
  });
  assert.deepEqual(profile.embeds[0].data.fields.map(f => f.value), ['61', '41', '7', '9', '3.21%', '是']);
  const page = { ok: true, page: 1, page_size: 1, total_items: 3, total_pages: 3, cards: [bot.card] };
  const first = await exchange(bot, interaction('inudoge', 'inventory'), inventory, page);
  const customId = first.components[0].toJSON().components[2].custom_id;
  assert.equal(customId, next);
  bot.receive = await bot.start();
  const denied = interaction(null, null, { customId, user: { id: other } });
  await bot.receive(denied);
  assert.deepEqual(denied.calls, [['reply', { content: '只有打开这个背包的玩家才能翻页。', flags: 64 }]]);
  assert.equal(bot.jobs.length, 2);
  const second = await exchange(bot, interaction(null, null, { customId }), { ...inventory, page: 2 },
    { ...page, page: 2, cards: [{ ...bot.card, id: '1025', display_name: '第二张' }] });
  assert.equal(second.embeds[0].data.title, '[SR] 第二张');
  assert.equal(second.embeds[0].data.footer.text, '第 2 / 3 张');
  assert.deepEqual(second.attachments, []);
  assert.equal(second.files[0].name, 'card_1025.jpg');
});

test('AC4 empty pages and failures stay public without exposing raw errors', async t => {
  const bot = await setup(t);
  const malformed = interaction(null, null, { customId: 'inv:next' });
  await bot.receive(malformed);
  assert.deepEqual(malformed.calls, [['reply', { content: fallback }]]);
  assert.equal(bot.jobs.length, 0);
  const empty = await exchange(bot, interaction('inudoge', 'inventory'), inventory,
    { ok: true, page: 1, page_size: 1, total_items: 0, total_pages: 0, cards: [] });
  assert.deepEqual(empty, { content: '没有符合条件的卡片。', embeds: [], attachments: [], files: [], components: [] });
  const failed = await exchange(bot, interaction(), { ...inventory, page: 2 },
    { ok: false, error_code: 'PAGE_OUT_OF_RANGE', message: 'private' }, 'followUp');
  assert.deepEqual(failed, { content: '这张卡片已不在当前位置，请重新打开背包。' });
  for (const result of [{ ok: true }, { ok: false, error_code: 'mock-token', message: 'private' }]) {
    const message = await exchange(bot, interaction('inudoge', 'profile'),
      { action: 'profile', user_id: other }, result);
    assert.deepEqual(message, { content: fallback });
  }
  assert.equal(bot.logs.at(-2).error_code, 'ENGINE_PROTOCOL_ERROR');
  assert.doesNotMatch(JSON.stringify(bot.logs), /private|mock-token/);
});

test('AC2 AC3 failed acknowledgements stop dispatch and leave the listener usable', async t => {
  const bot = await setup(t);
  const reject = async () => { throw new Error('mock-token'); };
  for (const input of [interaction('draw'), interaction('inudoge', 'profile'),
    interaction('inudoge', 'inventory'), interaction()]) {
    await bot.receive({ ...input, deferReply: reject, deferUpdate: reject });
    assert.deepEqual(input.calls, []);
  }
  assert.equal(bot.jobs.length, 0);
  assert.deepEqual(bot.logs.map(log => log.event), Array(4).fill('interaction_failed'));
  assert.doesNotMatch(JSON.stringify(bot.logs), /mock-token/);
  await exchange(bot, interaction(), { ...inventory, page: 2 },
    { ok: false, error_code: 'DB_ERROR', message: 'private' }, 'followUp');
});

test('AC5 commands and pagination share four processes and 32 waiting slots', async t => {
  const { receive, jobs, logs } = await setup(t);
  const inputs = Array.from({ length: 36 }, () => interaction('draw'));
  inputs[4] = interaction('inudoge', 'profile');
  inputs[5] = interaction('inudoge', 'inventory');
  inputs[6] = interaction();
  const pending = inputs.map(input => receive(input));
  const overflow = interaction('inudoge', 'inventory');
  await receive(overflow);
  assert.deepEqual(overflow.calls, [['deferReply'], ['editReply', { content: fallback }]]);
  assert.equal(logs[0].error_code, 'ENGINE_BUSY');
  for (let i = 0; i < inputs.length; ++i) {
    assert.equal(jobs.length, Math.min(i + 4, inputs.length));
    jobs[i].finish({ ok: false, error_code: 'DB_ERROR', message: 'private' });
    await pending[i];
  }
  assert.deepEqual(jobs.slice(4, 7).map(job => job.request.action), ['profile', 'inventory', 'inventory']);
  assert.equal(jobs[6].request.page, 2);
  assert.equal(jobs.length, 36);
});

test('AC4 unexpected failures after acknowledgement still answer publicly without another engine call', async t => {
  const bot = await setup(t);
  // discord.js marks the interaction as deferred once the acknowledgement succeeds.
  const acknowledged = (...args) => {
    const input = interaction(...args);
    for (const ack of ['deferReply', 'deferUpdate']) {
      input[ack] = async () => {
        input.calls.push([ack]);
        input.deferred = true;
      };
    }
    return input;
  };
  // A title beyond Discord's 256-character limit makes the embed builder throw.
  const longCard = { ...bot.card, display_name: 'x'.repeat(300) };

  const draw = acknowledged('draw');
  const drawing = bot.receive(draw);
  await setImmediate();
  bot.jobs.at(-1).finish({
    ok: true, card: longCard, draw: { is_new: true, ur_rate_bp: 200, next_ur_rate_bp: 200 },
    stats: { total_draws: 1, non_ur_streak: 1 },
  });
  await drawing;
  assert.deepEqual(draw.calls, [['deferReply'], ['editReply', {
    content: fallback, embeds: [], components: [], attachments: [], files: [],
  }]]);

  const button = acknowledged();
  const paging = bot.receive(button);
  await setImmediate();
  bot.jobs.at(-1).finish({ ok: true, page: 2, page_size: 1, total_items: 3, total_pages: 3, cards: [longCard] });
  await paging;
  assert.deepEqual(button.calls, [['deferUpdate'], ['followUp', { content: fallback }]]);

  assert.equal(bot.jobs.length, 2);
  assert.deepEqual(bot.logs.filter(log => log.event).map(log => log.event),
    ['interaction_failed', 'interaction_failed']);

  // A rejected fallback is swallowed and the listener keeps working.
  const expired = acknowledged('inudoge', 'profile');
  expired.editReply = async () => { throw new Error('mock-token'); };
  const pending = bot.receive(expired);
  await setImmediate();
  bot.jobs.at(-1).finish({ ok: true, stats: { total_draws: 0, unique_cards: 0, unique_ur_cards: 0,
    non_ur_streak: 0, current_ur_rate_bp: 200, drew_today: false } });
  await pending;
  assert.equal(bot.jobs.length, 3);
  assert.doesNotMatch(JSON.stringify(bot.logs), /mock-token/);
});
