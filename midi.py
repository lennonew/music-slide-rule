"""Standard MIDI File writing and optional MIDI input.

Exporting needs **no dependency**: the Standard MIDI File format is small
enough to write directly (a header chunk plus one track chunk of
note events), so scales, chords, arpeggios and exercises save as ``.mid``
files anyone can open in a DAW or notation app.  Everything is derived
from the music model (:mod:`music`), so a spelled note becomes exactly
the MIDI pitch its pitch class implies.

Input is **optional**: it needs ``python-rtmidi`` (the established
PortMIDI binding), which the app imports defensively through
:func:`input_available`.  Without it, or without any MIDI hardware,
the app behaves exactly as it always has; with it, played notes light up
their chips on the track.
"""
from __future__ import annotations

import music

#: Ticks per quarter note: the SMF resolution.  480 divides cleanly by
#: every note length this module uses (a 16th = 120 ticks, an eighth =
#: 240, a quarter = 480).
DIVISION = 480

#: Default tempo, microseconds per quarter note (500000 = 120 BPM).
DEFAULT_TEMPO = 500_000

#: Default MIDI velocity (0-127): a firm but not aggressive strike.
DEFAULT_VELOCITY = 100


def midi_pitch(note: music.Note, octave: int = 4) -> int:
    """MIDI pitch number for a spelled note at *octave* (C4 = 60, middle C).

    The accidental is applied to the pitch class, so C♯4 is 61 and D♭4 is
    also 61: MIDI carries sound, not spelling, exactly like the model's
    ``Note.pc``.
    """
    return 12 * (octave + 1) + (music.SEMITONES[note.letter] + note.acc)


def input_available() -> bool:
    """True when ``python-rtmidi`` is installed (the app then *may* find
    a MIDI keyboard; hardware is still checked when the port opens)."""
    try:
        import rtmidi  # noqa: F401  (presence is the whole check)
    except Exception:
        return False
    return True


def _vlq(n: int) -> bytes:
    """Variable-length quantity: SMF's delta-time encoding (7 bits per
    byte, high bit set on every byte but the last)."""
    if n < 0:
        raise ValueError(f"delta time must not be negative: {n}")
    out = [n & 0x7F]
    n >>= 7
    while n:
        out.append((n & 0x7F) | 0x80)
        n >>= 7
    return bytes(reversed(out))


# An event is (delta_ticks, kind, data):
#   "note_on"  -> data = (pitch, velocity)
#   "note_off" -> data = (pitch,)
#   "tempo"    -> data = (microseconds_per_quarter,)
#   "name"     -> data = (track_name,)
#   "end"      -> data = ()
Event = tuple


def _timed(timed: list[tuple[int, str, tuple]]) -> list[Event]:
    """Convert (absolute_time, kind, data) triples into delta-time events,
    sorted by time (stable, so simultaneous events keep insertion order).
    The track is closed with an end-of-track meta event."""
    ordered = sorted(timed, key=lambda e: e[0])
    out: list[Event] = []
    last = 0
    for t, kind, data in ordered:
        out.append((t - last, kind, data))
        last = t
    out.append((0, "end", ()))
    return out


def _track_chunk(events: list[Event]) -> bytes:
    """Serialise one track: tempo + name meta events first, then the
    note events, closed by end-of-track."""
    body = bytearray()
    for delta, kind, data in events:
        body += _vlq(delta)
        if kind == "note_on":
            pitch, vel = data
            body += bytes([0x90, pitch & 0x7F, vel & 0x7F])
        elif kind == "note_off":
            body += bytes([0x80, data[0] & 0x7F, 0x40])
        elif kind == "tempo":
            body += bytes([0xFF, 0x51, 0x03])
            body += (data[0] & 0xFFFFFF).to_bytes(3, "big")
        elif kind == "name":
            name = data[0].encode("utf-8")
            body += bytes([0xFF, 0x03, len(name)]) + name
        elif kind == "end":
            body += bytes([0xFF, 0x2F, 0x00])
        else:
            raise ValueError(f"unknown event kind: {kind!r}")
    return b"MTrk" + len(body).to_bytes(4, "big") + bytes(body)


def write_midi(path: str, events: list[Event], *,
               track_name: str | None = None,
               tempo: int = DEFAULT_TEMPO) -> None:
    """Write one format-0 track to *path* as a Standard MIDI File.

    *events* are delta-time events (see :data:`Event`); a tempo meta event
    and an optional track name are prepended automatically.  Raises
    :class:`OSError` on write failure and :class:`ValueError` on a
    negative delta.  The GUI catches both and reports them.
    """
    # Convert the caller's delta-time events into absolute times so the
    # meta events and the note stream share one timeline.
    timed: list[tuple[int, str, tuple]] = [(0, "tempo", (tempo,))]
    if track_name:
        timed.append((0, "name", (track_name,)))
    t = 0
    for delta, kind, data in events:
        if kind == "end":
            continue
        t += delta
        timed.append((t, kind, data))
    body = _timed(timed)
    header = (b"MThd" + (6).to_bytes(4, "big")
              + (0).to_bytes(2, "big")      # format 0: one track
              + (1).to_bytes(2, "big")      # one track
              + DIVISION.to_bytes(2, "big"))
    with open(path, "wb") as f:
        f.write(header + _track_chunk(body))


