import { Client, Events, GatewayIntentBits } from 'discord.js';
import { dirname, join } from 'node:path';
import { handleDraw } from './commands/draw.js';
import { handleInudoge } from './commands/inudoge.js';
import { handleInventoryButton } from './components/inventoryPagination.js';
import { COMMAND } from './config/constants.js';
import { loadEnv } from './config/env.js';
import { errorMessage } from './presentation/errorMessages.js';
import { createEngineRunner } from './services/engineRunner.js';
import { createLogger } from './services/logger.js';
import { isAllowedGuild } from './services/permissionService.js';

function createDispatcher(env) {
  const logger = createLogger(undefined, [env.DISCORD_TOKEN]);
  const services = {
    guildId: env.GUILD_ID,
    updateMarker: env.NODE_ENV === 'production'
      ? join(dirname(env.DATA_DIR), 'update-in-progress') : undefined,
    engineRunner: createEngineRunner(env, { logger }),
    logger,
  };

  return async interaction => {
    try {
      if (interaction.isChatInputCommand()) {
        if (interaction.commandName === COMMAND.DRAW) await handleDraw(interaction, services);
        else if (interaction.commandName === COMMAND.INUDOGE) await handleInudoge(interaction, services);
      } else if (interaction.isButton()) {
        await handleInventoryButton(interaction, services);
      }
    } catch {
      // Discord may reject an acknowledgement or reply. Never retry a draw.
      logger.warn({ event: 'interaction_failed' });
      await sendFallback(interaction);
    }
  };
}

// After an acknowledgement, never leave the player waiting on an unexpected
// failure. Send only the generic public prompt and never call the engine again.
async function sendFallback(interaction) {
  if (!interaction.deferred && !interaction.replied) return;
  const content = errorMessage('INTERNAL_ERROR');
  try {
    if (interaction.isChatInputCommand()) {
      await interaction.editReply({ content, embeds: [], components: [], attachments: [], files: [] });
    } else {
      // Keep the current inventory message, as for a failed page query.
      await interaction.followUp({ content });
    }
  } catch {
    // The interaction may have expired. The failure is already logged.
  }
}

export async function startBot({
  env = loadEnv(),
  client = new Client({ intents: [GatewayIntentBits.Guilds] }),
  onInteraction = createDispatcher(env),
} = {}) {
  client.on(Events.InteractionCreate, interaction => {
    if (!isAllowedGuild(interaction, env.GUILD_ID)) return;
    return onInteraction(interaction);
  });
  await client.login(env.DISCORD_TOKEN);
  return client;
}

if (import.meta.main) {
  startBot().catch(() => {
    console.error('Bot 启动失败。');
    process.exitCode = 1;
  });
}
