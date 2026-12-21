import { lstatSync } from 'node:fs';
import { dirname } from 'node:path';
import { COMMAND } from '../config/constants.js';
import { drawCardMessage } from '../presentation/cardMessage.js';
import { errorMessage } from '../presentation/errorMessages.js';
import { logger as defaultLogger } from '../services/logger.js';
import { isAllowedGuild } from '../services/permissionService.js';

function updating(marker) {
  if (!marker) return false;
  try {
    // ENOENT can also mean the state directory itself is missing.
    return !lstatSync(dirname(marker)).isDirectory() ||
      lstatSync(marker, { throwIfNoEntry: false }) !== undefined;
  } catch {
    return true;
  }
}

export async function handleDraw(interaction, { guildId, engineRunner, updateMarker, logger = defaultLogger }) {
  if (!isAllowedGuild(interaction, guildId)) return;

  await interaction.deferReply();
  if (updating(updateMarker)) {
    return interaction.editReply({ content: '系统正在维护，请稍后再试。' });
  }
  const result = await engineRunner({ action: COMMAND.DRAW, user_id: interaction.user.id });
  if (!result.ok && result.error_code !== 'ALREADY_DREW_TODAY') {
    return interaction.editReply({ content: errorMessage(result.error_code) });
  }

  const startedAt = performance.now();
  let message;
  try {
    message = await drawCardMessage(result, interaction, logger);
  } catch (error) {
    if (error.message !== 'ENGINE_PROTOCOL_ERROR') throw error;
    logger.request({
      action: COMMAND.DRAW, ok: false, source: 'bot', error_code: 'ENGINE_PROTOCOL_ERROR',
      reason: result.ok ? 'card' : 'today_card', duration_ms: performance.now() - startedAt,
    });
    message = { content: errorMessage('ENGINE_PROTOCOL_ERROR') };
  }
  return interaction.editReply(message);
}
