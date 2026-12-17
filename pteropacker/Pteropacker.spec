# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files, collect_submodules

datas = (
    collect_data_files("qfluentwidgets")
    + collect_data_files("qframelesswindow")
)

hiddenimports = (
    collect_submodules("qfluentwidgets")
    + collect_submodules("qframelesswindow")
    + [
        "darkdetect",
        "PyQt6.QtSvg",
        "PyQt6.QtXml",
    ]
)

a = Analysis(
    ["src/pteropacker/main.py"],
    pathex=["src"],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="Pteropacker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
