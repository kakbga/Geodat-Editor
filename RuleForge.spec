# -*- mode: python ; coding: utf-8 -*-
import os

ROOT = os.path.abspath(SPECPATH)
VENDOR = os.path.join(ROOT, "vendor")

a = Analysis(
    [os.path.join(ROOT, "src", "app.py")],
    pathex=[os.path.join(ROOT, "src"), ROOT, VENDOR],
    binaries=[],
    datas=[
        (os.path.join(ROOT, "src", "web"), "web"),
        (os.path.join(ROOT, "assets", "ruleforge.ico"), "assets"),
    ],
    hiddenimports=[
        "yaml",
        "zstandard",
        "core",
        "core.protobuf",
        "core.geodat",
        "core.mrs",
        "core.textfmt",
        "core.model",
        "core.detect",
        "core.doc",
        "server",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter", "unittest", "pydoc", "doctest", "test",
        "PyQt5", "PyQt6", "PySide2", "PySide6", "qtpy",
        "numpy", "pandas", "matplotlib", "scipy", "PIL",
        "curses", "lib2to3", "setuptools", "pip",
    ],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="rfserver",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(ROOT, "assets", "ruleforge.ico"),
    version=os.path.join(ROOT, "build", "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="rfserver",
)
