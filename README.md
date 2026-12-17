# Musical Slide Rule

<img src="assets/icon.png" alt="Musical Slide Rule icon" width="128" height="128">

A desktop recreation of an interactive music-theory slide rule, built with
[CustomTkinter](https://github.com/TomSchimansky/CustomTkinter). Pick one of
the twelve keys on the physical-looking key slider and explore every major
and harmonic-minor mode, melodic-minor and jazz scale, blues, octatonic and
Messiaen modes, Japanese/Indonesian/Indian/Jewish cultural scales, and thirty
chords and arpeggios, each rendered as an actual slide rule whose note chips
sit at positions proportional to their semitone distance from the root, so
intervals are literally visible. Click any chip (or press ▶) to hear a
Karplus-Strong synthesized pluck of that note or the whole row.

## Features

- **Key slider**: drag, click or scroll through all 12 keys; the key
  signature is shown live in the header.
- **92 scales & chords** grouped into eight sections, with a live search box.
- **Visual slide rule**: chips are placed by semitone distance, split cells
  (E|F, B|C) share divided boxes, and accidentals stack sharp-over-flat.
- **Audio playback**: pluck single notes or play whole rows, with per-note
  chip highlighting and a 0.5×–2× speed control. Two toggles beside ▶ add
  **↕ up-and-down** practice (the row plays up then back down) and **⟳
  looping**; chord rows strum their notes together instead of arpeggiating.
- **Keyboard navigation** throughout; everything on screen is derived from
  the music model at run time (nothing is hard-coded per key).

## Requirements

- Audio playback via `winsound` (Windows) or `sounddevice` (macOS/Linux)
- Python 3.10+
- [`customtkinter`](https://pypi.org/project/customtkinter/) (`pip install -r requirements.txt`)

## Running from source

```sh
python main.pyw        # or double-click it; pythonw.exe keeps the console hidden
```

Run `python main.pyw` from a shell when you want tracebacks and console output.

## Building

```sh
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm music-slide-rule.spec   # -> dist/MusicalSlideRule.exe
```

See [BUILD.md](BUILD.md) for prerequisites, the test suite, what the spec
bundles (icons + customtkinter theme data), and why PyInstaller was chosen
over Nuitka.

## Releasing

Push a version tag and everything is built, checksummed and published
automatically:

```sh
git tag v1.0.0 && git push origin v1.0.0
```

See [RELEASE.md](RELEASE.md) for the pipeline stages (test → build →
release), runner/architecture notes and the release asset names.

## Keyboard shortcuts

| Shortcut | Action |
| -------- | ------ |
| `↑` / `↓` | Browse scales & chords |
| `←` / `→` | Change the key |
| `Space` | Play/pause the selected scale or chord |
| `1`–`9`, `0` | Pluck an individual note of the row (1 = first … 0 = tenth) |
| `Ctrl+B` | Hide/show the sidebar (or click ☰) |
| `Ctrl+F` | Jump to the search box |
| `Enter` in search | Open the first match |

## Project layout

```
main.pyw                  # CustomTkinter GUI (entry point)
music.py                  # music-theory model: keys, scales, chords, cells
assets/icon.ico           # Windows executable icon
assets/icon.png           # window/taskbar icon (transparent)
tests/test_app.py           # functional GUI tests (run in CI before packaging)
music-slide-rule.spec       # PyInstaller build configuration
.github/workflows/release.yml   # tag-triggered cross-platform release pipeline
BUILD.md                   # build & test documentation
RELEASE.md                 # release pipeline documentation
```

## License

MIT © 2026 Lennon Eastwood-Williams. See [LICENSE](LICENSE) for details.