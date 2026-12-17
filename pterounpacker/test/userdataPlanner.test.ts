import { describe, expect, it } from 'vitest';
import { USERDATA_PROTECTED_DEFAULTS } from '@pteropack/shared';
import {
  extractLevelNameFromServerProperties,
  planUserdataProtection,
  type ServerRootEntry,
} from '../src/client/logic/userdataPlanner';

const SAMPLE_ROOT: ServerRootEntry[] = [
  { name: 'world', isDirectory: true, size: 0 },
  { name: 'world_nether', isDirectory: true, size: 0 },
  { name: 'world_the_end', isDirectory: true, size: 0 },
  { name: 'server.properties', isDirectory: false, size: 1024 },
  { name: 'ops.json', isDirectory: false, size: 256 },
  { name: 'whitelist.json', isDirectory: false, size: 128 },
  { name: 'mods', isDirectory: true, size: 0 },
  { name: 'config', isDirectory: true, size: 0 },
  { name: 'libraries', isDirectory: true, size: 0 },
  { name: 'server.jar', isDirectory: false, size: 40_000_000 },
  { name: 'run.sh', isDirectory: false, size: 200 },
];

describe('userdataPlanner', () => {
  it('preserves all default userdata by default and empties toDeleteUserdata', () => {
    const plan = planUserdataProtection({
      rootEntries: SAMPLE_ROOT,
      manifestIncludedTopLevel: ['mods', 'config', 'kubejs'],
    });

    expect(plan.deleteUserdata).toBe(false);
    expect(plan.toDeleteUserdata).toEqual([]);
    expect(plan.keptUserdata).toEqual([
      'world',
      'world_nether',
      'world_the_end',
      'server.properties',
      'ops.json',
      'whitelist.json',
    ]);
    expect(plan.toDeleteModpackManaged).toEqual(['mods', 'config']);
    expect(plan.preservedServerRuntime).toEqual(['libraries', 'server.jar', 'run.sh']);
    expect(plan.protectedNames).toEqual(expect.arrayContaining([...USERDATA_PROTECTED_DEFAULTS]));
  });

  it('never deletes userdata even if userdataToDelete is supplied when deleteUserdata is false', () => {
    const plan = planUserdataProtection({
      rootEntries: SAMPLE_ROOT,
      deleteUserdata: false,
      userdataToDelete: ['world', 'ops.json'],
    });

    expect(plan.deleteUserdata).toBe(false);
    expect(plan.toDeleteUserdata).toEqual([]);
    expect(plan.keptUserdata).toContain('world');
    expect(plan.keptUserdata).toContain('ops.json');
  });

  it('protects custom level-name worlds parsed from server.properties', () => {
    const serverProperties = [
      '#Minecraft server properties',
      'motd=A Modded Server',
      'level-name = skyblock_season_4 ',
      'difficulty=hard',
    ].join('\n');

    expect(extractLevelNameFromServerProperties(serverProperties)).toBe('skyblock_season_4');

    const rootWithCustomWorld: ServerRootEntry[] = [
      { name: 'skyblock_season_4', isDirectory: true, size: 0 },
      { name: 'skyblock_season_4_nether', isDirectory: true, size: 0 },
      { name: 'skyblock_season_4_the_end', isDirectory: true, size: 0 },
      { name: 'server.properties', isDirectory: false, size: 900 },
      { name: 'mods', isDirectory: true, size: 0 },
    ];

    const plan = planUserdataProtection({
      rootEntries: rootWithCustomWorld,
      serverPropertiesContent: serverProperties,
      manifestIncludedTopLevel: ['mods'],
    });

    expect(plan.customLevelName).toBe('skyblock_season_4');
    expect(plan.toDeleteUserdata).toEqual([]);
    expect(plan.keptUserdata).toEqual([
      'skyblock_season_4',
      'skyblock_season_4_nether',
      'skyblock_season_4_the_end',
      'server.properties',
    ]);
    expect(plan.toDeleteModpackManaged).toEqual(['mods']);
  });

  it('ignores unsafe level-name values in server.properties', () => {
    expect(extractLevelNameFromServerProperties('level-name=../../etc')).toBeNull();
    expect(extractLevelNameFromServerProperties('level-name=world/sub')).toBeNull();
  });

  it('allows opt-in selective deletion only for explicitly selected userdata entries', () => {
    const plan = planUserdataProtection({
      rootEntries: SAMPLE_ROOT,
      deleteUserdata: true,
      userdataToDelete: ['world', 'world_nether', 'world_the_end'],
    });

    expect(plan.deleteUserdata).toBe(true);
    expect(plan.toDeleteUserdata).toEqual(['world', 'world_nether', 'world_the_end']);
    expect(plan.keptUserdata).toEqual(['server.properties', 'ops.json', 'whitelist.json']);
  });
});
