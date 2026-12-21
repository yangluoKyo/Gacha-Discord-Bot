export const PROTOCOL_VERSION = 1;
export const ENGINE_TIMEOUT_MS = 8000;
export const MAX_ENGINE_PROCESSES = 4;
export const MAX_ENGINE_QUEUE = 32;
export const MAX_ENGINE_STDOUT_BYTES = 1048576;
export const MAX_ENGINE_STDERR_BYTES = 262144;
export const INVENTORY_PAGE_SIZE = 1;
export const MAX_DIAGNOSTIC_BYTES = 2048;

export const COMMAND = Object.freeze({
  DRAW: 'draw',
  INUDOGE: 'inudoge',
  PROFILE: 'profile',
  INVENTORY: 'inventory',
});
export const INVENTORY_ORDER = Object.freeze({ id: 'asc', rarity: 'desc', obtained: 'desc' });
export const INVENTORY_SORT = Object.freeze(Object.keys(INVENTORY_ORDER));
export const INVENTORY_ID_LIMIT = 100;
export const INVENTORY_SERIES = /^[a-z0-9_-]{1,32}$/;
export const RARITY_COLORS = Object.freeze({
  N: 0xffffff,
  R: 0x0000ff,
  SR: 0xe6e6fa,
  SSR: 0xffd700,
  UR: 0xff0000,
});
