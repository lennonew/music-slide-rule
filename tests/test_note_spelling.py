"""Note spelling and accidental handling: names, enharmonic alternatives
and the diatonic (letter-driven) spelling of every key's scale.

Run directly::

    python tests/test_note_spelling.py
"""
from __future__ import annotations

import support  # first: puts the repo root on sys.path
import music


def check_note_names() -> None:
    assert music.Note("C", 0).name == "C"
    assert music.Note("B", -1).name == "B♭"
    assert music.Note("G", 1).name == "G#"
    assert music.Note("F", -2).name == "F♭♭"
    assert music.Note("C", 2).name == "C♯♯", "a double sharp must not read " \
        "as a single sharp"
    # Enharmonic alternatives resolve by letter distance, with a natural
    # fallback when no neighbour exists (E has neither sharp nor flat).
    assert music.Note("G", 1).flat_name == "A♭"
    assert music.Note("G", 1).sharp_name == "G#"
    assert music.Note("E", 0).sharp_name == "E"     # E has no sharp neighbour
    assert music.Note("E", 0).flat_name == "F♭"
    assert music.Note("E", 1).flat_name == "F"      # E# falls back to F
    assert music.Note("B", -1).flat_name == "B♭"
    assert music.Note("B", 1).sharp_name == "B#"    # B# sounds as C natural
    support.ok("note names + enharmonic alternatives")


def check_diatonic_spelling() -> None:
    # Spelling is letter-driven, never inferred from semitone distance.
    # G major really spells F#, F# major really stacks sharps up to E#,
    # and D♭ major really carries flats, in every one of the twelve keys.
    for key in music.KEYS:
        notes = music.spell(key.tonic, music.MAJOR)
        start = music.LETTERS.index(key.tonic.letter)
        for i, note in enumerate(notes):
            assert note.letter == music.LETTERS[(start + i) % 7], \
                f"{key.name} degree {i}: letter {note.letter}"
            assert note.pc == (key.tonic.pc + music.MAJOR[i]) % 12, \
                f"{key.name} degree {i}: pc {note.pc}"
            assert -6 <= note.acc <= 5, f"{key.name} degree {i}: acc {note.acc}"
    # Spot-check three keys whose spellings a semitone-only model would get
    # wrong: G major (F#), F# major (E#) and D♭ major (whole flats).
    # (Note.name renders a single sharp as "#", matching the F#/Gb key
    # name; flats and double sharps use the full glyphs.)
    g = music.spell(music.Note("G", 0), music.MAJOR)
    assert [n.name for n in g] == ["G", "A", "B", "C", "D", "E", "F#"], \
        [n.name for n in g]
    fs = music.spell(music.Note("F", 1), music.MAJOR)
    assert [n.name for n in fs] == \
        ["F#", "G#", "A#", "B", "C#", "D#", "E#"], [n.name for n in fs]
    db = music.spell(music.Note("D", -1), music.MAJOR)
    assert [n.name for n in db] == \
        ["D♭", "E♭", "F", "G♭", "A♭", "B♭", "C"], [n.name for n in db]
    support.ok("diatonic spelling correct in all 12 keys "
               "(+ G / F♯ / D♭ spot-checks)")


def check_reference_spellings() -> None:
    """Independently verified reference cases: the twelve major keys and
    the classic minor forms, spelled the way theory spells them: a
    diatonic letter progression, never "whichever enharmonic is easiest".
    """
    references: dict[tuple[str, int], list[str]] = {
        # The circle of fifths, sharp side (single sharps render as "#").
        ("C", 0): ["C", "D", "E", "F", "G", "A", "B"],
        ("G", 0): ["G", "A", "B", "C", "D", "E", "F#"],
        ("D", 0): ["D", "E", "F#", "G", "A", "B", "C#"],
        ("A", 0): ["A", "B", "C#", "D", "E", "F#", "G#"],
        ("E", 0): ["E", "F#", "G#", "A", "B", "C#", "D#"],
        ("B", 0): ["B", "C#", "D#", "E", "F#", "G#", "A#"],
        ("F", 1): ["F#", "G#", "A#", "B", "C#", "D#", "E#"],
        ("C", 1): ["C#", "D#", "E#", "F#", "G#", "A#", "B#"],
        # Flat side: G♭ carries C♭ and C♭ carries F♭, the theoretical keys
        # a pitch-class-only model would mis-spell.  F♭ major carries all
        # seven flats, so its fourth degree is a double flat: B♭♭.
        ("F", -1): ["F♭", "G♭", "A♭", "B♭♭", "C♭", "D♭", "E♭"],
        ("B", -1): ["B♭", "C", "D", "E♭", "F", "G", "A"],
        ("E", -1): ["E♭", "F", "G", "A♭", "B♭", "C", "D"],
        ("A", -1): ["A♭", "B♭", "C", "D♭", "E♭", "F", "G"],
        ("D", -1): ["D♭", "E♭", "F", "G♭", "A♭", "B♭", "C"],
        ("G", -1): ["G♭", "A♭", "B♭", "C♭", "D♭", "E♭", "F"],
        ("C", -1): ["C♭", "D♭", "E♭", "F♭", "G♭", "A♭", "B♭"],
    }
    assert len(references) == 12 + 3, "all twelve keys must be referenced"
    for (letter, acc), names in references.items():
        got = [n.name for n in
               music.spell(music.Note(letter, acc), music.MAJOR)]
        assert got == names, f"{letter}{acc:+d}: {got} != {names}"
    support.ok("reference spellings: 15 major keys (incl. C♯/G♭/C♭)")


