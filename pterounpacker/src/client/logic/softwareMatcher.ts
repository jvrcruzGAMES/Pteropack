import {
  recommendJavaMajorVersion,
  type ModLoaderType,
  type PpackManifest,
} from '@pteropack/shared';

export interface PterodactylEggSummary {
  id: number;
  nestId: number;
  nestName?: string;
  name: string;
  description?: string;
  startup?: string;
  dockerImages?: string[];
  variables: string[];
  detectedLoaders?: ModLoaderType[];
}

export interface SoftwareMatchConfig {
  egg_id_vanilla?: number;
  egg_id_forge?: number;
  egg_id_neoforge?: number;
  egg_id_fabric?: number;
  egg_id_quilt?: number;
}

export interface SoftwareMatchPlan {
  egg: PterodactylEggSummary | null;
  dockerImage: string;
  javaMajorVersion: number;
  modLoader: {
    type: ModLoaderType;
    version: string | null;
  };
  minecraftVersion: string;
  desiredEnvironment: Record<string, string>;
  appliedEnvironment: Record<string, string>;
  matchMethod: 'override' | 'config' | 'auto';
  warnings: string[];
}

/**
 * Select the Pterodactyl Yolk Docker image for the recommended Java major version.
 */
export function selectDockerImageForJava(
  recommendedMajorVersion: number,
  mcVersion?: string,
  eggDockerImages?: string[]
): string {
  const effectiveMajor =
    Number.isInteger(recommendedMajorVersion) && recommendedMajorVersion >= 8
      ? recommendedMajorVersion
      : recommendJavaMajorVersion(mcVersion ?? '1.21.1');

  const bucket = effectiveMajor <= 8 ? 8 : effectiveMajor <= 17 ? 17 : 21;
  const suffix = `java_${bucket}`;

  if (eggDockerImages) {
    const matched = eggDockerImages.find((img) => img.toLowerCase().includes(suffix));
    if (matched) {
      return matched;
    }
  }

  return `ghcr.io/pterodactyl/yolks:java_${bucket}`;
}

/**
 * Build startup environment variables corresponding to the .ppack runtime metadata.
 */
export function buildStartupEnvironment(manifest: PpackManifest): Record<string, string> {
  const mcVersion = manifest.runtime.minecraftVersion;
  const loaderType = manifest.runtime.modLoader.type;
  const loaderVersion = manifest.runtime.modLoader.version;

  const env: Record<string, string> = {
    MINECRAFT_VERSION: mcVersion,
    MC_VERSION: mcVersion,
  };

  switch (loaderType) {
    case 'forge':
      if (loaderVersion) {
        env.FORGE_VERSION = loaderVersion;
      }
      break;
    case 'neoforge':
      if (loaderVersion) {
        env.NEOFORGE_VERSION = loaderVersion;
      }
      break;
    case 'fabric':
      if (loaderVersion) {
        env.FABRIC_VERSION = loaderVersion;
        env.LOADER_VERSION = loaderVersion;
      }
      break;
    case 'quilt':
      if (loaderVersion) {
        env.QUILT_VERSION = loaderVersion;
        env.LOADER_VERSION = loaderVersion;
      }
      break;
    case 'vanilla':
    default:
      env.VANILLA_VERSION = mcVersion;
      break;
  }

  return env;
}

/**
 * Score how well a Pterodactyl Egg matches a given Minecraft mod loader.
 * Explicitly distinguishes Forge from NeoForge.
 */
