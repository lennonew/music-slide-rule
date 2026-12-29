# Changelog

All notable changes to Musical Slide Rule, newest first. The format
follows [Keep a Changelog](https://keepachangelog.com/) and the project
adheres to [Semantic Versioning](https://semver.org/).

## [1.0.0] - 2026-12-30

The first official public release: an interactive music-theory slide
rule, ready to download and play.

### Added

- **An interactive slide rule**: twelve keys on a physical-looking
  slider running from A3 on the left to A♭4 on the right. Change the
  key and the row re-spells itself in place, with split cells for
  enharmonics, accidentals and octave repeats. An **octave picker** in
  the header lets you choose which octave the tonic sounds from.
- **92 scales and chords**, drawn as note chips spaced by semitone:
  major, harmonic and melodic minor, jazz, blues, octatonic and
  Messiaen modes, cultural scales, and triads and sevenths with
  arpeggios. Every label and position comes from the music-theory model
  itself, so nothing is written down twice.
- **Scale explanations**: most scales and chords carry a short note
  under their name explaining what gives them their character, such as
  why Dorian differs from natural minor. The explanations are searchable
  too. They are English only for now.
- **A circle of keys** (◉): a clickable wheel of all twelve keys, with
  pickers for the circles of fifths, fourths and relative minors. Click
  a key's slice and the rule retunes itself, gliding the knob to its
  notch.
- **Plucked audio**: notes, whole rows and chord strums are synthesised
  with a Karplus-Strong plucked-string model, with a speed control.
  Number keys pluck single notes. If the machine has no audio device the
  app simply runs quietly without it.
- **Quiz mode**: hear a mystery row and name it. Eight question pools:
  basic scales, the full catalogue, strummed chords, key signatures,
  interval identification, note identification, note-set construction
  and Adaptive, which starts on the basic scales and promotes you to
  harder pools as your streak grows. Every answer is explained in the
  feedback line. Correct answers chime a short two-note bell, misses get
  a comic descending bonk, and your best streak survives restarting the
  app.
- **Comparison panel** (⇄): pick any two scales, modes or chords and see
  them side by side. Shared notes glow on both tracks, each side's own
  notes carry its colour, and a text summary names the shared, exclusive,
  semitone and enharmonic-spelling differences. All comparisons go
  through the music model's own comparison.
- **Learning statistics** (∑): a local dashboard of your quiz answers:
  questions asked, correct answers and accuracy per category, with a
  reset button. Stored in the user settings file; no accounts, no
  analytics.
- **Twenty-one languages**: the header picker lists every language by
  its own name, including **English (UK)** and **English (US)**; a plain
  `en` or `en-NZ` system locale resolves to English (UK). On the first
  launch a language picker appears before the main UI, pre-set to the
  auto-detected language; picking a language only selects it, and the
  **Use** button confirms. The app follows your system locale, re-renders
  the whole interface live, and remembers your choice between launches.
- **MIDI export**: the **Export MIDI** button writes every catalogue row
  as its own Standard MIDI File into a folder of your choosing, so the
  whole library is exported in one click. Scale rows become practice
  exercises (up and back down), chord rows strums. The writer is a small
  hand-rolled SMF encoder in `midi.py`, so export needs no new dependency.
- **Optional MIDI keyboard input**: with `python-rtmidi` installed
  (`pip install -e .[midi]`), playing a MIDI keyboard lights up the
  matching note chips. The app imports the package defensively, so it
  works normally without any MIDI hardware or the package.
- **Search and sidebar navigation** across the whole row, smooth
  momentum scrolling shared by the sidebar and the comparison dropdowns,
  animated key-slider and colour transitions, and one consistent
  CustomTkinter interface throughout.
- **Small, mutually exclusive view toggles**: the quiz (**?**),
  comparison (**⇄**) and statistics (**∑**) header buttons share one
  small icon size, and only one view can be open at a time: entering one
  folds the other two away.
- Ready-to-run executables for **Windows, macOS and Linux** (x64 and
  ARM64). The release workflow builds every one of them and launches
  each to prove it starts before publishing, so what you download is
  known to work.

### Changed

- Hovering a sidebar row no longer tints it. The click-selection tint
  stays, so a highlight only ever marks what you actually picked.

### Fixed

- Closing the window while a row was still playing no longer raised a
  TclError on shutdown.
- Three scale names were updated to their contemporary forms:
  Mohammedan is now Arabic, Spanish Gypsy is now Spanish (Flamenco),
  and arabian is now arabic. The historical names are kept in the
  explanations.

### Engineering

- The release pipeline runs on every version tag: it tests, lints and
  type-checks the code, builds the executables for all six target
  platforms, starts each one to prove it launches, then publishes them
  with SHA-256 checksums and these release notes. A failed test or build
  cannot produce a release.
- Full pytest, ruff and mypy checks run on every push and pull request,
  on all six platforms.