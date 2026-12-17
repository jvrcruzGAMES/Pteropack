"""Manifest validation and slug helpers matching @pteropack/shared."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any

VALID_MOD_LOADERS: tuple[str, ...] = (
    "vanilla",
    "forge",
    "neoforge",
    "fabric",
    "quilt",
)

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


def slugify_pack_name(name: str) -> str:
    """Convert a pack display name into a lowercase kebab-case slug."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower().strip()).strip("-")
    return slug or "modpack"


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _is_valid_iso_datetime(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    try:
        datetime.fromisoformat(value)
    except ValueError:
        return False
    return True


def validate_ppack_manifest(data: Any) -> tuple[bool, list[str]]:
    """Validate a decoded manifest payload against the .ppack v1 contract."""
    errors: list[str] = []

    if not isinstance(data, dict):
        return False, ["Manifest must be a JSON object"]

    if not _is_int(data.get("formatVersion")) or data.get("formatVersion") != 1:
        errors.append("formatVersion must equal 1")

    # Validate pack
    pack = data.get("pack")
    if not isinstance(pack, dict):
        errors.append("pack must be an object")
    else:
        name = pack.get("name")
        if not isinstance(name, str) or not name.strip():
            errors.append("pack.name must be a non-empty string")
        slug = pack.get("slug")
        if not isinstance(slug, str) or not _SLUG_RE.match(slug):
            errors.append("pack.slug must be a lowercase kebab-case string")
        version = pack.get("version")
        if not isinstance(version, str) or not version.strip():
            errors.append("pack.version must be a non-empty string")

        for opt_str_key in ("author", "description", "websiteUrl", "icon", "iconUrl"):
            if opt_str_key in pack and not isinstance(pack[opt_str_key], str):
                errors.append(f"pack.{opt_str_key} must be a string")

        if "source" in pack:
            source = pack["source"]
            if not isinstance(source, dict):
                errors.append("pack.source must be an object")
            else:
                if source.get("launcher") not in ("curseforge", "custom"):
                    errors.append('pack.source.launcher must be "curseforge" or "custom"')
                if "instanceGuid" in source and not isinstance(source["instanceGuid"], str):
                    errors.append("pack.source.instanceGuid must be a string")
                for int_key in ("projectId", "fileId"):
                    if int_key in source and (not _is_int(source[int_key]) or source[int_key] < 0):
                        errors.append(f"pack.source.{int_key} must be a non-negative integer")

    # Validate runtime
    runtime = data.get("runtime")
    if not isinstance(runtime, dict):
        errors.append("runtime must be an object")
    else:
        mc_version = runtime.get("minecraftVersion")
        if not isinstance(mc_version, str) or not mc_version.strip():
            errors.append("runtime.minecraftVersion must be a non-empty string")

        mod_loader = runtime.get("modLoader")
        if not isinstance(mod_loader, dict):
            errors.append("runtime.modLoader must be an object")
        else:
            loader_type = mod_loader.get("type")
            if not isinstance(loader_type, str) or loader_type not in VALID_MOD_LOADERS:
                errors.append(
                    f"runtime.modLoader.type must be one of: {', '.join(VALID_MOD_LOADERS)}"
                )
            if "version" not in mod_loader or (
                mod_loader["version"] is not None and not isinstance(mod_loader["version"], str)
            ):
                errors.append("runtime.modLoader.version must be a string or null")
            if (
                "rawId" in mod_loader
                and mod_loader["rawId"] is not None
                and not isinstance(mod_loader["rawId"], str)
            ):
                errors.append("runtime.modLoader.rawId must be a string or null")

        java = runtime.get("java")
        if not isinstance(java, dict):
            errors.append("runtime.java must be an object")
        else:
            major = java.get("recommendedMajorVersion")
            if not _is_int(major) or major < 8:
                errors.append("runtime.java.recommendedMajorVersion must be an integer >= 8")

        if "memory" in runtime:
            memory = runtime["memory"]
            if not isinstance(memory, dict):
                errors.append("runtime.memory must be an object")
            elif "recommendedMb" in memory:
                rec_mb = memory["recommendedMb"]
                if not _is_int(rec_mb) or rec_mb < 512:
                    errors.append("runtime.memory.recommendedMb must be an integer >= 512")

    # Validate contents
    contents = data.get("contents")
    if not isinstance(contents, dict):
        errors.append("contents must be an object")
    else:
        if contents.get("rootPrefix") != "modpack/":
            errors.append('contents.rootPrefix must equal "modpack/"')
        for num_field in ("fileCount", "totalBytes", "modCount"):
            val = contents.get(num_field)
            if not _is_int(val) or val < 0:
                errors.append(f"contents.{num_field} must be a non-negative integer")
        included_top = contents.get("includedTopLevel")
        if not isinstance(included_top, list) or not all(isinstance(v, str) for v in included_top):
            errors.append("contents.includedTopLevel must be an array of strings")
        excluded_patterns = contents.get("excludedPatterns")
        if not isinstance(excluded_patterns, list) or not all(
            isinstance(v, str) for v in excluded_patterns
        ):
            errors.append("contents.excludedPatterns must be an array of strings")
        if "contentSha256" in contents:
            sha = contents["contentSha256"]
            if not isinstance(sha, str) or not _SHA256_RE.match(sha):
                errors.append(
                    "contents.contentSha256 must be a 64-character lowercase hex SHA-256"
                )

    # Validate userdata
    userdata = data.get("userdata")
    if not isinstance(userdata, dict):
        errors.append("userdata must be an object")
    else:
        protected = userdata.get("protectedDefaults")
        if not isinstance(protected, list) or not all(isinstance(v, str) for v in protected):
            errors.append("userdata.protectedDefaults must be an array of strings")

    # Validate timestamps & creator
    if not _is_valid_iso_datetime(data.get("createdAt")):
        errors.append("createdAt must be a valid ISO-8601 date-time string")

    created_by = data.get("createdBy")
    if not isinstance(created_by, dict):
        errors.append("createdBy must be an object")
    else:
        tool = created_by.get("tool")
        if not isinstance(tool, str) or len(tool) == 0:
            errors.append("createdBy.tool must be a non-empty string")
        version = created_by.get("version")
        if not isinstance(version, str) or len(version) == 0:
            errors.append("createdBy.version must be a non-empty string")

    return len(errors) == 0, errors


def assert_valid_ppack_manifest(data: dict[str, Any]) -> dict[str, Any]:
    """Assert that a manifest dict is valid, raising ValueError if invalid."""
    valid, errors = validate_ppack_manifest(data)
    if not valid:
        raise ValueError(f"Invalid .ppack manifest: {'; '.join(errors)}")
    return data
