"""Build portable .ppack archives from CurseForge Minecraft profiles."""

from __future__ import annotations

import hashlib
import json
import os
import re
import tempfile
import threading
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from .. import __version__
from .config import get_default_output_dir
from .exclusions import (
    LAUNCHER_AND_CLIENT_EXCLUSIONS,
    SERVER_SOFTWARE_EXCLUSIONS,
    USERDATA_PROTECTED_DEFAULTS,
    normalize_posix_path,
    should_exclude_entry,
)
from .icons import load_icon_bytes
from .models import CurseForgeProfile, PackOptions, PackProgress, PackResult
from .validation import assert_valid_ppack_manifest, slugify_pack_name

_CHUNK_SIZE = 256 * 1024
_REGULAR_FILE_ATTR = 0o100644 << 16


class PackCancelledError(RuntimeError):
    """Raised when a pack operation is cancelled via cancel_event."""


def _emit(
    cb: Callable[[PackProgress], None] | None,
    phase: str,
    processed_files: int,
    total_files: int,
    processed_bytes: int,
    total_bytes: int,
    current_file: str | None = None,
) -> None:
    if cb is not None:
        cb(
            PackProgress(
                phase=phase,
                processed_files=processed_files,
                total_files=total_files,
                processed_bytes=processed_bytes,
                total_bytes=total_bytes,
                current_file=current_file,
            )
        )


def _check_cancelled(cancel_event: threading.Event | None) -> None:
    if cancel_event is not None and cancel_event.is_set():
        raise PackCancelledError("Packing cancelled by user")


def _safe_filename_part(value: str) -> str:
    cleaned = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "-", value.strip())
    return cleaned.strip(".- ") or "1.0.0"


def _zip_timestamp() -> tuple[int, int, int, int, int, int]:
    now = time.localtime()
    year = max(1980, now.tm_year)
    return (year, now.tm_mon, now.tm_mday, now.tm_hour, now.tm_min, now.tm_sec)


def _collect_pack_files(
    game_root: Path,
    extra_excludes: list[str],
    force_include: list[str],
    cancel_event: threading.Event | None,
) -> tuple[list[tuple[Path, str, int]], set[str], int, int]:
    if not game_root.is_dir():
        raise FileNotFoundError(f"Game root directory not found: {game_root}")

    collected: list[tuple[Path, str, int]] = []
    included_top_level: set[str] = set()
    total_bytes = 0
    mod_count = 0
    has_force_include = bool(force_include)

    for root, dirnames, files in os.walk(game_root, followlinks=False):
        _check_cancelled(cancel_event)
        root_path = Path(root)
        rel_root = root_path.relative_to(game_root)

        kept_dirs: list[str] = []
        for dname in sorted(dirnames):
            dpath = root_path / dname
            if dpath.is_symlink():
                continue
            rel_posix = normalize_posix_path((rel_root / dname).as_posix())
            decision = should_exclude_entry(
                rel_posix,
                extra_excludes=extra_excludes,
                force_include=force_include,
            )
            if decision.excluded and (decision.locked or not has_force_include):
                continue
            kept_dirs.append(dname)
        dirnames[:] = kept_dirs

        for fname in sorted(files):
            _check_cancelled(cancel_event)
            fpath = root_path / fname
            if fpath.is_symlink():
                continue
            rel_posix = normalize_posix_path((rel_root / fname).as_posix())
            decision = should_exclude_entry(
                rel_posix,
                extra_excludes=extra_excludes,
                force_include=force_include,
            )
            if decision.excluded:
                continue

            size = fpath.stat().st_size
            collected.append((fpath, rel_posix, size))
            total_bytes += size
            top_segment = rel_posix.split("/", 1)[0]
            if top_segment:
                included_top_level.add(top_segment)
            if rel_posix.lower().startswith("mods/") and rel_posix.lower().endswith(".jar"):
                mod_count += 1

    collected.sort(key=lambda item: item[1])
    return collected, included_top_level, total_bytes, mod_count


