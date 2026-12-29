# Building Music Slide Rule

## Prerequisites

- Python 3.10+ (tested on 3.12 and 3.15)
- [`customtkinter`](https://pypi.org/project/customtkinter/) and
  [`pillow`](https://pypi.org/project/pillow/): `pip install -r requirements.txt`
- Audio: `winsound` on Windows (built in, no install needed); `sounddevice`
  on macOS/Linux, which uses the system PortAudio library
  (`brew install portaudio` / `apt install libportaudio2`)
- Optional: live MIDI keyboard input needs
  [`python-rtmidi`](https://pypi.org/project/python-rtmidi/):
  `pip install -e .[midi]`. [midi.py](midi.py) imports it defensively
  (`midi.input_available()`), so everything else works without it.

## Running from source

```sh
python main.pyw        # or double-click it; pythonw.exe keeps the console hidden
```

Run `python main.pyw` from a shell when you want tracebacks and console output.

## Tests

The canonical test command, from the repository root, is:

```sh
python -m pytest
```

pytest discovers every `check_*` function in `tests/` (configured in
[pyproject.toml](pyproject.toml)). Every run also reports coverage of the
pure modules (`music.py`, `audio.py`, `i18n.py`, `midi.py`). Dev tooling
lives in the `[dev]` extra:

```sh
pip install -r requirements.txt -e .[dev]    # pytest + pytest-cov + ruff + mypy
```

Every `tests/test_*.py` file is *also* a standalone suite (plain asserts,
no runner needed) and runs exactly the same checks:

```sh
python tests/test_music_model.py    # keys, catalogue shape, immutability
tests/test_note_spelling.py         # note names, enharmonics, spelling
tests/test_scales.py                # canonical patterns + position rule
tests/test_chords.py                # chord labels vs offsets
tests/test_transposition.py         # degree + harmonic-minor roots
tests/test_slide_rule_cells.py      # split cells, octave repeats, frames
tests/test_audio.py                 # synthesis voices + playback offsets
tests/test_i18n.py                  # language tables, locale, picker
tests/test_intervals_comparison.py  # interval names + row comparison
tests/test_midi.py                  # MIDI File writer/parser + events
tests/test_app.py                   # functional GUI test (needs a display)
```

All but `test_app.py` are pure calculations, needing no display or sound
device. `test_app.py` drives the real GUI headlessly (window build, all 92 rows in
three keys, search, key cycling, playback, speed); on Linux wrap it in
`xvfb-run -a`.

### Lint and type checking

```sh
ruff check .     # lint (rules configured in pyproject.toml)
mypy .           # static types for music.py, audio.py, i18n.py, main.pyw, tests
```

Run all three before committing: ruff, mypy and the full pytest suite.

## Building the executable

```sh
pip install pyinstaller
pyinstaller --noconfirm music-slide-rule.spec   # -> dist/MusicalSlideRule.exe
```

The spec ([music-slide-rule.spec](music-slide-rule.spec)) is the single build
configuration for every platform:

- embeds `assets/icons/icon.ico` as the Windows executable icon;
- bundles `assets/icons/icon.png` (plus customtkinter's theme data) so the window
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
  `sounddevice` needs the system PortAudio library on Linux).

## Cutting a release

Bump `project.version` in [pyproject.toml](pyproject.toml) to the new
version, give it a dated section in [CHANGELOG.md](CHANGELOG.md), commit
both, then tag and push: `git tag vX.Y.Z` followed by
`git push origin vX.Y.Z --tags`.

### Developer notes on the pure modules

- [music.py](music.py), the music-theory model: keys, the scale/chord
  catalogue, note spelling and enharmonics, interval names, chord
  inversions and `compare_rows`, the model-level comparison the ⇄ panel
  renders. Everything on screen is derived from it at run time.
- [audio.py](audio.py), Karplus-Strong pluck synthesis, bell/bonk sound
  effects and the `Player` (the GUI's only path to the sound card), with
  a voice cache so repeated playback never re-synthesises.
- [midi.py](midi.py), a hand-rolled Standard MIDI File writer (no
  dependency), a parser used by the tests to read files back, the event
  builders behind the **Export MIDI** button (`scale_events`,
  `chord_events`, `exercise_events`) and optional python-rtmidi keyboard
  input (`input_available()`).
- [i18n.py](i18n.py), twenty-one UI string tables (including English
  (UK) and English (US)), system-locale detection, and the settings file
  that persists the language, the best streak and the learning statistics.

The GUI (`main.pyw`) consumes these modules only: the comparison, quiz,
statistics and MIDI views are renderers over the model, covered by the
model's own tests plus the GUI smoke scenario in
`tests/test_app.py`.

### Why PyInstaller and not Nuitka?

Compatibility testing: Nuitka needs a C compiler as well (plus
Dependency Walker on Windows for standalone/onefile mode), while
PyInstaller works out of the box on Windows, Linux and macOS with no
extra toolchain.