"""Tests for exclusion rules, Java recommendations, and manifest validation."""

from __future__ import annotations

import pytest

from pteropacker.core.exclusions import (
    LAUNCHER_AND_CLIENT_EXCLUSIONS,
    SERVER_SOFTWARE_EXCLUSIONS,
    USERDATA_PROTECTED_DEFAULTS,
    matches_pattern,
    normalize_posix_path,
    should_exclude_entry,
)
from pteropacker.core.java import recommend_java_major_version
from pteropacker.core.validation import (
    assert_valid_ppack_manifest,
    slugify_pack_name,
    validate_ppack_manifest,
)


def test_normalize_posix_path() -> None:
    assert normalize_posix_path(r"\mods\jei.jar") == "mods/jei.jar"
    assert normalize_posix_path("/config//sub/") == "config/sub"
    assert normalize_posix_path("///") == ""


def test_matches_pattern_directory_and_globs() -> None:
    assert matches_pattern("libraries", "libraries/**")
    assert matches_pattern("libraries/com/foo.jar", "libraries/**")
    assert matches_pattern("LIBRARIES/com/foo.jar", "libraries/**")
    assert matches_pattern("world", "world")
    assert matches_pattern("world/level.dat", "world")
    assert matches_pattern("server.jar", "*.jar")
    assert not matches_pattern("mods/jei.jar", "*.jar")
    assert matches_pattern("ponders_watched_1.json", "ponders_watched*.json")


def test_should_exclude_entry_priorities_and_locking() -> None:
    # Server software is locked and cannot be force-included
    server_lib = should_exclude_entry("libraries/foo.jar", force_include=["libraries/**"])
    assert server_lib.excluded is True
    assert server_lib.locked is True
    assert server_lib.category == "server-software"

    root_jar = should_exclude_entry("forge-installer.jar", force_include=["*.jar"])
    assert root_jar.excluded is True
    assert root_jar.locked is True

    # Userdata excluded by default, but can be force-included
    world_default = should_exclude_entry("world/level.dat")
    assert world_default.excluded is True
    assert world_default.locked is False
    assert world_default.category == "userdata"

    world_forced = should_exclude_entry("world/datapacks/custom.zip", force_include=["world/datapacks/**"])
    assert world_forced.excluded is False

    # Launcher/client exclusions including icon.*
    for icon_name in ("icon.png", "icon.jpg", "icon.jpeg", "icon.webp"):
        icon_dec = should_exclude_entry(icon_name)
        assert icon_dec.excluded is True
        assert icon_dec.category == "launcher-client"

    # Custom extra_excludes
    custom_dec = should_exclude_entry(
        "kubejs/client_scripts/hide.js",
        extra_excludes=["kubejs/client_scripts/**"],
    )
    assert custom_dec.excluded is True
    assert custom_dec.category == "custom"
    assert custom_dec.locked is False

    # Normal modpack files are included
    assert should_exclude_entry("mods/jei.jar").excluded is False
    assert should_exclude_entry("config/common.toml").excluded is False


def test_exclusion_constant_completeness() -> None:
    assert "libraries/**" in SERVER_SOFTWARE_EXCLUSIONS
    assert "icon.png" in LAUNCHER_AND_CLIENT_EXCLUSIONS
    assert "icon.webp" in LAUNCHER_AND_CLIENT_EXCLUSIONS
    assert "world" in USERDATA_PROTECTED_DEFAULTS
    assert "server.properties" in USERDATA_PROTECTED_DEFAULTS


@pytest.mark.parametrize(
    ("mc_version", "expected_java"),
    [
        ("1.7.10", 8),
        ("1.12.2", 8),
        ("1.16.5", 8),
        ("1.17.1", 17),
        ("1.18.2", 17),
        ("1.20.1", 17),
        ("1.20.4", 17),
        ("1.20.5", 21),
        ("1.21.1", 21),
        ("v1.21.4", 21),
        ("26.1", 21),
        ("unknown", 21),
    ],
)
def test_recommend_java_major_version(mc_version: str, expected_java: int) -> None:
    assert recommend_java_major_version(mc_version) == expected_java


def test_slugify_and_manifest_validation() -> None:
    assert slugify_pack_name("All The Mods 10!") == "all-the-mods-10"
    assert slugify_pack_name("   ---   ") == "modpack"

    valid_manifest = {
        "formatVersion": 1,
        "pack": {
            "name": "Test Pack",
            "slug": "test-pack",
            "version": "1.0.0",
        },
        "runtime": {
            "minecraftVersion": "1.20.1",
            "modLoader": {"type": "forge", "version": "47.3.0"},
            "java": {"recommendedMajorVersion": 17},
        },
        "contents": {
            "rootPrefix": "modpack/",
            "fileCount": 2,
            "totalBytes": 128,
            "modCount": 1,
            "includedTopLevel": ["config", "mods"],
            "excludedPatterns": ["libraries/**"],
        },
        "userdata": {"protectedDefaults": ["world"]},
        "createdAt": "2026-01-01T00:00:00Z",
        "createdBy": {"tool": "pteropacker", "version": "1.0.0"},
    }

    ok, errors = validate_ppack_manifest(valid_manifest)
    assert ok is True
    assert errors == []
    assert assert_valid_ppack_manifest(valid_manifest) is valid_manifest

    bad_manifest = dict(valid_manifest)
    bad_manifest["formatVersion"] = True  # bool must not pass int check
    bad_manifest["pack"] = {"name": "", "slug": "Bad Slug", "version": ""}
    ok_bad, errors_bad = validate_ppack_manifest(bad_manifest)
    assert ok_bad is False
    assert len(errors_bad) >= 3
    with pytest.raises(ValueError, match="Invalid .ppack manifest"):
        assert_valid_ppack_manifest(bad_manifest)
