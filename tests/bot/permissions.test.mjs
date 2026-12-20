import assert from 'node:assert/strict';
import test from 'node:test';

import * as constants from '../../bot/config/constants.js';
import { loadRegistrationEnv } from '../../bot/config/env.js';
import { registerCommands } from '../../bot/deploy-commands.js';
import { checkInventoryOwner, isAllowedGuild } from '../../bot/services/permissionService.js';

const registration = {
  DISCORD_CLIENT_ID: '123456789012345678',
  GUILD_ID: '123456789012345679',
  DISCORD_TOKEN: 'mock-token',
};

test('AC3 protocol, process limits, page size and rarity colors', () => {
  assert.equal(constants.PROTOCOL_VERSION, 1);
  assert.equal(constants.ENGINE_TIMEOUT_MS, 8000);
  assert.equal(constants.MAX_ENGINE_PROCESSES, 4);
  assert.equal(constants.MAX_ENGINE_QUEUE, 32);
  assert.equal(constants.MAX_ENGINE_STDOUT_BYTES, 1048576);
  assert.equal(constants.MAX_ENGINE_STDERR_BYTES, 262144);
  assert.equal(constants.INVENTORY_PAGE_SIZE, 1);
  assert.deepEqual(constants.RARITY_COLORS, {
    N: 0xffffff, R: 0x0000ff, SR: 0xe6e6fa, SSR: 0xffd700, UR: 0xff0000,
  });
});

test('AC3 AC4 AC5 register only player commands for the permitted guild', async t => {
  const env = loadRegistrationEnv(registration);
  assert.deepEqual(env, registration);
  const rest = { setToken: t.mock.fn(), put: t.mock.fn() };
  await registerCommands(env, rest);
  assert.equal(rest.setToken.mock.callCount(), 1);
  assert.deepEqual(rest.setToken.mock.calls[0].arguments, [registration.DISCORD_TOKEN]);
  assert.equal(rest.put.mock.callCount(), 1);
  const [route, { body }] = rest.put.mock.calls[0].arguments;
  assert.equal(route, '/applications/123456789012345678/guilds/123456789012345679/commands');
  assert.ok(isAllowedGuild({ guildId: registration.GUILD_ID }, env.GUILD_ID));
  assert.deepEqual(body.map(command => command.name), ['draw', 'inudoge']);
  assert.deepEqual(body[0].options, []);
  const subs = body[1].options;
  assert.deepEqual(subs.map(sub => [sub.name, sub.type]), [['profile', 1], ['inventory', 1]]);
  const [profile, inventory] = subs;
  const options = sub => sub.options.map(o => [o.name, o.type, o.required]);
  assert.deepEqual(options(profile), [['user', 6, false]]);
  assert.deepEqual(options(inventory), [
    ['rarity', 3, false], ['series', 3, false], ['sort', 3, false],
  ]);
  const [rarity, series, sort] = inventory.options;
  assert.deepEqual(rarity.choices.map(c => c.value), ['N', 'R', 'SR', 'SSR', 'UR']);
  assert.equal(series.choices, undefined);
  assert.deepEqual(sort.choices.map(c => c.value), ['id', 'rarity', 'obtained']);
});

test('AC4 missing registration settings and REST failure cannot report success', async () => {
  for (const key of Object.keys(registration)) {
    const source = { ...registration, NODE_ENV: 'production', [key]: undefined };
    assert.throws(() => loadRegistrationEnv(source), new RegExp(key));
  }
  const rest = {
    setToken() {},
    async put() { throw new Error('mock failure'); },
  };
  await assert.rejects(registerCommands(registration, rest), /mock failure/);
});

test('AC6 only the original user can proceed, regardless of the profile target', async t => {
  const owner = '123456789012345678';
  const other = '123456789012345679';
  const interaction = {
    user: { id: other },
    options: { getUser: () => ({ id: owner }) },
    reply: t.mock.fn(),
    get message() { throw new Error('accessed message state before permission'); },
  };
  assert.equal(await checkInventoryOwner(interaction, owner), false);
  assert.equal(interaction.reply.mock.callCount(), 1);
  assert.deepEqual(interaction.reply.mock.calls[0].arguments, [{
    content: '只有打开这个背包的玩家才能翻页。',
    flags: 64,
  }]);
  interaction.user.id = owner;
  assert.equal(await checkInventoryOwner(interaction, owner), true);
  assert.equal(interaction.reply.mock.callCount(), 1);
  interaction.user.id = 123;
  assert.equal(await checkInventoryOwner(interaction, '123'), false);
});
