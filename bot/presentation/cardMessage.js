import fs from 'node:fs/promises';
import { extname, isAbsolute } from 'node:path';
import { AttachmentBuilder, EmbedBuilder } from 'discord.js';
import { RARITY_COLORS } from '../config/constants.js';
import { logger as defaultLogger } from '../services/logger.js';
import { errorMessage } from './errorMessages.js';
import { formatFirstObtained, formatNextDraw } from './formatters.js';

async function readImage(path, limit) {
  try {
    const info = await fs.stat(path);
    if (!info.isFile()) return { reason: 'unreadable' };
    if (info.size > limit) return { reason: 'too_large', size: info.size, limit };

    // Upload the bytes we checked, even if the file changes before editReply.
    const bytes = await fs.readFile(path);
    if (bytes.length > limit) return { reason: 'too_large', size: bytes.length, limit };
    return { bytes };
  } catch (error) {
    return { reason: error.code === 'ENOENT' ? 'missing' : 'unreadable' };
  }
}

async function cardMessage(card, { attachmentSizeLimit }, logger) {
  const { id, image_path, rarity } = card;
  if (typeof id !== 'string' || !/^[1-9][0-9]*$/.test(id) ||
      typeof image_path !== 'string' || !isAbsolute(image_path) ||
      !Number.isSafeInteger(attachmentSizeLimit) || attachmentSizeLimit < 0) {
    throw new Error('ENGINE_PROTOCOL_ERROR');
  }
  const ext = extname(image_path);
  if (!['.png', '.jpg', '.jpeg'].includes(ext)) throw new Error('ENGINE_PROTOCOL_ERROR');

  const embed = new EmbedBuilder()
    .setTitle(`[${rarity}] ${card.display_name ?? card.name}`)
    .setColor(RARITY_COLORS[rarity])
    .addFields({ name: '系列', value: card.series });
  const image = await readImage(image_path, attachmentSizeLimit);
  if (image.reason) {
    logger.warn({ event: 'card_image_unavailable', card_id: id, ...image });
    embed.addFields({ name: '卡图', value: '卡图暂时无法显示，请联系管理员。' });
    return { embeds: [embed], files: [] };
  }

  const name = `card_${id}${ext}`;
  embed.setImage(`attachment://${name}`);
  return { embeds: [embed], files: [new AttachmentBuilder(image.bytes, { name })] };
}

// Commands select a validated draw success or ALREADY_DREW_TODAY result.
export async function drawCardMessage(result, interaction, logger = defaultLogger) {
  const card = result.ok ? result.card : result.today_card;
  const message = await cardMessage(card, interaction, logger);
  if (result.ok) {
    message.embeds[0]
      .setDescription(result.draw.is_new ? 'New Card!' : 'Duplicate')
      .addFields({ name: 'Total Draws', value: String(result.stats.total_draws) });
  } else {
    message.embeds[0].setDescription(
      `${errorMessage(result.error_code)}\n${formatNextDraw(result.next_draw_at)}`
    );
  }
  return message;
}

export async function inventoryCardMessage(result, interaction, components, logger = defaultLogger) {
  if (result.total_items === 0) {
    return {
      content: '没有符合条件的卡片。',
      embeds: [], components: [], attachments: [], files: [],
    };
  }

  const card = result.cards[0];
  const message = await cardMessage(card, interaction, logger);
  message.embeds[0].addFields(
    { name: '卡片编号', value: card.id },
    { name: '首次获得时间', value: formatFirstObtained(card.first_obtained_at) },
  ).setFooter({ text: `第 ${result.page} / ${result.total_items} 张` });
  return { content: null, ...message, attachments: [], components };
}
