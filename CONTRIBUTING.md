# Contributing

Thanks for your interest in Musical Slide Rule. Bug reports, pull
requests and translation corrections are all welcome.

## Setting up a development environment

You need Python 3.10 or newer, plus Tk 8.6 (bundled with the standard
installers on Windows and macOS; on Linux, `apt install python3-tk`).

```sh
git clone https://github.com/lennonew/music-slide-rule.git
cd music-slide-rule
pip install -r requirements.txt -e .[dev]   # runtime + pytest, ruff, mypy
python main.pyw                             # run the app
```

Live MIDI keyboard input is optional: `pip install -e .[midi]` adds
`python-rtmidi`. Everything works without it.

## Running the checks

```sh
python -m pytest        # the full suite, including the GUI test
ruff check .            # lint
mypy .                  # static type check
```

On a headless Linux box, run the GUI test under a virtual display:

```sh
xvfb-run -a python -m pytest
```

Every `tests/test_*.py` file is also standalone, so you can run a single
suite while working on it: `python tests/test_scales.py`.

All three checks run on every push and pull request across all six
target platforms (see [.github/workflows/ci.yml](.github/workflows/ci.yml)).
Keep them green: a failed test or lint cannot be merged.

## Where things live

- [music.py](music.py): the music-theory model. Keys, scales, chords,
  note spelling and row comparison. Every label and position on screen
  is derived from this model at run time, so add music here first.
- [main.pyw](main.pyw): the CustomTkinter interface. The entry point.
- [audio.py](audio.py): Karplus-Strong synthesis and playback.
- [i18n.py](i18n.py): the twenty-one UI string tables and system-locale
  detection.
- [midi.py](midi.py): the Standard MIDI File writer, parser and the
  optional keyboard input.
- [BUILD.md](BUILD.md): build, packaging and platform notes.
- [RELEASE.md](RELEASE.md): how releases are cut.

## Adding a language

Copy the `EN` table in [i18n.py](i18n.py), translate every value (keep
the keys) and register it in `LANGUAGES` and `LANGUAGE_NAMES`. The
tables are diffable against `EN` on purpose, so keep the keys and order
identical.

## Adding a scale or chord

Add a `Row` in [music.py](music.py) with the right semitone pattern and
a short explanation of its character. Nothing else needs touching: the
sidebar, slide rule, quiz pools and MIDI export all read from the model.

## Code style

- Line length 80 (ruff enforces it).
- Plain functions and small classes; no framework beyond CustomTkinter.
- Comments explain *why*, not *what*. The codebase leans on them heavily;
  please keep that up.
- English (New Zealand) spelling in prose and comments.

## Reporting bugs

Open an issue with the bug report template. Include your OS, how you
installed the app, and any console output. Audio and MIDI behaviour
often differ between platforms, so say which one you are on.