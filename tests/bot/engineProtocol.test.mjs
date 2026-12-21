import assert from 'node:assert/strict';
import test from 'node:test';
import { parseEngineResponse } from '../../bot/services/engineProtocol.js';
import { createLogger } from '../../bot/services/logger.js';

const base = { protocol_version: 1, ok: true, user_id: '9007199254740993123' };
const card = {
  id: '1001', name: 'sample', series: 'sample-1', rarity: 'SR',
  image_path: '/tmp/cards/[SR]sample.png',
};
const draw = {
  ...base, action: 'draw', card,
  draw: { is_new: false, ur_rate_bp: 200, next_ur_rate_bp: 250 },
  stats: { total_draws: 57, non_ur_streak: 4 },
};
const profile = {
  ...base, action: 'profile',
  stats: {
    total_draws: 0, non_ur_streak: 0, unique_cards: 0, unique_ur_cards: 0,
    current_ur_rate_bp: 250, drew_today: false,
  },
};
const inventory = {
  ...base, action: 'inventory', page: 3, page_size: 1, total_items: 23, total_pages: 23,
  cards: [{ ...card, display_name: '示例', first_obtained_at: '2024-02-29T12:00:00Z' }],
};
const empty = { ...inventory, page: 1, total_items: 0, total_pages: 0, cards: [] };
const failure = {
  protocol_version: 1, ok: false, action: 'draw', error_code: 'DB_ERROR',
  message: 'private diagnostic',
};
const today = {
  ...failure, error_code: 'ALREADY_DREW_TODAY', today_card: card,
  next_draw_at: '2026-08-16T09:00:00Z',
};

function check(stdout, action, expected, reason) {
  const lines = [];
  const logger = createLogger(line => lines.push(JSON.parse(line)));
  const result = parseEngineResponse(stdout, action, { logger, startedAt: performance.now() - 20 });
  assert.deepEqual(result, expected);
  assert.equal(lines.length, 1);
  const [log] = lines;
  assert.equal(log.ok, expected.ok);
  assert.equal(log.reason, reason);
  assert.ok(log.duration_ms >= 20);
  if (!expected.ok) {
    assert.equal(log.source, reason ? 'bot' : 'engine');
    assert.equal(log.error_code, expected.error_code);
    assert.equal(log.exit_code, 0);
  }
  // Only DB_ERROR and INTERNAL_ERROR keep the engine message, as a redacted excerpt.
  const { detail, ...rest } = log;
  if (detail !== undefined) {
    assert.ok(!reason && ['DB_ERROR', 'INTERNAL_ERROR'].includes(expected.error_code));
    assert.equal(detail, 'private diagnostic');
  }
  assert.doesNotMatch(JSON.stringify(rest), /private diagnostic|sample\.png/);
}

function valid(response) {
  check(JSON.stringify(response) + '\n', response.action, response);
}

function invalid(response, reason, action = response.action) {
  const stdout = typeof response === 'string' || Buffer.isBuffer(response)
    ? response : JSON.stringify(response);
  check(stdout, action, { ok: false, error_code: 'ENGINE_PROTOCOL_ERROR' }, reason);
}

test('AC1 one complete UTF-8 JSON object, without banners or trailing output', () => {
  check(Buffer.from(JSON.stringify(inventory)), 'inventory', inventory);
  for (const text of ['', '{', 'null', '[]', '1', '"text"', 'true', '{}{}', 'log\n{}', '{}\nlog']) {
    invalid(text, 'json', 'draw');
  }
  const bytes = Buffer.from(JSON.stringify(failure));
  bytes[bytes.indexOf('private')] = 0xff;
  invalid(bytes, 'json', 'draw');
});

test('AC1 check version, ok and requested player action in order before payload', () => {
  for (const protocol_version of [undefined, '1', 2, true]) {
    invalid({ protocol_version, ok: 1, action: 'profile' }, 'protocol_version', 'draw');
  }
  for (const ok of [undefined, 0, 1, 'false', null]) {
    invalid({ protocol_version: 1, ok, action: 'profile' }, 'ok', 'draw');
  }
  for (const action of [undefined, null, 1, 'Draw', 'profile']) {
    invalid({ protocol_version: 1, ok: false, action }, 'action', 'draw');
  }
  for (const action of ['health', 'migrate', 'other', null]) invalid({ ...failure, action }, 'action');
});

