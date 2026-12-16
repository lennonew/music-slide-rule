# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build config for Musical Slide Rule.

Build with:  pyinstaller music-slide-rule.spec
Output:      dist/MusicalSlideRule.exe (windowed, no console)

* ``icon`` embeds assets/icon.ico into the Windows executable itself.
* ``datas`` bundles assets/icon.png so the GUI can set the window icon at
  run time via sys._MEIPASS (see asset_path() in main.pyw).
"""
from PyInstaller.utils.hooks import collect_data_files

# customtkinter ships theme JSON files that must travel with the bundle.
datas = [("assets/icon.png", "assets")] + collect_data_files("customtkinter")

a = Analysis(
    ["main.pyw"],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=["customtkinter"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="MusicalSlideRule",
    debug=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,          # .pyw app: no terminal window
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon="assets/icon.ico",  # Windows executable icon
)