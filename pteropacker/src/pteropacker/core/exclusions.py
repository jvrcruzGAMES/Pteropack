"""Exclusion rules and glob matching matching @pteropack/shared."""

from __future__ import annotations

import re
from functools import lru_cache

from .models import ExclusionDecision

SERVER_SOFTWARE_EXCLUSIONS: tuple[str, ...] = (
    "libraries/**",
    "versions/**",
    "jre/**",
    "runtime/**",
    "bundler/**",
    "cache/**",
    "*.jar",
    "run.sh",
    "run.bat",
    "start.sh",
    "start.bat",
    "user_jvm_args.txt",
)

LAUNCHER_AND_CLIENT_EXCLUSIONS: tuple[str, ...] = (
    "minecraftinstance.json",
    "manifest.json",
    "modlist.html",
    "launcher_profiles.json",
    "options.txt",
    "optionsof.txt",
    "optionsshaders.txt",
    "servers.dat",
    "servers.dat_old",
    "command_history.txt",
    ".mixin.out/**",
    "logs/**",
    "crash-reports/**",
    "downloads/**",
    "resourcepacks/**",
    "shaderpacks/**",
    "screenshots/**",
    "dynamic-resource-pack-cache/**",
    "journeymap/**",
    "local/**",
    "patchouli_data.json",
    "ponders_watched*.json",
    "observable_announce",
    "icon.png",
    "icon.jpg",
    "icon.jpeg",
    "icon.webp",
)

USERDATA_PROTECTED_DEFAULTS: tuple[str, ...] = (
    "world",
    "world_nether",
    "world_the_end",
    "saves",
    "backups",
    "server.properties",
    "ops.json",
    "whitelist.json",
    "banned-players.json",
    "banned-ips.json",
    "usercache.json",
    "eula.txt",
)


def normalize_posix_path(input_path: str) -> str:
    """Normalize a relative path to clean forward-slash POSIX form without leading/trailing slashes."""
    normalized = input_path.replace("\\", "/").lstrip("/")
    normalized = re.sub(r"/+", "/", normalized)
    return normalized.rstrip("/")


@lru_cache(maxsize=512)
def _glob_to_regex(glob: str) -> re.Pattern[str]:
    normalized = normalize_posix_path(glob)
    regex_parts: list[str] = ["^"]
    i = 0
    length = len(normalized)

    while i < length:
        ch = normalized[i]
        if ch == "*":
            if i + 1 < length and normalized[i + 1] == "*":
                if i + 2 < length and normalized[i + 2] == "/":
                    regex_parts.append("(?:.*/)?")
                    i += 3
                    continue
                regex_parts.append(".*")
                i += 2
                continue
            regex_parts.append("[^/]*")
            i += 1
            continue

        if ch == "?":
            regex_parts.append("[^/]")
            i += 1
            continue

        regex_parts.append(re.escape(ch))
        i += 1

    regex_parts.append("$")
    return re.compile("".join(regex_parts), re.IGNORECASE)


def matches_pattern(relative_posix_path: str, pattern: str) -> bool:
    """Return True if a relative POSIX path matches the given glob or directory pattern."""
    clean_path = normalize_posix_path(relative_posix_path)
    clean_pattern = normalize_posix_path(pattern)
    if not clean_path or not clean_pattern:
        return False

    # Exact directory name match should match directory and its contents
    if "*" not in clean_pattern and "?" not in clean_pattern:
        path_lower = clean_path.lower()
        pattern_lower = clean_pattern.lower()
        if path_lower == pattern_lower or path_lower.startswith(f"{pattern_lower}/"):
            return True

    # Patterns ending in /** should match both the directory itself and its contents
    if clean_pattern.endswith("/**"):
        dir_pattern = clean_pattern[:-3]
        if dir_pattern and matches_pattern(clean_path, dir_pattern):
            return True

    return _glob_to_regex(clean_pattern).match(clean_path) is not None


def should_exclude_entry(
    relative_posix_path: str,
    extra_excludes: list[str] | None = None,
    force_include: list[str] | None = None,
) -> ExclusionDecision:
    """Determine whether a relative instance path should be excluded from a .ppack archive.

    Server software exclusions are locked and remain excluded even if listed in force_include.
    """
    clean_path = normalize_posix_path(relative_posix_path)
    if not clean_path:
        return ExclusionDecision(excluded=False)

    # 1. Always enforce server software exclusions (locked)
    for pattern in SERVER_SOFTWARE_EXCLUSIONS:
        if matches_pattern(clean_path, pattern):
            return ExclusionDecision(
                excluded=True,
                category="server-software",
                reason=f"Excluded server software / runtime pattern ({pattern})",
                locked=True,
            )

    # Check if explicitly force-included (applies only to non-server-software entries)
    for pattern in force_include or ():
        if matches_pattern(clean_path, pattern):
            return ExclusionDecision(excluded=False)

    # 2. Userdata defaults
    for entry in USERDATA_PROTECTED_DEFAULTS:
        pattern = entry if "." in entry else f"{entry}/**"
        if matches_pattern(clean_path, entry) or matches_pattern(clean_path, pattern):
            return ExclusionDecision(
                excluded=True,
                category="userdata",
                reason=f"Excluded userdata/world entry ({entry})",
                locked=False,
            )

    # 3. Launcher & client-only exclusions
    for pattern in LAUNCHER_AND_CLIENT_EXCLUSIONS:
        if matches_pattern(clean_path, pattern):
            return ExclusionDecision(
                excluded=True,
                category="launcher-client",
                reason=f"Excluded launcher/client pattern ({pattern})",
                locked=False,
            )

    # 4. Custom user exclusions
    for pattern in extra_excludes or ():
        if matches_pattern(clean_path, pattern):
            return ExclusionDecision(
                excluded=True,
                category="custom",
                reason=f"Excluded by custom pattern ({pattern})",
                locked=False,
            )

    return ExclusionDecision(excluded=False)
