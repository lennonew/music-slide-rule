"""Model-level checks: the twelve keys, the shape of the 92-row catalogue,
the octave-repeat predicate, and the guards that protect the shared
definitions from accidental mutation or mistyping.

Pure calculations only: no GUI, no display, no audio.  Run directly::

    python tests/test_music_model.py
"""
from __future__ import annotations

from dataclasses import FrozenInstanceError

import support  # first: puts the repo root on sys.path
import music


def check_keys() -> None:
    expected = {
        "A major": ("A", 0, 3), "B♭ major": ("B", -1, -2),
        "B major": ("B", 0, 5), "C major": ("C", 0, 0),
        "D♭ major": ("D", -1, -5), "D major": ("D", 0, 2),
        "E♭ major": ("E", -1, -3), "E major": ("E", 0, 4),
        "F major": ("F", 0, -1), "F#/G♭ major": ("F", 1, 6),
        "G major": ("G", 0, 1), "A♭ major": ("A", -1, -4),
    }
    assert len(music.KEYS) == 12, len(music.KEYS)
    pcs = set()
    for key in music.KEYS:
        letter, acc, sig = expected[key.name]
        assert (key.letter, key.acc, key.signature) == \
            (letter, acc, sig), key.name
        assert key.tonic == music.Note(letter, acc), key.name
        pcs.add(key.tonic.pc)
    assert len(pcs) == 12, "the twelve keys must cover all pitch classes"
    # Slider order is chromatic by pitch class, not the circle of
    # fifths: A major (A3) sits at the far left and Ab major (Ab4) at
    # the far right, with Bb/B just below C in between.
    sigs = [k.signature for k in music.KEYS]
    assert sigs == [3, -2, 5, 0, -5, 2, -3, 4, -1, 6, 1, -4], sigs
    support.ok(f"12 keys: names, tonics, signatures, "
               f"slider order ({len(expected)})")


def check_pattern_invariants() -> None:
    """Generic sanity every pattern must obey: starts at the root, strictly
    ascending, closes by the octave at the latest."""
    for row in support.all_rows():
        p = row.pattern
        assert p and p[0] == 0, f"{row.title}: pattern must start at 0"
        assert all(a < b
                   for a, b in zip(p, p[1:], strict=False)), \
            f"{row.title}: pattern must be strictly ascending"
        assert 6 <= p[-1] <= 21, \
            f"{row.title}: must span at least a diminished fifth, no " \
            f"further than a 13th ({p[-1]})"
    support.ok(f"pattern invariants hold for all "
               f"{len(support.all_rows())} rows")


def check_immutability_and_validation() -> None:
    # Row stores patterns and labels as tuples: the catalogue entries are
    # shared with the GUI on every render, so a stray write could never
    # leak back into a definition.
    for row in support.all_rows():
        assert isinstance(row.pattern, tuple), row.title
        if row.labels is not None:
            assert isinstance(row.labels, tuple), row.title
    # Notes and keys are frozen values with structural equality and hashing.
    n = music.Note("C", 0)
    assert n == music.Note("C", 0)
    assert hash(n) == hash(music.Note("C", 0))
    assert n != music.Note("C", 1)
    try:
        n.letter = "D"  # type: ignore[misc]
    except FrozenInstanceError:
        pass
    else:
        raise AssertionError("Note must reject attribute writes")
    # Rows are frozen values too: every shared catalogue entry rejects
    # attribute writes, so UI code can never mutate a definition.
    row = music.MODE_ROWS[0]
    for attr in ("title", "prefix", "pattern", "labels", "description"):
        try:
            setattr(row, attr, "mutated")  # type: ignore[misc]
        except FrozenInstanceError:
            pass
        else:
            raise AssertionError(f"Row.{attr} must reject attribute writes")
    # Creation-time validation: a mistyped definition fails at import.
    for bad in ([0, 2, 1], [2, 4, 7], [0, 4, 4], [0, -1, 4],
                [0, 4, 7, 25], [0, True, 7]):
        try:
            music.Row("BAD", "", bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"validation accepted {bad}")
    try:
        music.Row("BAD", "", [0, 4, 7], labels=["1", "3"])
    except ValueError:
        pass
    else:
        raise AssertionError("label-count mismatch must be rejected")
    try:
        music.Row("BAD", "", [0, 4, 7], labels=["1", " ", "5"])
    except ValueError:
        pass
    else:
        raise AssertionError("blank label must be rejected")
    # An empty pattern is a legitimate definition (row_cells renders
    # nothing for it), so it must not be rejected.
    music.Row("EMPTY", "", [])
    support.ok("model definitions immutable + validated at creation")


