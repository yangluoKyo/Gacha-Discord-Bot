// The engine supplies validated UTC instants, including the next reset.
function unixSeconds(timestamp) {
  const ms = Date.parse(timestamp);
  if (!Number.isFinite(ms)) throw new RangeError('ENGINE_PROTOCOL_ERROR');
  return Math.floor(ms / 1000);
}

export function formatNextDraw(nextDrawAt) {
  const unix = unixSeconds(nextDrawAt);
  return `下次可抽卡时间为 <t:${unix}:F>（<t:${unix}:R>）。`;
}

export function formatFirstObtained(firstObtainedAt) {
  return `<t:${unixSeconds(firstObtainedAt)}:D>`;
}

export function formatRateBp(bp) {
  if (!Number.isInteger(bp) || bp < 0 || bp > 10000) {
    throw new RangeError('ENGINE_PROTOCOL_ERROR');
  }
  return `${bp / 100}%`;
}
