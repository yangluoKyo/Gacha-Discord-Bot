import { Client, Events, GatewayIntentBits } from 'discord.js';
import { handleDraw } from './commands/draw.js';
import { handleInudoge } from './commands/inudoge.js';
import { handleInventoryButton } from './components/inventoryPagination.js';
import { COMMAND } from './config/constants.js';
import { loadEnv } from './config/env.js';
import { createEngineRunner } from './services/engineRunner.js';
import { createLogger } from './services/logger.js';
import { isAllowedGuild } from './services/permissionService.js';

function createDispatcher(env) {
  const logger = createLogger(undefined, [env.DISCORD_TOKEN]);
  const services = {
    guildId: env.GUILD_ID,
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
    }
  };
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
