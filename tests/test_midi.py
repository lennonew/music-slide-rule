"""MIDI export checks: pitch mapping, the SMF writer, the event builders
and the round-trip through :func:`midi.parse_midi`.  No MIDI hardware and
no ``python-rtmidi`` needed: everything here is pure bytes.

Run directly::

    python tests/test_midi.py
"""
from __future__ import annotations

import os
import tempfile

import support  # first: puts the repo root on sys.path
import midi
import music


def check_midi_pitch() -> None:
    # Middle C at octave 4 is MIDI 60; accidentals apply to the pitch class.
    assert midi.midi_pitch(music.Note("C", 0), 4) == 60
    assert midi.midi_pitch(music.Note("C", 1), 4) == 61     # C#4
    assert midi.midi_pitch(music.Note("D", -1), 4) == 61    # Db4, enharmonic
    assert midi.midi_pitch(music.Note("A", 0), 4) == 69     # A4 = 440 Hz
    assert midi.midi_pitch(music.Note("C", 0), 0) == 12     # lowest octave
    assert midi.midi_pitch(music.Note("F", 2), 4) == 67     # F♯♯4 = G♯4's pitch
    support.ok("midi_pitch: octaves, accidentals, enharmonic equivalence")


def check_vlq() -> None:
    # Variable-length quantities: 7 bits per byte, high bit marks continuation.
    assert midi._vlq(0) == b"\x00"
    assert midi._vlq(127) == b"\x7f"
    assert midi._vlq(128) == b"\x81\x00"
    assert midi._vlq(0x3FFF) == b"\xff\x7f"
    assert midi._vlq(0x4000) == b"\x81\x80\x00"
    try:
        midi._vlq(-1)
    except ValueError:
        pass
    else:
        raise AssertionError("a negative delta must be rejected")
    support.ok("variable-length quantities encode delta times")


def check_write_and_round_trip() -> None:
    root = music.Note("C", 0)
    events = midi.scale_events(root, music.MAJOR)
    with tempfile.TemporaryDirectory() as tmp:
        path = os.path.join(tmp, "scale.mid")
        midi.write_midi(path, events, track_name="C major")
        with open(path, "rb") as f:
            data = f.read()
    # Header: format 0, one track, division 480.
    assert data[:4] == b"MThd"
    assert int.from_bytes(data[8:10], "big") == 0
    assert int.from_bytes(data[10:12], "big") == 1
    assert int.from_bytes(data[12:14], "big") == midi.DIVISION == 480
    fmt, division, back = midi.parse_midi(data)
    assert (fmt, division) == (0, 480)
    # The tempo and track-name meta events survive the round trip.
    kinds = [kind for _d, kind, _x in back]
    assert "tempo" in kinds and "name" in kinds
    assert any(k == "name" and x == ("C major",) for _d, k, x in back)
    notes = [(d, k, x) for d, k, x in back if k in ("note_on", "note_off")]
    assert len(notes) == 2 * len(music.MAJOR), "one on + one off per note"
    # note_on/note_off alternate per note, in order.
    pitches = [x[0] for _d, k, x in notes if k == "note_on"]
    assert pitches == [midi.midi_pitch(n, 4)
                       for n in music.spell(root, music.MAJOR)], pitches
    # A malformed file raises instead of half-parsing.
    try:
        midi.parse_midi(b"XXXX" + data[4:])
    except ValueError:
        pass
    else:
        raise AssertionError("a bad header must be rejected")
    support.ok("write_midi + parse_midi round trip (header, meta, notes)")


def check_event_builders() -> None:
    root = music.Note("C", 0)
    # Scale: sequential, no overlap, gaps exactly as asked.
    evs = midi.scale_events(root, [0, 4, 7], dur=480, gap=60)
    assert evs[-1] == (0, "end", ())
    ons = [d for d, k, _x in evs if k == "note_on"]
    # Delta times: each note starts *gap* ticks after the previous one
    # ended (the first starts at zero).
    assert ons == [0, 60, 60], ons
    # Chord: a real strum.  Each note starts step ticks later; all ring.
    evs = midi.chord_events(root, [0, 4, 7], dur=960, step=96)
    ons = [(d, x) for d, k, x in evs if k == "note_on"]
    # Delta times accumulate: 0, then step, then step.
    assert [d for d, _x in ons] == [0, 96, 96], ons
    # Arpeggio: up then down, the top note sounded once.
    evs = midi.arpeggio_events(root, [0, 4, 7], dur=100)
    seq = [x[0] for _d, k, x in evs if k == "note_on"]
    assert len(seq) == 5                       # C E G E C
    assert seq == [60, 64, 67, 64, 60], seq
    # Exercise: the full scale up, a breath, then the same scale down.
    evs = midi.exercise_events(root, music.MAJOR, dur=100, gap=50)
    pitches = [midi.midi_pitch(n, 4)
               for n in music.spell(root, music.MAJOR)]
    seq = [x[0] for _d, k, x in evs if k == "note_on"]
    assert seq == pitches + list(reversed(pitches)), seq
    support.ok("event builders: scale, strum, arpeggio, exercise timings")


def check_input_availability() -> None:
    # Without python-rtmidi installed the app must simply report no input;
    # with it installed the check is a presence test, never a crash.
    assert isinstance(midi.input_available(), bool)
    support.ok("input_available degrades gracefully without rtmidi")


def main() -> None:
    support.reconfigure_streams()
    check_midi_pitch()
    check_vlq()
    check_write_and_round_trip()
    check_event_builders()
    check_input_availability()
    support.finish("MIDI CHECKS")


if __name__ == "__main__":
    main()
