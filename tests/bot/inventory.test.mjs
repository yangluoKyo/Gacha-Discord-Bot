import assert from 'node:assert/strict';
import { mkdir, mkdtemp, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { handleInudoge } from '../../bot/commands/inudoge.js';
import { handleInventoryButton } from '../../bot/components/inventoryPagination.js';
import { parseEngineResponse } from '../../bot/services/engineProtocol.js';
import { createLogger } from '../../bot/services/logger.js';

const guildId = '1234';
const owner = '123456789012345678';
const next = 'inv:next:123456789012345678:4:::obtained:desc';
const filtered = 'inv:next:123456789012345678:4:SR:dragonmaid:obtained:desc';
const fallback = '系统暂时无法完成操作，请稍后再试。';
const base = { action: 'inventory', user_id: owner, page_size: 1, sort: 'obtained', order: 'desc' };
const empty = {
  ok: true, protocol_version: 1, action: 'inventory', user_id: owner,
  page: 1, page_size: 1, total_items: 0, total_pages: 0, cards: [],
};
const emptyMessage = {
  content: '没有符合条件的卡片。', embeds: [], attachments: [], files: [], components: [],
};

async function fixture(t) {
  const dir = await mkdtemp(join(tmpdir(), 'inudoge-inventory-'));
  t.after(() => rm(dir, { recursive: true, force: true }));
  const image_path = join(dir, '[SR]示例 卡.jpg');
  await writeFile(image_path, 'old');
  return {
    id: '9007199254740993123', name: '示例 卡', display_name: '展示名', rarity: 'SR',
    series: 'dragonmaid', first_obtained_at: '2026-08-10T15:24:11.999Z', image_path,
  };
}

function page(card, page = 1, count = 23) {
  return { ...empty, page, total_items: count, total_pages: count, cards: [card] };
}

function mock(result = empty, overrides = {}) {
  const calls = [];
  const logs = [];
  const record = name => async (...args) => { calls.push([name, ...args]); };
  const interaction = {
    guildId, user: { id: owner }, message: { id: 'one' }, attachmentSizeLimit: 3,
    deferReply: record('deferReply'), deferUpdate: record('deferUpdate'),
    editReply: record('edit'), reply: record('reply'), followUp: record('followUp'),
    ...overrides,
  };
  const services = {
    guildId, logger: createLogger(line => logs.push(JSON.parse(line))),
    async engineRunner(request) {
      calls.push(['engine', request]);
      return typeof result === 'function' ? result() : result;
    },
  };
  function open(options = {}) {
    const command = { getSubcommand: () => 'inventory', getString: key => options[key] ?? null };
    return handleInudoge({ ...interaction, options: command }, services);
  }
  function click(customId = next, handler = handleInventoryButton) {
    return handler({ ...interaction, customId }, services);
  }
  return { calls, logs, open, click };
}

function edited({ calls }, ack, request) {
  assert.equal(calls.length, 3);
  assert.deepEqual(calls.slice(0, 2), [[ack], ['engine', request]]);
  assert.equal(calls[2][0], 'edit');
  const message = calls[2][1];
  assert.ok(!('flags' in message) && !('ephemeral' in message));
  return message;
}

function buttons(message) {
  assert.equal(message.components.length, 1);
  const row = message.components[0].toJSON();
  assert.equal(row.type, 1);
  return row.components;
}

test('AC1 foreign guilds and DMs ignore both commands and buttons before validation', async () => {
  for (const guildId of [null, undefined, '4321']) {
    const ctx = mock(empty, { guildId });
    await ctx.open();
    await ctx.click();
    await ctx.click('bad');
    assert.deepEqual(ctx.calls, []);
    assert.deepEqual(ctx.logs, []);
  }
});

test('AC1 command waits for public acknowledgement and stops on rejection', async () => {
  const ack = Promise.withResolvers();
  const ctx = mock(empty, {
    deferReply(...args) {
      assert.deepEqual(args, []);
      return ack.promise;
    },
  });
  const pending = ctx.open();
  await Promise.resolve();
  assert.deepEqual(ctx.calls, []);
  ack.resolve();
  await pending;
  assert.deepEqual(ctx.calls, [['engine', { ...base, page: 1 }], ['edit', emptyMessage]]);
  const failed = mock(empty, { async deferReply() { throw new Error('ack'); } });
  await assert.rejects(failed.open(), /ack/);
  assert.deepEqual(failed.calls, []);
});

test('AC2 invalid series is rejected publicly before any query', async () => {
  for (const series of ['', 'A', 'abc.', 'x:y', 'x y', 'a'.repeat(33)]) {
    const ctx = mock();
    await ctx.open({ series });
    assert.deepEqual(ctx.calls, [['deferReply'], ['edit', { content: '系列标识格式不正确。' }]]);
  }
});

test('AC2 AC4 omitted, single and combined filters and sort directions survive paging', async t => {
  const card = await fixture(t);
  for (const [options, expected] of [
    [{}, {}],
    [{ sort: 'obtained', rarity: 'SR' }, { rarity: 'SR' }],
    [{ series: '-' }, { series: '-' }],
    [{ series: 'x_'.repeat(16), sort: 'id' }, { series: 'x_'.repeat(16), sort: 'id', order: 'asc' }],
    [{ rarity: 'SR', series: 'dragonmaid', sort: 'rarity' },
      { rarity: 'SR', series: 'dragonmaid', sort: 'rarity', order: 'desc' }],
  ]) {
    const ctx = mock(page(card));
    await ctx.open(options);
    const request = { ...base, ...expected };
    const message = edited(ctx, 'deferReply', { ...request, page: 1 });
    const another = mock();
    await another.click(buttons(message)[2].custom_id);
    edited(another, 'deferUpdate', { ...request, page: 2 });
  }
});

test('AC3 AC6 unknown series and emptied inventory clear all message fields', async () => {
  const ctx = mock();
  await ctx.open({ series: 'unknown' });
  assert.deepEqual(edited(ctx, 'deferReply', { ...base, page: 1, series: 'unknown' }), emptyMessage);
  const another = mock();
  await another.click();
  assert.deepEqual(edited(another, 'deferUpdate', { ...base, page: 4 }), emptyMessage);
});

test('AC3 AC4 single, first, middle and last pages use four distinct bounded targets', async t => {
  const card = await fixture(t);
  for (const [current, total, targets, disabled] of [
    [1, 1, [1, 1, 1, 1], [true, true, true, true]],
    [1, 2, [1, 1, 2, 2], [true, true, false, false]],
    [3, 23, [1, 2, 4, 23], [false, false, false, false]],
    [23, 23, [1, 22, 23, 23], [false, false, true, true]],
  ]) {
    const ctx = mock(page(card, current, total));
    await ctx.click(`inv:last:${owner}:${current}:SR:dragonmaid:obtained:desc`);
    const message = edited(ctx, 'deferUpdate', {
      ...base, page: current, rarity: 'SR', series: 'dragonmaid',
    });
    assert.equal(message.embeds.length, 1);
    const embed = message.embeds[0].toJSON();
    assert.equal(embed.title, '[SR] 展示名');
    assert.equal(embed.color, 0xe6e6fa);
    assert.deepEqual(embed.fields.map(f => f.value), ['dragonmaid', card.id, '<t:1786375451:D>']);
    assert.equal(embed.footer.text, `第 ${current} / ${total} 张`);
    assert.equal(embed.image.url, 'attachment://card_9007199254740993123.jpg');
    const row = buttons(message);
    assert.deepEqual(row.map(b => b.label), ['⏮ 首张', '◀ 上一张', '▶ 下一张', '⏭ 末张']);
    assert.deepEqual(row.map(b => b.disabled), disabled);
    assert.deepEqual(row.map(b => b.custom_id), ['first', 'prev', 'next', 'last'].map(
      (op, i) => `inv:${op}:${owner}:${targets[i]}:SR:dragonmaid:obtained:desc`));
    assert.equal(new Set(row.map(b => b.custom_id)).size, 4);
    for (const button of row) assert.ok(button.custom_id.length <= 100);
  }
});

test('AC4 both documented IDs round-trip and work in a freshly loaded module', async t => {
  const card = await fixture(t);
  for (const [id, filters] of [[next, {}], [filtered, { rarity: 'SR', series: 'dragonmaid' }]]) {
    const ctx = mock(page(card, 3));
    await ctx.click(id.replace(':4:', ':3:'));
    const message = edited(ctx, 'deferUpdate', { ...base, ...filters, page: 3 });
    const saved = buttons(message)[2].custom_id;
    assert.equal(saved, id);
    const fresh = await import('../../bot/components/inventoryPagination.js?restart=' + id.length);
    const current = mock(page(card, 4, 24));
    await current.click(saved, fresh.handleInventoryButton);
    const updated = edited(current, 'deferUpdate', { ...base, ...filters, page: 4 });
    assert.equal(updated.embeds[0].toJSON().footer.text, '第 4 / 24 张');
    assert.equal(buttons(updated)[3].custom_id.split(':')[3], '24');
  }
});

test('AC4 malformed IDs are rejected publicly before ownership or engine access', async () => {
  for (const id of [
    null, '', 'inv:next', next + ':', next.replace('inv', 'bag'), next.replace('next', 'toString'),
    next.replace(owner, ''), next.replace(owner, 'other'), next.replace(':::', '::'),
    ...['', '0', '-1', '1.2', '1e2', ' 2', '9007199254740993'].map(n => next.replace(':4:', ':' + n + ':')),
    filtered.replace('SR', 'X'), filtered.replace('dragonmaid', 'BAD'),
    filtered.replace('dragonmaid', 'a'.repeat(33)), next.replace('obtained', 'date'),
    next.replace('desc', 'asc'), next.replace('obtained', 'id'),
  ]) {
    const ctx = mock();
    await ctx.click(id);
    assert.deepEqual(ctx.calls, [['reply', { content: fallback }]]);
    assert.equal(ctx.logs.length, 1);
    assert.equal(ctx.logs[0].error_code, 'ENGINE_PROTOCOL_ERROR');
    assert.equal(ctx.logs[0].reason, 'pagination');
  }
});

test('AC4 generation and parsing accept exactly 100 characters and reject 101 without truncation', async t => {
  const card = await fixture(t);
  const template = 'inv:first::1:SSR:' + 'x'.repeat(32) + ':obtained:desc';
  const id = '9'.repeat(100 - template.length);
  const filters = { rarity: 'SSR', series: 'x'.repeat(32) };
  const ctx = mock(page(card), { user: { id } });
  await ctx.open(filters);
  const message = edited(ctx, 'deferReply', { ...base, user_id: id, page: 1, ...filters });
  const saved = buttons(message)[0].custom_id;
  assert.equal(saved.length, 100);
  const click = mock(empty, { user: { id } });
  await click.click(saved);
  edited(click, 'deferUpdate', { ...base, user_id: id, page: 1, ...filters });

  const long = mock(page(card), { user: { id: id + '9' } });
  await long.open(filters);
  assert.deepEqual(long.calls.at(-1), ['edit', { content: fallback }]);
  assert.equal(long.logs[0].reason, 'pagination');
  const invalid = mock(empty, { user: { id: id + '9' } });
  await invalid.click(saved.replace(id, id + '9'));
  assert.deepEqual(invalid.calls, [['reply', { content: fallback }]]);
});

test('AC5 only the owner may turn pages, even after selecting another profile', async () => {
  const other = mock(empty, {
    user: { id: '123456789012345679' }, options: { getUser: () => ({ id: owner }) },
    message: undefined,
  });
  await other.click();
  assert.deepEqual(other.calls, [['reply', { content: '只有打开这个背包的玩家才能翻页。', flags: 64 }]]);
});

async function retry() {
  const ctx = mock();
  await ctx.click();
  edited(ctx, 'deferUpdate', { ...base, page: 4 });
}

test('AC5 reserve synchronously, ignore repeated clicks, allow another message and release after confirmation', async () => {
  const ack = Promise.withResolvers();
  const first = mock(empty, { deferUpdate: () => ack.promise });
  const pending = first.click();
  const duplicate = mock();
  await duplicate.click();
  await duplicate.click();
  assert.deepEqual(duplicate.calls, [['deferUpdate'], ['deferUpdate']]);
  const other = mock(empty, { message: { id: 'two' } });
  await other.click();
  edited(other, 'deferUpdate', { ...base, page: 4 });
  assert.deepEqual(first.calls, []);
  ack.resolve();
  await pending;
  assert.deepEqual(first.calls, [['engine', { ...base, page: 4 }], ['edit', emptyMessage]]);
  await retry();
});

test('AC5 failed confirmation releases only the reservation this click owns', async () => {
  const ack = Promise.withResolvers();
  const first = mock(empty, { deferUpdate: () => ack.promise });
  const pending = first.click();
  const duplicate = mock(empty, { async deferUpdate() { throw new Error('duplicate'); } });
  await assert.rejects(duplicate.click(), /duplicate/);
  const ignored = mock();
  await ignored.click();
  assert.deepEqual(ignored.calls, [['deferUpdate']]);
  ack.reject(new Error('ack failed'));
  await assert.rejects(pending, /ack failed/);
  assert.deepEqual(first.calls, []);
  assert.deepEqual(duplicate.calls, []);
  await retry();
});

test('AC5 a pending query and its public failure notice both block duplicate queries', async () => {
  const query = Promise.withResolvers();
  const notice = Promise.withResolvers();
  const sending = Promise.withResolvers();
  const ctx = mock(() => query.promise, {
    followUp(message) { sending.resolve(message); return notice.promise; },
  });
  const pending = ctx.click();
  const duplicate = mock();
  await duplicate.click();
  assert.deepEqual(ctx.calls, [['deferUpdate'], ['engine', { ...base, page: 4 }]]);
  query.resolve({ ok: false, error_code: 'ENGINE_BUSY' });
  assert.deepEqual(await sending.promise, { content: fallback });
  await duplicate.click();
  assert.deepEqual(duplicate.calls, [['deferUpdate'], ['deferUpdate']]);
  notice.reject(new Error('followUp failed'));
  await assert.rejects(pending, /followUp failed/);
  await retry();
});

test('AC5 AC7 editing holds the reservation, edit failure logs no private data and sends no substitute', async () => {
  const editing = Promise.withResolvers();
  const started = Promise.withResolvers();
  const ctx = mock(empty, { editReply() { started.resolve(); return editing.promise; } });
  const pending = ctx.click();
  await started.promise;
  const ignored = mock();
  await ignored.click();
  assert.deepEqual(ignored.calls, [['deferUpdate']]);
  editing.reject(new Error('private /internal/path'));
  await pending;
  assert.deepEqual(ctx.calls, [['deferUpdate'], ['engine', { ...base, page: 4 }]]);
  assert.equal(ctx.logs.length, 1);
  assert.deepEqual(ctx.logs[0], { timestamp: ctx.logs[0].timestamp, event: 'inventory_edit_failed' });
  await retry();
});

test('AC6 a new image replaces the original attachment, embed, footer and controls', async t => {
  const card = await fixture(t);
  const ctx = mock(page(card));
  await ctx.open();
  const before = edited(ctx, 'deferReply', { ...base, page: 1 });
  assert.equal(before.files[0].attachment.toString(), 'old');
  const image_path = card.image_path + '.png';
  await writeFile(image_path, 'new');
  const another = mock(page({ ...card, image_path, id: '2', display_name: '新图' }, 2, 2));
  await another.click(buttons(before)[2].custom_id);
  const after = edited(another, 'deferUpdate', { ...base, page: 2 });
  assert.deepEqual(after.attachments, []);
  assert.equal(after.files.length, 1);
  assert.equal(after.files[0].name, 'card_2.png');
  assert.equal(after.files[0].attachment.toString(), 'new');
  const embed = after.embeds[0].toJSON();
  assert.equal(embed.title, '[SR] 新图');
  assert.equal(embed.image.url, 'attachment://card_2.png');
  assert.equal(embed.footer.text, '第 2 / 2 张');
  assert.deepEqual(buttons(after).map(b => b.disabled), [false, false, true, true]);
});

test('AC6 missing, unreadable and oversized images preserve cards and buttons on open and update', async t => {
  const card = await fixture(t);
  const directory = card.image_path + '.png';
  await mkdir(directory);
  for (const [reason, image_path] of [
    ['missing', card.image_path + '.jpeg'], ['unreadable', directory], ['too_large', card.image_path],
  ]) {
    for (const current of [1, 4]) {
      const ctx = mock(page({ ...card, image_path }, current), { attachmentSizeLimit: 2 });
      if (current === 1) await ctx.open();
      else await ctx.click();
      const message = edited(ctx, current === 1 ? 'deferReply' : 'deferUpdate', { ...base, page: current });
      assert.deepEqual(message.attachments, []);
      assert.deepEqual(message.files, []);
      const embed = message.embeds[0].toJSON();
      assert.equal(embed.image, undefined);
      assert.equal(embed.title, '[SR] 展示名');
      assert.equal(embed.footer.text, `第 ${current} / 23 张`);
      assert.equal(embed.fields.find(f => f.name === '卡图').value, '卡图暂时无法显示，请联系管理员。');
      assert.equal(buttons(message).length, 4);
      assert.equal(ctx.logs[0].reason, reason);
    }
  }
});

test('AC5 AC7 command errors edit publicly, page errors follow up publicly without replacing the card', async t => {
  const card = await fixture(t);
  const malformed = parseEngineResponse(JSON.stringify({ ...page(card), page_size: 2 }),
    'inventory', { logger: createLogger(() => {}) });
  assert.equal(malformed.error_code, 'ENGINE_PROTOCOL_ERROR');
  for (const [result, content] of [
    [{ ok: false, error_code: 'PAGE_OUT_OF_RANGE' }, '这张卡片已不在当前位置，请重新打开背包。'],
    [{ ok: false, error_code: 'CONFIG_ERROR' }, '当前抽卡系统配置异常，请联系管理员。'],
    [{ ok: false, error_code: 'DB_ERROR', message: 'private' }, fallback],
    [{ ok: false, error_code: 'ENGINE_TIMEOUT' }, fallback],
    [{ ok: false, error_code: 'UNKNOWN' }, fallback],
    [malformed, fallback], [page({ ...card, image_path: card.image_path + '.JPG' }), fallback],
    [async () => { throw new Error('private /internal/path'); }, fallback],
  ]) {
    const command = mock(result);
    await command.open();
    assert.deepEqual(edited(command, 'deferReply', { ...base, page: 1 }), { content });
    const click = mock(result);
    await click.click();
    assert.deepEqual(click.calls, [
      ['deferUpdate'], ['engine', { ...base, page: 4 }], ['followUp', { content }],
    ]);
    assert.doesNotMatch(JSON.stringify([command.logs, click.logs]), /private|internal\/path/);
    await retry();
  }
});
