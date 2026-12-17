"""Inspect and validate existing .ppack archive files."""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any

from .exclusions import SERVER_SOFTWARE_EXCLUSIONS, matches_pattern
from .models import InspectResult
from .validation import validate_ppack_manifest

_ICON_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "gif", "svg"}
_DRIVE_LETTER_RE = re.compile(r"^[A-Za-z]:")
_SYMLINK_MODE = 0o120000
_MODE_MASK = 0o170000


def _validate_zip_entry(info: zipfile.ZipInfo) -> str | None:
    name = info.filename
    if not name or "\0" in name:
        return "Archive contains an empty or null-byte entry path"
    if "\\" in name:
        return f'Archive entry "{name}" contains disallowed backslashes'
    if name.startswith("/") or _DRIVE_LETTER_RE.match(name):
        return f'Archive entry "{name}" uses an absolute path'

    segments = name.rstrip("/").split("/")
    for seg in segments:
        if seg in (".", ".."):
            return f'Archive entry "{name}" contains unsafe path traversal segment'

    posix_mode = (info.external_attr >> 16) & _MODE_MASK
    if posix_mode == _SYMLINK_MODE:
        return f'Archive entry "{name}" is a symlink, which is not permitted'

    return None


def _is_root_icon_entry(name: str) -> bool:
    if "/" in name:
        return False
    lower = name.lower()
    if not lower.startswith("icon."):
        return False
    ext = lower.rsplit(".", 1)[-1]
    return ext in _ICON_EXTENSIONS


def _is_disallowed_server_software(relative_path: str) -> bool:
    for pattern in SERVER_SOFTWARE_EXCLUSIONS:
        if matches_pattern(relative_path, pattern):
            return True
    return False


def inspect_ppack(ppack_path: str | Path) -> InspectResult:
    """Inspect a .ppack ZIP archive and validate its structure and manifest."""
    path = Path(ppack_path).expanduser()
    if not path.is_file():
        return InspectResult(
            file_path=str(path),
            valid=False,
            errors=[f"Archive file not found: {path}"],
            warnings=[],
            manifest=None,
            has_icon=False,
            icon_bytes=None,
            top_level_entries=[],
            entry_count=0,
        )

    errors: list[str] = []
    warnings: list[str] = []
    manifest: dict[str, Any] | None = None
    icon_entry: str | None = None
    icon_bytes: bytes | None = None
    top_level_set: set[str] = set()
    entry_count = 0

    try:
        with zipfile.ZipFile(path, mode="r") as zf:
            has_manifest = False
            for info in zf.infolist():
                path_error = _validate_zip_entry(info)
                if path_error:
                    errors.append(path_error)
                    continue

                raw_name = info.filename
                if raw_name == "manifest.json":
                    has_manifest = True
                    continue

                if _is_root_icon_entry(raw_name):
                    if icon_entry is None:
                        icon_entry = raw_name
                    continue

                if raw_name == "modpack/":
                    continue

                if not raw_name.startswith("modpack/"):
                    errors.append(f'Disallowed entry outside modpack/ prefix: "{raw_name}"')
                    continue

                relative = raw_name[len("modpack/") :]
                trimmed = relative.rstrip("/")
                if not trimmed:
                    continue

                if _is_disallowed_server_software(trimmed):
                    errors.append(
                        f'Prohibited server software entry inside modpack/: "{trimmed}"'
                    )
                    continue

                top_segment = trimmed.split("/", 1)[0]
                if top_segment:
                    top_level_set.add(top_segment)

                if not raw_name.endswith("/"):
                    entry_count += 1

            if not has_manifest:
                errors.append("Archive is missing required root manifest.json")
            else:
                try:
                    raw_manifest = zf.read("manifest.json").decode("utf-8")
                    decoded = json.loads(raw_manifest)
                except (KeyError, UnicodeDecodeError, json.JSONDecodeError) as exc:
                    errors.append(f"Failed to parse manifest.json: {exc}")
                else:
                    if isinstance(decoded, dict):
                        manifest = decoded
                    ok, manifest_errors = validate_ppack_manifest(decoded)
                    if not ok:
                        errors.extend(manifest_errors)

            if icon_entry is not None:
                try:
                    icon_bytes = zf.read(icon_entry)
                    if len(icon_bytes) > 2 * 1024 * 1024:
                        warnings.append(
                            f'Embedded icon "{icon_entry}" exceeds 2 MB ({len(icon_bytes)} bytes)'
                        )
                except (KeyError, OSError) as exc:
                    warnings.append(f'Unable to read embedded icon "{icon_entry}": {exc}')
                    icon_bytes = None
    except (zipfile.BadZipFile, OSError) as exc:
        return InspectResult(
            file_path=str(path),
            valid=False,
            errors=[f"Failed to open .ppack archive: {exc}"],
            warnings=[],
            manifest=None,
            has_icon=False,
            icon_bytes=None,
            top_level_entries=[],
            entry_count=0,
        )

    if manifest is not None:
        pack_icon = manifest.get("pack", {}).get("icon") if isinstance(manifest.get("pack"), dict) else None
        if pack_icon and icon_bytes is None:
            warnings.append(f'Manifest declares icon "{pack_icon}" but no root icon was found')

        contents = manifest.get("contents")
        if isinstance(contents, dict):
            declared_count = contents.get("fileCount")
            if isinstance(declared_count, int) and declared_count != entry_count:
                warnings.append(
                    f"Manifest fileCount ({declared_count}) differs from archive entry count ({entry_count})"
                )

    return InspectResult(
        file_path=str(path),
        valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
        manifest=manifest,
        has_icon=icon_bytes is not None,
        icon_bytes=icon_bytes,
        top_level_entries=sorted(top_level_set),
        entry_count=entry_count,
    )
