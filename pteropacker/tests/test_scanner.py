"""Tests for CurseForge directory resolution, config persistence, and profile scanning."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from pteropacker.core.config import (
    get_config_file_path,
    load_config,
    resolve_curseforge_instances_dir,
    save_config,
)
from pteropacker.core.models import AppConfig
from pteropacker.core.scanner import (
    preview_profile_contents,
    scan_curseforge_directory,
    scan_curseforge_profiles,
)


def test_resolve_curseforge_instances_dir(tmp_path: Path) -> None:
    cf_root = tmp_path / "curseforge"
    mc_dir = cf_root / "minecraft"
    instances_dir = mc_dir / "Instances"
    instances_dir.mkdir(parents=True)

    assert resolve_curseforge_instances_dir(cf_root) == instances_dir
    assert resolve_curseforge_instances_dir(mc_dir) == instances_dir
    assert resolve_curseforge_instances_dir(instances_dir) == instances_dir

    custom_dir = tmp_path / "custom-packs"
    custom_dir.mkdir()
    assert resolve_curseforge_instances_dir(custom_dir) == custom_dir


def test_config_load_and_save_honors_env_override(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg_file = tmp_path / "nested" / "config.json"
    monkeypatch.setenv("PTEROPACK_CONFIG_PATH", str(cfg_file))

    assert get_config_file_path() == cfg_file
    default_cfg = load_config()
    assert default_cfg.theme == "dark"
    assert default_cfg.embed_icon is True

    saved = save_config(
        AppConfig(
            curseforge_dir=str(tmp_path / "cf"),
            output_dir=str(tmp_path / "out"),
            theme="light",
            embed_icon=False,
        )
    )
    assert cfg_file.is_file()
    reloaded = load_config()
    assert reloaded == saved


def test_scan_curseforge_profiles_and_sorting(
    tmp_path: Path, make_curseforge_instance, sample_png_bytes: bytes
) -> None:
    instances_dir = tmp_path / "curseforge" / "minecraft" / "Instances"

    make_curseforge_instance(
        name="Zebra Fabric",
        mc_version="1.21.1",
        loader_name="fabric-0.16.5-1.21.1",
        loader_type=4,
        loader_version=None,
        guid="guid-zebra",
        include_icon=False,
        instances_parent=instances_dir,
    )
    alpha_dir = make_curseforge_instance(
        name="Alpha NeoForge",
        mc_version="1.21.1",
        loader_name="neoforge-21.1.77",
        loader_type=6,
        loader_version="21.1.77",
        guid="guid-alpha",
        include_icon=False,
        instances_parent=instances_dir,
    )
    # Use profileImagePath for Alpha NeoForge
    custom_img = tmp_path / "alpha-avatar.png"
    custom_img.write_bytes(sample_png_bytes)
    alpha_json = json.loads((alpha_dir / "minecraftinstance.json").read_text(encoding="utf-8"))
    alpha_json["profileImagePath"] = str(custom_img)
    (alpha_dir / "minecraftinstance.json").write_text(
        json.dumps(alpha_json), encoding="utf-8"
    )

    # Corrupt folder should be skipped gracefully
    corrupt_dir = instances_dir / "Broken Profile"
    corrupt_dir.mkdir(parents=True)
    (corrupt_dir / "minecraftinstance.json").write_text("{not-json", encoding="utf-8")

    resolved_dir, profiles = scan_curseforge_directory(tmp_path / "curseforge")
    assert resolved_dir == instances_dir
    assert [p.name for p in profiles] == ["Alpha NeoForge", "Zebra Fabric"]

    alpha, zebra = profiles
    assert alpha.mod_loader.type == "neoforge"
    assert alpha.mod_loader.version == "21.1.77"
    assert alpha.recommended_java_major_version == 21
    assert alpha.mod_count == 2  # excludes .jar.disabled
    assert alpha.icon.source == "local-profile-image"
    assert alpha.icon.local_path == str(custom_img)
    assert alpha.estimated_pack_bytes > 0

    assert zebra.mod_loader.type == "fabric"
    assert zebra.mod_loader.version == "0.16.5"
    assert zebra.icon.source == "remote-thumbnail"
    assert zebra.icon.remote_url == "https://example.invalid/thumb.png"


def test_scan_missing_directory_behavior(tmp_path: Path) -> None:
    missing = tmp_path / "does-not-exist"
    assert scan_curseforge_profiles(missing) == []
    with pytest.raises(FileNotFoundError):
        scan_curseforge_directory(missing)


def test_preview_profile_contents(tmp_path: Path, make_curseforge_instance) -> None:
    make_curseforge_instance(name="Preview Pack")
    profiles = scan_curseforge_profiles(tmp_path / "curseforge")
    assert len(profiles) == 1
    profile = profiles[0]

    preview = preview_profile_contents(
        profile,
        extra_excludes=["kubejs/client_scripts/**"],
        force_include=["libraries/**", "options.txt"],
    )
    by_name = {item.name: item for item in preview}

    assert by_name["mods"].included is True
    assert by_name["mods"].category == "included"
    assert by_name["mods"].file_count == 3  # 2 jars + 1 .disabled inside mods/

    # kubejs has server_scripts (included) + client_scripts (excluded)
    assert by_name["kubejs"].included is True
    assert by_name["kubejs"].file_count == 1

    # libraries remains excluded and locked even with force_include
    assert by_name["libraries"].included is False
    assert by_name["libraries"].locked is True
    assert by_name["libraries"].category == "server-software"

    # options.txt was force-included
    assert by_name["options.txt"].included is True
    assert by_name["options.txt"].category == "included"

    # world remains excluded
    assert by_name["world"].included is False
    assert by_name["world"].category == "userdata"