def check_shared_data_integrity() -> None:
    # The catalogue is shared with the GUI on every render: rendering a
    # row must not leak anything back into its definition.  Render every
    # row of every key, then re-check the definitions are untouched.
    before = [(row.title, row.prefix, row.pattern, row.labels)
              for row in support.all_rows()]
    for key in music.KEYS:
        for row, root in music.frame_rows(key):
            music.row_cells(row, root)
    after = [(row.title, row.prefix, row.pattern, row.labels)
             for row in support.all_rows()]
    assert before == after, "a render pass mutated a definition"
    # Equal-valued rows compare and hash equal (frozen dataclass);
    # rows differing in any field do not.
    a = music.Row("X", "I", [0, 4, 7], labels=["1", "3", "5"])
    b = music.Row("X", "I", [0, 4, 7], labels=["1", "3", "5"])
    c = music.Row("X", "I", [0, 4, 7], labels=["1", "3", "5"])
    assert a == b and hash(a) == hash(b) and a == c
    d = music.Row("X", "I", [0, 3, 7], labels=["1", "b3", "5"])
    assert a != d
    assert {a: "ionian-ish"}[b] == "ionian-ish"
    support.ok("shared definitions survive a full render + value equality")


def check_note_validation() -> None:
    # Notes validate at construction: a mistyped letter or accidental (e.g.
    # in a future catalogue entry) fails immediately with a clear message
    # instead of surfacing as a KeyError deep inside a render pass.
    try:
        music.Note("H", 0)                   # not a letter
    except ValueError:
        pass
    else:
        raise AssertionError("bad letter must be rejected")
    try:
        music.Note("C", 7)                   # beyond spell()'s range
    except ValueError:
        pass
    else:
        raise AssertionError("bad accidental must be rejected")
    try:
        music.Note("C", True)                # bool is not an accidental
    except ValueError:
        pass
    else:
        raise AssertionError("bool accidental must be rejected")
    for letter in music.LETTERS:
        music.Note(letter, -2)               # every letter + extremes accepted
        music.Note(letter, 2)
    # Enharmonic equivalence is pitch-class only: C♯ and D♭ sound alike but
    # are different spellings, so they must not compare or hash equal.
    cs, db = music.Note("C", 1), music.Note("D", -1)
    assert cs.pc == db.pc == 1
    assert cs != db and hash(cs) != hash(db)
    assert {cs: "spelled"}[music.Note("C", 1)] == "spelled"
    support.ok("note validation + enharmonic spelling vs pitch class")


def check_octave_repeat_rule() -> None:
    # The rule lives in music.has_octave_repeat: labelled rows and 8+-note
    # patterns close on the octave themselves; label-less ≤7-note rows get
    # the repeat appended.
    assert music.has_octave_repeat(music.MODE_ROWS[0])       # ionian
    assert music.has_octave_repeat(music.WHOLE_TONE)         # 6-note row
    assert not music.has_octave_repeat(music.CHROMATIC)      # labelled
    assert not music.has_octave_repeat(music.BLUES)          # labelled
    assert not music.has_octave_repeat(music.MAJOR_PENTATONIC)
    assert not music.has_octave_repeat(music.CHORDS[0])      # chord
    for row in support.all_rows():
        expected = row.labels is None and len(row.pattern) <= 7
        assert music.has_octave_repeat(row) is expected, row.title
    support.ok("octave-repeat predicate correct for all catalogue rows")


def main() -> None:
    support.reconfigure_streams()
    check_keys()
    check_pattern_invariants()
    check_immutability_and_validation()
    check_shared_data_integrity()
    check_note_validation()
    check_octave_repeat_rule()
    support.finish("MODEL CHECKS")


if __name__ == "__main__":
    main()
