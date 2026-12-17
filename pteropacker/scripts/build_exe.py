"""Build script for producing the single-file Pteropacker.exe bundle."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def _format_size(num_bytes: int) -> str:
    value = float(num_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0 or unit == "GB":
            return f"{value:.2f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{num_bytes} B"


def main() -> int:
    project_root = Path(__file__).resolve().parent.parent
    spec_path = project_root / "Pteropacker.spec"
    if not spec_path.is_file():
        print(f"ERROR: Spec file not found at {spec_path}", file=sys.stderr)
        return 1

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        str(spec_path),
        "--clean",
        "--noconfirm",
    ]
    print(f"Running: {' '.join(cmd)}")
    subprocess.run(cmd, cwd=project_root, check=True)

    exe_path = project_root / "dist" / "Pteropacker.exe"
    if not exe_path.is_file():
        print(f"ERROR: Expected executable not found at {exe_path}", file=sys.stderr)
        return 1

    size_bytes = exe_path.stat().st_size
    print(f"Built single-file executable: {exe_path} ({_format_size(size_bytes)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
