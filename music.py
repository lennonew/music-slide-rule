"""Unified music theory model for the slide rule GUI.

Everything on screen is derived from data here; nothing is hard-coded per
key.  The model provides:

* ``KEYS``: the 12 keys, in slider order (A major first).
* ``MODE_ROWS``: left column "MAJOR DIATONIC MODES" (+ progressions,
  pentatonics): rotations of the key's major scale.
* ``HARMONIC_ROWS``: right column, the seven modes of the *relative minor's
  harmonic minor* scale, each spelled from its own root.
* Centre rows: ``MELODIC_MINOR`` (anchored at degree 4), ``WHOLE_TONE``
  (major third below tonic) and ``DIMINISHED`` (degree 2).
* ``CHORDS``: bottom half "CHORDS AND ARPEGGIOS", built on the key's tonic.

Rendering rules encoded in :func:`row_cells`:

* **Stacking**: any note whose spelling carries an accidental is drawn as a
  vertical stack, sharp spelling on top (G# over Ab, A# over Bb, ...).
* **Split cells**: consecutive degrees a semitone apart share one divided
  box ([E|F], [B|C], [G | G#/Ab], ...).
* **Degree labels**: for scale rows the accidental on a label is computed
  from position: ``acc(i) = P[i] - MAJOR[i]`` where ``P`` is the row's own
  semitone pattern and ``MAJOR = [0,2,4,5,7,9,11]``.  That single rule yields
  b3/b6 on harmonic minor, #4/#5 on dorian#4/ionian#5, bb6/bb7 on ultrolocrian,
  and every other label shown on screen.
* **Note spelling**: degree *i* takes the next letter diatonically from the
  root; its accidental is ``(pitch - SEMITONES[letter]) mod 12`` mapped into
  [-2..+2], so whole-tone rows spell Bb (not A#) in C major, etc.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

LETTERS = "CDEFGAB"
SEMITONES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
MAJOR = [0, 2, 4, 5, 7, 9, 11]          # semitones of degrees 1-7 (label rule)
# Single sharps render as "#" (matching the F#/Gb key name); doubles use
# the full glyphs, so a double sharp never reads as a single sharp.
ACC_SYMBOLS = {-2: "♭♭", -1: "♭", 0: "", 1: "#", 2: "♯♯"}


@dataclass(frozen=True, slots=True)
class Note:
    """A spelled pitch: letter + accidental (validated at construction).

    Frozen: notes flow through the model and the GUI as shared values, so a
    stray attribute write can never corrupt a definition (and structural
    equality makes testing concise).  ``letter`` must be one of C D E F G A
    B; ``acc`` is any int in [-6..+6], and :func:`spell` deliberately leaves
    exotic accidentals unclamped, while display spellings stay in [-2..+2].
    Two notes are equal only when *both* spelling and accidental match: C♯
    and D♭ share a pitch class (``pc``) but are different musical spellings.
    """

    letter: str
    acc: int

    def __post_init__(self) -> None:
        # Validate at construction: a mistyped letter or accidental (e.g. in
        # a new catalogue entry) fails here with a clear message instead of
        # surfacing as a KeyError deep inside a render pass.  The accidental
        # range covers every value :func:`spell` can produce (it maps into
        # [-6..+5]); the GUI's display spellings stay within [-2..+2].
        if not isinstance(self.letter, str) \
                or self.letter not in SEMITONES:
            raise ValueError(f"note letter must be one of {LETTERS!r}, "
                             f"got {self.letter!r}")
        if not isinstance(self.acc, int) or isinstance(self.acc, bool) \
                or not -6 <= self.acc <= 6:
            raise ValueError(f"note accidental must be an int in [-6..+6], "
                             f"got {self.acc!r}")

    @property
    def pc(self) -> int:
        """Absolute pitch class 0-11."""
        return (SEMITONES[self.letter] + self.acc) % 12

    @property
    def name(self) -> str:
        if self.acc in ACC_SYMBOLS:
            return self.letter + ACC_SYMBOLS[self.acc]
        sym = "#" * self.acc if self.acc > 0 else "♭" * -self.acc
        return self.letter + sym

    def _alt_name(self, step: int, sym: str) -> str:
        """Name this pitch class via the letter *step* semitones away from a
        natural (``step=1`` -> the sharp spelling, ``step=-1`` -> the flat),
        falling back to the enharmonic natural when no such neighbour exists
        (e.g. E has neither a sharp nor a flat neighbour)."""
        for letter, semi in SEMITONES.items():
            if (semi + step) % 12 == self.pc:
                return letter + sym
        for letter, semi in SEMITONES.items():
            if semi % 12 == self.pc:
                return letter
        raise ValueError(self.pc)

    @property
    def sharp_name(self) -> str:
        """Name using the sharp spelling of this pitch class."""
        return self._alt_name(1, "#")

    @property
    def flat_name(self) -> str:
        """Name using the flat spelling of this pitch class."""
        return self._alt_name(-1, "♭")

    def __repr__(self) -> str:
        return f"Note({self.name!r})"


def spell(root: Note, pattern: Sequence[int]) -> list[Note]:
    """Spell *pattern* (semitones from root) diatonically from *root*.

    Degree i gets the next letter after the root's letter; its accidental is
    whatever makes that letter sound at ``root.pc + P[i]``.  The accidental is
    deliberately NOT clamped: subset rows (chords, pentatonics) need letters
    far from natural, and :func:`_glyphs_for` renders every note from its
    pitch class alone.  The spelling only matters for 7-note diatonic rows.
    """
    start = LETTERS.index(root.letter)
    notes: list[Note] = []
    for i, semi in enumerate(pattern):
        letter = LETTERS[(start + i) % 7]
        acc = (root.pc + semi - SEMITONES[letter]) % 12
        if acc > 6:
            acc -= 12                          # map into [-6..+5]
        notes.append(Note(letter, acc))
    return notes


@dataclass(frozen=True, slots=True)
class Key:
    """One slide-rule frame: a tonic plus its key signature.

    Frozen, like :class:`Note`: the twelve keys are shared catalogue
    entries the GUI reads from constantly.
    """

    name: str
    letter: str
    acc: int
    signature: int                             # sharps (+) / flats (-) in title
    tonic: Note = field(init=False)            # one stable Note instance

    def __post_init__(self) -> None:
        object.__setattr__(self, "tonic", Note(self.letter, self.acc))

    def __repr__(self) -> str:
        return f"Key({self.name!r})"


# Ambiguous keys like F#/Gb need no special casing: _glyphs_for renders
# every accidental from its pitch class alone.
KEYS = [
    Key("A major", "A", 0, 3),
    Key("B♭ major", "B", -1, -2),
    Key("B major", "B", 0, 5),
    Key("C major", "C", 0, 0),
    Key("D♭ major", "D", -1, -5),
    Key("D major", "D", 0, 2),
    Key("E♭ major", "E", -1, -3),
    Key("E major", "E", 0, 4),
    Key("F major", "F", 0, -1),
    Key("F#/G♭ major", "F", 1, 6),
    Key("G major", "G", 0, 1),
    Key("A♭ major", "A", -1, -4),
]


# -- row definitions ---------------------------------------------------------

@dataclass(frozen=True, slots=True)
class Row:
    """A labelled run of boxes on the track.

    Frozen, like :class:`Note` and :class:`Key`: every Row is a shared
    catalogue entry read by the GUI on each render, so ``pattern`` and
    ``labels`` are stored as tuples and even the attributes themselves
    reject writes, so a stray ``row.title = ...`` fails instead of leaking
    into a definition.  The constructor validates each definition as it is
    created, so a mistyped pattern fails at import time, not on some exotic
    key at run time.  ``description`` is a short educational note (English
    only for now) that the GUI shows, quietly, under the row's subtitle.
    """

    title: str
    prefix: str                                # Roman numeral before first box
    pattern: tuple[int, ...]
    labels: tuple[str, ...] | None             # chord rows: literal labels
    description: str                           # educational note (English)

    def __init__(self, title: str, prefix: str,
                 pattern: Sequence[int], *,
                 labels: Sequence[str] | None = None,
                 description: str = "") -> None:
        object.__setattr__(self, "title", title)
        object.__setattr__(self, "prefix", prefix)
        object.__setattr__(self, "pattern",
                           tuple(_check_offsets(title, pattern)))
        object.__setattr__(self, "labels",
                           tuple(labels) if labels is not None else None)
        object.__setattr__(self, "description", description)
        if labels is not None:
            if len(labels) != len(self.pattern):
                raise ValueError(f"{title!r}: {len(labels)} labels for "
                                 f"{len(self.pattern)} pattern notes")
            for lab in labels:
                if not isinstance(lab, str) or not lab.strip():
                    raise ValueError(f"{title!r}: labels must be non-empty "
                                     f"strings, got {lab!r}")


def _check_offsets(title: str, pattern: Sequence[int]) -> tuple[int, ...]:
    """Validate a row's semitone pattern and return it as a tuple.

    An empty pattern is allowed (``row_cells`` renders nothing for it); a
    non-empty one must start at the root, strictly ascend, stay within two
    octaves, and contain only plain ints (a bool would pass ``isinstance``
    as an int but is never a semitone offset).
    """
    for step in pattern:
        if not isinstance(step, int) or isinstance(step, bool):
            raise ValueError(f"{title!r}: pattern offsets must be ints, "
                             f"got {step!r}")
    pat = tuple(pattern)
    if pat:
        if pat[0] != 0 or any(b <= a for a, b in zip(pat, pat[1:],
                                                     strict=False)):
            raise ValueError(f"{title!r}: pattern must start at 0 and "
                             f"strictly ascend, got {pat}")
        if pat[-1] > 24:
            raise ValueError(f"{title!r}: pattern spans more than two "
                             f"octaves: {pat}")
    return pat


# Left column: rotations of the major scale (degrees 1-7).
MODE_ROWS = [
    Row("IONIAN - MAJOR DIATONIC SCALE", "I", [0, 2, 4, 5, 7, 9, 11],
        description="The major scale: the bright, resolved reference every "
                    "other mode is measured against."),
    Row("DORIAN - minor", "ii", [0, 2, 3, 5, 7, 9, 10],
        description="A minor scale with a natural sixth: the note that "
                    "lifts it above natural minor and gives folk, jazz and "
                    "film music its open, bittersweet sound."),
    Row("PHRYGIAN - minor", "iii", [0, 1, 3, 5, 7, 8, 10],
        description="Minor with a flattened second: dark and "
                    "Spanish-flavoured, and the parent of the altered "
                    "dominant."),
    Row("LYDIAN - major", "IV", [0, 2, 4, 6, 7, 9, 11],
        description="Major with a raised fourth: floating and unresolved, "
                    "the sound of dream sequences and film scores."),
    Row("MIXOLYDIAN - major", "V", [0, 2, 4, 5, 7, 9, 10],
        description="Major with a flattened seventh: the dominant-seventh "
                    "scale, bluesy and relaxed, a staple of rock and jazz."),
    Row("AEOLIAN - NATURAL MINOR - relative minor", "Vi",
        [0, 2, 3, 5, 7, 8, 10],
        description="The natural minor scale: the relative minor of the "
                    "major key, dark and songful."),
    Row("LOCRIAN - half-diminished", "Viiø", [0, 1, 3, 5, 6, 8, 10],
        description="Minor with a flattened second and fifth: the darkest "
                    "diatonic mode, half-diminished and tense."),
]

# Common progression / pentatonics: degree subsets of the major scale.
PROGRESSION = Row("COMMON PROGRESSION", "", [0, 5, 7], labels=["1", "4", "5"],
                  description="The I-IV-V skeleton of pop, rock and blues: "
                              "three chords every listener already knows.")
MAJOR_PENTATONIC = Row("MAJOR PENTATONIC", "", [0, 2, 4, 7, 9, 12],
                       labels=["1", "2", "3", "5", "6", "8"],
                       description="The bright five-note scale of folk and "
                                   "pop melodies, with no semitones to "
                                   "resolve.")
MINOR_PENTATONIC = Row("MINOR PENTATONIC", "", [0, 3, 5, 7, 10, 12],
                       labels=["1", "b3", "4", "5", "b7", "8"],
                       description="The dark five-note scale at the heart "
                                   "of rock, blues and folk, with no "
                                   "semitones.")

# Right column: modes of the relative minor's harmonic minor scale.  Roots
# are degrees 6,7,1,2,3,4,5 of the major key (= all seven degrees of that
# harmonic minor), each spelled from its own root with its own pattern.
HARMONIC_ROWS = [
    Row("HARMONIC MINOR - Aeolian Major Seventh - arabic", "i",
        [0, 2, 3, 5, 7, 8, 11],
        description="Minor with a raised seventh: the augmented second it "
                    "creates is the signature of Arabic music.  European "
                    "writers historically called it the Mohammedan scale."),
    Row("LOCRIAN #6 - half-diminished", "iiø", [0, 1, 3, 5, 6, 9, 10],
        description="Locrian with a raised sixth: a half-diminished mode, "
                    "tense but with a lifted sixth degree."),
    Row("IONIAN #5 - augmented", "iii+", [0, 2, 4, 5, 8, 9, 11],
        description="Major with a raised fifth: the augmented mode, "
                    "hovering and unresolved."),
    Row("DORIAN #4 - Romanian - Misheberakh - minor", "iv",
        [0, 2, 3, 6, 7, 9, 10],
        description="Minor with a raised fourth: the Romanian minor, a "
                    "warm ascending-minor form of folk and classical "
                    "music."),
    Row("PHRYGIAN MAJOR - Spanish (Flamenco)", "V", [0, 1, 4, 5, 7, 8, 10],
        description="Major with a flattened second: the flamenco cadence "
                    "scale, bright with a Spanish tinge.  Historically "
                    "called the Spanish gypsy scale."),
    Row("LYDIAN #2 - major", "Vi", [0, 3, 4, 6, 7, 9, 11],
        description="Major with a raised second: a bright, slightly exotic "
                    "scale with Indian and Middle Eastern flavour."),
    Row("ULTROLOCRIAN - diminished", "Vii°", [0, 1, 3, 4, 6, 8, 9],
        description="Locrian with a flattened sixth: the dimmest mode of "
                    "all, used for maximum tension."),
]

# Centre rows.
MELODIC_MINOR = Row("MELODIC MINOR", "", [0, 2, 3, 5, 7, 9, 11],
                    description="Minor with a raised sixth and seventh "
                                "ascending: the smooth jazz scale behind "
                                "minor-major chords.")
WHOLE_TONE = Row("WHOLE TONE - augmented - symmetrical", "",
                 [0, 2, 4, 6, 8, 10],
                 description="Six whole tones and no semitones: Debussy's "
                             "floating, dreamlike sound.")
DIMINISHED = Row("DIMINISHED - full diminished - symmetrical", "",
                 [0, 2, 3, 5, 6, 8, 9, 11, 12],
                 labels=["1", "2", "b3", "4", "b5", "b6", "6", "7",
                         "8"],
                 description="Whole and half tones alternating: the "
                             "symmetrical scale of diminished-seventh "
                             "harmony, dramatic and ambiguous.")

# Blues & chromatic.  These carry explicit labels (the position rule assumes
# a diatonic pattern) and close on the octave themselves, exactly like the
# pentatonics above, so row_cells adds no automatic repeat for them.
BLUES = Row("BLUES SCALE - minor blues", "", [0, 3, 5, 6, 7, 10, 12],
            labels=["1", "b3", "4", "b5", "5", "b7", "8"],
            description="The minor pentatonic plus the blue note: the "
                        "flattened fifth that gives the blues its bend.")
CHROMATIC = Row("CHROMATIC SCALE - all twelve semitones", "",
                list(range(13)),
                labels=["1", "#1", "2", "b3", "3", "4", "b5", "5",
                        "b6", "6", "b7", "7", "8"],
                description="All twelve semitones: the complete chromatic "
                            "palette, with no tonal centre.")

# World & exotic scales: also explicit-labelled and octave-closing.
DOUBLE_HARMONIC = Row("DOUBLE HARMONIC - arabic - byzantine", "",
                      [0, 1, 4, 5, 7, 8, 11, 12],
                      labels=["1", "b2", "3", "4", "5", "b6", "7", "8"],
                      description="Major with a flattened second and "
                                  "sixth: the Arabic and Byzantine scale, "
                                  "two augmented seconds apart, exotic and "
                                  "tense.")
HUNGARIAN_MINOR = Row("HUNGARIAN MINOR - gypsy", "",
                      [0, 2, 3, 6, 7, 8, 11, 12],
                      labels=["1", "2", "b3", "#4", "5", "b6", "7", "8"],
                      description="Major with a flattened third, raised "
                                  "fourth and flattened sixth: the fiery "
                                  "Hungarian (gypsy) minor of folk and "
                                  "classical music.")

# Bebop scales: a seven-note scale plus one chromatic passing tone, so that
# chord tones land on the beat in eighth-note jazz lines.  The passing tone is
# spelled for ascending use (#5 / b7->7 / b6); descending it reads as its flat.
BEBOP_MAJOR = Row("BEBOP MAJOR - major sixth diminished", "",
                  [0, 2, 4, 5, 7, 8, 9, 11, 12],
                  labels=["1", "2", "3", "4", "5", "#5", "6", "7", "8"],
                  description="The major scale plus a chromatic passing "
                              "tone (#5): every chord tone lands on the "
                              "beat in eighth-note jazz lines.")
BEBOP_DOMINANT = Row("BEBOP DOMINANT - mixolydian with natural seventh", "",
                     [0, 2, 4, 5, 7, 9, 10, 11, 12],
                     labels=["1", "2", "3", "4", "5", "6", "b7", "7", "8"],
                     description="Mixolydian with a natural seventh: the "
                                 "bebop form for dominant chords, "
                                 "resolving cleanly over V7.")
BEBOP_MELODIC_MINOR = Row("BEBOP MELODIC MINOR", "",
                          [0, 2, 3, 5, 7, 8, 9, 11, 12],
                          labels=["1", "2", "b3", "4", "5", "b6",
                                  "6", "7", "8"],
                          description="Melodic minor plus a chromatic "
                                      "passing tone (#5): the bebop form "
                                      "for minor-major chords.")

# Modes of the ascending melodic minor scale: four of them are staples of
# jazz vocabulary.  Seven-note patterns, so row_cells auto-labels them via
# the position rule and closes each with an octave repeat.
LYDIAN_AUGMENTED = Row("LYDIAN AUGMENTED - mode of melodic minor", "",
                       [0, 2, 4, 6, 8, 9, 11],
                       description="The Lydian-augmented mode of melodic "
                                   "minor: raised second and fifth, bright "
                                   "and floating.")
LYDIAN_DOMINANT = Row("LYDIAN DOMINANT - overtone - mode of melodic minor",
                      "", [0, 2, 4, 6, 7, 9, 10],
                      description="The overtone scale: Lydian dominant with "
                                  "a natural seventh, the jazz sound over "
                                  "7#5 chords.")
MIXOLYDIAN_FLAT6 = Row("MIXOLYDIAN FLAT SIX - hindu - mode of melodic minor",
                       "", [0, 2, 4, 5, 7, 8, 10],
                       description="Mixolydian with a flattened sixth: the "
                                   "Hindu scale, a bluesy cousin of the "
                                   "Lydian dominant.")
ALTERED = Row("ALTERED - super locrian - altered dominant", "",
              [0, 1, 3, 4, 6, 8, 10],
              description="Every degree altered: the super locrian, the "
                          "dominant scale that resolves to any tonality.")

# Classical / world scales.  Seven-note patterns again rely on the position
# rule for labels and the automatic octave repeat.
HARMONIC_MAJOR = Row("HARMONIC MAJOR", "", [0, 2, 4, 5, 7, 8, 11],
                     description="Major with a flattened sixth: the "
                                 "classical harmonic major, at home in "
                                 "both Western and Eastern music.")
NEAPOLITAN_MAJOR = Row("NEAPOLITAN MAJOR", "", [0, 1, 3, 5, 7, 9, 11],
                       description="Major with a flattened second: the "
                                   "Neapolitan, a chromatic brightener of "
                                   "the major scale.")
# Neapolitan minor is the harmonic minor with a flat second (natural 7th);
# Neapolitan major is the melodic minor with a flat second.
NEAPOLITAN_MINOR = Row("NEAPOLITAN MINOR", "", [0, 1, 3, 5, 7, 8, 11],
                       description="Harmonic minor with a flattened "
                                   "second: the dark, chromatic minor "
                                   "form.")
ROMANIAN_MINOR = Row("ROMANIAN MINOR - klezmer", "",
                     [0, 2, 3, 6, 7, 9, 10],
                     description="Minor with a raised fourth: the klezmer "
                                 "and Romanian folk minor, yearning and "
                                 "ornate.")
ENIGMATIC = Row("ENIGMATIC - verdi", "", [0, 1, 4, 6, 8, 10, 11],
                description="Verdi's riddle scale: ambiguous between "
                            "every mode, its character resolved only by "
                            "context.")
HUNGARIAN_MAJOR = Row("HUNGARIAN MAJOR - lydian dominant sharp two",
                      "", [0, 3, 4, 6, 7, 9, 10],
                      description="Lydian dominant with a raised second: "
                                  "the Hungarian major, folk-flavoured and "
                                  "bright.")
BHAIRAV = Row("BHAIRAV - indian", "", [0, 1, 4, 5, 7, 8, 11],
              description="The morning raga of Hindustani music: a "
                          "major-coloured scale with flattened second and "
                          "sixth, serene and devotional.")

# Major blues: needs literal labels because the position rule would call
# its natural third a flat four; closes on the octave itself.
MAJOR_BLUES = Row("MAJOR BLUES SCALE", "",
                  [0, 2, 3, 4, 7, 9, 11, 12],
                  labels=["1", "2", "b3", "3", "5", "6", "7", "8"],
                  description="Major with a blue note: the major "
                              "pentatonic plus the flattened third, the "
                              "sunny side of the blues.")

# The two octatonic (eight-note diminished) scales.  Both contain adjacent
# semitone pairs, hence the literal labels; they close on the octave.
OCTATONIC_WHOLE_HALF = Row("OCTATONIC - whole-half diminished", "",
                           [0, 2, 3, 5, 6, 8, 9, 11, 12],
                           labels=["1", "2", "b3", "4", "b5", "b6", "6", "7",
                                   "8"],
                           description="Alternating whole and half tones: "
                                       "the octatonic scale that opens "
                                       "with a whole tone, dramatic and "
                                       "ambiguous.")
OCTATONIC_HALF_WHOLE = Row("OCTATONIC - half-whole diminished", "",
                           [0, 1, 3, 4, 6, 7, 9, 10, 12],
                           labels=["1", "b2", "b3", "3", "#4", "5", "6", "b7",
                                   "8"],
                           description="Alternating half and whole tones: "
                                       "the octatonic scale that opens "
                                       "with a semitone, the jazz favourite "
                                       "over diminished chords.")

# Japanese & Russian pentatonics / six-note scales: literal labels (the
# position rule assumes seven diatonic degrees) and an explicit octave.
HIRAJOSHI = Row("HIRAJOSHI - japanese", "", [0, 2, 3, 7, 8, 12],
                labels=["1", "2", "b3", "5", "b6", "8"],
                description="The Japanese flat scale: minor pentatonic "
                            "without the fourth, cool and reflective.")
IN_SCALE = Row("IN - japanese insen", "", [0, 1, 5, 7, 10, 12],
               labels=["1", "b2", "4", "5", "b7", "8"],
               description="Insen: the Japanese scale of shamisen music, "
                           "a tense pentatonic with a flattened second.")
PROMETHEUS = Row("PROMETHEUS - scriabin mystic chord", "",
                 [0, 2, 4, 6, 9, 10, 12],
                 labels=["1", "2", "3", "#4", "6", "b7", "8"],
                 description="Scriabin's mystic chord: stacked on "
                             "augmented triads, the hovering sound of The "
                             "Poem of Fire.")

# Indian raga.  Seven-note rows carry no literal labels: the position rule
# yields exactly these degree names (1 b2 b3 #4 5 b6 7) and row_cells adds
# the octave repeat, same treatment as BHAIRAV below.
TODI = Row("TODI - indian", "", [0, 1, 3, 6, 7, 8, 11],
           description="Todi: the quintessential morning raga, tense from "
                       "its flattened second and sixth against the "
                       "augmented fourth.")

# Messiaen's modes of limited transposition.  Mode 1 is the whole-tone scale
# and mode 2 is the octatonic (both already exist above as WHOLE_TONE and the
# two OCTATONIC rows); these are modes three through seven, each closed on
# the octave with literal labels.
MESSIAEN_3 = Row("MESSIAEN MODE THREE - tcherepnin", "",
                 [0, 2, 3, 4, 6, 7, 8, 10, 11, 12],
                 labels=["1", "2", "b3", "3", "#4", "5", "b6", "b7", "7",
                         "8"],
                 description="Messiaen's mode three: a nine-note symmetric "
                             "scale, transposable only four times before it "
                             "repeats.")
MESSIAEN_4 = Row("MESSIAEN MODE FOUR", "",
                 [0, 1, 2, 5, 6, 7, 8, 11, 12],
                 labels=["1", "b2", "2", "4", "#4", "5", "b6", "7", "8"],
                 description="Messiaen's mode four: an eight-note symmetric "
                             "scale, transposable only six times.")
MESSIAEN_5 = Row("MESSIAEN MODE FIVE", "",
                 [0, 1, 5, 6, 7, 11, 12],
                 labels=["1", "b2", "4", "#4", "5", "7", "8"],
                 description="Messiaen's mode five: a six-note symmetric "
                             "scale, transposable only six times.")
MESSIAEN_6 = Row("MESSIAEN MODE SIX", "",
                 [0, 2, 4, 5, 6, 8, 10, 11, 12],
                 labels=["1", "2", "3", "4", "#4", "b6", "b7", "7", "8"],
                 description="Messiaen's mode six: an eight-note symmetric "
                             "scale, transposable only six times.")
MESSIAEN_7 = Row("MESSIAEN MODE SEVEN", "",
                 [0, 1, 2, 3, 5, 6, 7, 8, 9, 11, 12],
                 labels=["1", "b2", "2", "b3", "4", "#4", "5", "b6", "6",
                         "7", "8"],
                 description="Messiaen's mode seven: a ten-note symmetric "
                             "scale, transposable only six times, the "
                             "largest of the seven modes.")

# Cultural scales: traditional scales of Japan, Indonesia, India and the
# Jewish diaspora.  All use literal labels (the position rule assumes seven
# diatonic degrees) and close on the octave.
YO = Row("YO - japanese", "", [0, 2, 5, 7, 9, 12],
         labels=["1", "2", "4", "5", "6", "8"],
         description="Yo: the bright Japanese folk scale, a pentatonic "
                     "built on fourths and seconds with no semitones.")
IWATO = Row("IWATO - japanese rock-cave", "", [0, 1, 5, 6, 10, 12],
            labels=["1", "b2", "4", "b5", "b7", "8"],
            description="Iwato: the rock-cave scale of Japanese folk and "
                        "bugaku music, dark and exotic.")
KUMOI = Row("KUMOI-JOSHI - japanese cloud", "", [0, 1, 5, 7, 8, 12],
            labels=["1", "b2", "4", "5", "b6", "8"],
            description="Kumoi-joshi: the cloud-woman scale, a wistful "
                        "Japanese pentatonic with a flattened second.")
RYUKYU = Row("RYUKYU - okinawan sanshin", "", [0, 4, 5, 7, 11, 12],
             labels=["1", "3", "4", "5", "7", "8"],
             description="Ryukyu: the Okinawan scale of the sanshin, "
                         "bright and resolved, with a major seventh.")

SLENDRO = Row("SLENDRO - indonesian gamelan", "", [0, 2, 5, 7, 10, 12],
              labels=["1", "2", "4", "5", "b7", "8"],
              description="Slendro: the five-note gamelan scale of Java "
                          "and Bali, with near-even steps.")
PELOG = Row("PELOG - indonesian gamelan", "",
            [0, 1, 3, 5, 7, 8, 10, 12],
            labels=["1", "b2", "b3", "4", "5", "b6", "b7", "8"],
            description="Pelog: the seven-note gamelan scale with unequal "
                        "steps, its modes named by colour.")

BHAIRAVI = Row("BHAIRAVI - indian sindhu bhairavi", "",
               [0, 1, 3, 5, 7, 8, 10, 12],
               labels=["1", "b2", "b3", "4", "5", "b6", "b7", "8"],
               description="Bhairavi: the most common thaat of Hindustani "
                           "music, minor with flattened second and "
                           "seventh, parent of the kafi family.")
# Raag Marwa, the sunset raga, omits Pa; this is the six-note raga form
# (the seven-note thaat parent would add offset 7).  Howlett's jazz gloss:
# "Lydian mode with a flat second and no fifth".
MARVA = Row("MARVA - indian sunset raga", "", [0, 1, 4, 6, 9, 11, 12],
            labels=["1", "b2", "3", "#4", "6", "7", "8"],
            description="Marwa: the sunset raga, a Lydian-coloured scale "
                        "with a flattened second and no fifth.")
PURVI = Row("PURVI - indian dusk", "", [0, 1, 4, 6, 7, 8, 11, 12],
            labels=["1", "b2", "3", "#4", "5", "b6", "7", "8"],
            description="Purvi: the dusk raga, a major-coloured scale with "
                        "flattened second and sixth.")
KAFI = Row("KAFI - indian dorian shape", "",
           [0, 2, 3, 5, 7, 9, 10, 12],
           labels=["1", "2", "b3", "4", "5", "6", "b7", "8"],
           description="Kafi: the natural-minor-shaped raga of Hindustani "
                       "folk music, with a flattened second.")
ASAVARI = Row("ASAVARI - indian natural minor shape", "",
              [0, 2, 3, 5, 7, 8, 10, 12],
              labels=["1", "2", "b3", "4", "5", "b6", "b7", "8"],
              description="Asavari: the natural minor of Hindustani music, "
                          "the asava thaat's parent scale.")

AHAVA_RABBA = Row("AHAVA RABBHA - jewish klezmer", "",
                  [0, 1, 4, 5, 7, 8, 10, 12],
                  labels=["1", "b2", "3", "4", "5", "b6", "b7", "8"],
                  description="Ahava rabbha ('great love'): the Klezmer "
                              "mode with a flattened second, yearning and "
                              "ornate.")

# Bottom half: chords on the key's tonic.  Labels are literal (constant in
# every key); offsets are semitones from the root.
CHORDS = [
    Row("MAJOR TRIAD", "", [0, 4, 7], labels=["1", "3", "5"],
        description="Root, major third and perfect fifth: the consonant "
                    "foundation of tonal music."),
    Row("SEVENTH CHORD - Dominant Seventh", "", [0, 4, 7, 10],
        labels=["1", "3", "5", "b7"],
        description="The dominant seventh: tense and bluesy, the engine of "
                    "harmonic resolution."),
    Row("MAJOR SEVENTH CHORD - Major Seventh - maj7", "", [0, 4, 7, 11],
        labels=["1", "3", "5", "7"],
        description="Root, major third, fifth and major seventh: warm, "
                    "rich, softly resolved."),
    Row("SIXTH CHORD - Major Sixth", "", [0, 4, 7, 9],
        labels=["1", "3", "5", "6"]),
    Row("SUSPENDED SECOND CHORD - sus2", "", [0, 2, 7], labels=["1", "2", "5"]),
    Row("SUSPENDED FOURTH CHORD - sus4", "", [0, 5, 7], labels=["1", "4", "5"]),
    Row("SEVENTH SUSPENDED FOURTH CHORD - 7sus4", "", [0, 5, 7, 10],
        labels=["1", "4", "5", "b7"]),
    Row("NINTH CHORD - 9", "", [0, 4, 7, 10, 14],
        labels=["1", "3", "5", "b7", "9"]),
    Row("MAJOR NINTH CHORD - maj9", "", [0, 4, 7, 11, 14],
        labels=["1", "3", "5", "7", "9"]),
    Row("ADDED NINTH CHORD - add9", "", [0, 4, 7, 14],
        labels=["1", "3", "5", "9"]),
    Row("ADDED FLAT NINTH CHORD - addb9", "", [0, 4, 7, 13],
        labels=["1", "3", "5", "b9"]),
    Row("ADDED SHARP NINTH CHORD - adds9", "", [0, 4, 7, 15],
        labels=["1", "3", "5", "#9"]),
    Row("ELEVENTH CHORD - 11", "", [0, 7, 10, 14, 17],
        labels=["1", "5", "b7", "9", "11"]),
    Row("THIRTEENTH CHORD - 13", "", [0, 4, 7, 10, 14, 21],
        labels=["1", "3", "5", "b7", "9", "13"]),
    Row("AUGMENTED TRIAD", "", [0, 4, 8], labels=["1", "3", "#5"],
        description="Three major thirds: symmetric and hovering, with no "
                    "single centre of gravity."),
    Row("AUGMENTED MAJOR SEVENTH CHORD - Maj7#5", "", [0, 4, 8, 11],
        labels=["1", "3", "#5", "7"]),
    Row("MINOR TRIAD", "", [0, 3, 7], labels=["1", "b3", "5"],
        description="Root, minor third and perfect fifth: the consonant "
                    "foundation in a darker colour."),
    Row("DIMINISHED TRIAD", "", [0, 3, 6], labels=["1", "b3", "b5"],
        description="Two stacked minor thirds: the tense, ambiguous chord "
                    "of diminished harmony."),
    Row("DIMINISHED SEVENTH CHORD - dim7", "", [0, 3, 6, 9],
        labels=["1", "b3", "b5", "bb7"],
        description="Four stacked minor thirds: perfectly symmetric, able "
                    "to resolve in four directions."),
    Row("MINOR SEVENTH CHORD - m7", "", [0, 3, 7, 10],
        labels=["1", "b3", "5", "b7"],
        description="Root, minor third, fifth and minor seventh: the "
                    "mellow jazz staple."),
    Row("MINOR MAJOR SEVENTH CHORD - Mmaj7", "", [0, 3, 7, 11],
        labels=["1", "b3", "5", "7"]),
    Row("MINOR SIXTH CHORD - m6", "", [0, 3, 7, 9],
        labels=["1", "b3", "5", "6"]),
    Row("MINOR SIXTH ADDED-NINTH CHORD - m6/9", "", [0, 3, 7, 9, 14],
        labels=["1", "b3", "5", "6", "9"]),
    Row("MINOR SEVENTH FLAT FIFTH - m7b5 - half-diminished", "", [0, 3, 6, 10],
        labels=["1", "b3", "b5", "b7"]),
    Row("SEVENTH FLAT FIFTH CHORD - 7b5", "", [0, 4, 6, 10],
        labels=["1", "3", "b5", "b7"]),
    Row("SEVENTH SHARP FIFTH CHORD - 7#5", "", [0, 4, 8, 10],
        labels=["1", "3", "#5", "b7"]),
    Row("MINOR NINTH CHORD - m9", "", [0, 3, 7, 10, 14],
        labels=["1", "b3", "5", "b7", "9"]),
    Row("MAJOR SIXTH ADDED-NINTH CHORD - 6/9", "", [0, 4, 7, 9, 14],
        labels=["1", "3", "5", "6", "9"]),
    Row("SEVENTH SHARP NINTH CHORD - 7#9", "", [0, 4, 7, 10, 15],
        labels=["1", "3", "5", "b7", "#9"]),
    Row("SEVENTH FLAT NINTH CHORD - 7b9", "", [0, 4, 7, 10, 13],
        labels=["1", "3", "5", "b7", "b9"]),
]


# -- intervals, inversions and comparison ------------------------------------

#: Conventional names for simple intervals, 0-12 semitones.  Used by the
#: interval-identification quiz and the comparison panel's explanations.
#: Compound intervals are named "octave(s) + X" by :func:`interval_name`.
INTERVAL_NAMES: dict[int, str] = {
    0: "unison", 1: "minor second", 2: "major second", 3: "minor third",
    4: "major third", 5: "perfect fourth", 6: "tritone", 7: "perfect fifth",
    8: "minor sixth", 9: "major sixth", 10: "minor seventh",
    11: "major seventh", 12: "octave",
}


def interval_name(semitones: int) -> str:
    """Name a semitone distance the way theory names it.

    0-12 semitones take their conventional name (``7 -> "perfect fifth"``);
    anything wider is reported as ``"N octaves + X"`` (``19 -> "1 octave +
    major seventh"``).  Negative distances fall back to "N semitones" so a
    stray call never crashes the quiz.
    """
    if semitones in INTERVAL_NAMES:
        return INTERVAL_NAMES[semitones]
    if semitones < 0:
        return f"{semitones} semitones"
    octaves, rest = divmod(semitones, 12)
    base = INTERVAL_NAMES.get(rest, f"{rest} semitones")
    word = "octave" if octaves == 1 else "octaves"
    return f"{octaves} {word} + {base}"


def chord_inversions(pattern: Sequence[int]) -> list[tuple[int, ...]]:
    """Root position first, then one entry per inversion.

    Inversion *k* takes ``pattern[k]`` as the bass and stacks the remaining
    members above it in close position (each raised octaves as needed to
    stay above the bass).  A triad yields three positions, a seventh chord
    four.  Symmetric chords (dim7, augmented) yield the same *shape*, but
    the bass still moves, which is exactly what lets them resolve in four
    directions.  An empty pattern yields no inversions.
    """
    pat = tuple(pattern)
    n = len(pat)
    inversions: list[tuple[int, ...]] = []
    for k in range(n):
        inv = [pat[k]]
        for j in range(1, n):
            v = pat[(k + j) % n]
            while v <= inv[-1]:
                v += 12
            inv.append(v)
        inversions.append(tuple(inv))
    return inversions


@dataclass(frozen=True, slots=True)
class Comparison:
    """The result of comparing two structures.

    Notes are compared by *pitch class* (C\u266f and D\u266d are the same
    sound), so ``common`` / ``a_only`` / ``b_only`` carry A's (resp. B's)
    spelling for display.  ``semitone_diffs`` lists, per aligned degree, the two
    patterns' semitone values; ``spelling_diffs`` lists the two structures'
    spellings where they differ, keeping pitch-class equivalence and
    theoretical spelling as separate concepts.
    """

    common: tuple[Note, ...]
    a_only: tuple[Note, ...]
    b_only: tuple[Note, ...]
    semitone_diffs: tuple[tuple[int, int, int], ...]
    spelling_diffs: tuple[tuple[int, str, str], ...]


def compare_rows(a: Row, b: Row, root_a: Note, root_b: Note) -> Comparison:
    """Compare two structures rooted at *root_a* / *root_b*.

    Degrees are aligned by position: semitone and spelling differences are
    reported for every degree index present in *both* patterns.  Notes are
    grouped by pitch class, so an enharmonic match (C\u266f vs D\u266d) counts
    as a shared note while its two spellings are also reported as a
    spelling difference.  All calculations go through :func:`spell`, so the
    comparison never invents a definition of its own.
    """
    notes_a = spell(root_a, a.pattern)
    notes_b = spell(root_b, b.pattern)
    pcs_a = {n.pc for n in notes_a}
    pcs_b = {n.pc for n in notes_b}
    common = tuple(n for n in notes_a if n.pc in pcs_b)
    a_only = tuple(n for n in notes_a if n.pc not in pcs_b)
    b_only = tuple(n for n in notes_b if n.pc not in pcs_a)
    shared = min(len(notes_a), len(notes_b))
    semitone_diffs = tuple(
        (i, a.pattern[i], b.pattern[i])
        for i in range(shared) if a.pattern[i] != b.pattern[i])
    spelling_diffs = tuple(
        (i, notes_a[i].name, notes_b[i].name)
        for i in range(shared) if notes_a[i].name != notes_b[i].name)
    return Comparison(common, a_only, b_only, semitone_diffs, spelling_diffs)


# -- cell computation ---------------------------------------------------------

class Cell:
    """One box on the track.

    ``halves`` is a list of glyph stacks: normally one half holding either a
    single spelling or a sharp-over-flat stack; a split cell has two halves
    separated by a divider, each with its own label.  ``labels`` matches
    ``halves`` element-for-element.  ``offset`` is the cell's position in
    semitones from the row's root; the GUI places chips proportionally.
    """

    __slots__ = ("halves", "labels", "offset")

    def __init__(self, halves: list[list[str]], labels: list[str],
                 offset: int):
        self.halves = halves
        self.labels = labels
        self.offset = offset

    @property
    def split(self) -> bool:
        return len(self.halves) > 1

    def __repr__(self) -> str:
        return f"Cell({self.halves}, {self.labels})"


def _glyphs_for(note: Note) -> list[str]:
    """Glyph stack for one note, derived from its pitch class alone.

    A natural pitch renders as a single letter; anything else stacks the two
    spellings with the sharp on top (G# over Ab, A# over Bb, ...).  This is
    why subset rows (chords, pentatonics) can ignore positional letters:
    the stack always shows both enharmonic names.
    """
    for letter, semi in SEMITONES.items():
        if semi % 12 == note.pc:
            return [letter]                      # natural pitch -> single glyph
    return [note.sharp_name, note.flat_name]     # accidental -> sharp on top


def _label_for(pattern: Sequence[int], i: int) -> str:
    """Degree label via the position rule: acc(i) = P[i] - MAJOR[i]."""
    base = ["1", "2", "3", "4", "5", "6", "7"][i] if i < 7 else "8"
    acc = pattern[i] - MAJOR[i]
    return base + ACC_SYMBOLS[acc] if acc else base


def has_octave_repeat(row: Row) -> bool:
    """True when a row closes with an automatic octave repeat.

    Scale rows (those without literal labels and with at most seven
    degrees) get the tonic an octave up appended, so every scale sounds
    and draws closed.  Rows that carry literal labels (chords, pentatonics,
    blues, octatonics, …) already close on the octave themselves and are
    excluded.  The GUI's playback and highlight code consults this same
    predicate, so the drawn chips and the sounded notes can never drift
    apart."""
    return row.labels is None and len(row.pattern) <= 7


def row_cells(row: Row, root: Note) -> list[Cell]:
    """Compute the boxes for *row* rooted at *root*, including the octave
    repeat cell that closes every scale row."""
    pattern = list(row.pattern)
    if not pattern:                            # empty chord rows (dim7 quirk)
        return []
    notes = spell(root, pattern)
    if row.labels is not None:                 # copy: rows store tuples
        labels = list(row.labels)
    else:
        labels = [_label_for(pattern, i) for i in range(len(pattern))]

    if has_octave_repeat(row):
        notes.append(Note(root.letter, root.acc))   # octave repeat, one up
        labels.append("8")

    cells: list[Cell] = []
    i = 0
    while i < len(notes):
        halves = [_glyphs_for(notes[i])]
        cell_labels = [labels[i]]
        # The cell sits at its FIRST note's semitone position, captured
        # before any merge advances ``i``, so a split cell spans exactly the
        # two positions it shows (e.g. E|F -> offset 4, halves at X(4)/X(5)).
        offset = pattern[i] if i < len(pattern) else 12   # octave repeat
        # Split cell: merge the next degree when it is a semitone above.
        if i + 1 < len(notes) and (notes[i + 1].pc - notes[i].pc) % 12 == 1:
            halves.append(_glyphs_for(notes[i + 1]))
            cell_labels.append(labels[i + 1])
            i += 1
        cells.append(Cell(halves, cell_labels, offset))
        i += 1
    return cells


def _root_at(key: Key, degree: int, semi: int | None = None) -> Note:
    """Root note for the row built on *degree* of *key*'s major scale: the
    letter *degree* steps above the tonic, spelled diatonically, with
    whatever accidental makes that letter sound at
    ``key.tonic.pc + semi`` (``MAJOR[degree]`` by default).

    The accidental is mapped into [-6..+5] exactly like :func:`spell` and
    deliberately NOT clamped to the display range: clamping would silently
    change the pitch class of an exotic theoretical spelling (a clamped
    ``C♭♭`` sounds as ``C♭``), and the GUI renders every note from its
    pitch class alone anyway.  Diatonic spelling keeps the twelve catalogue
    keys within [-1..+1] regardless.
    """
    start = LETTERS.index(key.tonic.letter)
    letter = LETTERS[(start + degree) % 7]
    acc = (key.tonic.pc + (MAJOR[degree] if semi is None else semi)
           - SEMITONES[letter]) % 12
    if acc > 6:
        acc -= 12
    return Note(letter, acc)


def _mode_root(key: Key, row: Row) -> Note:
    """Root note for a left-column mode row (degree = its position)."""
    return _root_at(key, MODE_ROWS.index(row))


def harmonic_roots(key: Key) -> list[Note]:
    """Roots of the seven harmonic-minor modes: degrees 6,7,1,2,3,4 of the
    major key plus its *raised* 5th.  The harmonic minor is exactly the major
    scale with a semitone-raised 5th (G -> G# in C major), so its seven modes
    root on those seven pitches."""
    roots = [_mode_root(key, MODE_ROWS[i]) for i in (5, 6, 0, 1, 2, 3)]
    fifth = _mode_root(key, MODE_ROWS[4])
    roots.append(Note(fifth.letter, fifth.acc + 1))
    return roots


def frame_rows(key: Key) -> list[tuple[Row, Note]]:
    """Every (row, root) pair for one frame, in the order they are drawn."""
    pairs: list[tuple[Row, Note]] = []
    for row in MODE_ROWS:
        pairs.append((row, _mode_root(key, row)))
    pairs.append((PROGRESSION, key.tonic))
    pairs.append((MAJOR_PENTATONIC, key.tonic))
    pairs.append((MINOR_PENTATONIC, _root_at(key, 5)))   # relative minor
    # Centre rows.
    pairs.append((MELODIC_MINOR, _root_at(key, 3)))      # degree 4
    pairs.append((WHOLE_TONE, _root_at(key, 5, semi=8)))  # major 3rd below
    dim_root = _mode_root(key, MODE_ROWS[1])       # degree 2 of the major key
    pairs.append((DIMINISHED, dim_root))
    # Blues & chromatic and world scales: built on the tonic.
    pairs.append((BLUES, key.tonic))
    pairs.append((CHROMATIC, key.tonic))
    pairs.append((DOUBLE_HARMONIC, key.tonic))
    pairs.append((HUNGARIAN_MINOR, key.tonic))
    pairs.append((BEBOP_MAJOR, key.tonic))
    pairs.append((BEBOP_DOMINANT, key.tonic))
    pairs.append((BEBOP_MELODIC_MINOR, key.tonic))
    # Melodic-minor modes & jazz.
    pairs.append((LYDIAN_AUGMENTED, key.tonic))
    pairs.append((LYDIAN_DOMINANT, key.tonic))
    pairs.append((MIXOLYDIAN_FLAT6, key.tonic))
    pairs.append((ALTERED, key.tonic))
    # Classical & world scales.
    pairs.append((HARMONIC_MAJOR, key.tonic))
    pairs.append((NEAPOLITAN_MAJOR, key.tonic))
    pairs.append((NEAPOLITAN_MINOR, key.tonic))
    pairs.append((ROMANIAN_MINOR, key.tonic))
    pairs.append((ENIGMATIC, key.tonic))
    pairs.append((HUNGARIAN_MAJOR, key.tonic))
    pairs.append((BHAIRAV, key.tonic))
    # Blues & octatonic.
    pairs.append((MAJOR_BLUES, key.tonic))
    pairs.append((OCTATONIC_WHOLE_HALF, key.tonic))
    pairs.append((OCTATONIC_HALF_WHOLE, key.tonic))
    # Japanese / Russian / Indian.
    pairs.append((HIRAJOSHI, key.tonic))
    pairs.append((IN_SCALE, key.tonic))
    pairs.append((PROMETHEUS, key.tonic))
    pairs.append((TODI, key.tonic))
    # Cultural scales: Japan.
    pairs.append((YO, key.tonic))
    pairs.append((IWATO, key.tonic))
    pairs.append((KUMOI, key.tonic))
    pairs.append((RYUKYU, key.tonic))
    # Indonesia (gamelan).
    pairs.append((SLENDRO, key.tonic))
    pairs.append((PELOG, key.tonic))
    # India: the remaining thaat parents.
    pairs.append((BHAIRAVI, key.tonic))
    pairs.append((MARVA, key.tonic))
    pairs.append((PURVI, key.tonic))
    pairs.append((KAFI, key.tonic))
    pairs.append((ASAVARI, key.tonic))
    # Jewish / klezmer.
    pairs.append((AHAVA_RABBA, key.tonic))
    # Messiaen's modes of limited transposition (3-7).
    pairs.append((MESSIAEN_3, key.tonic))
    pairs.append((MESSIAEN_4, key.tonic))
    pairs.append((MESSIAEN_5, key.tonic))
    pairs.append((MESSIAEN_6, key.tonic))
    pairs.append((MESSIAEN_7, key.tonic))
    # Right column: the seven modes of the relative minor's harmonic minor
    # scale.  Roots are the major key's degrees starting at degree 6; each
    # row is spelled from its own root with its own pattern.
    for row, root in zip(HARMONIC_ROWS, harmonic_roots(key), strict=True):
        pairs.append((row, root))
    # Bottom half: chords on the tonic.
    for row in CHORDS:
        pairs.append((row, key.tonic))
    return pairs


if __name__ == "__main__":
    # Quick self-check for the C major frame.
    c = KEYS[3]
    for row, root in frame_rows(c):
        cells = row_cells(row, root)
        parts = []
        for cell in cells:
            halves = "/".join("|".join(h) for h in cell.halves)
            parts.append(f"[{halves}]({','.join(cell.labels)})")
        print(f"{row.prefix:>4} {root.name:<5} " + "  ".join(parts))
