# -*- mode: python ; coding: utf-8 -*-

import sys
import sysconfig
from pathlib import Path


binaries = []
datas = [("Crystal.mp3", ".")]

# PyInstaller collects Tcl/Tk by itself; on Windows it is also added by hand.
if sys.platform == "win32":
    python_stdlib = Path(sysconfig.get_paths()["stdlib"])
    python_root = python_stdlib.parent
    python_dlls = python_root / "DLLs"
    tcl_root = python_root / "tcl"
    binaries += [
        (str(python_dlls / "_tkinter.pyd"), "."),
        (str(python_dlls / "tcl86t.dll"), "."),
        (str(python_dlls / "tk86t.dll"), "."),
    ]
    datas += [
        (str(python_stdlib / "tkinter"), "tkinter"),
        (str(tcl_root / "tcl8.6"), "_tcl_data"),
        (str(tcl_root / "tk8.6"), "_tk_data"),
    ]

a = Analysis(
    ["gui.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=["tkinter", "_tkinter"],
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
    [],
    exclude_binaries=True,
    name="ZaraStockChecker",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=True,
    upx_exclude=[],
    name="ZaraStockChecker",
)

app = BUNDLE(
    coll,
    name="ZaraStockChecker.app",
    icon=None,
    bundle_identifier=None,
)
