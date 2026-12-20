import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import test from 'node:test';
import { drawCardMessage, inventoryCardMessage } from '../../bot/presentation/cardMessage.js';
import {
  formatFirstObtained, formatNextDraw, formatRateBp,
} from '../../bot/presentation/formatters.js';
import { createLogger } from '../../bot/services/logger.js';

const bytes = Buffer.from([1, 2, 3, 4]);
const interaction = { attachmentSizeLimit: bytes.length };
const buttons = [{ type: 1, components: [{ type: 2, custom_id: 'mock' }] }];
const nextDraw = '下次可抽卡时间为 <t:1786870800:F>（<t:1786870800:R>）。';

async function fixture(t, ext = '.jpg') {
  const dir = await fs.mkdtemp(join(tmpdir(), 'inudoge-card-'));
  t.after(() => fs.rm(dir, { recursive: true, force: true }));
  const image_path = join(dir, '[SR]示例 卡' + ext);
  await fs.writeFile(image_path, bytes);
  return {
    id: '9007199254740993123', name: '示例 卡', display_name: '展示名',
    rarity: 'SR', series: 'sample-1', image_path,
  };
}

function draw(card, is_new = true) {
  return { ok: true, card, draw: { is_new }, stats: { total_draws: 57 } };
}

function today(today_card) {
  return {
    ok: false, error_code: 'ALREADY_DREW_TODAY', message: 'private diagnostic',
    today_card, next_draw_at: '2026-08-16T09:00:00Z',
  };
}

function inventory(card, page = 3) {
  return {
    page, total_items: 23,
    cards: [{ ...card, first_obtained_at: '2026-08-10T15:24:11.999Z' }],
  };
}

function embed(message) {
  assert.equal(message.embeds.length, 1);
  return message.embeds[0].toJSON();
}

test('AC1 UTC instants use whole seconds for both reset styles and the collection date', () => {
  assert.equal(formatNextDraw('2026-08-16T09:00:00Z'), nextDraw);
  assert.equal(formatNextDraw('2026-08-16T09:00:00.999Z'), nextDraw);
  assert.equal(formatFirstObtained('2026-08-10T15:24:11.999Z'), '<t:1786375451:D>');
  for (const format of [formatNextDraw, formatFirstObtained]) {
    assert.throws(() => format('invalid'), /ENGINE_PROTOCOL_ERROR/);
  }
});

test('AC2 percentages preserve basis points without trailing zeroes', () => {
  assert.deepEqual([0, 1, 200, 250, 9999, 10000].map(formatRateBp),
    ['0%', '0.01%', '2%', '2.5%', '99.99%', '100%']);
  for (const bp of [-1, 10001, 1.5, NaN, Infinity, '200', null, true]) {
    assert.throws(() => formatRateBp(bp), /ENGINE_PROTOCOL_ERROR/);
  }
});

test('AC3 all card views share five colors, series and display name precedence', async t => {
  const base = await fixture(t);
  const colors = { N: 0xffffff, R: 0x0000ff, SR: 0xe6e6fa, SSR: 0xffd700, UR: 0xff0000 };
  for (const [rarity, color] of Object.entries(colors)) {
    for (const useDisplayName of [true, false]) {
      const card = { ...base, rarity };
      if (!useDisplayName) delete card.display_name;
      for (const message of [
        await drawCardMessage(draw(card), interaction),
        await drawCardMessage(today(card), interaction),
        await inventoryCardMessage(inventory(card), interaction, buttons),
      ]) {
        const data = embed(message);
        assert.equal(data.title, `[${rarity}] ${useDisplayName ? '展示名' : '示例 卡'}`);
        assert.equal(data.color, color);
        assert.deepEqual(data.fields[0], { name: '系列', value: 'sample-1' });
        assert.equal(data.image.url, 'attachment://card_9007199254740993123.jpg');
      }
    }
  }
});

test('AC1 AC3 new and duplicate draws show totals, retrieval shows only the next reset', async t => {
  const card = await fixture(t);
  for (const isNew of [true, false]) {
    const data = embed(await drawCardMessage(draw(card, isNew), interaction));
    assert.equal(data.description, isNew ? 'New Card!' : 'Duplicate');
    assert.deepEqual(data.fields[1], { name: 'Total Draws', value: '57' });
  }
  const data = embed(await drawCardMessage(today(card), interaction));
  assert.equal(data.description, '你今天已经抽过了。\n' + nextDraw);
  assert.deepEqual(data.fields, [{ name: '系列', value: 'sample-1' }]);
  assert.doesNotMatch(JSON.stringify(data), /private diagnostic|New Card|Duplicate|Total Draws/);
});

test('AC4 safe filenames match large images at the exact interaction limit', async t => {
  for (const ext of ['.png', '.jpg', '.jpeg']) {
    const card = await fixture(t, ext);
    const message = await drawCardMessage(draw(card), interaction);
    assert.equal(message.files.length, 1);
    const [file] = message.files;
    assert.equal(file.name, 'card_9007199254740993123' + ext);
    assert.deepEqual(file.attachment, bytes);
    assert.equal(embed(message).image.url, 'attachment://' + file.name);
  }
});

