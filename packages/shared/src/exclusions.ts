import type { ExclusionCategory, ExclusionDecision, ExclusionRule } from './types.js';

export const SERVER_SOFTWARE_EXCLUSIONS: readonly string[] = [
  'libraries/**',
  'versions/**',
  'jre/**',
  'runtime/**',
  'bundler/**',
  'cache/**',
  '*.jar',
  'run.sh',
  'run.bat',
  'start.sh',
  'start.bat',
  'user_jvm_args.txt',
];

export const LAUNCHER_AND_CLIENT_EXCLUSIONS: readonly string[] = [
  'minecraftinstance.json',
  'manifest.json',
  'modlist.html',
  'launcher_profiles.json',
  'options.txt',
  'optionsof.txt',
  'optionsshaders.txt',
  'servers.dat',
  'servers.dat_old',
  'command_history.txt',
  '.mixin.out/**',
  'logs/**',
  'crash-reports/**',
  'downloads/**',
  'resourcepacks/**',
  'shaderpacks/**',
  'screenshots/**',
  'dynamic-resource-pack-cache/**',
  'journeymap/**',
  'local/**',
  'patchouli_data.json',
  'ponders_watched*.json',
  'observable_announce',
  'icon.png',
  'icon.jpg',
  'icon.jpeg',
  'icon.webp',
];

export const USERDATA_PROTECTED_DEFAULTS: readonly string[] = [
  'world',
  'world_nether',
  'world_the_end',
  'saves',
  'backups',
  'server.properties',
  'ops.json',
  'whitelist.json',
  'banned-players.json',
  'banned-ips.json',
  'usercache.json',
  'eula.txt',
];

export const DEFAULT_EXCLUSION_RULES: readonly ExclusionRule[] = [
  ...SERVER_SOFTWARE_EXCLUSIONS.map((pattern) => ({
    pattern,
    category: 'server-software' as const,
    reason: 'Server software, libraries, and runtime launchers are installed by Pterodactyl',
    locked: true,
  })),
  ...USERDATA_PROTECTED_DEFAULTS.map((pattern) => ({
    pattern: pattern.includes('.') ? pattern : `${pattern}/**`,
    category: 'userdata' as const,
    reason: 'World/userdata files are excluded from modpacks and preserved on the server',
    locked: false,
  })),
  ...LAUNCHER_AND_CLIENT_EXCLUSIONS.map((pattern) => ({
    pattern,
    category: 'launcher-client' as const,
    reason: 'Launcher metadata or client-only asset/cache file',
    locked: false,
  })),
];

export function normalizePosixPath(inputPath: string): string {
  return inputPath
    .replace(/\\/g, '/')
    .replace(/^\/+/, '')
    .replace(/\/+/g, '/')
    .replace(/\/$/, '');
}

function globToRegExp(glob: string): RegExp {
  const normalized = normalizePosixPath(glob);
  let regexStr = '^';
  let i = 0;

  while (i < normalized.length) {
    const ch = normalized[i];
    if (ch === '*') {
      if (normalized[i + 1] === '*') {
        if (normalized[i + 2] === '/') {
          regexStr += '(?:.*/)?';
          i += 3;
          continue;
        }
        regexStr += '.*';
        i += 2;
        continue;
      }
      regexStr += '[^/]*';
      i += 1;
      continue;
    }

    if (ch === '?') {
      regexStr += '[^/]';
      i += 1;
      continue;
    }

    regexStr += ch.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
    i += 1;
  }

  regexStr += '$';
  return new RegExp(regexStr, 'i');
}

export function matchesPattern(relativePosixPath: string, pattern: string): boolean {
  const cleanPath = normalizePosixPath(relativePosixPath);
  const cleanPattern = normalizePosixPath(pattern);
  if (!cleanPath || !cleanPattern) {
    return false;
  }

  // Exact directory name match should match directory and its contents
  if (!cleanPattern.includes('*') && !cleanPattern.includes('?')) {
    if (
      cleanPath.toLowerCase() === cleanPattern.toLowerCase() ||
      cleanPath.toLowerCase().startsWith(`${cleanPattern.toLowerCase()}/`)
    ) {
      return true;
    }
  }

  // Patterns ending in /** should match both the directory itself and its contents
  if (cleanPattern.endsWith('/**')) {
    const dirPattern = cleanPattern.slice(0, -3);
    if (dirPattern && matchesPattern(cleanPath, dirPattern)) {
      return true;
    }
  }

  return globToRegExp(cleanPattern).test(cleanPath);
}

/**
 * Determines whether a relative path inside a Minecraft instance should be excluded
 * when packing into a .ppack archive.
 *
 * Server software exclusions (`libraries/**`, root `*.jar`, `versions/**`, etc.) are
 * locked and remain excluded even if listed in `forceInclude`.
 */
export function shouldExcludeEntry(
  relativePosixPath: string,
  options?: { extraExcludes?: string[]; forceInclude?: string[] }
): ExclusionDecision {
  const cleanPath = normalizePosixPath(relativePosixPath);
  if (!cleanPath) {
    return { excluded: false };
  }

  // 1. Always enforce server software exclusions (locked)
  for (const pattern of SERVER_SOFTWARE_EXCLUSIONS) {
    if (matchesPattern(cleanPath, pattern)) {
      return {
        excluded: true,
        category: 'server-software',
        reason: `Excluded server software / runtime pattern (${pattern})`,
        locked: true,
      };
    }
  }

  // Check if explicitly force-included (applies only to non-server-software entries)
  const forceInclude = options?.forceInclude ?? [];
  for (const pattern of forceInclude) {
    if (matchesPattern(cleanPath, pattern)) {
      return { excluded: false };
    }
  }

  // 2. Userdata defaults
  for (const entry of USERDATA_PROTECTED_DEFAULTS) {
    const pattern = entry.includes('.') ? entry : `${entry}/**`;
    if (matchesPattern(cleanPath, entry) || matchesPattern(cleanPath, pattern)) {
      return {
        excluded: true,
        category: 'userdata',
        reason: `Excluded userdata/world entry (${entry})`,
        locked: false,
      };
    }
  }

  // 3. Launcher & client-only exclusions
  for (const pattern of LAUNCHER_AND_CLIENT_EXCLUSIONS) {
    if (matchesPattern(cleanPath, pattern)) {
      return {
        excluded: true,
        category: 'launcher-client',
        reason: `Excluded launcher/client pattern (${pattern})`,
        locked: false,
      };
    }
  }

  // 4. Custom user exclusions
  const extraExcludes = options?.extraExcludes ?? [];
  for (const pattern of extraExcludes) {
    if (matchesPattern(cleanPath, pattern)) {
      return {
        excluded: true,
        category: 'custom' as ExclusionCategory,
        reason: `Excluded by custom pattern (${pattern})`,
        locked: false,
      };
    }
  }

  return { excluded: false };
}
