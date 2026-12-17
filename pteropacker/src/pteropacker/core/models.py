"""Dataclass models shared across Pteropacker core and UI."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class ModLoaderInfo:
    """Detected mod loader metadata for a Minecraft instance."""

    type: str
    version: str | None = None
    raw_id: str | None = None


@dataclass(slots=True)
class ProfileIconInfo:
    """Resolved icon source information for a CurseForge profile."""

    source: str  # 'local-profile-image' | 'local-file' | 'remote-thumbnail' | 'none'
    local_path: str | None = None
    remote_url: str | None = None


@dataclass(slots=True)
class PackSourceInfo:
    """Launcher origin identifiers for a modpack profile."""

    launcher: str = "curseforge"
    instance_guid: str | None = None
    project_id: int | None = None
    file_id: int | None = None


@dataclass(slots=True)
class CurseForgeProfile:
    """Scanned CurseForge Minecraft profile summary."""

    id: str
    name: str
    slug: str
    instance_path: str
    game_root_path: str
    version: str
    minecraft_version: str
    mod_loader: ModLoaderInfo
    recommended_java_major_version: int
    mod_count: int
    estimated_pack_bytes: int
    top_level_entries: list[str]
    icon: ProfileIconInfo
    source: PackSourceInfo
    author: str | None = None
    website_url: str | None = None
    recommended_mb: int | None = None


@dataclass(slots=True)
class ExclusionDecision:
    """Result of evaluating exclusion rules against a relative POSIX path."""

    excluded: bool
    reason: str | None = None
    category: str | None = None
    locked: bool = False


@dataclass(slots=True)
class TopLevelPreviewItem:
    """Preview row describing inclusion/exclusion status of a top-level entry."""

    name: str
    is_dir: bool
    size_bytes: int
    file_count: int
    included: bool
    category: str  # 'included' | 'server-software' | 'userdata' | 'launcher-client' | 'custom'
    reason: str
    locked: bool


@dataclass(slots=True)
class PackOptions:
    """User-configurable options when packing a profile into a .ppack archive."""

    output_path: str | None = None
    pack_name: str | None = None
    pack_version: str | None = None
    author: str | None = None
    description: str | None = None
    recommended_mb: int | None = None
    extra_excludes: list[str] = field(default_factory=list)
    force_include: list[str] = field(default_factory=list)
    embed_icon: bool = True


@dataclass(slots=True)
class PackProgress:
    """Progress snapshot emitted while scanning, packing, and finalizing."""

    phase: str
    processed_files: int
    total_files: int
    processed_bytes: int
    total_bytes: int
    current_file: str | None = None


@dataclass(slots=True)
class PackResult:
    """Summary returned after building a .ppack archive."""

    output_path: str
    archive_bytes: int
    manifest: dict[str, Any]
    embedded_icon: bool


@dataclass(slots=True)
class InspectResult:
    """Inspection and validation report for an existing .ppack archive."""

    file_path: str
    valid: bool
    errors: list[str]
    warnings: list[str]
    manifest: dict[str, Any] | None
    has_icon: bool
    icon_bytes: bytes | None
    top_level_entries: list[str]
    entry_count: int


@dataclass(slots=True)
class AppConfig:
    """Persisted user configuration for Pteropacker."""

    curseforge_dir: str
    output_dir: str
    theme: str = "dark"
    embed_icon: bool = True
