import { EmbedBuilder } from 'discord.js';
import { formatRateBp } from './formatters.js';

export function profileMessage({ user_id, stats }) {
  const embed = new EmbedBuilder()
    .setTitle('个人资料')
    .setDescription(`<@${user_id}>`)
    .addFields(
      { name: '总抽数', value: String(stats.total_draws), inline: true },
      { name: '不同卡片数量', value: String(stats.unique_cards), inline: true },
      { name: '不同 UR 卡片数量', value: String(stats.unique_ur_cards), inline: true },
      { name: '连续未获得 UR 的次数', value: String(stats.non_ur_streak), inline: true },
      { name: '当前 UR 概率', value: formatRateBp(stats.current_ur_rate_bp), inline: true },
      { name: '今日是否已抽', value: stats.drew_today ? '是' : '否', inline: true },
    );
  return { embeds: [embed] };
}
