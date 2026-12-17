"""Application entry point, CLI commands, and GUI smoke-test runner for Pteropacker."""

from __future__ import annotations

import argparse
import dataclasses
import json
import multiprocessing
import sys
from pathlib import Path
from typing import Any

APP_VERSION = "1.0.0"


def _to_json_safe(value: Any) -> Any:
    """Convert dataclasses, Paths, and bytes into JSON-serializable values."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        result: dict[str, Any] = {}
        for field in dataclasses.fields(value):
            field_val = getattr(value, field.name)
            if field.name == "icon_bytes":
                result["icon_size_bytes"] = len(field_val) if field_val else 0
                continue
            result[field.name] = _to_json_safe(field_val)
        return result
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, bytes):
        return len(value)
    if isinstance(value, list):
        return [_to_json_safe(item) for item in value]
    if isinstance(value, dict):
        return {str(k): _to_json_safe(v) for k, v in value.items()}
    return value


def _write_or_print_json(payload: Any, output_json: str | None) -> None:
    text = json.dumps(payload, indent=2, ensure_ascii=False)
    if output_json:
        out_path = Path(output_json)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text + "\n", encoding="utf-8")
    else:
        print(text)


def _find_matching_profile(profiles: list[Any], query: str) -> Any:
    """Match a CurseForge profile by id, slug, or name."""
    needle = query.strip().lower()
    if not needle:
        raise ValueError("Profile selector cannot be empty.")

    for prof in profiles:
        if (
            prof.id.lower() == needle
            or prof.slug.lower() == needle
            or prof.name.lower() == needle
        ):
            return prof

    partial = [
        prof
        for prof in profiles
        if needle in prof.name.lower() or needle in prof.slug.lower()
    ]
    if len(partial) == 1:
        return partial[0]
    if len(partial) > 1:
        names = ", ".join(p.name for p in partial[:5])
        raise ValueError(f"Ambiguous profile '{query}'. Matches: {names}")
    raise LookupError(f"Profile '{query}' not found.")


def _run_scan(args: argparse.Namespace) -> int:
    from pteropacker.core.config import load_config
    from pteropacker.core.scanner import scan_curseforge_directory

    target_dir = args.dir or load_config().curseforge_dir
    resolved_dir, profiles = scan_curseforge_directory(target_dir)
    payload = {
        "ok": True,
        "resolved_dir": str(resolved_dir),
        "count": len(profiles),
        "profiles": _to_json_safe(profiles),
    }
    _write_or_print_json(payload, args.output_json)
    return 0


def _run_pack(args: argparse.Namespace) -> int:
    from pteropacker.core.config import load_config
    from pteropacker.core.models import PackOptions
    from pteropacker.core.packer import pack_profile
    from pteropacker.core.scanner import scan_curseforge_profiles

    target_dir = args.dir or load_config().curseforge_dir
    profiles = scan_curseforge_profiles(target_dir)
    profile = _find_matching_profile(profiles, args.pack)

    options = PackOptions(
        output_path=args.output,
        embed_icon=not args.no_icon,
    )
    result = pack_profile(profile, options=options)
    payload = {
        "ok": True,
        "result": _to_json_safe(result),
    }
    _write_or_print_json(payload, args.output_json)
    return 0


def _run_inspect(args: argparse.Namespace) -> int:
    from pteropacker.core.inspector import inspect_ppack

    result = inspect_ppack(args.inspect)
    payload = {
        "ok": bool(result.valid),
        "result": _to_json_safe(result),
    }
    _write_or_print_json(payload, args.output_json)
    return 0 if result.valid else 1


def _init_qt_application() -> Any:
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication

    if hasattr(Qt, "HighDpiScaleFactorRoundingPolicy"):
        QApplication.setHighDpiScaleFactorRoundingPolicy(
            Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
        )

    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    app.setApplicationName("Pteropacker")
    app.setApplicationVersion(APP_VERSION)
    return app


def _run_smoke_test(report_path: str) -> int:
    from pteropacker.core.config import load_config
    from pteropacker.ui.main_window import MainWindow
    from pteropacker.ui.theme import apply_app_theme, create_app_icon

    app = _init_qt_application()
    apply_app_theme(load_config().theme)
    app_icon = create_app_icon()
    app.setWindowIcon(app_icon)

    window = MainWindow(auto_scan=False)
    interfaces = window.interface_names()

    assert len(interfaces) == 4, f"Expected 4 interfaces, got {interfaces}"
    assert not window.windowIcon().isNull(), "MainWindow icon is null"
    assert not app_icon.isNull(), "App icon is null"

    app.processEvents()
    window.close()
    app.processEvents()

    report = {
        "ok": True,
        "version": APP_VERSION,
        "interfaces": interfaces,
    }
    _write_or_print_json(report, report_path or None)
    return 0


def _run_gui() -> int:
    from pteropacker.core.config import load_config
    from pteropacker.ui.main_window import MainWindow
    from pteropacker.ui.theme import apply_app_theme, create_app_icon

    app = _init_qt_application()
    apply_app_theme(load_config().theme)
    app.setWindowIcon(create_app_icon())

    window = MainWindow(auto_scan=True)
    window.show()
    return int(app.exec())


def build_parser() -> argparse.ArgumentParser:
    """Build the CLI argument parser for Pteropacker."""
    parser = argparse.ArgumentParser(
        prog="pteropacker",
        description="CurseForge Minecraft modpack to Pterodactyl .ppack converter.",
    )
    parser.add_argument(
        "--smoke-test",
        nargs="?",
        const="",
        default=None,
        metavar="REPORT_PATH",
        help="Construct MainWindow, verify interfaces/icons, optionally write JSON report, and exit.",
    )
    parser.add_argument(
        "--scan",
        action="store_true",
        help="Scan a CurseForge directory for modpack profiles and exit.",
    )
    parser.add_argument(
        "--pack",
        metavar="PROFILE",
        default=None,
        help="Pack a CurseForge profile (matched by id, slug, or name) into a .ppack archive.",
    )
    parser.add_argument(
        "--inspect",
        metavar="PPACK",
        default=None,
        help="Validate and inspect an existing .ppack archive.",
    )
    parser.add_argument(
        "--dir",
        default=None,
        metavar="PATH",
        help="CurseForge install or Instances directory (used with --scan / --pack).",
    )
    parser.add_argument(
        "-o",
        "--output",
        default=None,
        metavar="OUTPUT",
        help="Output .ppack file path (used with --pack).",
    )
    parser.add_argument(
        "--no-icon",
        action="store_true",
        help="Do not embed an icon into the .ppack archive (used with --pack).",
    )
    parser.add_argument(
        "--output-json",
        default=None,
        metavar="PATH",
        help="Write JSON output to PATH instead of stdout.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    """Run the Pteropacker CLI or desktop GUI."""
    multiprocessing.freeze_support()
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.smoke_test is not None:
        return _run_smoke_test(args.smoke_test)
    if args.scan:
        return _run_scan(args)
    if args.pack is not None:
        return _run_pack(args)
    if args.inspect is not None:
        return _run_inspect(args)
    return _run_gui()


if __name__ == "__main__":
    multiprocessing.freeze_support()
    raise SystemExit(main())
