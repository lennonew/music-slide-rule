"""Scale definitions: the canonical semitone patterns of every scale the
catalogue offers (a regression lock), and the position rule that derives
each scale degree's label from its pattern.

Run directly::

    python tests/test_scales.py
"""
from __future__ import annotations

import support  # first: puts the repo root on sys.path
import music


def check_patterns() -> None:
    # The canonical semitone patterns, locked as a regression guard: every
    # scale the catalogue offers, exactly as theory defines it.
    canon = {
        "IONIAN - MAJOR DIATONIC SCALE": (0, 2, 4, 5, 7, 9, 11),
        "DORIAN - minor": (0, 2, 3, 5, 7, 9, 10),
        "PHRYGIAN - minor": (0, 1, 3, 5, 7, 8, 10),
        "LYDIAN - major": (0, 2, 4, 6, 7, 9, 11),
        "MIXOLYDIAN - major": (0, 2, 4, 5, 7, 9, 10),
        "AEOLIAN - NATURAL MINOR - relative minor": (0, 2, 3, 5, 7, 8, 10),
        "LOCRIAN - half-diminished": (0, 1, 3, 5, 6, 8, 10),
        # Harmonic-minor modes (right column).
        "HARMONIC MINOR - Aeolian Major Seventh - arabic":
            (0, 2, 3, 5, 7, 8, 11),
        "LOCRIAN #6 - half-diminished": (0, 1, 3, 5, 6, 9, 10),
        "IONIAN #5 - augmented": (0, 2, 4, 5, 8, 9, 11),
        "DORIAN #4 - Romanian - Misheberakh - minor": (0, 2, 3, 6, 7, 9, 10),
        "PHRYGIAN MAJOR - Spanish (Flamenco)": (0, 1, 4, 5, 7, 8, 10),
        "LYDIAN #2 - major": (0, 3, 4, 6, 7, 9, 11),
        "ULTROLOCRIAN - diminished": (0, 1, 3, 4, 6, 8, 9),
        # Centre rows, blues, chromatic, bebop, melodic-minor modes.
        "MELODIC MINOR": (0, 2, 3, 5, 7, 9, 11),
        "WHOLE TONE - augmented - symmetrical": (0, 2, 4, 6, 8, 10),
        "DIMINISHED - full diminished - symmetrical":
            (0, 2, 3, 5, 6, 8, 9, 11, 12),
        "ENIGMATIC - verdi": (0, 1, 4, 6, 8, 10, 11),
        "MESSIAEN MODE SEVEN": (0, 1, 2, 3, 5, 6, 7, 8, 9, 11, 12),
        "BLUES SCALE - minor blues": (0, 3, 5, 6, 7, 10, 12),
        "BEBOP MAJOR - major sixth diminished":
            (0, 2, 4, 5, 7, 8, 9, 11, 12),
        "BEBOP DOMINANT - mixolydian with natural seventh":
            (0, 2, 4, 5, 7, 9, 10, 11, 12),
        "BEBOP MELODIC MINOR": (0, 2, 3, 5, 7, 8, 9, 11, 12),
        "LYDIAN AUGMENTED - mode of melodic minor": (0, 2, 4, 6, 8, 9, 11),
        "LYDIAN DOMINANT - overtone - mode of melodic minor":
            (0, 2, 4, 6, 7, 9, 10),
        "MIXOLYDIAN FLAT SIX - hindu - mode of melodic minor":
            (0, 2, 4, 5, 7, 8, 10),
        "ALTERED - super locrian - altered dominant": (0, 1, 3, 4, 6, 8, 10),
    }
    by_title = {row.title: row for row in support.all_rows()}
    for title, pattern in canon.items():
        assert title in by_title, f"row missing from the model: {title}"
        assert by_title[title].pattern == pattern, \
            f"{title}: {by_title[title].pattern} != {pattern}"
    support.ok(f"canonical patterns locked for {len(canon)} scale rows")


def check_position_rule() -> None:
    # acc(i) = P[i] - MAJOR[i] must yield the conventional degree names for
    # every seven-note, label-less row in the catalogue.  The position rule
    # renders accidentals as suffixes (3♭), the catalogue's established
    # display for these rows (chord labels use the prefix style instead).
    want = {
        "DORIAN - minor": ["1", "2", "3♭", "4", "5", "6", "7♭"],
        "PHRYGIAN - minor": ["1", "2♭", "3♭", "4", "5", "6♭", "7♭"],
        # Single sharps render as ASCII "#" (matching the F#/Gb key name),
        # flats use the full glyph, matching the app's established convention.
        "LYDIAN - major": ["1", "2", "3", "4#", "5", "6", "7"],
        "MIXOLYDIAN - major": ["1", "2", "3", "4", "5", "6", "7♭"],
        "AEOLIAN - NATURAL MINOR - relative minor":
            ["1", "2", "3♭", "4", "5", "6♭", "7♭"],
        "LOCRIAN - half-diminished":
            ["1", "2♭", "3♭", "4", "5♭", "6♭", "7♭"],
        "IONIAN - MAJOR DIATONIC SCALE":
            ["1", "2", "3", "4", "5", "6", "7"],
    }
    for row in music.MODE_ROWS:
        got = [music._label_for(row.pattern, i)
               for i in range(len(row.pattern))]
        assert got == want[row.title], f"{row.title}: {got}"
    # And row_cells must apply the same rule on the track, closing every
    # such row with an octave repeat labelled "8".
    cells = music.row_cells(music.MODE_ROWS[0], music.Note("C", 0))
    assert ["/".join(c.labels) for c in cells] == \
        ["1", "2", "3/4", "5", "6", "7/8"], [c.labels for c in cells]
    support.ok("position rule yields conventional degrees "
               "(+ '8' octave repeat)")


def main() -> None:
    support.reconfigure_streams()
    check_patterns()
    check_position_rule()
    support.finish("SCALE CHECKS")


if __name__ == "__main__":
    main()
