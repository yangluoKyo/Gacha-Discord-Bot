import { isAbsolute } from 'node:path';
import { COMMAND, INVENTORY_PAGE_SIZE, PROTOCOL_VERSION, RARITY_COLORS } from '../config/constants.js';
import { logger as defaultLogger } from './logger.js';

const decoder = new TextDecoder('utf-8', { fatal: true, ignoreBOM: true });
const isObject = value => value !== null && typeof value === 'object' && !Array.isArray(value);
const isCount = value => Number.isSafeInteger(value) && value >= 0;
const isRate = value => isCount(value) && value <= 10000;

function isTimestamp(value) {
  if (typeof value !== 'string' ||
      !/^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z$/.test(value)) return false;
  // Date.parse normalizes some impossible dates, e.g. February 30.
  const time = Date.parse(value);
  return Number.isFinite(time) && new Date(time).toISOString().slice(0, 19) === value.slice(0, 19);
}

function isCard(card) {
  return isObject(card) &&
    typeof card.id === 'string' && /^[1-9][0-9]*$/.test(card.id) &&
    typeof card.name === 'string' && card.name.length > 0 &&
    (!Object.hasOwn(card, 'display_name') || typeof card.display_name === 'string') &&
    typeof card.series === 'string' && /^[a-z0-9_-]{1,32}$/.test(card.series) &&
    typeof card.rarity === 'string' && Object.hasOwn(RARITY_COLORS, card.rarity) &&
    typeof card.image_path === 'string' && isAbsolute(card.image_path) && !card.image_path.includes('\0');
}

function inventoryProblem({ page, page_size, total_items, total_pages, cards }) {
  if (page_size !== INVENTORY_PAGE_SIZE || !isCount(page) || page < 1 ||
      !isCount(total_items) || total_pages !== total_items ||
      page > Math.max(1, total_pages)) return 'pagination';
  if (!Array.isArray(cards) || cards.length !== (total_items === 0 ? 0 : 1)) return 'cards';
  if (cards.length) {
    if (!isCard(cards[0])) return 'cards';
    if (!isTimestamp(cards[0].first_obtained_at)) return 'first_obtained_at';
  }
}

function successProblem(response) {
  const { action, user_id, card, draw, stats } = response;
  if (typeof user_id !== 'string' || !/^[0-9]+$/.test(user_id)) return 'user_id';
  if (action === COMMAND.INVENTORY) return inventoryProblem(response);

  if (!isObject(stats) || !isCount(stats.total_draws) || !isCount(stats.non_ur_streak)) return 'stats';
  if (action === COMMAND.DRAW) {
    if (!isCard(card)) return 'card';
    if (!isObject(draw) || typeof draw.is_new !== 'boolean') return 'draw';
    if (!isRate(draw.ur_rate_bp)) return 'draw.ur_rate_bp';
    if (!isRate(draw.next_ur_rate_bp)) return 'draw.next_ur_rate_bp';
  } else {
    if (!isCount(stats.unique_cards) || !isCount(stats.unique_ur_cards) ||
        typeof stats.drew_today !== 'boolean') return 'stats';
    if (!isRate(stats.current_ur_rate_bp)) return 'stats.current_ur_rate_bp';
  }
}

function failureProblem({ action, error_code, message, today_card, next_draw_at }) {
  if (typeof error_code !== 'string') return 'error_code';
  if (typeof message !== 'string') return 'message';
  if (error_code === 'ALREADY_DREW_TODAY') {
    if (action !== COMMAND.DRAW || !isCard(today_card)) return 'today_card';
    if (!isTimestamp(next_draw_at)) return 'next_draw_at';
  }
}

function protocolProblem(response, action) {
  if (!isObject(response)) return 'json';
  if (response.protocol_version !== PROTOCOL_VERSION) return 'protocol_version';
  if (typeof response.ok !== 'boolean') return 'ok';
  if (response.action !== action ||
      ![COMMAND.DRAW, COMMAND.PROFILE, COMMAND.INVENTORY].includes(action)) return 'action';
  return response.ok ? successProblem(response) : failureProblem(response);
}

// Only after a clean process close. Pass the request's performance.now() start
// time so the one request log includes the engine call as well as validation.
export function parseEngineResponse(stdout, action, {
  startedAt = performance.now(), logger = defaultLogger, stderr,
} = {}) {
  let response;
  try {
    response = JSON.parse(typeof stdout === 'string' ? stdout : decoder.decode(stdout));
  } catch {
    // Parser exceptions can include fragments of the untrusted output.
    response = null;
  }
  const reason = protocolProblem(response, action);
  const result = reason ? { ok: false, error_code: 'ENGINE_PROTOCOL_ERROR' } : response;
  logger.request({
    action, ok: result.ok, error_code: result.error_code, source: reason ? 'bot' : 'engine',
    exit_code: 0, duration_ms: performance.now() - startedAt, reason, stderr,
    // The logger keeps a redacted excerpt only for the error codes of B§9.2.
    message: reason ? undefined : response.message,
  });
  return result;
}