def _note_events(notes: list[music.Note], *, dur: int, octave: int,
                 starts: list[int]) -> list[tuple[int, str, tuple]]:
    """(time, kind, data) triples for *notes* starting at *starts*
    (one start per note), each sounding for *dur* ticks."""
    timed: list[tuple[int, str, tuple]] = []
    for note, start in zip(notes, starts, strict=True):
        pitch = midi_pitch(note, octave)
        timed.append((start, "note_on", (pitch, DEFAULT_VELOCITY)))
        timed.append((start + dur, "note_off", (pitch,)))
    return timed


def scale_events(root: music.Note, pattern, *, octave: int = 4,
                dur: int = 480, gap: int = 0) -> list[Event]:
    """A scale (or any pattern) ascending: each note sounds *dur* ticks,
    notes separated by *gap* ticks of silence."""
    notes = music.spell(root, list(pattern))
    starts = [i * (dur + gap) for i in range(len(notes))]
    return _timed(_note_events(notes, dur=dur, octave=octave,
                               starts=starts))


def chord_events(root: music.Note, pattern, *, octave: int = 4,
                 dur: int = 960, step: int = 96) -> list[Event]:
    """A strummed chord: each note starts *step* ticks after the previous
    (a real strum, not a simultaneous block) and all ring for *dur*."""
    notes = music.spell(root, list(pattern))
    starts = [i * step for i in range(len(notes))]
    return _timed(_note_events(notes, dur=dur, octave=octave,
                               starts=starts))


def arpeggio_events(root: music.Note, pattern, *, octave: int = 4,
                    dur: int = 480) -> list[Event]:
    """An arpeggio: the pattern ascending, then back down (the top note
    sounded once), each note *dur* ticks with no gap."""
    notes = music.spell(root, list(pattern))
    seq = notes + list(reversed(notes[:-1]))
    starts = [i * dur for i in range(len(seq))]
    return _timed(_note_events(seq, dur=dur, octave=octave, starts=starts))


def exercise_events(root: music.Note, pattern, *, octave: int = 4,
                    dur: int = 480, gap: int = 60) -> list[Event]:
    """A practice exercise: the scale ascending with a breath between
    notes, then descending.  One file a student can loop all day."""
    notes = music.spell(root, list(pattern))
    up = _note_events(notes, dur=dur, octave=octave,
                      starts=[i * (dur + gap) for i in range(len(notes))])
    down_start = len(notes) * (dur + gap) + gap
    down = _note_events(list(reversed(notes)), dur=dur, octave=octave,
                        starts=[down_start + i * (dur + gap)
                                for i in range(len(notes))])
    return _timed(up + down)


def parse_midi(data: bytes) -> tuple[int, int, list[Event]]:
    """Read back a Standard MIDI File written here: (format, division,
    events).  Round-trip support for tests; raises :class:`ValueError` on
    anything malformed."""
    if data[:4] != b"MThd":
        raise ValueError("not a MIDI file: bad header")
    fmt = int.from_bytes(data[8:10], "big")
    division = int.from_bytes(data[12:14], "big")
    pos = 14
    events: list[Event] = []          # delta-time events, like write_midi
    while pos + 8 <= len(data):
        if data[pos:pos + 4] != b"MTrk":
            raise ValueError(f"bad track chunk at {pos}")
        length = int.from_bytes(data[pos + 4:pos + 8], "big")
        body = data[pos + 8:pos + 8 + length]
        pos += 8 + length
        # Walk the track's delta-time stream.
        i = 0
        while i < len(body):
            delta = 0
            while True:
                b = body[i]
                i += 1
                delta = (delta << 7) | (b & 0x7F)
                if not b & 0x80:
                    break
            if i >= len(body):
                break
            status = body[i]
            i += 1
            if status == 0xFF:                 # meta event
                mtype = body[i]
                i += 1
                mlen = 0
                while True:
                    b = body[i]
                    i += 1
                    mlen = (mlen << 7) | (b & 0x7F)
                    if not b & 0x80:
                        break
                mdata = body[i:i + mlen]
                i += mlen
                if mtype == 0x51:
                    events.append((delta, "tempo",
                                   (int.from_bytes(mdata, "big"),)))
                elif mtype == 0x03:
                    events.append((delta, "name", (mdata.decode("utf-8"),)))
                elif mtype == 0x2F:
                    events.append((delta, "end", ()))
                    break
                else:
                    events.append((delta, f"meta{mtype:02X}",
                                   (bytes(mdata),)))
            elif status & 0xF0 == 0x90:        # note on
                events.append((delta, "note_on", (body[i], body[i + 1])))
                i += 2
            elif status & 0xF0 == 0x80:        # note off (pitch + release)
                events.append((delta, "note_off", (body[i],)))
                i += 2
            else:
                raise ValueError(f"unexpected status byte {status:#x} "
                                 f"at {i - 1}")
    return fmt, division, events
