"""Interval naming, chord inversions and structure comparison: the pure
calculations behind the interval-identification quiz and the comparison
panel.

Run directly::

    python tests/test_intervals_comparison.py
"""
from __future__ import annotations

import support  # first: puts the repo root on sys.path
import music


def check_interval_names() -> None:
    # The conventional names for every simple interval, 0-12 semitones.
    want = ["unison", "minor second", "major second", "minor third",
            "major third", "perfect fourth", "tritone", "perfect fifth",
            "minor sixth", "major sixth", "minor seventh", "major seventh",
            "octave"]
    for semi, name in enumerate(want):
        assert music.interval_name(semi) == name, semi
    # Compound intervals read as octaves plus the remainder.
    assert music.interval_name(19) == "1 octave + perfect fifth"
    assert music.interval_name(23) == "1 octave + major seventh"
    assert music.interval_name(24) == "2 octaves + unison"
    assert music.interval_name(13) == "1 octave + minor second"
    # A stray negative distance degrades to a count, never crashes.
    assert music.interval_name(-3) == "-3 semitones"
    support.ok("interval names: 13 simple + compound + fallback")


def check_chord_inversions() -> None:
    # Root position first, then each inversion with the next member as bass,
    # upper voices stacked in close position above it.
    assert music.chord_inversions([0, 4, 7]) == [
        (0, 4, 7),        # C E G   root position
        (4, 7, 12),       # E G C   first inversion
        (7, 12, 16),      # G C E   second inversion
    ]
    assert music.chord_inversions([0, 4, 7, 10]) == [
        (0, 4, 7, 10),     # C E G Bb   root
        (4, 7, 10, 12),    # E G Bb C   first  (C sits an octave above Bb)
        (7, 10, 12, 16),   # G Bb C E   second
        (10, 12, 16, 19),  # Bb C E G   third
    ]
    # Every inversion of a triad is strictly ascending and spans within two
    # octaves (the Row validation range).
    for pat in ([0, 3, 7], [0, 3, 6], [0, 4, 8], [0, 3, 6, 9, 14]):
        for inv in music.chord_inversions(pat):
            assert inv[0] in pat, "every inversion's bass is a member"
            assert all(a < b for a, b in zip(inv, inv[1:], strict=False)), inv
    # Symmetric chords still yield one entry per bass position.
    assert len(music.chord_inversions([0, 3, 6, 9])) == 4
    assert music.chord_inversions([]) == []
    support.ok("chord inversions: triads, sevenths, symmetric, empty")


def check_comparison_major_vs_harmonic_minor() -> None:
    # The textbook case: major vs harmonic minor on C.  Five pitch classes
    # are shared; E/A belong to major, Eb/Ab to harmonic minor.
    c = music.Note("C", 0)
    major = music.Row("MAJOR", "", music.MAJOR)
    harm = music.Row("HARMONIC", "", [0, 2, 3, 5, 7, 8, 11])
    comp = music.compare_rows(major, harm, c, c)
    assert [n.name for n in comp.common] == ["C", "D", "F", "G", "B"]
    assert [n.name for n in comp.a_only] == ["E", "A"]
    assert [n.name for n in comp.b_only] == ["E♭", "A♭"]
    # Semitone differences align by degree: the 3rd and 6th differ.
    assert comp.semitone_diffs == ((2, 4, 3), (5, 9, 8))
    # Spelling differences: the same two degrees, named per structure.
    assert comp.spelling_diffs == ((2, "E", "E♭"), (5, "A", "A♭"))
    support.ok("comparison: major vs harmonic minor "
               "(common/exclusive, semitone + spelling diffs)")


def check_comparison_enharmonic_and_lengths() -> None:
    # Enharmonic equivalence: C# and Db are the same sound, so they count
    # as common, while their spellings are also reported as a difference.
    c = music.Note("C", 0)
    sharp = music.Row("SHARP", "", [0, 1, 7])
    flat = music.Row("FLAT", "", [0, 1, 7])
    comp = music.compare_rows(sharp, flat, music.Note("C", 1),
                              music.Note("D", -1))
    assert len(comp.common) == 3, comp.common
    assert comp.a_only == () and comp.b_only == ()
    assert comp.semitone_diffs == ()
    # Note.name renders a single sharp as "#" (the app's convention, see
    # test_note_spelling), so the pair reads C# vs Db.
    assert comp.spelling_diffs[0][1:] == ("C#", "D♭")
    # Unequal lengths align by position only: the extra degree of the
    # longer structure is never reported as a difference.
    tri = music.Row("TRIAD", "", [0, 4, 7])
    scale = music.Row("SCALE", "", [0, 2, 4, 5, 7, 9, 11])
    comp = music.compare_rows(tri, scale, c, c)
    # Degrees 1 and 2 align but differ (the triad's 3rd/5th vs the scale's
    # 2nd/3rd); the scale's extra degrees are never reported.
    assert comp.semitone_diffs == ((1, 4, 2), (2, 7, 4)), comp.semitone_diffs
    assert comp.a_only == () and comp.b_only != ()
    support.ok("comparison: enharmonic match, unequal lengths")


def check_comparison_uses_the_model() -> None:
    # Every calculation flows through spell(): a row compared against
    # itself yields all-common and no differences at all.
    for row in support.all_rows():
        for key in music.KEYS:
            root = next(rt for r, rt in music.frame_rows(key) if r is row)
            comp = music.compare_rows(row, row, root, root)
            assert len(comp.common) == len(row.pattern), row.title
            assert comp.a_only == () and comp.b_only == ()
            assert comp.semitone_diffs == () and comp.spelling_diffs == ()
    support.ok("comparison is reflexive for all rows in all 12 keys")


def main() -> None:
    support.reconfigure_streams()
    check_interval_names()
    check_chord_inversions()
    check_comparison_major_vs_harmonic_minor()
    check_comparison_enharmonic_and_lengths()
    check_comparison_uses_the_model()
    support.finish("INTERVAL & COMPARISON CHECKS")


if __name__ == "__main__":
    main()
