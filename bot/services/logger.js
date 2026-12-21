import { COMMAND } from '../config/constants.js';

const actions = [COMMAND.DRAW, COMMAND.PROFILE, COMMAND.INVENTORY];
const summaries = new Map([
  ['ENGINE_BUSY', 'queue_full'],
  ['ENGINE_TIMEOUT', 'execution_timeout'],
  ['ENGINE_PROCESS_ERROR', 'process_failure'],
  ['ENGINE_PROTOCOL_ERROR', 'invalid_response'],
  ['DB_ERROR', 'database_operation_failed'],
  ['INTERNAL_ERROR', 'internal_engine_error'],
]);

// Only fixed diagnostic labels may cross the logging boundary. Never serialize
// an Error, environment, engine message, stdout or stderr, even on parse failure.
const reasons = new Set([
  'json', 'protocol_version', 'ok', 'action', 'user_id', 'card', 'draw', 'stats',
  'draw.ur_rate_bp', 'draw.next_ur_rate_bp', 'stats.current_ur_rate_bp',
  'pagination', 'cards', 'first_obtained_at', 'error_code', 'message',
  'today_card', 'next_draw_at', 'spawn', 'stdin', 'EPIPE', 'exit', 'signal',
  'stdout_limit', 'stderr_limit',
]);

export function createLogger(write = line => console.log(line), secrets = []) {
  function emit(fields) {
    write(JSON.stringify({ timestamp: new Date().toISOString(), ...fields }));
  }

  function request({ action, ok, duration_ms, error_code, source, exit_code, reason }) {
    const entry = {
      action: actions.includes(action) ? action : 'unknown',
      ok: ok === true,
      duration_ms: Number.isFinite(duration_ms) ? duration_ms : null,
    };
    if (!entry.ok) {
      entry.source = source === 'engine' ? 'engine' : 'bot';
      // Keep unknown symbolic codes for diagnosis, never arbitrary free text.
      entry.error_code = typeof error_code === 'string' &&
        /^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(error_code) &&
        !secrets.some(value => value && error_code.includes(value)) ? error_code : '[redacted]';
      if (Number.isInteger(exit_code)) entry.exit_code = exit_code;
      entry.diagnostic = summaries.get(entry.error_code) ?? 'engine_error';
      if (reasons.has(reason)) entry.reason = reason;
    }
    emit(entry);
  }

  function warn({ event, card_id, reason, size, limit }) {
    if (event === 'inventory_edit_failed' || event === 'interaction_failed') {
      emit({ event });
      return;
    }
    if (event !== 'card_image_unavailable' || typeof card_id !== 'string' ||
        !/^[1-9][0-9]*$/.test(card_id) || !['missing', 'unreadable', 'too_large'].includes(reason)) {
      return;
    }
    const entry = { event, card_id, reason };
    if (reason === 'too_large' && Number.isSafeInteger(size) && Number.isSafeInteger(limit)) {
      entry.size = size;
      entry.limit = limit;
    }
    emit(entry);
  }

  return { request, warn };
}

export const logger = createLogger();
