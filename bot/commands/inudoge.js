import { COMMAND } from '../config/constants.js';
import { errorMessage } from '../presentation/errorMessages.js';
import { profileMessage } from '../presentation/profileMessage.js';
import { isAllowedGuild } from '../services/permissionService.js';

export async function handleInudoge(interaction, { guildId, engineRunner }) {
  if (!isAllowedGuild(interaction, guildId)) return;
  if (interaction.options.getSubcommand() !== COMMAND.PROFILE) return;

  const target = interaction.options.getUser('user') ?? interaction.user;
  await interaction.deferReply();
  const result = await engineRunner({ action: COMMAND.PROFILE, user_id: target.id });
  return interaction.editReply(result.ok
    ? profileMessage(result)
    : { content: errorMessage(result.error_code) });
}
