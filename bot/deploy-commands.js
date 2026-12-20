import { REST, Routes, SlashCommandBuilder } from 'discord.js';
import { COMMAND, INVENTORY_SORT, RARITY_COLORS } from './config/constants.js';
import { loadRegistrationEnv } from './config/env.js';

function choices(values) {
  return values.map(value => ({ name: value, value }));
}

const draw = new SlashCommandBuilder()
  .setName(COMMAND.DRAW).setDescription('抽取今天的卡片');

const inudoge = new SlashCommandBuilder()
  .setName(COMMAND.INUDOGE).setDescription('查看个人资料或背包')
  .addSubcommand(sub => sub
    .setName(COMMAND.PROFILE).setDescription('查看个人资料')
    .addUserOption(option => option.setName('user').setDescription('要查看的玩家')))
  .addSubcommand(sub => sub
    .setName(COMMAND.INVENTORY).setDescription('浏览自己的背包')
    .addStringOption(option => option.setName('rarity').setDescription('按稀有度筛选')
      .addChoices(...choices(Object.keys(RARITY_COLORS))))
    .addStringOption(option => option.setName('series').setDescription('按系列标识筛选'))
    .addStringOption(option => option.setName('sort').setDescription('排序方式')
      .addChoices(...choices(INVENTORY_SORT))));

export async function registerCommands(env = loadRegistrationEnv(), rest = new REST()) {
  rest.setToken(env.DISCORD_TOKEN);
  await rest.put(Routes.applicationGuildCommands(env.DISCORD_CLIENT_ID, env.GUILD_ID), {
    body: [draw.toJSON(), inudoge.toJSON()],
  });
}

if (import.meta.main) {
  registerCommands().catch(() => {
    console.error('服务器命令注册失败。');
    process.exitCode = 1;
  });
}
