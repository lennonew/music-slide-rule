"""Slide-rule cell computation: split cells (E|F, B|C), the octave-repeat
chips that close scale rows, and the integrity of all twelve frames.

Run directly::

    python tests/test_slide_rule_cells.py
"""
from __future__ import annotations

import support  # first: puts the repo root on sys.path
import music


def check_split_cells() -> None:
    # In C major the major scale must show [E|F] and [B|C] split cells,
    # each spanning exactly the two semitone positions it displays.
    cells = music.row_cells(music.MODE_ROWS[0], music.Note("C", 0))
    splits = [c for c in cells if c.split]
    assert len(splits) == 2, [c.halves for c in splits]
    e_f, b_c = splits
    assert e_f.offset == 4 and e_f.halves == [["E"], ["F"]], e_f
    assert e_f.labels == ["3", "4"], e_f.labels
    assert b_c.offset == 11 and b_c.halves == [["B"], ["C"]], b_c
    assert b_c.labels == ["7", "8"], b_c.labels
    # Accidentals stack sharp-over-flat from the pitch class alone; a single
    # sharp renders as ASCII "#" (established convention, cf. F#/Gb major).
    chrom = music.row_cells(music.CHROMATIC, music.Note("C", 0))
    assert all(c.split for c in chrom[:-1]), "chromatic splits at every " \
        "accidental pitch"
    assert chrom[0].halves == [["C"], ["C#", "D♭"]], chrom[0].halves
    assert chrom[0].offset == 0 and chrom[-1].offset == 12
    assert not chrom[-1].split, "the closing C is a full chip, not split"
    # Semitone-adjacent pairs merge only when truly a semitone apart.
    whole = music.row_cells(music.WHOLE_TONE, music.Note("C", 0))
    assert not any(c.split for c in whole), [c.halves for c in whole]
    support.ok("split cells: E|F, B|C, full chromatic stacks, "
               "whole-tone unsplit")


def check_octave_repeat_cells() -> None:
    # Every row's rendered cells must close where theory says they close:
    # repeat rows on the octave chip at offset 12 (or on the split cell
    # that carries it, e.g. B|C in C major ionian); other rows on their
    # top pattern note.
    for row in support.all_rows():
        cells = music.row_cells(row, music.Note("C", 0))
        ends = cells[-1].offset + (1 if cells[-1].split else 0)
        expected = 12 if music.has_octave_repeat(row) else max(row.pattern)
        assert ends == expected, \
            f"{row.title}: cells end at {ends}, expected {expected}"
    support.ok(f"octave-repeat cells consistent for all "
               f"{len(support.all_rows())} rows")


def check_frames() -> None:
    # Every one of the twelve frames renders completely: frame_rows covers
    # every row exactly once, and every row's cells are well-formed.
    expected_rows = len(support.all_rows())
    for key in music.KEYS:
        pairs = music.frame_rows(key)
        assert len(pairs) == expected_rows, \
            f"{key.name}: {len(pairs)} pairs != {expected_rows} rows"
        seen = {id(row) for row, _ in pairs}
        assert len(seen) == expected_rows, f"{key.name}: duplicate rows"
        for row, root in pairs:
            assert root.pc == (music.SEMITONES[root.letter] + root.acc) % 12
            cells = music.row_cells(row, root)
            assert cells, f"{row.title} in {key.name}: no cells"
            for cell in cells:
                assert cell.offset >= 0
                assert len(cell.halves) == len(cell.labels), \
                    f"{row.title}: halves/labels mismatch"
                assert all(1 <= len(h) <= 2 for h in cell.halves)
    support.ok(f"all 12 frames render {expected_rows} rows "
               "with well-formed cells")


def main() -> None:
    support.reconfigure_streams()
    check_split_cells()
    check_octave_repeat_cells()
    check_frames()
    support.finish("CELL CHECKS")


if __name__ == "__main__":
    main()