test('AC2 complete draw and profile, preserving long IDs and engine values', () => {
  valid(draw);
  valid(profile);
  valid({ ...profile, stats: { ...profile.stats, total_draws: 1, unique_cards: 1, drew_today: true } });
  for (const response of [draw, profile, inventory]) {
    for (const user_id of [undefined, 123, '', '12a', null]) invalid({ ...response, user_id }, 'user_id');
  }
  for (const response of [draw, profile]) {
    for (const stats of [undefined, [], null]) invalid({ ...response, stats }, 'stats');
    for (const key of Object.keys(response.stats)) {
      if (key === 'current_ur_rate_bp') continue;
      for (const value of [undefined, '0', -1, 0.5, null]) {
        invalid({ ...response, stats: { ...response.stats, [key]: value } }, 'stats');
      }
    }
  }
  for (const value of [undefined, null, {}, { ...draw.draw, is_new: 1 }]) {
    invalid({ ...draw, draw: value }, 'draw');
  }
});

test('AC2 shared card fields, decimal ID, absolute path and optional display name', () => {
  valid({ ...draw, card: { ...card, display_name: '示例', series: '-', id: '90071992547409931' } });
  for (const key of Object.keys(card)) {
    invalid({ ...draw, card: { ...card, [key]: undefined } }, 'card');
  }
  for (const fields of [
    { id: 1 }, { id: '01' }, { id: '0' }, { name: '' }, { name: 1 },
    { display_name: null }, { display_name: 3 }, { series: 'A' }, { series: 'a'.repeat(33) },
    { rarity: 'rare' }, { rarity: 'constructor' }, { image_path: 'relative.jpg' }, { image_path: 1 },
  ]) invalid({ ...draw, card: { ...card, ...fields } }, 'card');
  for (const value of [undefined, null, []]) invalid({ ...draw, card: value }, 'card');
});

test('AC2 all three basis point fields are integers in the inclusive range', () => {
  for (const [response, section, key] of [
    [draw, 'draw', 'ur_rate_bp'], [draw, 'draw', 'next_ur_rate_bp'],
    [profile, 'stats', 'current_ur_rate_bp'],
  ]) {
    const withRate = value => ({ ...response, [section]: { ...response[section], [key]: value } });
    for (const value of [0, 10000]) valid(withRate(value));
    for (const value of [undefined, 0.5, '200', -1, 10001, null, false]) {
      invalid(withRate(value), section + '.' + key);
    }
  }
});

const badTimes = [
  undefined, null, 123, 'bad', '2026-02-29T12:00:00Z', '2026-13-01T00:00:00Z',
  '2026-01-01', '2026-01-01T00:00:00+02:00',
];

test('AC3 inventory requires consistent counts and one dated card or an empty first page', () => {
  valid(inventory);
  valid(empty);
  for (const fields of [
    { page_size: 2 }, { page_size: '1' }, { page_size: undefined }, { page: 0 }, { page: 24 },
    { page: '1' }, { page: 1.5 }, { total_pages: 22 }, { total_pages: undefined },
    { total_items: '23' }, { total_items: undefined },
  ]) invalid({ ...inventory, ...fields }, 'pagination');
  for (const fields of [{ page: 2 }, { total_pages: 1 }, { total_items: 1 }]) {
    invalid({ ...empty, ...fields }, 'pagination');
  }
  invalid({ ...empty, cards: inventory.cards }, 'cards');
  for (const cards of [undefined, {}, [], [card, card], [null], [{ ...card, display_name: 1 }]]) {
    invalid({ ...inventory, cards }, 'cards');
  }
  for (const first_obtained_at of badTimes) {
    invalid({ ...inventory, cards: [{ ...card, first_obtained_at }] }, 'first_obtained_at');
  }
});

test('AC4 preserve handled failures and unknown codes only after validating both strings', () => {
  for (const error_code of ['DB_ERROR', 'INTERNAL_ERROR', 'NEW_ENGINE_CODE']) {
    valid({ ...failure, error_code });
  }
  for (const value of [undefined, null, 1, {}]) {
    invalid({ ...failure, error_code: value, message: value }, 'error_code');
    invalid({ ...failure, message: value }, 'message');
  }
});

test('AC4 already drawn requires a full card and valid UTC reset timestamp', () => {
  valid(today);
  for (const today_card of [undefined, null, {}, { ...card, id: 1 }, { ...card, display_name: false }]) {
    invalid({ ...today, today_card }, 'today_card');
  }
  for (const next_draw_at of badTimes) invalid({ ...today, next_draw_at }, 'next_draw_at');
  invalid({ ...today, action: 'profile' }, 'today_card');
});
