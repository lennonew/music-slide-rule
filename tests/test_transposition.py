"""Transposition and root placement: degree roots are spelled diatonically
from the key's tonic (never inferred from semitone distance), in every
twelve-key frame, and the special anchors sit where the layout puts them.

Run directly::

    python tests/test_transposition.py
"""
from __future__ import annotations

import support  # first: puts the repo root on sys.path
import music


def check_degree_roots() -> None:
    # Degree roots are spelled diatonically from the key's tonic.
    c = music.KEYS[3]
    got = [music._mode_root(c, row).name for row in music.MODE_ROWS]
    assert got == ["C", "D", "E", "F", "G", "A", "B"], got
    g = next(k for k in music.KEYS if k.name == "G major")
    got = [music._mode_root(g, row).name for row in music.MODE_ROWS]
    assert got == ["G", "A", "B", "C", "D", "E", "F#"], got
    fs = next(k for k in music.KEYS if k.name == "F#/G♭ major")
    got = [music._mode_root(fs, row).name for row in music.MODE_ROWS]
    assert got == ["F#", "G#", "A#", "B", "C#", "D#", "E#"], got
    support.ok("degree roots spelled diatonically in C / G / F♯ major")


def check_harmonic_roots() -> None:
    # The harmonic-minor modes root on degrees 6,7,1,2,3,4 plus a raised 5.
    c = music.KEYS[3]
    g = next(k for k in music.KEYS if k.name == "G major")
    fs = next(k for k in music.KEYS if k.name == "F#/G♭ major")
    roots = [n.name for n in music.harmonic_roots(c)]
    assert roots == ["A", "B", "C", "D", "E", "F", "G#"], roots
    roots = [n.name for n in music.harmonic_roots(g)]
    assert roots == ["E", "F#", "G", "A", "B", "C", "D#"], roots
    # F#/Gb: the raised fifth is C♯♯, a double sharp, never C♯.
    roots = [n.name for n in music.harmonic_roots(fs)]
    assert roots == ["D#", "E#", "F#", "G#", "A#", "B", "C♯♯"], roots
    support.ok("harmonic-minor mode roots "
               "(+ C♯♯ double-sharp fifth in F♯ major)")


def check_anchors() -> None:
    # Special anchors: whole tone sits a major third below the tonic
    # (A♭ in C major); diminished roots on degree 2 (D in C major).
    c = music.KEYS[3]
    assert music._root_at(c, 5, semi=8).name == "A♭"
    assert music._mode_root(c, music.MODE_ROWS[1]).name == "D"
    support.ok("layout anchors: whole-tone root, diminished root")


def check_root_consistency() -> None:
    # _root_at and spell share one accidental rule: the accidental is
    # mapped into [-6..+5] and NOT clamped to the display range, so an
    # exotic theoretical spelling keeps its exact pitch class.  (A clamped
    # implementation would silently fold the C♭♭♭♭ below into C♭♭.)
    exotic = music._root_at(music.KEYS[3], 0, semi=8)
    assert exotic.letter == "C" and exotic.acc == -4 and exotic.pc == 8, \
        exotic
    # And in every one of the twelve catalogue keys, diatonic degree roots
    # stay within the conventional accidental range [-2..+2] *and* land on
    # the right pitch class, the invariant the unclamped rule preserves.
    for key in music.KEYS:
        for i, row in enumerate(music.MODE_ROWS):
            root = music._mode_root(key, row)
            assert root.pc == (key.tonic.pc + music.MAJOR[i]) % 12, \
                f"{key.name} degree {i}: pc {root.pc}"
            assert -2 <= root.acc <= 2, \
                f"{key.name} degree {i}: acc {root.acc} outside display range"
    support.ok("_root_at/spell accidental consistency + 12-key invariants")


def main() -> None:
    support.reconfigure_streams()
    check_degree_roots()
    check_harmonic_roots()
    check_anchors()
    check_root_consistency()
    support.finish("TRANSPOSITION CHECKS")


if __name__ == "__main__":
    main()
