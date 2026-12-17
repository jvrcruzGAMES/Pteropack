"""Configuration loading, saving, and CurseForge directory resolution."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from .models import AppConfig


def get_default_curseforge_dir() -> Path:
    """Return the default OS CurseForge Minecraft Instances directory."""
    home = Path.home()
    if sys.platform == "darwin":
        docs_cf = home / "Documents" / "curseforge" / "minecraft" / "Instances"
        if docs_cf.exists():
            return docs_cf
    return home / "curseforge" / "minecraft" / "Instances"


def get_default_output_dir() -> Path:
    """Return the default directory for exported .ppack archives."""
    return Path.home() / ".pteropack" / "exports"


def resolve_curseforge_instances_dir(dir_path: str | Path) -> Path:
    """Resolve a CurseForge root, minecraft, or Instances directory into the Instances folder."""
    raw = str(dir_path).strip()
    if not raw:
        return get_default_curseforge_dir()

    path = Path(raw).expanduser()
    lower_name = path.name.lower()

    if lower_name == "instances":
        return path

    direct_instances = path / "Instances"
    if direct_instances.is_dir():
        return direct_instances

    nested_instances = path / "minecraft" / "Instances"
    if nested_instances.is_dir():
        return nested_instances

    if lower_name == "minecraft":
        return direct_instances

    if lower_name == "curseforge":
        return nested_instances

    return path


def get_config_file_path() -> Path:
    """Return the config file path, honoring the PTEROPACK_CONFIG_PATH env override."""
    override = os.environ.get("PTEROPACK_CONFIG_PATH", "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".pteropack" / "config.json"


def _default_config() -> AppConfig:
    return AppConfig(
        curseforge_dir=str(get_default_curseforge_dir()),
        output_dir=str(get_default_output_dir()),
        theme="dark",
        embed_icon=True,
    )


def load_config() -> AppConfig:
    """Load persisted AppConfig from disk, falling back cleanly to defaults."""
    defaults = _default_config()
    config_path = get_config_file_path()
    if not config_path.is_file():
        return defaults

    try:
        raw = json.loads(config_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return defaults

    if not isinstance(raw, dict):
        return defaults

    curseforge_dir = raw.get("curseforge_dir") or raw.get("curseforgeDir")
    output_dir = raw.get("output_dir") or raw.get("outputDir")
    theme = raw.get("theme")
    embed_icon = raw.get("embed_icon") if "embed_icon" in raw else raw.get("embedIcon")

    return AppConfig(
        curseforge_dir=(
            str(curseforge_dir).strip()
            if isinstance(curseforge_dir, str) and curseforge_dir.strip()
            else defaults.curseforge_dir
        ),
        output_dir=(
            str(output_dir).strip()
            if isinstance(output_dir, str) and output_dir.strip()
            else defaults.output_dir
        ),
        theme=theme if theme in ("dark", "light") else defaults.theme,
        embed_icon=embed_icon if isinstance(embed_icon, bool) else defaults.embed_icon,
    )


def save_config(config: AppConfig) -> AppConfig:
    """Persist AppConfig to disk and return the saved config."""
    config_path = get_config_file_path()
    config_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "curseforge_dir": config.curseforge_dir,
        "output_dir": config.output_dir,
        "theme": config.theme if config.theme in ("dark", "light") else "dark",
        "embed_icon": bool(config.embed_icon),
    }
    config_path.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    return config