test('AC4 invalid IDs, paths and extensions are protocol errors before image fallback', async t => {
  const card = await fixture(t);
  const logger = { warn: t.mock.fn() };
  const reject = overrides => assert.rejects(
    drawCardMessage(draw({ ...card, ...overrides }), interaction, logger),
    /ENGINE_PROTOCOL_ERROR/
  );
  for (const id of [0, 1, '', '0', '01', '-1', '../1', '1.5', '1\n']) await reject({ id });
  for (const suffix of ['.PNG', '.Jpg', '.JPeG', '.gif', '.png.exe', '.']) {
    await reject({ image_path: card.image_path + suffix });
  }
  await reject({ image_path: 'relative.jpg' });
  assert.equal(logger.warn.mock.callCount(), 0);
});

test('AC1 AC6 inventory replaces the previous attachment, preserves ID, date, footer and buttons', async t => {
  const card = await fixture(t);
  const message = await inventoryCardMessage(inventory(card), interaction, buttons);
  assert.deepEqual(message.attachments, []);
  assert.equal(message.files.length, 1);
  assert.equal(message.files[0].name, 'card_9007199254740993123.jpg');
  assert.equal(message.content, null);
  assert.deepEqual(message.components, buttons);
  const data = embed(message);
  assert.equal(data.footer.text, '第 3 / 23 张');
  assert.deepEqual(data.fields, [
    { name: '系列', value: 'sample-1' },
    { name: '卡片编号', value: '9007199254740993123' },
    { name: '首次获得时间', value: '<t:1786375451:D>' },
  ]);
});

test('AC6 an empty result clears the previous embed, buttons and attachments', async () => {
  const empty = { cards: [], page: 1, total_items: 0 };
  assert.deepEqual(await inventoryCardMessage(empty, interaction, buttons), {
    content: '没有符合条件的卡片。', embeds: [], components: [], attachments: [], files: [],
  });
});

for (const reason of ['missing', 'unreadable', 'too_large']) {
  test(`AC5 ${reason} keeps draw, retrieval, first inventory and page results intact`, async t => {
    const card = await fixture(t);
    const lines = [];
    const logger = createLogger(line => lines.push(JSON.parse(line)));
    const views = [
      (c, i) => drawCardMessage(draw(c), i, logger),
      (c, i) => drawCardMessage(draw(c, false), i, logger),
      (c, i) => drawCardMessage(today(c), i, logger),
      (c, i) => inventoryCardMessage(inventory(c, 1), i, buttons, logger),
      (c, i) => inventoryCardMessage(inventory(c), i, buttons, logger),
    ];
    const original = await Promise.all(views.map(view => view(card, interaction)));
    const limit = reason === 'too_large' ? bytes.length - 1 : bytes.length;
    if (reason !== 'too_large') await fs.unlink(card.image_path);
    if (reason === 'unreadable') await fs.mkdir(card.image_path);
    for (const [index, view] of views.entries()) {
      const message = await view(card, { attachmentSizeLimit: limit });
      assert.deepEqual(message.files, []);
      assert.deepEqual(message.components, original[index].components);
      assert.deepEqual(message.attachments, original[index].attachments);
      const expected = embed(original[index]);
      delete expected.image;
      const actual = embed(message);
      assert.deepEqual(actual.fields.filter(field => field.name === '卡图'),
        [{ name: '卡图', value: '卡图暂时无法显示，请联系管理员。' }]);
      actual.fields = actual.fields.filter(field => field.name !== '卡图');
      assert.deepEqual(actual, expected);

      assert.equal(lines.length, index + 1);
      const { timestamp, ...entry } = lines[index];
      assert.ok(timestamp);
      assert.deepEqual(entry, {
        event: 'card_image_unavailable', card_id: card.id, reason,
        ...(reason === 'too_large' ? { size: bytes.length, limit } : {}),
      });
    }
  });
}

test('AC5 permission failure and growth after stat cannot upload unchecked bytes', async t => {
  const card = await fixture(t);
  const logger = { warn: t.mock.fn() };
  const read = t.mock.method(fs, 'readFile', async () => {
    throw Object.assign(new Error('private path'), { code: 'EACCES' });
  });
  const denied = await drawCardMessage(today(card), interaction, logger);
  assert.deepEqual(denied.files, []);
  assert.equal(logger.warn.mock.calls[0].arguments[0].reason, 'unreadable');
  read.mock.mockImplementation(async () => Buffer.alloc(5));
  const grown = await drawCardMessage(today(card), interaction, logger);
  assert.deepEqual(grown.files, []);
  assert.deepEqual(logger.warn.mock.calls[1].arguments[0], {
    event: 'card_image_unavailable', card_id: card.id, reason: 'too_large', size: 5, limit: 4,
  });
});
