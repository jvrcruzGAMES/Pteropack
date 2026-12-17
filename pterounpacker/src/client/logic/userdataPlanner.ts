import {
  SERVER_SOFTWARE_EXCLUSIONS,
  USERDATA_PROTECTED_DEFAULTS,
  matchesPattern,
  type UserdataEntry,
  type UserdataProtectionPlan,
} from '@pteropack/shared';

export interface ServerRootEntry {
  name: string;
  isDirectory: boolean;
  size: number;
}

export interface UserdataPlanInput {
  rootEntries: ServerRootEntry[];
  serverPropertiesContent?: string | null;
  configProtectedUserdata?: string | null;
  manifestIncludedTopLevel?: string[];
  deleteUserdata?: boolean;
  userdataToDelete?: string[];
}

export interface DetailedUserdataPlan extends UserdataProtectionPlan {
  customLevelName: string | null;
  protectedNames: string[];
  entries: UserdataEntry[];
}

const MODPACK_MANAGED_NAMES = new Set([
  'mods',
  'config',
  'kubejs',
  'scripts',
  'defaultconfigs',
  'datapacks',
  'packmenu',
  'fancymenu_data',
  'global_packs',
  'patchouli_books',
  'structures',
]);

const SERVER_RUNTIME_EXACT = new Set([
  'libraries',
  'versions',
  'jre',
  'runtime',
  'bundler',
  'cache',
  'run.sh',
  'run.bat',
  'start.sh',
  'start.bat',
  'user_jvm_args.txt',
  '.pteropack-installed.json',
]);

/**
 * Parse comma-separated protected userdata config into normalized entry names,
 * falling back to USERDATA_PROTECTED_DEFAULTS when empty.
 */
export function parseProtectedUserdataConfig(configValue?: string | null): string[] {
  if (!configValue || configValue.trim().length === 0) {
    return [...USERDATA_PROTECTED_DEFAULTS];
  }

  const parsed = configValue
    .split(',')
    .map((item) => item.trim())
    .filter((item) => item.length > 0);

  return parsed.length > 0 ? parsed : [...USERDATA_PROTECTED_DEFAULTS];
}

/**
 * Extract a safe `level-name` value from Minecraft's `server.properties` content.
 */
export function extractLevelNameFromServerProperties(content?: string | null): string | null {
  if (!content || content.trim().length === 0) {
    return null;
  }

  const lines = content.split(/\r\n|\r|\n/);
  for (const line of lines) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#') || trimmed.startsWith('!')) {
      continue;
    }

    const match = trimmed.match(/^level-name\s*=\s*(.+)$/i);
    if (!match) {
      continue;
    }

    const value = match[1].trim();
    if (
      !value ||
      value === '.' ||
      value === '..' ||
      value.includes('/') ||
      value.includes('\\') ||
      value.includes('..')
    ) {
      return null;
    }

    return value;
  }

  return null;
}

/**
 * Merge base protected userdata names with custom world directories derived from `level-name`.
 */
export function getEffectiveProtectedUserdata(
  baseProtected: readonly string[],
  serverPropertiesContent?: string | null
): { protectedNames: string[]; customLevelName: string | null } {
  const customLevelName = extractLevelNameFromServerProperties(serverPropertiesContent);
  const candidates = [...baseProtected];

  if (customLevelName) {
    candidates.push(customLevelName, `${customLevelName}_nether`, `${customLevelName}_the_end`);
  }

  const seen = new Set<string>();
  const protectedNames: string[] = [];

  for (const candidate of candidates) {
    const lower = candidate.toLowerCase();
    if (!seen.has(lower)) {
      seen.add(lower);
      protectedNames.push(candidate);
    }
  }

  return { protectedNames, customLevelName };
}

function isServerRuntimeEntry(name: string): boolean {
  const lower = name.toLowerCase();
  if (SERVER_RUNTIME_EXACT.has(lower) || lower.endsWith('.jar')) {
    return true;
  }
  return SERVER_SOFTWARE_EXCLUSIONS.some((pattern) => matchesPattern(name, pattern));
}

/**
 * Plan which root entries are kept vs deleted during .ppack installation.
 *
 * Guarantee: `toDeleteUserdata` is ALWAYS empty unless `deleteUserdata === true` AND
 * explicit `userdataToDelete` entries are provided.
 */
export function planUserdataProtection(input: UserdataPlanInput): DetailedUserdataPlan {
  const deleteUserdata = input.deleteUserdata === true;
  const baseProtected = parseProtectedUserdataConfig(input.configProtectedUserdata);
  const { protectedNames, customLevelName } = getEffectiveProtectedUserdata(
    baseProtected,
    input.serverPropertiesContent
  );

  const protectedLookup = new Set(protectedNames.map((n) => n.toLowerCase()));
  const manifestTopLookup = new Set(
    (input.manifestIncludedTopLevel ?? []).map((n) => n.toLowerCase())
  );
  const requestedDeleteLookup = new Set(
    deleteUserdata
      ? (input.userdataToDelete ?? []).map((n) => n.trim().toLowerCase()).filter(Boolean)
      : []
  );

  const keptUserdata: string[] = [];
  const toDeleteUserdata: string[] = [];
  const toDeleteModpackManaged: string[] = [];
  const preservedServerRuntime: string[] = [];
  const entries: UserdataEntry[] = [];

  for (const rawEntry of input.rootEntries) {
    const name = rawEntry.name;
    if (!name || name === '.' || name === '..') {
      continue;
    }

    const lower = name.toLowerCase();

    if (protectedLookup.has(lower)) {
      const selectedForDeletion = deleteUserdata && requestedDeleteLookup.has(lower);
      if (selectedForDeletion) {
        toDeleteUserdata.push(name);
      } else {
        keptUserdata.push(name);
      }

      const isCustomLevel =
        customLevelName !== null && lower.startsWith(customLevelName.toLowerCase());

      entries.push({
        name,
        isDirectory: rawEntry.isDirectory,
        size: rawEntry.size,
        protected: true,
        selectedForDeletion,
        reason: isCustomLevel
          ? `Protected custom world/userdata from server.properties level-name=${customLevelName}`
          : 'Protected world/userdata entry preserved by default',
      });
      continue;
    }

    if (isServerRuntimeEntry(name)) {
      preservedServerRuntime.push(name);
      entries.push({
        name,
        isDirectory: rawEntry.isDirectory,
        size: rawEntry.size,
        protected: true,
        selectedForDeletion: false,
        reason: 'Server software/runtime file managed by Pterodactyl',
      });
      continue;
    }

    if (manifestTopLookup.has(lower) || MODPACK_MANAGED_NAMES.has(lower)) {
      toDeleteModpackManaged.push(name);
      entries.push({
        name,
        isDirectory: rawEntry.isDirectory,
        size: rawEntry.size,
        protected: false,
        selectedForDeletion: true,
        reason: 'Modpack-managed directory/file replaced during installation',
      });
      continue;
    }

    preservedServerRuntime.push(name);
    entries.push({
      name,
      isDirectory: rawEntry.isDirectory,
      size: rawEntry.size,
      protected: true,
      selectedForDeletion: false,
      reason: 'Unrecognized server root entry preserved by default',
    });
  }

  return {
    deleteUserdata,
    customLevelName,
    protectedNames,
    keptUserdata,
    toDeleteUserdata: deleteUserdata ? toDeleteUserdata : [],
    toDeleteModpackManaged,
    preservedServerRuntime,
    entries,
  };
}
