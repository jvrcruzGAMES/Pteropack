import { describe, expect, it } from 'vitest';
import type { ModLoaderType, PpackManifest } from '@pteropack/shared';
import {
  matchEggForManifest,
  type PterodactylEggSummary,
} from '../src/client/logic/softwareMatcher';

const SAMPLE_EGGS: PterodactylEggSummary[] = [
  {
    id: 1,
    nestId: 1,
    nestName: 'Minecraft',
    name: 'Vanilla Minecraft',
    dockerImages: ['ghcr.io/pterodactyl/yolks:java_21', 'ghcr.io/pterodactyl/yolks:java_17'],
    variables: ['SERVER_JARFILE', 'VANILLA_VERSION'],
  },
  {
    id: 2,
    nestId: 1,
    nestName: 'Minecraft',
    name: 'Forge Enhanced',
    dockerImages: ['ghcr.io/pterodactyl/yolks:java_17', 'ghcr.io/pterodactyl/yolks:java_8'],
    variables: ['SERVER_JARFILE', 'MC_VERSION', 'FORGE_VERSION'],
  },
  {
    id: 3,
    nestId: 1,
    nestName: 'Minecraft',
    name: 'NeoForge',
    dockerImages: ['ghcr.io/pterodactyl/yolks:java_21'],
    variables: ['MINECRAFT_VERSION', 'NEOFORGE_VERSION'],
  },
  {
    id: 4,
    nestId: 1,
    nestName: 'Minecraft',
    name: 'Fabric',
    dockerImages: ['ghcr.io/pterodactyl/yolks:java_21', 'ghcr.io/pterodactyl/yolks:java_17'],
    variables: ['MC_VERSION', 'FABRIC_VERSION', 'LOADER_VERSION'],
  },
  {
    id: 5,
    nestId: 1,
    nestName: 'Minecraft',
    name: 'Quilt',
    dockerImages: ['ghcr.io/pterodactyl/yolks:java_17'],
    variables: ['MINECRAFT_VERSION', 'QUILT_VERSION', 'LOADER_VERSION'],
  },
];

function makeManifest(
  loaderType: ModLoaderType,
  loaderVersion: string | null,
  mcVersion: string,
  javaMajor: number
): PpackManifest {
  return {
    formatVersion: 1,
    pack: {
      name: 'Test Pack',
      slug: 'test-pack',
      version: '1.0.0',
    },
    runtime: {
      minecraftVersion: mcVersion,
      modLoader: {
        type: loaderType,
        version: loaderVersion,
      },
      java: {
        recommendedMajorVersion: javaMajor,
      },
    },
    contents: {
      rootPrefix: 'modpack/',
      fileCount: 10,
      totalBytes: 1024,
      modCount: 5,
      includedTopLevel: ['mods', 'config'],
      excludedPatterns: [],
    },
    userdata: {
      protectedDefaults: ['world'],
    },
    createdAt: '2026-01-01T00:00:00.000Z',
    createdBy: {
      tool: 'pteropacker',
      version: '1.0.0',
    },
  };
}

describe('softwareMatcher', () => {
  it('matches NeoForge without confusing it with Forge and selects Java 21', () => {
    const manifest = makeManifest('neoforge', '21.1.72', '1.21.1', 21);
    const plan = matchEggForManifest(manifest, SAMPLE_EGGS);

    expect(plan.egg?.id).toBe(3);
    expect(plan.matchMethod).toBe('auto');
    expect(plan.dockerImage).toBe('ghcr.io/pterodactyl/yolks:java_21');
    expect(plan.appliedEnvironment).toEqual({
      MINECRAFT_VERSION: '1.21.1',
      NEOFORGE_VERSION: '21.1.72',
    });
  });

  it('matches Forge (ignoring NeoForge) and selects Java 8 for MC 1.12.2', () => {
    const manifest = makeManifest('forge', '14.23.5.2860', '1.12.2', 8);
    const plan = matchEggForManifest(manifest, SAMPLE_EGGS);

    expect(plan.egg?.id).toBe(2);
    expect(plan.dockerImage).toBe('ghcr.io/pterodactyl/yolks:java_8');
    expect(plan.appliedEnvironment).toEqual({
      MC_VERSION: '1.12.2',
      FORGE_VERSION: '14.23.5.2860',
    });
  });

  it('matches Fabric with FABRIC_VERSION and LOADER_VERSION', () => {
    const manifest = makeManifest('fabric', '0.16.9', '1.20.4', 17);
    const plan = matchEggForManifest(manifest, SAMPLE_EGGS);

    expect(plan.egg?.id).toBe(4);
    expect(plan.dockerImage).toBe('ghcr.io/pterodactyl/yolks:java_17');
    expect(plan.appliedEnvironment).toEqual({
      MC_VERSION: '1.20.4',
      FABRIC_VERSION: '0.16.9',
      LOADER_VERSION: '0.16.9',
    });
  });

  it('matches Quilt with QUILT_VERSION and LOADER_VERSION', () => {
    const manifest = makeManifest('quilt', '0.26.4', '1.20.1', 17);
    const plan = matchEggForManifest(manifest, SAMPLE_EGGS);

    expect(plan.egg?.id).toBe(5);
    expect(plan.dockerImage).toBe('ghcr.io/pterodactyl/yolks:java_17');
    expect(plan.appliedEnvironment).toEqual({
      MINECRAFT_VERSION: '1.20.1',
      QUILT_VERSION: '0.26.4',
      LOADER_VERSION: '0.26.4',
    });
  });

  it('matches Vanilla with VANILLA_VERSION', () => {
    const manifest = makeManifest('vanilla', null, '1.21.4', 21);
    const plan = matchEggForManifest(manifest, SAMPLE_EGGS);

    expect(plan.egg?.id).toBe(1);
    expect(plan.dockerImage).toBe('ghcr.io/pterodactyl/yolks:java_21');
    expect(plan.appliedEnvironment).toEqual({
      VANILLA_VERSION: '1.21.4',
    });
  });

  it('respects config Egg ID override and explicit UI Egg ID override', () => {
    const manifest = makeManifest('forge', '47.3.0', '1.20.1', 17);

    const configPlan = matchEggForManifest(manifest, SAMPLE_EGGS, { egg_id_forge: 1 });
    expect(configPlan.egg?.id).toBe(1);
    expect(configPlan.matchMethod).toBe('config');

    const overridePlan = matchEggForManifest(manifest, SAMPLE_EGGS, { egg_id_forge: 1 }, 3);
    expect(overridePlan.egg?.id).toBe(3);
    expect(overridePlan.matchMethod).toBe('override');
  });
});