export function scoreEggForLoader(
  egg: PterodactylEggSummary,
  loaderType: ModLoaderType
): number {
  const name = egg.name.toLowerCase();
  const description = (egg.description ?? '').toLowerCase();
  const startup = (egg.startup ?? '').toLowerCase();
  const nestName = (egg.nestName ?? '').toLowerCase();
  const envVars = egg.variables.map((v) => v.toUpperCase());

  let score = 0;
  if (nestName.includes('minecraft')) {
    score += 10;
  }

  switch (loaderType) {
    case 'neoforge':
      if (name.includes('neoforge')) score += 100;
      if (envVars.includes('NEOFORGE_VERSION')) score += 60;
      if (description.includes('neoforge') || startup.includes('neoforge')) score += 30;
      return score > 10 ? score : 0;

    case 'forge':
      if (name.includes('neoforge') || envVars.includes('NEOFORGE_VERSION')) {
        return 0;
      }
      if (name.includes('forge')) score += 100;
      if (envVars.includes('FORGE_VERSION')) score += 60;
      if (description.includes('forge') || startup.includes('forge')) score += 30;
      return score > 10 ? score : 0;

    case 'fabric':
      if (name.includes('fabric')) score += 100;
      if (envVars.includes('FABRIC_VERSION')) score += 60;
      if (envVars.includes('LOADER_VERSION') && name.includes('fabric')) score += 20;
      if (description.includes('fabric')) score += 25;
      return score > 10 ? score : 0;

    case 'quilt':
      if (name.includes('quilt')) score += 100;
      if (envVars.includes('QUILT_VERSION')) score += 60;
      if (description.includes('quilt')) score += 25;
      return score > 10 ? score : 0;

    case 'vanilla':
    default:
      if (name.includes('vanilla')) {
        score += 100;
      } else if (name.includes('paper') || name.includes('purpur')) {
        score += 40;
      }
      if (envVars.includes('VANILLA_VERSION')) score += 40;
      if (
        name.includes('forge') ||
        name.includes('fabric') ||
        name.includes('quilt') ||
        name.includes('bedrock')
      ) {
        return 0;
      }
      return score > 10 ? score : 0;
  }
}

/**
 * Match a Pterodactyl Egg, Docker image, and startup environment variables for a .ppack manifest.
 */
export function matchEggForManifest(
  manifest: PpackManifest,
  eggs: PterodactylEggSummary[],
  config: SoftwareMatchConfig = {},
  overrideEggId?: number | null
): SoftwareMatchPlan {
  const loaderType = manifest.runtime.modLoader.type;
  const mcVersion = manifest.runtime.minecraftVersion;
  const javaMajorVersion =
    manifest.runtime.java.recommendedMajorVersion >= 8
      ? manifest.runtime.java.recommendedMajorVersion
      : recommendJavaMajorVersion(mcVersion);

  const warnings: string[] = [];
  let matchedEgg: PterodactylEggSummary | null = null;
  let matchMethod: 'override' | 'config' | 'auto' = 'auto';

  if (overrideEggId && overrideEggId > 0) {
    const found = eggs.find((egg) => egg.id === overrideEggId) ?? null;
    if (found) {
      matchedEgg = found;
      matchMethod = 'override';
    } else {
      warnings.push(`Requested Egg override ID ${overrideEggId} was not found.`);
    }
  }

  if (!matchedEgg) {
    const configKey = `egg_id_${loaderType}` as keyof SoftwareMatchConfig;
    const configuredId = Number(config[configKey] ?? 0);
    if (configuredId > 0) {
      const found = eggs.find((egg) => egg.id === configuredId) ?? null;
      if (found) {
        matchedEgg = found;
        matchMethod = 'config';
      } else {
        warnings.push(`Configured ${configKey}=${configuredId} was not found.`);
      }
    }
  }

  if (!matchedEgg) {
    let bestScore = 0;
    for (const egg of eggs) {
      const score = scoreEggForLoader(egg, loaderType);
      if (score > bestScore) {
        bestScore = score;
        matchedEgg = egg;
      }
    }
    matchMethod = 'auto';
  }

  if (!matchedEgg) {
    warnings.push(`No matching Pterodactyl Egg found for loader "${loaderType}".`);
  }

  const dockerImage = selectDockerImageForJava(
    javaMajorVersion,
    mcVersion,
    matchedEgg?.dockerImages
  );
  const desiredEnvironment = buildStartupEnvironment(manifest);
  const appliedEnvironment: Record<string, string> = {};

  if (matchedEgg) {
    const availableVars = new Set(matchedEgg.variables.map((v) => v.toUpperCase()));
    for (const [key, value] of Object.entries(desiredEnvironment)) {
      if (availableVars.has(key.toUpperCase())) {
        appliedEnvironment[key] = value;
      }
    }
  }

  return {
    egg: matchedEgg,
    dockerImage,
    javaMajorVersion,
    modLoader: {
      type: loaderType,
      version: manifest.runtime.modLoader.version,
    },
    minecraftVersion: mcVersion,
    desiredEnvironment,
    appliedEnvironment,
    matchMethod,
    warnings,
  };
}