def check_minor_and_chord_spellings() -> None:
    # Minor keys follow the same diatonic rule from their own tonic.
    a_min = music.spell(music.Note("A", 0), [0, 2, 3, 5, 7, 8, 10])
    assert [n.name for n in a_min] == \
        ["A", "B", "C", "D", "E", "F", "G"], [n.name for n in a_min]
    eb_min = music.spell(music.Note("E", -1), [0, 2, 3, 5, 7, 8, 10])
    assert [n.name for n in eb_min] == \
        ["E♭", "F", "G♭", "A♭", "B♭", "C♭", "D♭"], [n.name for n in eb_min]
    # Harmonic vs melodic minor: the raised 6th/7th are the difference.
    harm = music.spell(music.Note("C", 0), [0, 2, 3, 5, 7, 8, 11])
    assert [n.name for n in harm] == \
        ["C", "D", "E♭", "F", "G", "A♭", "B"], [n.name for n in harm]
    mel = music.spell(music.Note("C", 0), [0, 2, 3, 5, 7, 9, 11])
    assert [n.name for n in mel] == \
        ["C", "D", "E♭", "F", "G", "A", "B"], [n.name for n in mel]
    # Chord subsets: spell() keeps the diatonic letter progression for
    # every row, so a chord's letters are consecutive (C D E F, not the
    # stack-of-thirds C E G B).  The musical content of a subset row is its
    # pitch class: _glyphs_for renders each note from its pc alone and
    # stacks both enharmonic names, so assert the pcs here.
    d7 = music.spell(music.Note("C", 0), [0, 3, 6, 9])
    assert [n.letter for n in d7] == ["C", "D", "E", "F"]
    assert [n.pc for n in d7] == [0, 3, 6, 9]
    aug = music.spell(music.Note("C", 0), [0, 4, 8])
    assert [n.letter for n in aug] == ["C", "D", "E"]
    assert [n.pc for n in aug] == [0, 4, 8]
    maj9 = music.spell(music.Note("C", 0), [0, 4, 7, 11, 14])
    assert [n.letter for n in maj9] == ["C", "D", "E", "F", "G"]
    assert [n.pc for n in maj9] == [0, 4, 7, 11, 2]
    # The glyph stack comes from the pitch class, never the positional
    # spelling: the third degree (pc 3) shows the D#/E♭ stack, and the
    # seventh (pc 9) is a natural, A.
    assert music._glyphs_for(d7[1]) == ["D#", "E♭"]
    assert music._glyphs_for(d7[3]) == ["A"]
    support.ok("minor / harmonic-minor / dim7 / aug / maj9 spellings")


def check_exotic_accidentals() -> None:
    # spell() deliberately leaves theoretical accidentals unclamped: a
    # subset row rooted on an accidental (e.g. locrian on G♯) needs far
    # exotic letters, and the range stays inside Note's [-6..+6].
    loc = music.spell(music.Note("G", 1), [0, 1, 3, 5, 6, 8, 10])
    assert [n.letter for n in loc] == ["G", "A", "B", "C", "D", "E", "F"]
    for n, semi in zip(loc, [0, 1, 3, 5, 6, 8, 10], strict=True):
        assert -6 <= n.acc <= 6 and n.pc == (8 + semi) % 12, n
    # Double sharps and double flats render with full glyphs, never as a
    # single accidental ("F♯♯" must not read as "F#").
    assert music.Note("F", 2).name == "F♯♯"
    assert music.Note("B", -2).name == "B♭♭"
    assert music.Note("E", 2).name == "E♯♯"
    assert music.Note("C", -2).name == "C♭♭"
    support.ok("exotic accidentals stay unclamped; double glyphs render")


def main() -> None:
    support.reconfigure_streams()
    check_note_names()
    check_diatonic_spelling()
    check_reference_spellings()
    check_minor_and_chord_spellings()
    check_exotic_accidentals()
    support.finish("SPELLING CHECKS")


if __name__ == "__main__":
    main()
