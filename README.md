# Musical Slide Rule

<img src="assets/icons/icon.png" alt="Musical Slide Rule icon" width="128" height="128">

A desktop music-theory slide rule built with
[CustomTkinter](https://github.com/TomSchimansky/CustomTkinter). Pick one
of the twelve keys on the physical-looking key slider and browse 92
scales and chords: every major and harmonic-minor mode, melodic-minor and
jazz scale, blues, octatonic and Messiaen modes, Japanese, Indonesian,
Indian and Jewish cultural scales, plus thirty chords and arpeggios. Each
row is drawn as an actual slide rule, with note chips placed at positions
proportional to their semitone distance from the root, so intervals are
literally visible. Click any chip (or press ▶) to hear a Karplus-Strong
synthesised pluck of that note or the whole row.

## Download

No Python installation needed: grab the executable for your platform from
the [releases page](https://github.com/lennonew/music-slide-rule/releases)
and run it.

| Platform | File | First launch |
| -------- | ---- | ------------ |
| Windows (x64 or ARM64) | `MusicalSlideRule-<version>-windows-*.exe` | double-click it; if SmartScreen asks, choose **More info → Run anyway** (the executables are not code-signed yet) |
| macOS (Apple Silicon or Intel) | `MusicalSlideRule-<version>-macos-*` | right-click → **Open** the first time (Gatekeeper asks for unsigned apps) |
| Linux (x86_64 or ARM64) | `MusicalSlideRule-<version>-linux-*` | `chmod +x` it, then run it from a terminal |

Every release also ships a `SHA256SUMS.txt`; verify a download with
`sha256sum -c SHA256SUMS.txt` (`shasum -a 256` on macOS).

## Screenshots

**Main view**: the slide rule for the selected scale, the key slider
above it and the browsable library on the left.

<img src="assets/screenshots/main-view.png" width="760" alt="Main view: slide rule, key slider and scale library">

**Quiz mode**: a ▶ Listen button and four answer options, with the live
score and best streak in the card header.

<img src="assets/screenshots/quiz-mode.png" width="760" alt="Quiz mode with four answer options">

**Circle of keys**: the ◉ header button opens a clickable wheel of the
twelve keys, with a picker above it for the circles of 5ths, 4ths and
minors.

<img src="assets/screenshots/circle-of-keys.png" width="760" alt="Circle of keys wheel with a picker for the three circles">

**Twenty-one languages**: the header dropdown re-renders the whole UI
live and the choice is remembered between launches, and a first-launch
dialog lets you pick before the main UI appears. Here the same window
in Japanese.

<img src="assets/screenshots/japanese-ui.png" width="760" alt="The same UI rendered in Japanese">

## Features

- **Key slider**: drag, click or scroll through all 12 keys. The knob
  glides between notches on eased frames instead of snapping, the key
  signature updates live in the header, and changing key only recomputes
  what depends on it, so dragging across notches stays instant.
- **Keyboard-row pitch**: the slider reads like a keyboard row, A3 at
  the left up to A♭4 at the right, so B♭ and B sit just below C and no
  key jumps an octave out of place. Sliding left lowers the pitch,
  sliding right raises it.
- **Octave picker**: a header dropdown chooses the octave the key's
  tonic sounds from (2 to 6). The entries name the note you will
  actually hear (`C4`, `B♭3` …) and follow the key like the slider
  labels do.
- **92 scales and chords** grouped into eight sections, with a live
  search box and momentum wheel scrolling that coasts to rest smoothly.
- **Scale explanations**: most scales and chords carry a short note
  under their name explaining what gives them their character, for
  example why Dorian differs from natural minor. The explanations are
  searchable too (search “flamenco” and you find the flamenco scale).
  They are English only for now.
- **Visual slide rule**: chips are placed by semitone distance, split
  cells (E|F, B|C) share divided boxes, and accidentals stack sharp over
  flat.
- **Quiz mode** (the **?** header button): hear a mystery row and answer
  from four options. The question-pool dropdown offers eight pools:
  basic scales (Simple), the full catalogue (Advanced), strummed chords
  (with a slider to slow or quicken the strum), key signatures, interval
  identification, note identification, note-set construction, and
  Adaptive, which starts on the basic scales and promotes you to harder
  pools as your streak grows (every scale and chords after three in a
  row, everything after six). Answers can be clicked while the row is
  still playing; right answers chime a short two-note bell and misses
  get a comic descending bonk. The streak resets on a miss and your best
  run is kept as a high score that survives between launches.
- **Comparison** (the **⇄** header button): pick any two scales, modes or
  chords and see them side by side. Shared notes glow in the accent
  colour on both tracks, each side's own notes carry its colour, and a
  text summary names the shared notes, the exclusive ones, the semitone
  differences and any enharmonic spelling differences, all computed by
  the music model.
- **Learning statistics** (the **∑** header button): a local dashboard
  of your quiz answers: questions asked, correct answers and accuracy
  per question category, so weak areas are visible at a glance.
  Everything is stored in your user settings file (no accounts, no
  analytics) and can be reset from the dashboard.
- **MIDI export**: the **Export MIDI** button writes every catalogue
  row as its own Standard MIDI File into a folder of your choosing, so
  the whole library is exported in one click: scale rows become
  practice exercises (up and back down), chord rows strums, ready for
  any notation or DAW software. With the optional `python-rtmidi`
  package installed, a connected MIDI keyboard also lights up the
  matching note chips as you play (everything works without it).
- **Circle of keys**: the ◉ header button opens a clickable wheel for
  retuning the rule. Three circles are available: 5ths (C at twelve
  o'clock, clockwise), 4ths (mirrored, with F at the top) and minors
  (each node labelled with the key's relative minor). Clicking anywhere
  in a key's slice retunes the rule and the knob glides to its notch.
  The sidebar and key slider stay visible, so the wheel is an
  alternative key picker rather than a full-screen mode, and it folds
  the quiz away (and vice versa).
- **Audio playback**: pluck single notes or whole rows, with per-note
  chip highlighting while they sound. Every row carries exactly one
  speed slider: a 0.5x to 2x playback control on scale rows and a
  strum-speed control in ms on chord rows. Two toggles beside ▶ add
  up-and-down practice and looping. Chord rows strum their notes
  together instead of arpeggiating.
- **Keyboard navigation** throughout; every label and position on
  screen is derived from the music model at run time, nothing is
  hard-coded per key.
- **Smooth transitions**: colour changes and answer reveals animate
  instead of snapping, and rapid clicks re-target mid-flight rather
  than flickering.
- **System language and first-launch picker**: the app starts in the
  user's system language (the Windows locale API on Windows,
  `LANG`/`LC_ALL` elsewhere) with English (UK) as the fallback. On the first
  launch a language picker appears, listing every language by its own
  name and pre-set to the auto-detected one; picking a language only
  selects it, and the **Use** button confirms. Closing the dialog
  without confirming simply remembers the system language, so it never
  nags again. The app ships with **twenty-one language tables** in
  [i18n.py](i18n.py),
  including **English (UK)** and **English (US)**; a plain ``en`` or
  ``en-NZ`` system locale resolves to English (UK). The header dropdown
  switches live, and the choice is remembered between launches.

## Platforms & requirements

| | Supported |
| --- | --- |
| Windows | 10 / 11, x64 and ARM64 |
| macOS | 12+, Apple Silicon and Intel |
| Linux | any distro with Tk 8.6 and PortAudio |
| Audio | any output device; Windows uses the built-in `winsound`, macOS/Linux use `sounddevice` against the system PortAudio library (`brew install portaudio` / `apt install libportaudio2`) |
| Screen | 920×560 minimum (the window opens at 1280×800) |

Running **from source** additionally needs Python 3.10+, plus
[`customtkinter`](https://pypi.org/project/customtkinter/) and
[`pillow`](https://pypi.org/project/pillow/) (the dial icon is drawn at
runtime): `pip install -r requirements.txt`. Live MIDI keyboard input is
optional: `pip install -e .[midi]` adds `python-rtmidi`.

## First-time setup

1. Launch the app. A first-launch dialog asks which language to use,
   pre-set to your system language (twenty-one are supported, including
   English (UK) and English (US)). Pick one and press **Use** (or close
   the dialog to keep the system language). The app then opens in that
   language with C major selected.
2. Pick a key: drag, click or scroll the key slider in the header, use
   the ← → arrow keys, or click the ◉ button for the circle-of-keys wheel.
3. Click any scale or chord in the sidebar (or search with `Ctrl+F`),
   then press ▶ (or `Space`) to hear it, or click individual note chips
   to pluck single notes.
4. Try the **Quiz** button to test your ear. Your language choice and
   quiz best streak are remembered between launches.

## Running from source

```sh
python main.pyw        # or double-click it; pythonw.exe keeps the console hidden
```

Run `python main.pyw` from a shell when you want tracebacks and console
output.

## Tests

```sh
pip install -r requirements.txt -e .[dev]   # pytest + pytest-cov + ruff + mypy
python -m pytest    # canonical command; each suite also runs standalone
```

Every run also reports coverage of the pure modules (`music.py`,
`audio.py`, `i18n.py`, `midi.py`), which are calculations the suite
exercises end to end. CI also lints with `ruff check .` and type-checks with
`mypy .`; see [BUILD.md](BUILD.md) for the development setup.

## Building

```sh
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm music-slide-rule.spec   # -> dist/MusicalSlideRule.exe
```

See [BUILD.md](BUILD.md) for prerequisites, the test suite, what the spec
bundles (icons + customtkinter theme data), and why PyInstaller was chosen
over Nuitka.

## Keyboard shortcuts

| Shortcut | Action |
| -------- | ------ |
| `↑` / `↓` | Browse scales & chords |
| `←` / `→` | Change the key |
| `Space` | Play/pause the selected scale or chord |
| `1`–`9`, `0` | Pluck an individual note of the row (1 = first … 0 = tenth) |
| `1`–`4` in quiz mode | Answer the quiz option |
| `Space` in quiz mode | Replay the mystery scale |
| `Ctrl+B` | Hide/show the sidebar (or click ☰) |
| `Ctrl+F` | Jump to the search box |
| `Enter` in search | Open the first match |

## Troubleshooting

- **No sound**: check the OS default output device first. On Linux, the
  app needs the system PortAudio library (`apt install libportaudio2`);
  with no device available it stays silent rather than crashing.
- **Windows SmartScreen / macOS Gatekeeper prompt**: the executables are
  not code-signed yet. Windows: **More info → Run anyway**. macOS:
  right-click → **Open**.
- **The app opens in a language you did not expect**: it starts in your
  system language, or in whatever you picked last time (remembered in
  your user settings). On the very first launch a language picker
  appears before the main UI; change it any time with the header
  dropdown.
- **MIDI keyboard does nothing**: live input needs the optional
  `python-rtmidi` package (`pip install -e .[midi]`); without it the app
  simply runs without keyboard input, and MIDI *export* works either way.
- **Search finds nothing**: row titles are English (plus the raw
  catalogue title and the explanation), so search in English, e.g.
  “dorian”, “slendro” or “flamenco”.
- **The window opens off-screen or small**: it always centres itself on
  your screen at launch; drag it anywhere and it stays there until the
  next launch.

## Known limitations

- Scale and chord explanations are English only for now; translating
  them into the other nineteen languages is planned but not done.
- One-file builds unpack to a temporary folder on every launch, so the
  first launch is slightly slower than later ones.
- Executables are unsigned (no code-signing certificate yet), hence the
  SmartScreen/Gatekeeper prompts above.
- Audio is synthesised (Karplus-Strong plucks, bell chimes, a comic
  bonk), not sampled instruments; there is no MIDI import and no
  notation export.
- The chord quiz asks about basic triads and sevenths only.

## Contributing

Bug reports, pull requests and translation corrections are all welcome.

1. `pip install -r requirements.txt -e .[dev]` (pytest, pytest-cov, ruff,
   mypy).
2. `python -m pytest` runs the full suite, including the GUI test
   (`xvfb-run -a python -m pytest` on a headless Linux box).
3. `ruff check .` and `mypy .` must stay clean; CI enforces all three on
   every push and pull request.
4. To add a language: copy the `EN` table in [i18n.py](i18n.py),
   translate every value (keep the keys) and register it in `LANGUAGES`
   and `LANGUAGE_NAMES`. To add a scale or chord: add a `Row` in
   [music.py](music.py), where every label and position on screen is derived
   from the model at run time.

See [CONTRIBUTING.md](CONTRIBUTING.md) for the full developer guide,
[BUILD.md](BUILD.md) for the development setup and
[RELEASE.md](RELEASE.md) for how releases are cut.

## Version

Current release: **v1.0.0** (2026-12-30), the first official public
release. Release notes live in [CHANGELOG.md](CHANGELOG.md); the project
follows [semantic versioning](https://semver.org/).

## Project layout

```
main.pyw                        # CustomTkinter GUI (entry point)
music.py                        # music-theory model: keys, scales, chords, cells
audio.py                        # synthesis voices + playback engine (Player)
i18n.py                         # UI string tables + system-locale detection
midi.py                         # Standard MIDI File writer, parser, keyboard input
pyproject.toml                  # packaging metadata; pytest/ruff/mypy config
assets/icons/icon.ico           # Windows executable icon
assets/icons/icon.png           # window/taskbar icon (transparent)
assets/screenshots/             # README showcase screenshots
tests/support.py                # shared helpers for the test modules
tests/test_music_model.py       # keys, catalogue shape, immutability guards
tests/test_note_spelling.py     # note names, enharmonics, diatonic spelling
tests/test_scales.py            # canonical scale patterns + position rule
tests/test_chords.py            # chord labels vs semitone offsets
tests/test_transposition.py     # degree roots + harmonic-minor roots
tests/test_slide_rule_cells.py  # split cells, octave repeats, frame integrity
tests/test_audio.py             # synthesis voices + playback offsets
tests/test_i18n.py              # language tables, locale resolution, picker
tests/test_intervals_comparison.py  # interval names + row comparison model
tests/test_midi.py              # MIDI File writer/parser round-trips + events
tests/test_app.py               # functional GUI tests (run in CI on every push)
music-slide-rule.spec           # PyInstaller build configuration
.github/workflows/ci.yml        # push/PR test matrix (every target OS)
.github/workflows/release.yml   # tag-triggered build + publish pipeline
.github/dependabot.yml          # weekly dependency update checks
BUILD.md                        # build & test documentation
CONTRIBUTING.md                 # developer guide
SECURITY.md                     # vulnerability reporting
CODE_OF_CONDUCT.md              # community standards
RELEASE.md                      # release & publishing instructions
CHANGELOG.md                    # version history, newest first
```

## Licence

GNU GPL v3.0 © 2026 Lennon Eastwood-Williams. See [LICENSE](LICENSE) for
details, or read the [full licence text](https://www.gnu.org/licenses/gpl-3.0.en.html).