def _build_manifest(
    profile: CurseForgeProfile,
    pack_name: str,
    pack_slug: str,
    pack_version: str,
    author: str | None,
    description: str | None,
    recommended_mb: int | None,
    icon_filename: str | None,
    file_count: int,
    total_bytes: int,
    mod_count: int,
    included_top_level: list[str],
    extra_excludes: list[str],
    content_sha256: str,
) -> dict[str, Any]:
    pack_obj: dict[str, Any] = {
        "name": pack_name,
        "slug": pack_slug,
        "version": pack_version,
    }
    if author:
        pack_obj["author"] = author
    if description:
        pack_obj["description"] = description
    if profile.website_url:
        pack_obj["websiteUrl"] = profile.website_url
    if icon_filename:
        pack_obj["icon"] = icon_filename
    if profile.icon.remote_url:
        pack_obj["iconUrl"] = profile.icon.remote_url

    source_obj: dict[str, Any] = {"launcher": profile.source.launcher}
    if profile.source.instance_guid:
        source_obj["instanceGuid"] = profile.source.instance_guid
    if profile.source.project_id is not None:
        source_obj["projectId"] = profile.source.project_id
    if profile.source.file_id is not None:
        source_obj["fileId"] = profile.source.file_id
    pack_obj["source"] = source_obj

    mod_loader_obj: dict[str, Any] = {
        "type": profile.mod_loader.type,
        "version": profile.mod_loader.version,
    }
    if profile.mod_loader.raw_id is not None:
        mod_loader_obj["rawId"] = profile.mod_loader.raw_id

    runtime_obj: dict[str, Any] = {
        "minecraftVersion": profile.minecraft_version,
        "modLoader": mod_loader_obj,
        "java": {"recommendedMajorVersion": profile.recommended_java_major_version},
    }
    if recommended_mb is not None:
        runtime_obj["memory"] = {"recommendedMb": recommended_mb}

    excluded_patterns = [
        *SERVER_SOFTWARE_EXCLUSIONS,
        *USERDATA_PROTECTED_DEFAULTS,
        *LAUNCHER_AND_CLIENT_EXCLUSIONS,
        *extra_excludes,
    ]

    manifest: dict[str, Any] = {
        "formatVersion": 1,
        "pack": pack_obj,
        "runtime": runtime_obj,
        "contents": {
            "rootPrefix": "modpack/",
            "fileCount": file_count,
            "totalBytes": total_bytes,
            "modCount": mod_count,
            "includedTopLevel": included_top_level,
            "excludedPatterns": excluded_patterns,
            "contentSha256": content_sha256,
        },
        "userdata": {
            "protectedDefaults": list(USERDATA_PROTECTED_DEFAULTS),
        },
        "createdAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "createdBy": {
            "tool": "pteropacker",
            "version": __version__,
        },
    }

    return assert_valid_ppack_manifest(manifest)


