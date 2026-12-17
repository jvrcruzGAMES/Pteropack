"""Tests for icon loading, .ppack packing, jsonschema validation, and inspection."""

from __future__ import annotations

import json
import threading
import urllib.request
import zipfile
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from pteropacker.core.icons import load_icon_bytes
from pteropacker.core.inspector import inspect_ppack
from pteropacker.core.models import PackOptions, PackProgress, ProfileIconInfo
from pteropacker.core.packer import PackCancelledError, pack_profile
from pteropacker.core.scanner import scan_curseforge_profiles


def test_pack_and_inspect_roundtrip_validates_against_jsonschema(
    tmp_path: Path,
    make_curseforge_instance,
    manifest_schema: dict[str, Any],
) -> None:
    make_curseforge_instance(name="My Cool Pack", mc_version="1.20.1")
    profile = scan_curseforge_profiles(tmp_path / "curseforge")[0]
    out_file = tmp_path / "exports" / "my-cool-pack.ppack"

    progress_events: list[PackProgress] = []
    result = pack_profile(
        profile,
        options=PackOptions(
            output_path=str(out_file),
            description="A portable test pack",
            extra_excludes=["kubejs/client_scripts/**"],
            force_include=["libraries/**"],  # locked: must still be excluded
            embed_icon=True,
        ),
        progress_cb=progress_events.append,
    )

    assert out_file.is_file()
    assert result.output_path == str(out_file)
    assert result.archive_bytes == out_file.stat().st_size
    assert result.embedded_icon is True

    # Validate generated manifest against canonical JSON Schema
    jsonschema.validate(instance=result.manifest, schema=manifest_schema)

    assert progress_events[0].phase == "scanning"
    assert any(ev.phase == "packing" for ev in progress_events)
    assert any(ev.phase == "finalizing" for ev in progress_events)
    assert progress_events[-1].phase == "complete"

    with zipfile.ZipFile(out_file, "r") as zf:
        names = set(zf.namelist())
        assert "manifest.json" in names
        assert "icon.png" in names
        assert "modpack/mods/jei-1.20.1.jar" in names
        assert "modpack/config/jei-client.toml" in names
        assert "modpack/kubejs/server_scripts/recipes.js" in names
        assert "modpack/kubejs/client_scripts/hide.js" not in names
        assert "modpack/libraries/net/minecraftforge/forge.jar" not in names
        assert "modpack/server.jar" not in names
        assert "modpack/world/level.dat" not in names
        assert "modpack/options.txt" not in names

    inspected = inspect_ppack(out_file)
    assert inspected.valid is True
    assert inspected.errors == []
    assert inspected.has_icon is True
    assert inspected.icon_bytes is not None
    assert inspected.manifest == result.manifest
    assert inspected.top_level_entries == ["config", "kubejs", "mods"]
    assert inspected.entry_count == result.manifest["contents"]["fileCount"]


def test_pack_without_icon(tmp_path: Path, make_curseforge_instance) -> None:
    make_curseforge_instance(name="No Icon Pack")
    profile = scan_curseforge_profiles(tmp_path / "curseforge")[0]
    out_file = tmp_path / "no-icon.ppack"

    result = pack_profile(profile, options=PackOptions(output_path=str(out_file), embed_icon=False))
    assert result.embedded_icon is False
    assert "icon" not in result.manifest["pack"]

    inspected = inspect_ppack(out_file)
    assert inspected.valid is True
    assert inspected.has_icon is False
    assert inspected.icon_bytes is None


def test_pack_cancellation_cleans_up_temp_files(tmp_path: Path, make_curseforge_instance) -> None:
    make_curseforge_instance(name="Cancel Pack")
    profile = scan_curseforge_profiles(tmp_path / "curseforge")[0]
    out_file = tmp_path / "exports" / "cancelled.ppack"
    cancel = threading.Event()
    cancel.set()

    with pytest.raises(PackCancelledError):
        pack_profile(profile, options=PackOptions(output_path=str(out_file)), cancel_event=cancel)

    assert not out_file.exists()
    assert list(out_file.parent.glob("*.tmp")) == []


def test_load_icon_bytes_local_and_cached_remote(
    tmp_path: Path, sample_png_bytes: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    local_icon = tmp_path / "pack.png"
    local_icon.write_bytes(sample_png_bytes)

    loaded_local = load_icon_bytes(
        ProfileIconInfo(source="local-file", local_path=str(local_icon))
    )
    assert loaded_local == (sample_png_bytes, ".png")

    calls = 0

    class _FakeResponse:
        headers = {"Content-Type": "image/png"}

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self) -> bytes:
            return sample_png_bytes

    def _fake_urlopen(req, timeout=6.0):
        nonlocal calls
        calls += 1
        return _FakeResponse()

    monkeypatch.setattr(urllib.request, "urlopen", _fake_urlopen)

    cache_dir = tmp_path / "icon-cache"
    remote_info = ProfileIconInfo(
        source="remote-thumbnail", remote_url="https://cdn.example.com/icon.png"
    )
    first = load_icon_bytes(remote_info, cache_dir=cache_dir)
    second = load_icon_bytes(remote_info, cache_dir=cache_dir)

    assert first == (sample_png_bytes, ".png")
    assert second == (sample_png_bytes, ".png")
    assert calls == 1  # second call served from cache_dir


def test_inspect_ppack_detects_invalid_archives(tmp_path: Path) -> None:
    missing = inspect_ppack(tmp_path / "missing.ppack")
    assert missing.valid is False
    assert missing.errors

    bad_zip = tmp_path / "bad.ppack"
    bad_zip.write_text("not a zip", encoding="utf-8")
    assert inspect_ppack(bad_zip).valid is False

    # Archive with path traversal, disallowed root entry, and server software inside modpack/
    suspicious = tmp_path / "suspicious.ppack"
    manifest_payload = {
        "formatVersion": 1,
        "pack": {"name": "Bad", "slug": "bad", "version": "1.0.0"},
        "runtime": {
            "minecraftVersion": "1.20.1",
            "modLoader": {"type": "forge", "version": "47.3.0"},
            "java": {"recommendedMajorVersion": 17},
        },
        "contents": {
            "rootPrefix": "modpack/",
            "fileCount": 1,
            "totalBytes": 10,
            "modCount": 0,
            "includedTopLevel": [],
            "excludedPatterns": [],
        },
        "userdata": {"protectedDefaults": []},
        "createdAt": "2026-01-01T00:00:00Z",
        "createdBy": {"tool": "pteropacker", "version": "1.0.0"},
    }
    with zipfile.ZipFile(suspicious, "w") as zf:
        zf.writestr("manifest.json", json.dumps(manifest_payload))
        zf.writestr("extra.txt", "disallowed outside modpack/")
        zf.writestr("modpack/../escape.txt", "traversal")
        zf.writestr("modpack/libraries/server.jar", "prohibited")

    result = inspect_ppack(suspicious)
    assert result.valid is False
    assert any("outside modpack/" in e for e in result.errors)
    assert any("traversal" in e for e in result.errors)
    assert any("server software" in e for e in result.errors)
