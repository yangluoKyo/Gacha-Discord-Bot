import { COMMAND, MAX_DIAGNOSTIC_BYTES } from '../config/constants.js';

const actions = [COMMAND.DRAW, COMMAND.PROFILE, COMMAND.INVENTORY];
const summaries = new Map([
  ['ENGINE_BUSY', 'queue_full'],
  ['ENGINE_TIMEOUT', 'execution_timeout'],
  ['ENGINE_PROCESS_ERROR', 'process_failure'],
  ['ENGINE_PROTOCOL_ERROR', 'invalid_response'],
  ['DB_ERROR', 'database_operation_failed'],
  ['INTERNAL_ERROR', 'internal_engine_error'],
]);

// Errors whose engine message and stderr are kept as a redacted excerpt (B§9.2).
// Never serialize an Error, environment, stdout or a whole response.
const detailed = new Set([
  'ENGINE_TIMEOUT', 'ENGINE_PROCESS_ERROR', 'ENGINE_PROTOCOL_ERROR', 'DB_ERROR', 'INTERNAL_ERROR',
]);
const lenient = new TextDecoder('utf-8');
const encoder = new TextEncoder();
const ELLIPSIS = '…';

// Redact credentials, URLs and absolute paths, then cap the UTF-8 size.
export function diagnosticExcerpt(parts, secrets = []) {
  let text = parts
    .map(part => (typeof part === 'string' ? part : part instanceof Uint8Array ? lenient.decode(part) : ''))
    .map(part => part.trim())
    .filter(Boolean)
    .join('\n');
  if (!text) return;
  for (const value of secrets) {
    if (typeof value === 'string' && value) text = text.split(value).join('[redacted]');
  }
  text = text
    .replace(/[a-z][a-z0-9+.-]*:\/\/\S+/gi, '[url]')
    .replace(/\b([A-Za-z0-9_]*(?:TOKEN|SECRET|PASSWORD|PASSWD|KEY|WEBHOOK|CREDENTIAL)[A-Za-z0-9_]*)(\s*[=:]\s*)\S+/gi,
      '$1$2[redacted]')
    .replace(/\b[A-Za-z]:[\\/][^\s'"<>|]*|\\\\[^\s'"<>|]+|(?<![\w.~-])\/[^\s'"<>|]+/g, '[path]')
    // eslint-disable-next-line no-control-regex
    .replace(/[\u0000-\u0008\u000b-\u001f\u007f]/g, ' ')
    .trim();
  const bytes = encoder.encode(text);
  if (bytes.length <= MAX_DIAGNOSTIC_BYTES) return text;
  const head = lenient.decode(bytes.subarray(0, MAX_DIAGNOSTIC_BYTES - encoder.encode(ELLIPSIS).length));
  return head.replace(/\uFFFD$/, '') + ELLIPSIS;
}

// Only fixed labels and the redacted excerpt may cross the logging boundary.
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

  function request({ action, ok, duration_ms, error_code, source, exit_code, reason, message, stderr }) {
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
      if (detailed.has(entry.error_code)) {
        const detail = diagnosticExcerpt([message, stderr], secrets);
        if (detail) entry.detail = detail;
      }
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
