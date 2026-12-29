# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller build config for Musical Slide Rule.

Build with:  pyinstaller music-slide-rule.spec
Output:      dist/MusicalSlideRule.exe (windowed, no console)

* ``icon`` embeds assets/icons/icon.ico into the Windows executable itself.
* ``datas`` bundles assets/icons/icon.png so the GUI can set the window icon at
  run time via sys._MEIPASS (see asset_path() in main.pyw).
"""
from PyInstaller.utils.hooks import collect_data_files

# customtkinter ships theme JSON files that must travel with the bundle.
datas = [("assets/icons/icon.png", "assets/icons")] + collect_data_files("customtkinter")

a = Analysis(
    ["main.pyw"],
    pathex=[],
    binaries=[],
    datas=datas,
    # customtkinter's CTkImage renders through PIL.ImageTk, which imports
    # PIL._tkinter_finder lazily, which PyInstaller's static analysis
    # misses, so the frozen app dies on Linux with ModuleNotFoundError.
    hiddenimports=["customtkinter", "PIL._tkinter_finder"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
# Use the *system* ALSA library on Linux instead of bundling CI's copy:
# distros with a newer alsa-lib (e.g. Ubuntu 26.04) load pulse-plugin modules
# that require newer symbol versions than the bundled libasound provides.
a.binaries = [b for b in a.binaries if not str(b[0]).endswith("libasound.so.2")]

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
    icon="assets/icons/icon.ico",  # Windows executable icon
)