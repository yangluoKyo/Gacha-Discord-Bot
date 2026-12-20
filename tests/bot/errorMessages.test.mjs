import assert from 'node:assert/strict';
import test from 'node:test';
import { errorMessage } from '../../bot/presentation/errorMessages.js';
import { parseEngineResponse } from '../../bot/services/engineProtocol.js';
import { createLogger } from '../../bot/services/logger.js';

const fallback = '系统暂时无法完成操作，请稍后再试。';

test('AC5 B§9.1 all 16 engine codes, 4 Bot codes and unknown values', () => {
  for (const code of [
    'INVALID_JSON', 'UNSUPPORTED_PROTOCOL_VERSION', 'INVALID_ACTION', 'INVALID_USER_ID',
    'INVALID_ARGUMENT', 'SCHEMA_OUTDATED', 'SCHEMA_TOO_NEW', 'MIGRATION_ERROR', 'DB_ERROR',
    'INTERNAL_ERROR', 'ENGINE_TIMEOUT', 'ENGINE_PROCESS_ERROR', 'ENGINE_PROTOCOL_ERROR',
    'ENGINE_BUSY', 'NEW_ENGINE_CODE', 'constructor', '__proto__',
  ]) assert.equal(errorMessage(code), fallback, code);
  for (const code of ['CONFIG_ERROR', 'POOL_EMPTY', 'POOL_INVALID']) {
    assert.equal(errorMessage(code), '当前抽卡系统配置异常，请联系管理员。', code);
  }
  assert.equal(errorMessage('ALREADY_DREW_TODAY'), '你今天已经抽过了。');
  assert.equal(errorMessage('PAGE_OUT_OF_RANGE'), '这张卡片已不在当前位置，请重新打开背包。');
  assert.equal(errorMessage('CARD_NOT_FOUND'), '暂时无法找到这张卡片，请联系管理员。');
});

test('AC5 developer diagnostics and untrusted output cannot select or enter the prompt', () => {
  const logger = createLogger(() => {});
  const message = 'POOL_EMPTY at /private/file.js:20\nDISCORD_TOKEN=fixture';
  const response = { protocol_version: 1, action: 'profile', ok: false, message };
  for (const stdout of [
    message, JSON.stringify(response), JSON.stringify({ ...response, error_code: message }),
    JSON.stringify({ ...response, error_code: 'DB_ERROR' }),
  ]) {
    const result = parseEngineResponse(stdout, 'profile', { logger });
    assert.equal(errorMessage(result.error_code), fallback);
  }
});
