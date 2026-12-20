import { accessSync, constants, readFileSync, statSync } from 'node:fs';
import { isAbsolute } from 'node:path';
import { fileURLToPath } from 'node:url';
import dotenv from 'dotenv';

const localEnv = fileURLToPath(new URL('../../local/.env', import.meta.url));
const registrationKeys = ['DISCORD_TOKEN', 'DISCORD_CLIENT_ID', 'GUILD_ID'];
const pathKeys = ['DATA_DIR', 'LOG_DIR', 'DB_PATH', 'ENGINE_BIN', 'MIGRATION_DIR'];

function invalid(key) {
  throw new Error(`Missing or invalid configuration: ${key}`);
}

function readConfig(source, file, keys) {
  if (Object.hasOwn(source, 'ADMIN_WEBHOOK_URL')) {
    throw new Error('Unexpected operations credential in Bot environment');
  }

  // Parse into a private object. Never populate process.env from the file.
  let local = {};
  if (source.NODE_ENV === 'development' ||
      (source.NODE_ENV === undefined && keys.some(key => source[key] === undefined))) {
    try {
      local = dotenv.parse(readFileSync(file));
    } catch (error) {
      if (error.code !== 'ENOENT') invalid('local configuration file');
    }
    if (local.NODE_ENV === 'production') invalid('NODE_ENV');
  }

  const config = {};
  for (const key of keys) {
    const value = source[key] ?? local[key];
    if (typeof value !== 'string' || !value.trim() || value.includes('\0')) invalid(key);
    config[key] = value;
  }
  if (/\s/.test(config.DISCORD_TOKEN)) invalid('DISCORD_TOKEN');
  for (const key of ['DISCORD_CLIENT_ID', 'GUILD_ID']) {
    if (!/^[0-9]+$/.test(config[key])) invalid(key);
  }
  return Object.freeze(config);
}

export function loadRegistrationEnv(source = process.env, file = localEnv) {
  return readConfig(source, file, registrationKeys);
}

export function loadEnv(source = process.env, file = localEnv) {
  const config = readConfig(source, file, [...registrationKeys, ...pathKeys, 'NODE_ENV']);
  if (!['development', 'test', 'production'].includes(config.NODE_ENV)) invalid('NODE_ENV');
  for (const key of pathKeys) {
    if (!isAbsolute(config[key])) invalid(key);
  }

  try {
    if (!statSync(config.ENGINE_BIN).isFile()) invalid('ENGINE_BIN');
    accessSync(config.ENGINE_BIN, constants.X_OK);
  } catch {
    invalid('ENGINE_BIN');
  }
  return config;
}
