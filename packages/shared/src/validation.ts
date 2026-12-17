import type { ModLoaderType, PpackManifest } from './types.js';

const VALID_MOD_LOADERS: readonly ModLoaderType[] = [
  'vanilla',
  'forge',
  'neoforge',
  'fabric',
  'quilt',
];

export function slugifyPackName(name: string): string {
  const slug = name
    .toLowerCase()
    .trim()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '');

  return slug || 'modpack';
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value);
}

export function validatePpackManifest(data: unknown): { valid: boolean; errors: string[] } {
  const errors: string[] = [];

  if (!isRecord(data)) {
    return { valid: false, errors: ['Manifest must be a JSON object'] };
  }

  if (data.formatVersion !== 1) {
    errors.push('formatVersion must equal 1');
  }

  // Validate pack
  if (!isRecord(data.pack)) {
    errors.push('pack must be an object');
  } else {
    if (typeof data.pack.name !== 'string' || data.pack.name.trim().length === 0) {
      errors.push('pack.name must be a non-empty string');
    }
    if (
      typeof data.pack.slug !== 'string' ||
      !/^[a-z0-9]+(?:-[a-z0-9]+)*$/.test(data.pack.slug)
    ) {
      errors.push('pack.slug must be a lowercase kebab-case string');
    }
    if (typeof data.pack.version !== 'string' || data.pack.version.trim().length === 0) {
      errors.push('pack.version must be a non-empty string');
    }
    if (data.pack.source !== undefined) {
      if (!isRecord(data.pack.source)) {
        errors.push('pack.source must be an object');
      } else if (
        data.pack.source.launcher !== 'curseforge' &&
        data.pack.source.launcher !== 'custom'
      ) {
        errors.push('pack.source.launcher must be "curseforge" or "custom"');
      }
    }
  }

  // Validate runtime
  if (!isRecord(data.runtime)) {
    errors.push('runtime must be an object');
  } else {
    if (
      typeof data.runtime.minecraftVersion !== 'string' ||
      data.runtime.minecraftVersion.trim().length === 0
    ) {
      errors.push('runtime.minecraftVersion must be a non-empty string');
    }

    if (!isRecord(data.runtime.modLoader)) {
      errors.push('runtime.modLoader must be an object');
    } else {
      const loaderType = data.runtime.modLoader.type;
      if (
        typeof loaderType !== 'string' ||
        !VALID_MOD_LOADERS.includes(loaderType as ModLoaderType)
      ) {
        errors.push(
          `runtime.modLoader.type must be one of: ${VALID_MOD_LOADERS.join(', ')}`
        );
      }
      if (
        data.runtime.modLoader.version !== null &&
        typeof data.runtime.modLoader.version !== 'string'
      ) {
        errors.push('runtime.modLoader.version must be a string or null');
      }
    }

    if (!isRecord(data.runtime.java)) {
      errors.push('runtime.java must be an object');
    } else if (
      typeof data.runtime.java.recommendedMajorVersion !== 'number' ||
      !Number.isInteger(data.runtime.java.recommendedMajorVersion) ||
      data.runtime.java.recommendedMajorVersion < 8
    ) {
      errors.push('runtime.java.recommendedMajorVersion must be an integer >= 8');
    }

    if (data.runtime.memory !== undefined) {
      if (!isRecord(data.runtime.memory)) {
        errors.push('runtime.memory must be an object');
      } else if (
        data.runtime.memory.recommendedMb !== undefined &&
        (typeof data.runtime.memory.recommendedMb !== 'number' ||
          !Number.isInteger(data.runtime.memory.recommendedMb) ||
          data.runtime.memory.recommendedMb < 512)
      ) {
        errors.push('runtime.memory.recommendedMb must be an integer >= 512');
      }
    }
  }

  // Validate contents
  if (!isRecord(data.contents)) {
    errors.push('contents must be an object');
  } else {
    if (data.contents.rootPrefix !== 'modpack/') {
      errors.push('contents.rootPrefix must equal "modpack/"');
    }
    for (const numField of ['fileCount', 'totalBytes', 'modCount'] as const) {
      const val = data.contents[numField];
      if (typeof val !== 'number' || !Number.isInteger(val) || val < 0) {
        errors.push(`contents.${numField} must be a non-negative integer`);
      }
    }
    if (
      !Array.isArray(data.contents.includedTopLevel) ||
      !data.contents.includedTopLevel.every((v) => typeof v === 'string')
    ) {
      errors.push('contents.includedTopLevel must be an array of strings');
    }
    if (
      !Array.isArray(data.contents.excludedPatterns) ||
      !data.contents.excludedPatterns.every((v) => typeof v === 'string')
    ) {
      errors.push('contents.excludedPatterns must be an array of strings');
    }
    if (
      data.contents.contentSha256 !== undefined &&
      (typeof data.contents.contentSha256 !== 'string' ||
        !/^[a-f0-9]{64}$/.test(data.contents.contentSha256))
    ) {
      errors.push('contents.contentSha256 must be a 64-character lowercase hex SHA-256');
    }
  }

  // Validate userdata
  if (!isRecord(data.userdata)) {
    errors.push('userdata must be an object');
  } else if (
    !Array.isArray(data.userdata.protectedDefaults) ||
    !data.userdata.protectedDefaults.every((v) => typeof v === 'string')
  ) {
    errors.push('userdata.protectedDefaults must be an array of strings');
  }

  // Validate timestamps & creator
  if (typeof data.createdAt !== 'string' || Number.isNaN(Date.parse(data.createdAt))) {
    errors.push('createdAt must be a valid ISO-8601 date-time string');
  }

  if (!isRecord(data.createdBy)) {
    errors.push('createdBy must be an object');
  } else {
    if (typeof data.createdBy.tool !== 'string' || data.createdBy.tool.length === 0) {
      errors.push('createdBy.tool must be a non-empty string');
    }
    if (typeof data.createdBy.version !== 'string' || data.createdBy.version.length === 0) {
      errors.push('createdBy.version must be a non-empty string');
    }
  }

  return {
    valid: errors.length === 0,
    errors,
  };
}

export function assertValidPpackManifest(data: unknown): PpackManifest {
  const result = validatePpackManifest(data);
  if (!result.valid) {
    throw new Error(`Invalid .ppack manifest: ${result.errors.join('; ')}`);
  }
  return data as PpackManifest;
}
