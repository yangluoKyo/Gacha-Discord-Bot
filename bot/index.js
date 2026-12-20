import { Client, Events, GatewayIntentBits } from 'discord.js';
import { loadEnv } from './config/env.js';
import { isAllowedGuild } from './services/permissionService.js';

export async function startBot({
  env = loadEnv(),
  client = new Client({ intents: [GatewayIntentBits.Guilds] }),
  onInteraction,
} = {}) {
  client.on(Events.InteractionCreate, interaction => {
    if (!isAllowedGuild(interaction, env.GUILD_ID)) return;
    return onInteraction?.(interaction);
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
