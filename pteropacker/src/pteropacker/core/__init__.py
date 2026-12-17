"""Public exports for pteropacker.core."""

from .config import (
    get_config_file_path,
    get_default_curseforge_dir,
    get_default_output_dir,
    load_config,
    resolve_curseforge_instances_dir,
    save_config,
)
from .exclusions import (
    LAUNCHER_AND_CLIENT_EXCLUSIONS,
    SERVER_SOFTWARE_EXCLUSIONS,
    USERDATA_PROTECTED_DEFAULTS,
    matches_pattern,
    normalize_posix_path,
    should_exclude_entry,
)
from .icons import load_icon_bytes
from .inspector import inspect_ppack
from .java import recommend_java_major_version
from .models import (
    AppConfig,
    CurseForgeProfile,
    ExclusionDecision,
    InspectResult,
    ModLoaderInfo,
    PackOptions,
    PackProgress,
    PackResult,
    PackSourceInfo,
    ProfileIconInfo,
    TopLevelPreviewItem,
)
from .packer import PackCancelledError, pack_profile
from .scanner import (
    preview_profile_contents,
    scan_curseforge_directory,
    scan_curseforge_profiles,
)
from .validation import (
    assert_valid_ppack_manifest,
    slugify_pack_name,
    validate_ppack_manifest,
)

__all__ = [
    "AppConfig",
    "CurseForgeProfile",
    "ExclusionDecision",
    "InspectResult",
    "LAUNCHER_AND_CLIENT_EXCLUSIONS",
    "ModLoaderInfo",
    "PackCancelledError",
    "PackOptions",
    "PackProgress",
    "PackResult",
    "PackSourceInfo",
    "ProfileIconInfo",
    "SERVER_SOFTWARE_EXCLUSIONS",
    "TopLevelPreviewItem",
    "USERDATA_PROTECTED_DEFAULTS",
    "assert_valid_ppack_manifest",
    "get_config_file_path",
    "get_default_curseforge_dir",
    "get_default_output_dir",
    "inspect_ppack",
    "load_config",
    "load_icon_bytes",
    "matches_pattern",
    "normalize_posix_path",
    "pack_profile",
    "preview_profile_contents",
    "recommend_java_major_version",
    "resolve_curseforge_instances_dir",
    "save_config",
    "scan_curseforge_directory",
    "scan_curseforge_profiles",
    "should_exclude_entry",
    "slugify_pack_name",
    "validate_ppack_manifest",
]
