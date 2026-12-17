"""Read-only CurseForge instance scanner and content previewer."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from .config import resolve_curseforge_instances_dir
from .exclusions import normalize_posix_path, should_exclude_entry
from .java import recommend_java_major_version
from .models import (
    CurseForgeProfile,
    ModLoaderInfo,
    PackSourceInfo,
    ProfileIconInfo,
    TopLevelPreviewItem,
)
from .validation import slugify_pack_name

_LOCAL_ICON_NAMES: tuple[str, ...] = ("icon.png", "icon.jpg", "icon.jpeg", "icon.webp")
_CURSEFORGE_LOADER_TYPES: dict[int, str] = {
    1: "forge",
    4: "fabric",
    5: "quilt",
    6: "neoforge",
}


def _read_json_dict(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _non_empty_str(value: Any) -> str | None:
    if isinstance(value, str):
        stripped = value.strip()
        return stripped or None
    return None


def _extract_loader_version(raw_id: str, loader_type: str, mc_version: str) -> str | None:
    if loader_type == "vanilla":
        return None

    text = raw_id.strip()
    lower = text.lower()
    prefixes = {
        "neoforge": ("neoforge-",),
        "forge": ("minecraftforge-", "forge-"),
        "fabric": ("fabric-loader-", "fabric-"),
        "quilt": ("quilt-loader-", "quilt-"),
    }.get(loader_type, ())

    version = text
    for prefix in prefixes:
        if lower.startswith(prefix):
            version = text[len(prefix) :]
            break

    if mc_version:
        mc_suffix = f"-{mc_version}"
        if version.endswith(mc_suffix) and len(version) > len(mc_suffix):
            version = version[: -len(mc_suffix)]
        mc_prefix = f"{mc_version}-"
        if version.startswith(mc_prefix) and len(version) > len(mc_prefix):
            version = version[len(mc_prefix) :]

    version = version.strip()
    return version or None


def _parse_mod_loader(
    instance_data: dict[str, Any],
    manifest_data: dict[str, Any] | None,
    mc_version: str,
) -> ModLoaderInfo:
    base_loader = instance_data.get("baseModLoader")
    raw_id: str | None = None
    loader_type = "vanilla"
    version: str | None = None

    if isinstance(base_loader, dict):
        raw_id = _non_empty_str(base_loader.get("name")) or _non_empty_str(
            base_loader.get("versionId")
        )
        type_num = base_loader.get("type")
        if isinstance(type_num, int) and not isinstance(type_num, bool):
            loader_type = _CURSEFORGE_LOADER_TYPES.get(type_num, "vanilla")

        if raw_id:
            lower = raw_id.lower()
            if "neoforge" in lower:
                loader_type = "neoforge"
            elif "forge" in lower:
                loader_type = "forge"
            elif "fabric" in lower:
                loader_type = "fabric"
            elif "quilt" in lower:
                loader_type = "quilt"
            elif "vanilla" in lower:
                loader_type = "vanilla"

        forge_ver = _non_empty_str(base_loader.get("forgeVersion"))
        if loader_type != "vanilla":
            if forge_ver:
                version = forge_ver
            elif raw_id:
                version = _extract_loader_version(raw_id, loader_type, mc_version)

        return ModLoaderInfo(type=loader_type, version=version, raw_id=raw_id)

    # Fallback to CurseForge manifest.json minecraft.modLoaders
    if isinstance(manifest_data, dict):
        mc_obj = manifest_data.get("minecraft")
        if isinstance(mc_obj, dict) and isinstance(mc_obj.get("modLoaders"), list):
            for entry in mc_obj["modLoaders"]:
                if isinstance(entry, dict):
                    candidate = _non_empty_str(entry.get("id"))
                    if not candidate:
                        continue
                    raw_id = candidate
                    lower = candidate.lower()
                    if "neoforge" in lower:
                        loader_type = "neoforge"
                    elif "forge" in lower:
                        loader_type = "forge"
                    elif "fabric" in lower:
                        loader_type = "fabric"
                    elif "quilt" in lower:
                        loader_type = "quilt"
                    version = _extract_loader_version(candidate, loader_type, mc_version)
                    return ModLoaderInfo(type=loader_type, version=version, raw_id=raw_id)

    return ModLoaderInfo(type="vanilla", version=None, raw_id=None)


def _resolve_game_root(instance_dir: Path) -> Path:
    if (instance_dir / "mods").is_dir() or (instance_dir / "config").is_dir():
        return instance_dir
    nested = instance_dir / "minecraft"
    if nested.is_dir() and ((nested / "mods").is_dir() or (nested / "config").is_dir()):
        return nested
    return instance_dir


def _resolve_icon_info(
    instance_data: dict[str, Any],
    instance_dir: Path,
    game_root: Path,
) -> ProfileIconInfo:
    installed_modpack = (
        instance_data.get("installedModpack")
        if isinstance(instance_data.get("installedModpack"), dict)
        else {}
    )
    remote_url = _non_empty_str(installed_modpack.get("thumbnailUrl")) or _non_empty_str(
        instance_data.get("thumbnailUrl")
    )

    profile_img = _non_empty_str(instance_data.get("profileImagePath"))
    if profile_img:
        img_path = Path(profile_img)
        if not img_path.is_absolute():
            img_path = instance_dir / img_path
        if img_path.is_file():
            return ProfileIconInfo(
                source="local-profile-image",
                local_path=str(img_path),
                remote_url=remote_url,
            )

    for search_dir in (instance_dir, game_root):
        for icon_name in _LOCAL_ICON_NAMES:
            candidate = search_dir / icon_name
            if candidate.is_file():
                return ProfileIconInfo(
                    source="local-file",
                    local_path=str(candidate),
                    remote_url=remote_url,
                )

    if remote_url:
        return ProfileIconInfo(source="remote-thumbnail", remote_url=remote_url)

    return ProfileIconInfo(source="none")


def _count_mods(game_root: Path) -> int:
    mods_dir = game_root / "mods"
    if not mods_dir.is_dir():
        return 0
    count = 0
    for root, _, files in os.walk(mods_dir, followlinks=False):
        root_path = Path(root)
        for fname in files:
            if fname.lower().endswith(".jar") and not (root_path / fname).is_symlink():
                count += 1
    return count


def _scan_game_root_stats(game_root: Path) -> tuple[list[str], int]:
    if not game_root.is_dir():
        return [], 0

    try:
        top_names = sorted(
            (entry.name for entry in game_root.iterdir() if not entry.is_symlink()),
            key=lambda s: s.lower(),
        )
    except OSError:
        return [], 0

    estimated_bytes = 0
    for root, dirnames, files in os.walk(game_root, followlinks=False):
        root_path = Path(root)
        rel_root = root_path.relative_to(game_root)

        kept_dirs: list[str] = []
        for dname in dirnames:
            dpath = root_path / dname
            if dpath.is_symlink():
                continue
            rel_posix = normalize_posix_path((rel_root / dname).as_posix())
            decision = should_exclude_entry(rel_posix)
            if decision.excluded:
                continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in files:
            fpath = root_path / fname
            if fpath.is_symlink():
                continue
            rel_posix = normalize_posix_path((rel_root / fname).as_posix())
            if should_exclude_entry(rel_posix).excluded:
                continue
            try:
                estimated_bytes += fpath.stat().st_size
            except OSError:
                pass

    return top_names, estimated_bytes


def _parse_profile_dir(instance_dir: Path) -> CurseForgeProfile | None:
    instance_json_path = instance_dir / "minecraftinstance.json"
    instance_data = _read_json_dict(instance_json_path)
    if instance_data is None:
        return None

    manifest_data = _read_json_dict(instance_dir / "manifest.json")
    installed_modpack = (
        instance_data.get("installedModpack")
        if isinstance(instance_data.get("installedModpack"), dict)
        else {}
    )
    installed_file = (
        installed_modpack.get("installedFile")
        if isinstance(installed_modpack.get("installedFile"), dict)
        else {}
    )

    name = _non_empty_str(instance_data.get("name")) or instance_dir.name
    slug = slugify_pack_name(name)
    guid = _non_empty_str(instance_data.get("guid"))
    profile_id = guid or instance_dir.name

    mc_version = (
        _non_empty_str(instance_data.get("gameVersion"))
        or (
            _non_empty_str(instance_data["baseModLoader"].get("minecraftVersion"))
            if isinstance(instance_data.get("baseModLoader"), dict)
            else None
        )
        or (
            _non_empty_str(manifest_data["minecraft"].get("version"))
            if isinstance(manifest_data, dict)
            and isinstance(manifest_data.get("minecraft"), dict)
            else None
        )
        or "unknown"
    )

    version = (
        _non_empty_str(installed_modpack.get("version"))
        or _non_empty_str(installed_file.get("displayName"))
        or (_non_empty_str(manifest_data.get("version")) if manifest_data else None)
        or _non_empty_str(instance_data.get("version"))
        or "1.0.0"
    )

    author = (
        _non_empty_str(instance_data.get("customAuthor"))
        or _non_empty_str(installed_modpack.get("author"))
        or _non_empty_str(instance_data.get("author"))
        or (_non_empty_str(manifest_data.get("author")) if manifest_data else None)
    )

    website_url = _non_empty_str(installed_modpack.get("websiteUrl")) or _non_empty_str(
        instance_data.get("websiteUrl")
    )

    project_id_raw = installed_modpack.get("projectID")
    if project_id_raw is None:
        project_id_raw = instance_data.get("projectID")
    project_id = (
        project_id_raw
        if isinstance(project_id_raw, int)
        and not isinstance(project_id_raw, bool)
        and project_id_raw >= 0
        else None
    )

    file_id_raw = installed_file.get("id")
    if file_id_raw is None:
        file_id_raw = instance_data.get("fileID")
    file_id = (
        file_id_raw
        if isinstance(file_id_raw, int)
        and not isinstance(file_id_raw, bool)
        and file_id_raw >= 0
        else None
    )

    rec_mb_raw = instance_data.get("allocatedMemory")
    if rec_mb_raw is None:
        rec_mb_raw = instance_data.get("memory")
    if rec_mb_raw is None and isinstance(manifest_data, dict):
        mc_obj = manifest_data.get("minecraft")
        if isinstance(mc_obj, dict):
            rec_mb_raw = mc_obj.get("recommendedRam")
    recommended_mb = (
        rec_mb_raw
        if isinstance(rec_mb_raw, int)
        and not isinstance(rec_mb_raw, bool)
        and rec_mb_raw >= 512
        else None
    )

    mod_loader = _parse_mod_loader(instance_data, manifest_data, mc_version)
    recommended_java = recommend_java_major_version(mc_version)
    game_root = _resolve_game_root(instance_dir)
    icon_info = _resolve_icon_info(instance_data, instance_dir, game_root)
    mod_count = _count_mods(game_root)
    top_level_entries, estimated_pack_bytes = _scan_game_root_stats(game_root)

    return CurseForgeProfile(
        id=profile_id,
        name=name,
        slug=slug,
        instance_path=str(instance_dir),
        game_root_path=str(game_root),
        version=version,
        minecraft_version=mc_version,
        mod_loader=mod_loader,
        recommended_java_major_version=recommended_java,
        mod_count=mod_count,
        estimated_pack_bytes=estimated_pack_bytes,
        top_level_entries=top_level_entries,
        icon=icon_info,
        source=PackSourceInfo(
            launcher="curseforge",
            instance_guid=guid,
            project_id=project_id,
            file_id=file_id,
        ),
        author=author,
        website_url=website_url,
        recommended_mb=recommended_mb,
    )


def scan_curseforge_directory(dir_path: str | Path) -> tuple[Path, list[CurseForgeProfile]]:
    """Resolve a CurseForge directory and return (resolved_dir, sorted_profiles).

    Raises FileNotFoundError if the resolved directory does not exist.
    """
    resolved = resolve_curseforge_instances_dir(dir_path)
    if not resolved.is_dir():
        raise FileNotFoundError(f"CurseForge directory not found: {resolved}")

    profiles: list[CurseForgeProfile] = []
    for entry in sorted(resolved.iterdir(), key=lambda p: p.name.lower()):
        if entry.is_dir() and not entry.is_symlink():
            profile = _parse_profile_dir(entry)
            if profile is not None:
                profiles.append(profile)

    if not profiles and (resolved / "minecraftinstance.json").is_file():
        single = _parse_profile_dir(resolved)
        if single is not None:
            profiles.append(single)

    profiles.sort(key=lambda p: (p.name.lower(), p.name))
    return resolved, profiles


def scan_curseforge_profiles(dir_path: str | Path) -> list[CurseForgeProfile]:
    """Scan a CurseForge directory and return sorted profiles, or [] if directory is missing."""
    try:
        _, profiles = scan_curseforge_directory(dir_path)
    except FileNotFoundError:
        return []
    return profiles


def _measure_directory(
    dir_path: Path,
    game_root: Path,
    extra_excludes: list[str] | None,
    force_include: list[str] | None,
) -> tuple[int, int, int, int]:
    """Return (total_bytes, total_files, included_bytes, included_files) for a directory."""
    total_bytes = 0
    total_files = 0
    included_bytes = 0
    included_files = 0

    for root, dirnames, files in os.walk(dir_path, followlinks=False):
        root_path = Path(root)
        dirnames[:] = [d for d in dirnames if not (root_path / d).is_symlink()]
        rel_root = root_path.relative_to(game_root)

        for fname in files:
            fpath = root_path / fname
            if fpath.is_symlink():
                continue
            try:
                size = fpath.stat().st_size
            except OSError:
                size = 0
            total_bytes += size
            total_files += 1

            rel_posix = normalize_posix_path((rel_root / fname).as_posix())
            decision = should_exclude_entry(
                rel_posix,
                extra_excludes=extra_excludes,
                force_include=force_include,
            )
            if not decision.excluded:
                included_bytes += size
                included_files += 1

    return total_bytes, total_files, included_bytes, included_files


def preview_profile_contents(
    profile: CurseForgeProfile,
    extra_excludes: list[str] | None = None,
    force_include: list[str] | None = None,
) -> list[TopLevelPreviewItem]:
    """Preview inclusion/exclusion decisions for each top-level entry of a profile."""
    game_root = Path(profile.game_root_path)
    if not game_root.is_dir():
        return []

    items: list[TopLevelPreviewItem] = []
    entries = sorted(
        (entry for entry in game_root.iterdir() if not entry.is_symlink()),
        key=lambda e: (not e.is_dir(), e.name.lower()),
    )

    for entry in entries:
        is_dir = entry.is_dir()
        decision = should_exclude_entry(
            entry.name,
            extra_excludes=extra_excludes,
            force_include=force_include,
        )

        if not is_dir:
            try:
                size_bytes = entry.stat().st_size
            except OSError:
                size_bytes = 0
            included = not decision.excluded
            items.append(
                TopLevelPreviewItem(
                    name=entry.name,
                    is_dir=False,
                    size_bytes=size_bytes,
                    file_count=1,
                    included=included,
                    category="included" if included else (decision.category or "custom"),
                    reason=(
                        "Included in .ppack archive"
                        if included
                        else (decision.reason or "Excluded")
                    ),
                    locked=decision.locked,
                )
            )
            continue

        total_bytes, total_files, inc_bytes, inc_files = _measure_directory(
            entry,
            game_root,
            extra_excludes,
            force_include,
        )

        if decision.locked:
            items.append(
                TopLevelPreviewItem(
                    name=entry.name,
                    is_dir=True,
                    size_bytes=total_bytes,
                    file_count=total_files,
                    included=False,
                    category=decision.category or "server-software",
                    reason=decision.reason or "Excluded server software",
                    locked=True,
                )
            )
        elif decision.excluded:
            if inc_files > 0:
                items.append(
                    TopLevelPreviewItem(
                        name=entry.name,
                        is_dir=True,
                        size_bytes=inc_bytes,
                        file_count=inc_files,
                        included=True,
                        category="included",
                        reason="Partially included via force-include rule",
                        locked=False,
                    )
                )
            else:
                items.append(
                    TopLevelPreviewItem(
                        name=entry.name,
                        is_dir=True,
                        size_bytes=total_bytes,
                        file_count=total_files,
                        included=False,
                        category=decision.category or "custom",
                        reason=decision.reason or "Excluded",
                        locked=False,
                    )
                )
        else:
            if total_files > 0 and inc_files == 0:
                items.append(
                    TopLevelPreviewItem(
                        name=entry.name,
                        is_dir=True,
                        size_bytes=total_bytes,
                        file_count=total_files,
                        included=False,
                        category="custom",
                        reason="All contents excluded by custom rules",
                        locked=False,
                    )
                )
            else:
                items.append(
                    TopLevelPreviewItem(
                        name=entry.name,
                        is_dir=True,
                        size_bytes=inc_bytes,
                        file_count=inc_files,
                        included=True,
                        category="included",
                        reason="Included in .ppack archive",
                        locked=False,
                    )
                )

    return items
