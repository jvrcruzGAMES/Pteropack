"""Java major version recommendation logic matching @pteropack/shared."""

from __future__ import annotations

import re

_MC_VERSION_RE = re.compile(r"^(\d+)\.(\d+)(?:\.(\d+))?")


def recommend_java_major_version(mc_version: str) -> int:
    """Recommend the target Java major version for a Minecraft version string.

    - Minecraft >= 1.20.5 (or major >= 2) requires Java 21
    - Minecraft 1.17 - 1.20.4 requires Java 17
    - Minecraft <= 1.16.5 uses Java 8
    """
    cleaned = re.sub(r"^v", "", mc_version.strip(), flags=re.IGNORECASE)
    match = _MC_VERSION_RE.match(cleaned)
    if not match:
        return 21

    major = int(match.group(1))
    minor = int(match.group(2))
    patch = int(match.group(3)) if match.group(3) is not None else 0

    if major > 1:
        return 21

    if minor > 20 or (minor == 20 and patch >= 5):
        return 21

    if minor >= 17:
        return 17

    return 8
