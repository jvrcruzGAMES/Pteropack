"""Shared pytest fixtures for Pteropacker tests (all using tmp_path)."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import pytest

# Minimal valid 1x1 PNG bytes
SAMPLE_PNG_BYTES = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


@pytest.fixture
def sample_png_bytes() -> bytes:
    """Return a valid minimal 1x1 PNG byte string."""
    return SAMPLE_PNG_BYTES


@pytest.fixture
def schema_path() -> Path:
    """Return path to the canonical .ppack manifest JSON schema."""
    return Path(__file__).resolve().parents[2] / "spec" / "ppack-manifest.schema.json"


@pytest.fixture
def manifest_schema(schema_path: Path) -> dict[str, Any]:
    """Load the .ppack manifest JSON schema."""
    return json.loads(schema_path.read_text(encoding="utf-8"))


@pytest.fixture
def make_curseforge_instance(tmp_path: Path):
    """Factory fixture to build realistic CurseForge instance folders inside tmp_path."""

    def _create(
        name: str = "Test Modpack",
        folder_name: str | None = None,
        mc_version: str = "1.20.1",
        loader_name: str = "forge-47.3.0",
        loader_type: int = 1,
        loader_version: str | None = "47.3.0",
        guid: str = "11111111-2222-3333-4444-555555555555",
        pack_version: str = "1.2.0",
        author: str = "PackAuthor",
        include_icon: bool = True,
        instances_parent: Path | None = None,
    ) -> Path:
        base = instances_parent or (tmp_path / "curseforge" / "minecraft" / "Instances")
        inst_dir = base / (folder_name or name)
        inst_dir.mkdir(parents=True, exist_ok=True)

        instance_json: dict[str, Any] = {
            "name": name,
            "guid": guid,
            "gameVersion": mc_version,
            "allocatedMemory": 6144,
            "customAuthor": author,
            "installedModpack": {
                "name": name,
                "version": pack_version,
                "author": author,
                "projectID": 987654,
                "websiteUrl": "https://www.curseforge.com/minecraft/modpacks/test-modpack",
                "thumbnailUrl": "https://example.invalid/thumb.png",
                "installedFile": {
                    "id": 543210,
                    "displayName": pack_version,
                },
            },
        }
        if loader_name or loader_type:
            instance_json["baseModLoader"] = {
                "name": loader_name,
                "type": loader_type,
                "minecraftVersion": mc_version,
            }
            if loader_version is not None:
                instance_json["baseModLoader"]["forgeVersion"] = loader_version

        (inst_dir / "minecraftinstance.json").write_text(
            json.dumps(instance_json, indent=2), encoding="utf-8"
        )

        # Modpack-owned files
        (inst_dir / "mods").mkdir(exist_ok=True)
        (inst_dir / "mods" / "jei-1.20.1.jar").write_bytes(b"fake-mod-jar-1")
        (inst_dir / "mods" / "create-1.20.1.jar").write_bytes(b"fake-mod-jar-2")
        (inst_dir / "mods" / "disabled-mod.jar.disabled").write_bytes(b"disabled")
        (inst_dir / "config").mkdir(exist_ok=True)
        (inst_dir / "config" / "jei-client.toml").write_text("enabled = true\n", encoding="utf-8")
        (inst_dir / "kubejs" / "server_scripts").mkdir(parents=True, exist_ok=True)
        (inst_dir / "kubejs" / "server_scripts" / "recipes.js").write_text(
            "// recipe tweaks\n", encoding="utf-8"
        )
        (inst_dir / "kubejs" / "client_scripts").mkdir(parents=True, exist_ok=True)
        (inst_dir / "kubejs" / "client_scripts" / "hide.js").write_text(
            "// client script\n", encoding="utf-8"
        )

        # Excluded server software, userdata, and launcher/client artifacts
        (inst_dir / "libraries" / "net" / "minecraftforge").mkdir(parents=True, exist_ok=True)
        (inst_dir / "libraries" / "net" / "minecraftforge" / "forge.jar").write_bytes(b"server-lib")
        (inst_dir / "versions" / mc_version).mkdir(parents=True, exist_ok=True)
        (inst_dir / "versions" / mc_version / f"{mc_version}.jar").write_bytes(b"mc-jar")
        (inst_dir / "server.jar").write_bytes(b"root-server-jar")
        (inst_dir / "run.sh").write_text("#!/bin/sh\njava -jar server.jar\n", encoding="utf-8")
        (inst_dir / "world" / "region").mkdir(parents=True, exist_ok=True)
        (inst_dir / "world" / "level.dat").write_bytes(b"world-data")
        (inst_dir / "server.properties").write_text("motd=Test\n", encoding="utf-8")
        (inst_dir / "logs").mkdir(exist_ok=True)
        (inst_dir / "logs" / "latest.log").write_text("log line\n", encoding="utf-8")
        (inst_dir / "options.txt").write_text("fov:70\n", encoding="utf-8")

        if include_icon:
            (inst_dir / "icon.png").write_bytes(SAMPLE_PNG_BYTES)

        return inst_dir

    return _create
