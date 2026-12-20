import { MessageFlags } from 'discord.js';

export function isAllowedGuild(interaction, guildId) {
  return typeof guildId === 'string' && guildId.length > 0 && interaction.guildId === guildId;
}

// Called after guild and customId validation, before reserving a message ID.
export async function checkInventoryOwner(interaction, ownerId) {
  if (typeof ownerId === 'string' && interaction.user.id === ownerId) return true;
  await interaction.reply({
    content: '只有打开这个背包的玩家才能翻页。',
    flags: MessageFlags.Ephemeral,
  });
  return false;
}
