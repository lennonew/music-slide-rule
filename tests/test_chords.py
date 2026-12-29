"""Chord definitions: every chord label must agree with its semitone
offset, the way theory spells them.

Run directly::

    python tests/test_chords.py
"""
from __future__ import annotations

import support  # first: puts the repo root on sys.path
import music


def check_chord_labels() -> None:
    # 9 is the one genuine enharmonic pair in the catalogue: a major sixth
    # above the root may be labelled "6" or "bb7" depending on context.
    by_offset = {0: "1", 2: "2", 3: "b3", 4: "3", 5: "4", 6: "b5",
                 7: "5", 8: "#5", 9: {"6", "bb7"}, 10: "b7", 11: "7",
                 13: "b9", 14: "9", 15: "#9", 17: "11", 21: "13"}
    for row in music.CHORDS:
        assert row.labels is not None and len(row.labels) == len(row.pattern), \
            f"{row.title}: labels must match the pattern one-for-one"
        for off, label in zip(row.pattern, row.labels, strict=True):
            want = by_offset.get(off)
            assert want is not None and label in \
                (want if isinstance(want, set) else {want}), \
                f"{row.title}: offset {off} labelled {label!r}"
    support.ok(f"chord labels match their semitone offsets "
               f"({len(music.CHORDS)} chords)")


def main() -> None:
    support.reconfigure_streams()
    check_chord_labels()
    support.finish("CHORD CHECKS")


if __name__ == "__main__":
    main()
