import { ActionRowBuilder, ButtonBuilder, ButtonStyle } from 'discord.js';
import {
  COMMAND, INVENTORY_ID_LIMIT, INVENTORY_ORDER, INVENTORY_PAGE_SIZE, INVENTORY_SERIES,
  INVENTORY_SORT, RARITY_COLORS,
} from '../config/constants.js';
import { inventoryCardMessage } from '../presentation/cardMessage.js';
import { errorMessage } from '../presentation/errorMessages.js';
import { logger as defaultLogger } from '../services/logger.js';
import { checkInventoryOwner, isAllowedGuild } from '../services/permissionService.js';

const labels = { first: '⏮ 首张', prev: '◀ 上一张', next: '▶ 下一张', last: '⏭ 末张' };
const updating = new Set();

function decodeButton(id) {
  if (typeof id !== 'string' || id.length > INVENTORY_ID_LIMIT) return;
  const fields = id.split(':');
  if (fields.length !== 8) return;
  const [prefix, operation, user_id, target, rarity, series, sort, order] = fields;
  const page = Number(target);
  if (prefix !== 'inv' || !Object.hasOwn(labels, operation) || !/^\d+$/.test(user_id) ||
      !/^\d+$/.test(target) || !Number.isSafeInteger(page) || page < 1 ||
      (rarity && !Object.hasOwn(RARITY_COLORS, rarity)) ||
      (series && !INVENTORY_SERIES.test(series)) ||
      !INVENTORY_SORT.includes(sort) || INVENTORY_ORDER[sort] !== order) return;

  const request = { action: COMMAND.INVENTORY, user_id, page, page_size: INVENTORY_PAGE_SIZE, sort, order };
  if (rarity) request.rarity = rarity;
  if (series) request.series = series;
  return request;
}

function buttons({ page, total_pages }, { user_id, rarity, series, sort, order }) {
  if (typeof user_id !== 'string') return;
  const targets = {
    first: 1, prev: Math.max(1, page - 1),
    next: Math.min(total_pages, page + 1), last: total_pages,
  };
  const row = new ActionRowBuilder();
  for (const [operation, target] of Object.entries(targets)) {
    const id = ['inv', operation, user_id, target, rarity, series, sort, order].join(':');
    // Apply exactly the same checks before publishing an ID and after a restart.
    if (!decodeButton(id)) return;
    row.addComponents(new ButtonBuilder()
      .setCustomId(id).setLabel(labels[operation]).setStyle(ButtonStyle.Secondary)
      .setDisabled(target === page));
  }
  return [row];
}

function failure(logger, startedAt, error_code, reason) {
  logger.request({
    action: COMMAND.INVENTORY, ok: false, source: 'bot', error_code, reason,
    duration_ms: performance.now() - startedAt,
  });
  return { error: errorMessage(error_code) };
}

export async function queryInventory(interaction, request, { engineRunner, logger = defaultLogger }) {
  const startedAt = performance.now();
  let result;
  try {
    result = await engineRunner(request);
  } catch {
    return failure(logger, startedAt, 'ENGINE_PROCESS_ERROR');
  }
  if (!result.ok) return { error: errorMessage(result.error_code) };
  const components = result.total_items === 0 ? [] : buttons(result, request);
  if (!components) return failure(logger, startedAt, 'ENGINE_PROTOCOL_ERROR', 'pagination');
  try {
    return { message: await inventoryCardMessage(result, interaction, components, logger) };
  } catch (error) {
    if (error.message !== 'ENGINE_PROTOCOL_ERROR') throw error;
    return failure(logger, startedAt, 'ENGINE_PROTOCOL_ERROR', 'cards');
  }
}

export async function handleInventoryButton(interaction, services) {
  if (!isAllowedGuild(interaction, services.guildId)) return;
  const { logger = defaultLogger } = services;
  const startedAt = performance.now();
  const request = decodeButton(interaction.customId);
  if (!request) {
    const { error } = failure(logger, startedAt, 'ENGINE_PROTOCOL_ERROR', 'pagination');
    return interaction.reply({ content: error });
  }
  // Only the denial path may await a reply before reserving the message.
  if (interaction.user.id !== request.user_id) {
    return checkInventoryOwner(interaction, request.user_id);
  }
  const id = interaction.message.id;
  if (updating.has(id)) return interaction.deferUpdate();
  updating.add(id);
  try {
    await interaction.deferUpdate();
    const { message, error } = await queryInventory(interaction, request, services);
    if (error) {
      await interaction.followUp({ content: error });
      return;
    }
    try {
      await interaction.editReply(message);
    } catch {
      logger.warn({ event: 'inventory_edit_failed' });
    }
  } finally {
    updating.delete(id);
  }
}