def pack_profile(
    profile: CurseForgeProfile,
    options: PackOptions | None = None,
    progress_cb: Callable[[PackProgress], None] | None = None,
    cancel_event: threading.Event | None = None,
) -> PackResult:
    """Package a CurseForgeProfile into a validated .ppack ZIP archive."""
    opts = options or PackOptions()

    pack_name = (opts.pack_name or profile.name).strip() or profile.name
    pack_slug = slugify_pack_name(pack_name)
    pack_version = (opts.pack_version or profile.version or "1.0.0").strip() or "1.0.0"

    raw_author = opts.author if opts.author is not None else profile.author
    author = raw_author.strip() if isinstance(raw_author, str) and raw_author.strip() else None

    description = (
        opts.description.strip()
        if isinstance(opts.description, str) and opts.description.strip()
        else None
    )

    recommended_mb = opts.recommended_mb if opts.recommended_mb is not None else profile.recommended_mb
    if recommended_mb is not None and recommended_mb < 512:
        raise ValueError("recommended_mb must be at least 512 MB")

    if opts.output_path:
        output_path = Path(opts.output_path).expanduser()
    else:
        safe_ver = _safe_filename_part(pack_version)
        output_path = get_default_output_dir() / f"{pack_slug}-{safe_ver}.ppack"
    output_path.parent.mkdir(parents=True, exist_ok=True)

    _emit(progress_cb, "scanning", 0, 0, 0, 0, None)
    _check_cancelled(cancel_event)

    game_root = Path(profile.game_root_path)
    collected, included_top_level, total_bytes, mod_count = _collect_pack_files(
        game_root,
        extra_excludes=opts.extra_excludes,
        force_include=opts.force_include,
        cancel_event=cancel_event,
    )
    total_files = len(collected)

    icon_loaded = load_icon_bytes(profile.icon) if opts.embed_icon else None
    icon_filename = f"icon{icon_loaded[1]}" if icon_loaded is not None else None

    tmp_fd, tmp_name = tempfile.mkstemp(
        prefix=f".{output_path.stem}-",
        suffix=".ppack.tmp",
        dir=str(output_path.parent),
    )
    os.close(tmp_fd)
    tmp_path = Path(tmp_name)

    try:
        sha256 = hashlib.sha256()
        processed_files = 0
        processed_bytes = 0
        zip_dt = _zip_timestamp()

        with zipfile.ZipFile(
            tmp_path,
            mode="w",
            compression=zipfile.ZIP_DEFLATED,
            compresslevel=6,
        ) as zf:
            for src_path, rel_posix, _file_size in collected:
                _check_cancelled(cancel_event)
                archive_name = f"modpack/{rel_posix}"
                zinfo = zipfile.ZipInfo(filename=archive_name, date_time=zip_dt)
                zinfo.compress_type = zipfile.ZIP_DEFLATED
                zinfo.external_attr = _REGULAR_FILE_ATTR

                sha256.update(rel_posix.encode("utf-8"))
                sha256.update(b"\0")

                with src_path.open("rb") as src_fh, zf.open(zinfo, mode="w") as dst_fh:
                    while True:
                        _check_cancelled(cancel_event)
                        chunk = src_fh.read(_CHUNK_SIZE)
                        if not chunk:
                            break
                        sha256.update(chunk)
                        dst_fh.write(chunk)
                        processed_bytes += len(chunk)

                processed_files += 1
                _emit(
                    progress_cb,
                    "packing",
                    processed_files,
                    total_files,
                    processed_bytes,
                    total_bytes,
                    rel_posix,
                )

            _check_cancelled(cancel_event)
            _emit(
                progress_cb,
                "finalizing",
                total_files,
                total_files,
                processed_bytes,
                total_bytes,
                "manifest.json",
            )

            manifest = _build_manifest(
                profile=profile,
                pack_name=pack_name,
                pack_slug=pack_slug,
                pack_version=pack_version,
                author=author,
                description=description,
                recommended_mb=recommended_mb,
                icon_filename=icon_filename,
                file_count=total_files,
                total_bytes=total_bytes,
                mod_count=mod_count,
                included_top_level=sorted(included_top_level),
                extra_excludes=list(opts.extra_excludes),
                content_sha256=sha256.hexdigest(),
            )

            manifest_info = zipfile.ZipInfo(filename="manifest.json", date_time=zip_dt)
            manifest_info.compress_type = zipfile.ZIP_DEFLATED
            manifest_info.external_attr = _REGULAR_FILE_ATTR
            zf.writestr(manifest_info, json.dumps(manifest, indent=2) + "\n")

            if icon_loaded is not None and icon_filename is not None:
                icon_info = zipfile.ZipInfo(filename=icon_filename, date_time=zip_dt)
                icon_info.compress_type = zipfile.ZIP_DEFLATED
                icon_info.external_attr = _REGULAR_FILE_ATTR
                zf.writestr(icon_info, icon_loaded[0])

        os.replace(tmp_path, output_path)
    except BaseException:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise

    _emit(progress_cb, "complete", total_files, total_files, total_bytes, total_bytes, None)
    return PackResult(
        output_path=str(output_path),
        archive_bytes=output_path.stat().st_size,
        manifest=manifest,
        embedded_icon=icon_loaded is not None,
    )
