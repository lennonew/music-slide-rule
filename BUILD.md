# Building Music Slide Rule

## Prerequisites

- Python 3.10+ (tested on 3.12 and 3.15)
- [`customtkinter`](https://pypi.org/project/customtkinter/): `pip install -r requirements.txt`
- Audio: `winsound` on Windows (built in, no install needed); `simpleaudio`
  on macOS/Linux, which needs a C compiler and the system PortAudio library
  (`brew install portaudio` / `apt install libportaudio2`)

## Running from source

```sh
python main.pyw        # or double-click it; pythonw.exe keeps the console hidden
```

Run `python main.pyw` from a shell when you want tracebacks and console output.

## Tests

The functional suite drives the real GUI headlessly: window build, all 92
rows rendered in three keys, search, key cycling, playback synthesis and the
speed control:

```sh
python tests/test_app.py           # Windows / macOS
xvfb-run -a python tests/test_app.py   # Linux (headless display)
```

CI runs it on every target OS before packaging (see [RELEASE.md](RELEASE.md)).

## Building the executable

```sh
pip install pyinstaller
pyinstaller --noconfirm music-slide-rule.spec   # -> dist/MusicalSlideRule.exe
```

The spec ([music-slide-rule.spec](music-slide-rule.spec)) is the single build
configuration for every platform:

- embeds `assets/icon.ico` as the Windows executable icon;
- bundles `assets/icon.png` (plus customtkinter's theme data) so the window
  icon resolves at runtime from source *and* frozen (`asset_path()` in
  [main.pyw](main.pyw) switches between `sys._MEIPASS` and the script folder);
- builds a windowed one-file app with no console, matching the `.pyw` entry point.

## Testing the generated executable

After a local build, check that the standalone package works without a
Python installation on PATH:

```sh
dist/MusicalSlideRule.exe        # Windows: window opens with the app icon
```

- The window title and taskbar/Explorer icon should show the app artwork.
- Click chips and press ▶ to confirm audio (all platforms now sound;
  `simpleaudio` needs the system PortAudio library on Linux).
- On GitHub-hosted runners the same checks happen automatically: the test
  stage runs `tests/test_app.py` on all six targets, and the build stage
  validates that each executable exists and is non-empty before packaging.

### Why PyInstaller and not Nuitka?

Compatibility testing: Nuitka additionally requires a C compiler (and, on
Windows, Dependency Walker for standalone/onefile mode), while PyInstaller
works out of the box on Windows, Linux and macOS with no extra toolchain.
The decision is recorded in the workflow header as well.