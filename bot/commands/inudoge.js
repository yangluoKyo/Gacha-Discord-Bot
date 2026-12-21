import { COMMAND, INVENTORY_ORDER, INVENTORY_PAGE_SIZE, INVENTORY_SERIES } from '../config/constants.js';
import { queryInventory } from '../components/inventoryPagination.js';
import { errorMessage } from '../presentation/errorMessages.js';
import { profileMessage } from '../presentation/profileMessage.js';
import { isAllowedGuild } from '../services/permissionService.js';

async function openInventory(interaction, services) {
  const user_id = interaction.user.id;
  await interaction.deferReply();
  const series = interaction.options.getString('series');
  if (series != null && !INVENTORY_SERIES.test(series)) {
    return interaction.editReply({ content: '系列标识格式不正确。' });
  }
  const rarity = interaction.options.getString('rarity');
  const sort = interaction.options.getString('sort') ?? 'obtained';
  const request = {
    action: COMMAND.INVENTORY, user_id, page: 1, page_size: INVENTORY_PAGE_SIZE,
    sort, order: INVENTORY_ORDER[sort],
  };
  if (series != null) request.series = series;
  if (rarity) request.rarity = rarity;
  const { message, error } = await queryInventory(interaction, request, services);
  return interaction.editReply(message ?? { content: error });
}

export async function handleInudoge(interaction, services) {
  const { guildId, engineRunner } = services;
  if (!isAllowedGuild(interaction, guildId)) return;
  const subcommand = interaction.options.getSubcommand();
  if (subcommand === COMMAND.INVENTORY) return openInventory(interaction, services);
  if (subcommand !== COMMAND.PROFILE) return;

  const target = interaction.options.getUser('user') ?? interaction.user;
  await interaction.deferReply();
  const result = await engineRunner({ action: COMMAND.PROFILE, user_id: target.id });
  return interaction.editReply(result.ok
    ? profileMessage(result)
    : { content: errorMessage(result.error_code) });
}
