import { describe, expect, it } from 'vitest';
import {
  USERDATA_PROTECTED_DEFAULTS,
  recommendJavaMajorVersion,
  shouldExcludeEntry,
  slugifyPackName,
  validatePpackManifest,
} from '../src/index.js';

describe('recommendJavaMajorVersion', () => {
  it('recommends Java 21 for Minecraft 1.20.5 and newer', () => {
    expect(recommendJavaMajorVersion('1.20.5')).toBe(21);
    expect(recommendJavaMajorVersion('1.21.1')).toBe(21);
    expect(recommendJavaMajorVersion('1.21.4')).toBe(21);
  });

  it('recommends Java 17 for Minecraft 1.17 through 1.20.4', () => {
    expect(recommendJavaMajorVersion('1.17.1')).toBe(17);
    expect(recommendJavaMajorVersion('1.18.2')).toBe(17);
    expect(recommendJavaMajorVersion('1.19.2')).toBe(17);
    expect(recommendJavaMajorVersion('1.20.1')).toBe(17);
    expect(recommendJavaMajorVersion('1.20.4')).toBe(17);
  });

  it('recommends Java 8 for Minecraft 1.16.5 and older', () => {
    expect(recommendJavaMajorVersion('1.16.5')).toBe(8);
    expect(recommendJavaMajorVersion('1.12.2')).toBe(8);
    expect(recommendJavaMajorVersion('1.7.10')).toBe(8);
  });
});

describe('shouldExcludeEntry', () => {
  it('always excludes server software and libraries even when forceInclude is provided', () => {
    expect(shouldExcludeEntry('libraries/net/neoforged/loader.jar', { forceInclude: ['libraries/**'] }))
      .toMatchObject({ excluded: true, category: 'server-software', locked: true });
    expect(shouldExcludeEntry('server.jar', { forceInclude: ['server.jar'] }))
      .toMatchObject({ excluded: true, category: 'server-software', locked: true });
    expect(shouldExcludeEntry('versions/1.21.1/1.21.1.jar')).toMatchObject({
      excluded: true,
      category: 'server-software',
    });
    expect(shouldExcludeEntry('run.sh')).toMatchObject({
      excluded: true,
      category: 'server-software',
    });
  });

  it('excludes launcher, client, and userdata entries by default', () => {
    expect(shouldExcludeEntry('minecraftinstance.json').excluded).toBe(true);
    expect(shouldExcludeEntry('options.txt').excluded).toBe(true);
    expect(shouldExcludeEntry('saves/MyWorld/level.dat').excluded).toBe(true);
    expect(shouldExcludeEntry('world/region/r.0.0.mca').excluded).toBe(true);
    expect(shouldExcludeEntry('logs/latest.log').excluded).toBe(true);
  });

  it('includes modpack mods, configs, and kubejs scripts', () => {
    expect(shouldExcludeEntry('mods/jei-1.21.1.jar').excluded).toBe(false);
    expect(shouldExcludeEntry('config/common.toml').excluded).toBe(false);
    expect(shouldExcludeEntry('defaultconfigs/server.toml').excluded).toBe(false);
    expect(shouldExcludeEntry('kubejs/server_scripts/recipes.js').excluded).toBe(false);
  });

  it('allows forceInclude for non-server-software optional folders like resourcepacks', () => {
    expect(shouldExcludeEntry('resourcepacks/pack.zip').excluded).toBe(true);
    expect(
      shouldExcludeEntry('resourcepacks/pack.zip', { forceInclude: ['resourcepacks/**'] }).excluded
    ).toBe(false);
  });
});

describe('validatePpackManifest', () => {
  const validManifest = {
    formatVersion: 1,
    pack: {
      name: 'All the Mods 10',
      slug: 'all-the-mods-10',
      version: '1.0.0',
      author: 'ATMTeam',
      source: {
        launcher: 'curseforge',
        projectId: 12345,
      },
    },
    runtime: {
      minecraftVersion: '1.21.1',
      modLoader: {
        type: 'neoforge',
        version: '21.1.250',
        rawId: 'neoforge-21.1.250',
      },
      java: {
        recommendedMajorVersion: 21,
      },
      memory: {
        recommendedMb: 8192,
      },
    },
    contents: {
      rootPrefix: 'modpack/',
      fileCount: 150,
      totalBytes: 123456789,
      modCount: 140,
      includedTopLevel: ['mods', 'config', 'kubejs'],
      excludedPatterns: ['libraries/**', '*.jar'],
    },
    userdata: {
      protectedDefaults: [...USERDATA_PROTECTED_DEFAULTS],
    },
    createdAt: '2026-12-16T20:00:00.000Z',
    createdBy: {
      tool: 'pteropacker',
      version: '1.0.0',
    },
  };

  it('accepts a valid manifest', () => {
    expect(validatePpackManifest(validManifest)).toEqual({ valid: true, errors: [] });
  });

  it('rejects invalid manifests with clear error messages', () => {
    const invalid = {
      ...validManifest,
      formatVersion: 2,
      contents: { ...validManifest.contents, rootPrefix: 'other/' },
    };
    const res = validatePpackManifest(invalid);
    expect(res.valid).toBe(false);
    expect(res.errors.length).toBeGreaterThanOrEqual(2);
  });

  it('slugifies pack names cleanly', () => {
    expect(slugifyPackName('All the Mods 10 Aeronautics ATM10A')).toBe(
      'all-the-mods-10-aeronautics-atm10a'
    );
  });
});
