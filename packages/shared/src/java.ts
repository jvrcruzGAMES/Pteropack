/**
 * Recommends the minimum/target Java major version for a given Minecraft version string.
 * - Minecraft >= 1.20.5 requires Java 21
 * - Minecraft 1.18 - 1.20.4 requires Java 17
 * - Minecraft 1.17.x requires Java 17 (or 16, 17 is LTS)
 * - Minecraft <= 1.16.5 uses Java 8
 */
export function recommendJavaMajorVersion(mcVersion: string): number {
  const cleaned = mcVersion.trim().replace(/^v/i, '');
  const match = cleaned.match(/^(\d+)\.(\d+)(?:\.(\d+))?/);
  if (!match) {
    return 21;
  }

  const major = Number.parseInt(match[1], 10);
  const minor = Number.parseInt(match[2], 10);
  const patch = match[3] !== undefined ? Number.parseInt(match[3], 10) : 0;

  // Handle snapshot or newer major version conventions (e.g. 26.x+)
  if (major > 1) {
    return 21;
  }

  if (minor > 20 || (minor === 20 && patch >= 5)) {
    return 21;
  }

  if (minor >= 17) {
    return 17;
  }

  return 8;
}
