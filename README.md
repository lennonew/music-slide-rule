# Musical Slide Rule

![Musical Slide Rule icon](assets/icon.png)

A desktop recreation of an interactive music-theory slide rule, built with
[CustomTkinter](https://github.com/TomSchimansky/CustomTkinter). Pick one of
the twelve keys on the physical-looking key slider and explore every major
and harmonic-minor mode, melodic-minor and jazz scale, blues, octatonic and
Messiaen modes, Japanese/Indonesian/Indian/Jewish cultural scales, and thirty
chords and arpeggios — each rendered as an actual slide rule whose note chips
sit at positions proportional to their semitone distance from the root, so
intervals are literally visible. Click any chip (or press ▶) to hear a
Karplus-Strong synthesized pluck of that note or the whole row.

## Features

- **Key slider** — drag, click or scroll through all 12 keys; the key
  signature is shown live in the header.
- **92 scales & chords** grouped into eight sections, with a live search box.
- **Visual slide rule** — chips are placed by semitone distance, split cells
  (E|F, B|C) share divided boxes, and accidentals stack sharp-over-flat.
- **Audio playback** — pluck single notes or play whole rows ascending, with
  per-note chip highlighting and a 0.5×–2× speed control.
- **Keyboard navigation** throughout; everything on screen is derived from
  the music model at run time (nothing is hard-coded per key).

## Requirements

- Windows for audio playback (`winsound`; Linux/macOS builds run silently)
- Python 3.10+
- [`customtkinter`](https://pypi.org/project/customtkinter/) (`pip install -r requirements.txt`)

## Running from source

```sh
python main.pyw        # or double-click it; pythonw.exe keeps the console hidden
```

Run `python main.pyw` from a shell when you want tracebacks and console output.

## Building the Windows executable

```sh
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm music-slide-rule.spec   # -> dist/MusicalSlideRule.exe
```

The spec embeds `assets/icon.ico` as the executable icon and bundles
`assets/icon.png` for the window icon at runtime.

> **Why PyInstaller?** It was chosen over Nuitka after compatibility
testing: Nuitka additionally needs a C compiler (and, on Windows,
Dependency Walker), while PyInstaller works out of the box on all three
operating systems.

## Release pipeline

Pushing a version tag builds and publishes everything automatically:

```sh
git tag v1.0.0 && git push origin v1.0.0
```

The workflow (`.github/workflows/release.yml`) runs three stages, each of
which must fully succeed before the next begins:

| Stage | What it does |
| ----- | ------------ |
| **test** | Runs `tests/test_app.py` on every target OS (Windows x64, Linux x86_64, macOS Apple Silicon + Intel) so a broken build never reaches the release. |
| **build** | Packages each platform with PyInstaller into an archive containing the executable, LICENSE and README, then uploads it as an artifact. |
| **release** | Collects all artifacts, writes `SHA256SUMS.txt`, and creates the GitHub Release with auto-generated notes. Because it waits for *every* build leg, a failed architecture yields no release at all — nothing partial is ever published. |

Run the tests yourself any time:

```sh
python tests/test_app.py           # Windows / macOS
xvfb-run -a python tests/test_app.py   # Linux (headless display)
```

Release assets per tag: `MusicalSlideRule-<tag>-windows-x64.zip`,
`…-linux-x86_64.tar.gz`, `…-macos-apple-silicon.tar.gz`,
`…-macos-intel.tar.gz`, plus `SHA256SUMS.txt`.

## Keyboard shortcuts

| Shortcut | Action |
| -------- | ------ |
| `↑` / `↓` | Browse scales & chords |
| `←` / `→` | Change the key |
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
```

## License

MIT © 2026 Lennon Eastwood-Williams — see [LICENSE](LICENSE).