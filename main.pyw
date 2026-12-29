"""Musical Slide Rule: a minimal customtkinter GUI over the model in music.py.

Layout:
* **Header**: app title, key signature readout, an *octave* picker whose
  entries name the key's tonic at each octave (``C2`` … ``C6``) instead of
  showing a bare number, the language picker, and the *key slider*: a
  physical-looking rule with one notch per key whose knob you drag, click
  or scroll to change key.  It reads like a keyboard row (A♭3 up to A♭4),
  so sliding left lowers the pitch and sliding right raises it, with B♭
  and B sitting just below C, and every move glides between notches on eased
  frames instead of snapping.  The **◉** button beside ☰ swaps the main
  panel for a *circle of keys*: the twelve keys as a clickable wheel that
  retunes the rule when a node is clicked, the header knob gliding there
  like a slider drag.  A picker above the wheel switches between the three
  circles: **Circle of 5ths** (C at twelve o'clock, clockwise by fifths),
  **Circle of 4ths** (the mirror: clockwise by fourths, F at the top) and
  **Circle of minors** (each node labelled with the key's relative minor).
* **Sidebar**: every scale and chord grouped into sections; click an item to
  open it.  Selected items are tinted with the accent colour.  Wheel
  scrolling adds momentum that coasts to rest over ~60 fps frames
  instead of jumping per event, so fast spins stay smooth.
  A search box at its top filters the list live (Enter jumps to the first
  match).  The ☰ button (or ``Ctrl+B``) hides/shows it;
  ``Ctrl+F`` jumps straight to its search box.
* **Main panel**: the selected row as an actual slide rule: a horizontal
  track whose note chips sit at positions proportional to their semitone
  distance from the root (intervals are visible), with tick marks along the
  top edge, the root chip tinted with the accent colour, and degree labels
  underneath.  The whole row is fitted to the window and centred: big
  chips, no dragging needed.  Clicking a chip plucks that note.

Keyboard: ``Up`` / ``Down`` move through scales & chords, ``Left`` / ``Right``
change the key, ``Space`` plays/pauses the selected row, number keys pluck
individual notes (``1`` = first note … ``0`` = tenth), ``Ctrl+B`` toggles the
sidebar and ``Ctrl+F`` jumps to search.  Everything on screen is derived from
:mod:`music` at run time.

The **?** button beside ◉ switches to quiz mode: the browsing sidebar
and the key rule fold away and a centred **question card** takes over the
window, with the pool picker and live score in its header,
a big ▶ Listen button at its heart (silent until pressed, or ``Space``),
and four numbered options beneath (number keys ``1``–``4`` also answer).  A dropdown switches the
question pool between the basic scales (**Simple**), every scale
(**Advanced**), strummed chords (**Chords**, whose strum speed a slider
slows or quickens) and the key a major scale is rooted in (**Key**).
**Exit quiz** (or the header's ? button) restores the browsing view.
Right answers chime a short two-note jingle and misses bonk; a miss
resets the streak, and the best run is kept as a high score beside the
live score.

The ▶ button next to a row's title plays that scale (or chord)
(:mod:`winsound` on Windows, :mod:`sounddevice` elsewhere), highlighting each
note chip as it sounds; a slider at the right of that row sets its
speed (playback speed, 0.5× to 2×, on scale rows and strum speed in ms on
chord rows), so every row carries exactly one slider; click again to stop.  Two more toggles
sit beside ▶: **↕** plays the row up *and back down* (how scales are
actually practised), and **⟳** loops the row until stopped.  Chord rows
strum: notes sweep in strum-speed steps (default ~100 ms, adjustable; chord
rows and the chord quiz share one speed) instead of arpeggiating one by one.
Clicking any chip on the track plucks just that note and lights it while it
rings.
"""
from __future__ import annotations

import contextlib
import math
import os
import random
import re
import sys
import time
import tkinter as tk
from array import array
from tkinter import filedialog
from typing import Literal

import customtkinter as ctk
from PIL import Image, ImageDraw, ImageFont

import audio
import i18n
import midi
import music

S = i18n.STRINGS            # UI strings for the detected system language

SEMI_PX = 64          # max pixels per semitone; dense rows shrink to fit
TRACK_PAD = 46        # breathing room kept at both ends of a fitted row
CHIP_HH = 34          # chip half-height (px); notes are deliberately big

SAMPLE_RATE = audio.SAMPLE_RATE   # Hz for the synthesised playback buffers
NOTE_DUR = 0.42        # seconds per note when playing a row (pluck ring-out)
NOTE_GAP = 0.05        # silence between notes
PLAY_LEAD_MS = 60      # highlights trail the audible onset by this much
STRUM_S = 0.10         # seconds between chord-note onsets when strumming
#                        (60 ms read as one blur; 100 ms keeps every
#                        strummed note audible while still strumming)

# UI animation: colour changes glide instead of snapping, so clicking
# around (selecting rows, flipping toggles, answering) feels smooth.
ANIM_MS = 140          # duration of one colour transition
ANIM_STEP_MS = 16      # tween frame interval (~60 fps)
SCROLL_IMPULSE = 28.0  # wheel impulse per 120 delta, per px of canvas
SCROLL_FRICTION = 0.52 # wheel-momentum kept per frame (~9 px per notch)
SCROLL_V_MAX = 0.08    # wheel-velocity cap (canvas fractions per frame)


class WheelMomentum:
    """Wheel-scroll state for one list: the current velocity plus the
    pending glide frame.  Every scrollable list in the app (the sidebar
    and the compare dropdown's list) runs the same :func:`wheel_impulse`
    and :func:`animate_wheel` machinery on its own instance, so they all
    move at exactly the same speed.
    """

    def __init__(self) -> None:
        self.vel = 0.0                  # fraction of the list per frame
        self.anim: str | None = None    # pending glide frame id


def wheel_impulse(cv: tk.Canvas, mo: WheelMomentum, delta: int) -> None:
    """Add one wheel notch's impulse to *mo* and let momentum carry the
    list on *cv* to rest.  ``delta`` is negative when scrolling down and
    the impulse moves with it; a sub-pixel impulse accumulates in the
    float velocity, so high-resolution wheels stay precise."""
    top, bottom = cv.yview()
    if bottom - top >= 1.0:
        return                            # everything already fits
    h = max(1, cv.winfo_height())
    vel = mo.vel - delta / SCROLL_IMPULSE / h
    mo.vel = max(-SCROLL_V_MAX, min(SCROLL_V_MAX, vel))
    animate_wheel(cv, mo)


def animate_wheel(cv: tk.Canvas, mo: WheelMomentum) -> None:
    """Integrate wheel momentum at ~60 fps: every frame moves the list by
    the current velocity, then decays it by :data:`SCROLL_FRICTION` so a
    spin coasts to rest instead of stopping dead.  Each frame re-lays out
    every child widget once, which is what keeps the list crisp during
    fast spins."""
    if mo.anim is not None:
        return                            # a glide is already running
    # Seed the glide's position from the canvas once, then integrate it
    # internally.  Reading the position back from the canvas on every
    # frame looks symmetric but is not: X11's canvas can report the old
    # position right after a yview_moveto, which collapses the coast.
    top = cv.yview()[0]

    def tick() -> None:
        mo.anim = None
        nonlocal top
        _, bottom = cv.yview()
        span = bottom - top
        if span >= 1.0:
            mo.vel = 0.0
            return                        # list shrank to fit: nothing to do
        vel = mo.vel
        nxt = vel * SCROLL_FRICTION
        if abs(nxt) < 0.0005:
            # Last frame: spend the unspent tail now and come to rest,
            # so the coast always covers the full vel/(1-friction)
            # distance.
            cur = top + vel + nxt / (1.0 - SCROLL_FRICTION)
            mo.vel = 0.0
        else:
            cur = top + vel
            mo.vel = nxt
        if cur <= 0.0 or cur >= 1.0 - span:   # hit an end: stop dead
            cur = min(max(cur, 0.0), 1.0 - span)
            mo.vel = 0.0
        top = cur
        cv.yview_moveto(cur)
        if abs(mo.vel) >= 0.0005:
            mo.anim = cv.after(ANIM_STEP_MS, tick)

    mo.anim = cv.after(ANIM_STEP_MS, tick)

# UI spacing rhythm: every structural pad in the app is one of these two,
# so all screens share the same rhythm instead of per-screen guesses: the
# panel inset (how far header / main / quiz content sits from the window
# edge) and the gap between distinct header controls (the readout versus
# the pickers beside it).
PAD_PANEL = 24     # side inset of header, main panel and quiz content
PAD_GROUP = 14     # gap between distinct controls in the header
PAD_ICON = 8       # gap between the header's icon buttons: one even
                   # rhythm across all five, never per-button guesses

# Quiz mode pools.  "Simple" quizzes just the basic scales: the major and
# natural minor scales and their pentatonics.  "Advanced" draws on every
# cultural, world, Messiaen and other uncommon scale as well.
SIMPLE_ROWS = (music.MODE_ROWS[0], music.MODE_ROWS[5],   # major & natural minor
               music.MAJOR_PENTATONIC, music.MINOR_PENTATONIC)

# The chord-quiz pool: basic triads and sevenths, strummed instead of
# arpeggiated (matched by title, since the chord rows are inline literals).
CHORD_QUIZ_TITLES = ("MAJOR TRIAD", "MINOR TRIAD", "DIMINISHED TRIAD",
                     "AUGMENTED TRIAD", "SEVENTH CHORD - Dominant Seventh",
                     "MAJOR SEVENTH CHORD - Major Seventh - maj7",
                     "MINOR SEVENTH CHORD - m7")
LOOP_PAUSE_MS = 400    # breath between looped repetitions

# Chord codes that must keep their lowercase form after title-casing.
_CODES = ("Sus4", "Sus2", "7Sus4", "Add9", "Addb9", "Adds9",
          "Dim7", "Maj7", "Maj7#5", "Maj9")

# Relative-minor names for the circle of fifths' inner ring: the minor key
# sharing each major key's signature (C → Am, G → Em, …).  Keyed by pitch
# class; display-only, so the conventional spellings are enough.
_REL_MINOR = {0: "Am", 7: "Em", 2: "Bm", 9: "F♯m", 4: "C♯m", 11: "G♯m",
              6: "D♯m", 1: "B♭m", 8: "Fm", 3: "Cm", 10: "Gm", 5: "Dm"}


def pretty_title(row: music.Row) -> str:
    """ALL-CAPS row title -> readable Title Case, keeping chord codes like
    ``m7``, ``7b5`` or ``sus4`` in their conventional casing."""
    def fix(word: str) -> str:
        if (re.match(r"^[Mm]\d", word) or re.match(r"^\d[bB]", word)
                or word in _CODES):
            return word.lower()
        return word
    return " ".join(fix(w) for w in row.title.rstrip("-").strip().title().split(" "))


class _NamedOption:
    """A quiz option that is a *name*, not a Row or a Key: an interval
    name, a note name or a note-name set.  Wrapping it keeps
    :meth:`SlideRuleApp._option_name` and the identity-based answer
    scoring working for every quiz mode."""

    __slots__ = ("name",)

    def __init__(self, name: str) -> None:
        self.name = name

    def __repr__(self) -> str:
        return f"_NamedOption({self.name!r})"


# Conventional chromatic spellings for the note quiz: (letter, accidental)
# per pitch class, sharps above the naturals (the app's glyph convention:
# a single sharp renders as ``#``).
_CHROMATIC = (("C", 0), ("C", 1), ("D", 0), ("D", 1), ("E", 0), ("F", 0),
              ("F", 1), ("G", 0), ("G", 1), ("A", 0), ("A", 1), ("B", 0))


def _display_note_name(note: music.Note) -> str:
    """A note's name for on-screen display: conventional spellings only.

    :attr:`music.Note.name` carries the row's true spelling, and for rows
    whose pattern skips letters (chromatic, blues, Messiaen modes) that
    can stack three to six accidentals: "A######".  A learner reading it
    in the build quiz sees a ridiculous name instead of the note they
    would say aloud, so anything outside the conventional accidental
    range [-2..+2] folds to its nearest conventional spelling: the sharp
    side for sharp-leaning notes, the flat side for flat-leaning ones,
    each falling back to the natural when no such neighbour exists."""
    if note.acc in music.ACC_SYMBOLS:
        return note.name
    if note.acc > 0:
        return note._alt_name(1, "#")
    return note._alt_name(-1, "\u266d")


# -- palette -------------------------------------------------------------------

PALETTE = {
    "bg": "#1B1B18",
    "sidebar": "#22221F",
    "card": "#2A2A26",
    "border": "#3A3A34",
    "text": "#EDEBE2",
    "muted": "#98958A",
    "accent": "#8B84F4",
    "accent_soft": "#31304A",
    "hover": "#2E2E29",
    "correct": "#4E9A63",      # quiz: right answer
    "wrong": "#B0574F",        # quiz: wrong pick
    # Comparison panel: each structure's own-note colour.  Shared notes
    # glow in the accent colour on both tracks; everything else carries
    # its own structure's colour, so "what belongs to which side" never
    # relies on colour alone (the text summary names them too).
    "compare_a": "#5B9BD5",    # structure A's exclusive notes (blue)
    "compare_b": "#D9A05B",    # structure B's exclusive notes (amber)
}

# Pick the best available UI font for the current platform.  On Windows
# this resolves to "Segoe UI"; on Linux it picks the first match from a
# priority list (Ubuntu → Cantarell → DejaVu Sans) or falls back to the
# Tk default.  The helper is called once at import time so every font
# constant below shares the same family.
_FONT_FAMILIES = ("Segoe UI", "Ubuntu", "Cantarell", "DejaVu Sans",
                  "Noto Sans", "Helvetica Neue", "Arial")

def _pick_font() -> str:
    """Return the first available font family from :data:`_FONT_FAMILIES`."""
    import tkinter.font as tkfont
    try:
        available = set(tkfont.families())
    except Exception:
        available = set()
    for fam in _FONT_FAMILIES:
        if fam in available:
            return fam
    return "TkDefaultFont"          # Tk's built-in fallback

_UI_FONT = _pick_font()

def _text_width(text: str, font: tuple) -> int:
    """The pixel width *text* takes in *font*.

    CTkOptionMenu never auto-sizes to its values, so a picker whose
    entries vary in length must measure the widest one first or the
    button clips it.  Used by the comparison pickers, whose titles run
    from a few characters to 49."""
    import tkinter.font as tkfont
    family, size = font[0], font[1]
    weight: Literal["normal", "bold"] = "normal"
    if len(font) > 2 and font[2] == "bold":
        weight = "bold"
    return tkfont.Font(family=family, size=size, weight=weight).measure(text)


F_SECTION = (_UI_FONT, 9, "bold")
F_APP = (_UI_FONT, 14, "bold")       # header wordmark
F_TITLE = (_UI_FONT, 20, "bold")
F_SUBTITLE = (_UI_FONT, 12)
F_ACTION = (_UI_FONT, 13)            # big push buttons (play, options, next)
F_ICON = (_UI_FONT, 15)              # glyph buttons (▶ ↕ ⟳)
F_BODY = (_UI_FONT, 11)              # sidebar items & dropdown labels
F_CHIP = (_UI_FONT, 16, "bold")
F_DEGREE = (_UI_FONT, 9)
F_HINT = (_UI_FONT, 8)


def _hex_rgb(c: str) -> tuple[int, int, int]:
    """Parse ``#rrggbb`` into an RGB triple; anything else reads as black."""
    c = (c or "").lstrip("#")
    if len(c) != 6:
        return (0, 0, 0)
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))  # type: ignore[return-value]


def _mix_rgb(a: tuple[int, int, int], b: tuple[int, int, int],
             t: float) -> str:
    """Linear blend of two RGB triples at *t* (0 = a, 1 = b), as hex."""
    return "#{:02x}{:02x}{:02x}".format(*(
        round(x + (y - x) * t) for x, y in zip(a, b, strict=True)))


def asset_path(name: str) -> str:
    """Resolve a bundled asset path that works from source *and* frozen.

    PyInstaller unpacks ``--add-data`` files into ``sys._MEIPASS`` at run
    time; when running from source the assets sit next to this file.
    """
    base = (getattr(sys, "_MEIPASS", None)
            or os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", name)


# PhotoImages handed to iconphoto, kept alive here: Tk does not own the
# image, so without a live reference it can be garbage-collected and the
# icon would vanish.  A module-level list outlives every window.
_ICON_IMAGES: list[tk.PhotoImage] = []

# Identities of the chord rows, for the O(1) check in App._is_chord_row.
_CHORD_IDS: frozenset[int] = frozenset(id(c) for c in music.CHORDS)


def set_window_icon(win: tk.Tk | tk.Toplevel) -> None:
    """Set the window/taskbar icon.

    Windows prefers ``iconbitmap`` with a real .ico; other platforms (and
    any Tcl that rejects the ico) fall back to ``iconphoto`` with the PNG,
    which Tk 8.6+ can load natively.  Works for the main window and any
    dialog Toplevel alike, so every window the app opens carries the app
    icon instead of Tk's default feather.
    """
    try:
        win.iconbitmap(asset_path("icons/icon.ico"))
    except tk.TclError:
        img = tk.PhotoImage(file=asset_path("icons/icon.png"))
        win.iconphoto(True, img)
        _ICON_IMAGES.append(img)   # keep a reference so Tk doesn't GC it


def _action_button(parent, text, command, *, font=None, width=None,
                   height=None, corner: int = 8, accent: bool = False):
    """A consistently-styled push button, bound to *command* on release.

    Every button in the app looks the same (card fill, bordered, hand
    cursor) except accent buttons (Next question), which are filled with
    the accent colour and carry no border.

    The click is bound on ``<ButtonRelease-1>`` rather than via CTk's
    ``command``: CTkButton's own handler only fires while the pointer is
    inside *and* its click animation clears that flag on every press, so a
    second click without moving the mouse (e.g. re-showing the sidebar)
    would be swallowed."""
    p = PALETTE
    kw: dict = {}
    if font is not None:
        kw["font"] = font
    if width is not None:
        kw["width"] = width
    if height is not None:
        kw["height"] = height
    btn = ctk.CTkButton(parent, text=text, cursor="hand2", **kw)
    btn.configure(fg_color=p["accent"] if accent else p["card"],
                  hover_color="#756EE0" if accent else p["hover"],
                  text_color="#FFFFFF" if accent else p["text"],
                  corner_radius=corner)
    if not accent:
        btn.configure(border_width=1, border_color=p["border"])

    def _release_click(_e):
        command()

    def _bind_release() -> None:
        """Bind the release handler to every widget that can sit under
        the pointer.

        Tk delivers a release to whichever widget is under the pointer,
        and CTkButton builds its text and image labels *lazily*, on the first
        ``configure`` that sets a text or an image.  A label created
        after the initial binding swallows clicks in the middle of the
        button: that is why the ◉ wheel and the quiz options, whose faces are
        set after creation, were dead there while their edges
        (canvas) still worked.  Re-applying the binding after every
        configure keeps the whole button clickable, wherever the click
        lands; the frame itself is bound too, for the corner slivers
        outside the rounded canvas.  The ``"_release_click" not in``
        checks stop repeated configures stacking duplicate bindings (a
        toggle bound twice would flip itself twice per click).  ``bind`` with
        no funcid returns the widget's bind script, which names
        every handler registered on it."""
        for widget in (btn._canvas, btn._text_label, btn._image_label):
            if widget is not None and "_release_click" not in widget.bind(
                    "<ButtonRelease-1>"):
                widget.bind("<ButtonRelease-1>", _release_click)
        if "_release_click" not in tk.Frame.bind(btn, "<ButtonRelease-1>"):
            tk.Frame.bind(btn, "<ButtonRelease-1>", _release_click)

    _plain_configure = btn.configure

    def _configure_then_bind(*args, **kwargs):
        result = _plain_configure(*args, **kwargs)
        _bind_release()          # labels may have been (re)created within
        return result

    btn.configure = _configure_then_bind   # type: ignore[method-assign]
    _bind_release()
    return btn


_QUIZ_FONT_CANDIDATES = (
    # The system UI font on each platform, so the drawn "?" matches
    # the type used everywhere else in the interface:
    # Segoe UI on Windows, DejaVu or Ubuntu on Linux, Helvetica on
    # macOS.  First file that exists wins.
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/ubuntu/Ubuntu-R.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
    "/System/Library/Fonts/Helvetica.ttc",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
)
_quiz_font_cache: dict[int, ImageFont.FreeTypeFont | None] = {}


def _quiz_font(px: int) -> ImageFont.FreeTypeFont | None:
    """The system UI font at ``px``, or None if no candidate exists.

    Result is cached per pixel size: icons are redrawn on every toggle
    flip, and re-reading a font file each time is wasted work.
    """
    if px in _quiz_font_cache:
        return _quiz_font_cache[px]
    font: ImageFont.FreeTypeFont | None = None
    for path in _QUIZ_FONT_CANDIDATES:
        try:
            font = ImageFont.truetype(path, px)
            break
        except OSError:
            continue
    _quiz_font_cache[px] = font
    return font


def _header_icon(name: str, active: bool) -> ctk.CTkImage:
    """One header toggle's icon, drawn with Pillow at 2× supersampling.

    Every header glyph is shown at a fixed 24 px, so all five are the
    same size and perfectly centred in their buttons.  The four
    geometric glyphs (hamburger ☰, wheel ◉, swap ⇄, sigma ∑) are drawn
    as shapes, because font glyphs differ in height, width and
    baseline.  The question mark is the exception: it is rendered as a
    real typeface glyph (the system UI font), because drawn versions
    of a "?" kept looking angular.  Where no font file exists it
    falls back to drawing the mark as shapes.

    While a toggle is active its button tints with the accent colour,
    so the glyph is drawn white then (the text colour of tinted
    buttons); at rest it is the muted grey of the dark header.  The
    wheel keeps its dial reading: a thin ring with a hub and a single
    spoke up to the top node, the \"you-are-here\" marker (a ring
    studded with twelve even nodes read as a settings gear; one spoke
    reads as a dial).
    """
    ss = 2
    size = 24 * ss
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    c = size / 2.0
    col = _hex_rgb("#FFFFFF" if active else PALETTE["muted"])
    w = 2 * ss                      # stroke weight, identical on every glyph
    s = ss                          # 1× unit -> supersampled pixel
    if name == "menu":
        # Hamburger: three even bars.
        for dy in (-5, 0, 5):
            d.line([(c - 8 * s, c + dy * s), (c + 8 * s, c + dy * s)],
                   fill=col, width=w)
    elif name == "circle":
        # The wheel: thin ring, hub at the centre, spoke up to the top
        # node (the dial's pointer, its tip slightly enlarged).
        r = c - 4 * s
        d.ellipse([c - r, c - r, c + r, c + r], outline=col, width=ss)
        hub = 1.8 * s
        d.ellipse([c - hub, c - hub, c + hub, c + hub], fill=col)
        d.line([c, c - hub, c, c - r], fill=col, width=ss)
        node = 2.6 * s
        d.ellipse([c - node, c - r - node, c + node, c - r + node],
                  fill=col)
    elif name == "quiz":
        font = _quiz_font(int(size * 0.8))
        if font is not None:
            # A real typeface glyph: one smooth curve drawn by the
            # font engine, exactly like the "?" in the rest of the
            # interface, instead of an approximation from arcs and
            # lines.  Sits 1 supersampled pixel high so the dot does
            # not crowd the bottom edge.
            d.text((c, c - ss), "?", fill=col, font=font, anchor="mm")
        else:
            # Fallback where no font file exists: draw the mark as
            # shapes.  The hook sweeps over the top of its circle and
            # its right end curves into a vertical stem, with a dot
            # beneath; the whole stroke is one polyline with rounded
            # joins and round caps at both ends.
            r = 5.5 * s
            hc = c - 3.0 * s        # hook circle centre, above middle
            pts = []
            a = 145.0               # open end: lower left of the hook
            while a < 372.0:        # clockwise over the top, to ~12 deg
                pts.append((c + r * math.cos(math.radians(a)),
                            hc + r * math.sin(math.radians(a))))
                a += 8.0
            # Curve the hook's end inward onto the stem axis with a
            # quadratic bezier (sampled), then a short vertical stem.
            x0 = c + r * math.cos(math.radians(12))
            y0 = hc + r * math.sin(math.radians(12))
            x2, y2 = c, hc + r * 0.55   # stem top, on the centre axis
            for t in (0.3, 0.55, 0.75, 0.9, 1.0):
                pts.append(((1 - t) ** 2 * x0 + 2 * (1 - t) * t * x0
                            + t ** 2 * x2,
                            (1 - t) ** 2 * y0 + 2 * (1 - t) * t * (y0 + 2.2 * s)
                            + t ** 2 * y2))
            pts.append((c, c + 2.5 * s))  # stem, ending above the dot
            d.line(pts, fill=col, width=w, joint="curve")
            for cap in (pts[0], pts[-1]):  # round caps on both ends
                d.ellipse([cap[0] - w / 2, cap[1] - w / 2,
                           cap[0] + w / 2, cap[1] + w / 2], fill=col)
            dot = 1.7 * s
            d.ellipse([c - dot, c + 6.5 * s - dot,
                       c + dot, c + 6.5 * s + dot], fill=col)
    elif name == "compare":
        # Two opposing arrows: right-pointing above, left-pointing below.
        y1, y2 = c - 4 * s, c + 4 * s
        d.line([(c - 8 * s, y1), (c + 6 * s, y1)], fill=col, width=w)
        d.polygon([(c + 9 * s, y1), (c + 4 * s, y1 - 3.5 * s),
                   (c + 4 * s, y1 + 3.5 * s)], fill=col)
        d.line([(c + 8 * s, y2), (c - 6 * s, y2)], fill=col, width=w)
        d.polygon([(c - 9 * s, y2), (c - 4 * s, y2 - 3.5 * s),
                   (c - 4 * s, y2 + 3.5 * s)], fill=col)
    elif name == "stats":
        # Sigma: top bar, diagonals meeting at the centre, bottom bar.
        d.line([(c + 7 * s, c - 7 * s), (c - 7 * s, c - 7 * s),
                (c - 1 * s, c), (c - 7 * s, c + 7 * s),
                (c + 7 * s, c + 7 * s)], fill=col, width=w, joint="curve")
    return ctk.CTkImage(light_image=img, dark_image=img, size=(24, 24))


def _dropdown(parent, values, command, *, width: int = 160,
              variable: tk.StringVar | None = None):
    """A consistently-styled dropdown: card fill, hover feedback, the app's
    font and rounded corners, so every picker in the app (language, quiz
    pool, octave) looks identical.

    ``width`` is the button's width in pixels.  CTkOptionMenu clips its
    button text at any width below the widest value, so pickers whose
    entries vary in length should size it with :func:`_text_width`."""
    p = PALETTE
    kw: dict = {}
    if variable is not None:
        kw["variable"] = variable
    menu = ctk.CTkOptionMenu(
        parent, values=values, command=command, width=width, height=30,
        corner_radius=8, font=F_BODY, **kw)
    menu.configure(fg_color=p["card"], button_color=p["card"],
                   button_hover_color=p["hover"], text_color=p["text"],
                   dropdown_fg_color=p["card"],
                   dropdown_hover_color=p["hover"],
                   dropdown_text_color=p["text"])
    return menu


def _scroll_dropdown(parent, values, command, *, width: int = 160,
                     current: str = ""):
    """An option menu whose open list scrolls with the wheel.

    CTkOptionMenu's dropdown is the platform's native menu: it clips at
    the screen edge and cannot be scrolled, so a long list (the
    comparison panel's pickers, which offer the whole catalogue) is
    mostly unreachable with it.  This variant opens a styled floating
    frame holding a scrollable list of option rows: the wheel scrolls
    the list, a row click picks it, and a click anywhere else (or
    Escape) closes it.  ``current`` is the value the closed button
    displays.
    """
    p = PALETTE
    box = ctk.CTkFrame(parent, fg_color="transparent")
    btn = ctk.CTkButton(
        box, text=f"{current}  \u25be", font=F_BODY, height=30,
        width=width, fg_color=p["card"], hover_color=p["hover"],
        text_color=p["text"], border_width=1, border_color=p["border"],
        corner_radius=8, command=lambda: _open())
    btn.pack()
    btn._scroll_button = True     # lets tests find the scroll pickers
    state: dict = {"menu": None, "binding": None}

    def _close(_e: object = None) -> None:
        menu = state["menu"]
        if menu is None:
            return
        state["menu"] = None
        root = box.winfo_toplevel()
        if state["binding"] is not None:
            root.unbind_all("<Button-1>")
            root.unbind_all("<Escape>")
            state["binding"] = None
        # Stop any wheel glide still running: its canvas is about to be
        # destroyed with the menu, and a late frame would fault on it.
        mo = state.get("mo")
        if mo is not None and mo.anim is not None:
            root.after_cancel(mo.anim)
            mo.anim = None
        if menu.winfo_exists():
            menu.destroy()

    def _close_outside(event) -> None:
        """Close on a click anywhere *except* inside the open list: rows,
        the scrollbar and its drag must all keep the list alive."""
        menu = state["menu"]
        try:
            if menu is not None and event.widget.winfo_toplevel() is menu:
                return
        except tk.TclError:
            pass
        _close()

    def _open() -> None:
        if state["menu"] is not None:
            _close()                      # re-clicking toggles it shut
            return
        menu = ctk.CTkToplevel(box)
        menu.overrideredirect(True)
        state["menu"] = menu
        mo = WheelMomentum()
        state["mo"] = mo
        # Show just below the button, or above it when the screen's
        # bottom edge is closer.  Ten rows are visible at once; the
        # wheel scrolls the rest.
        rows_h = min(len(values), 10) * 32 + 12
        x = box.winfo_rootx()
        y = box.winfo_rooty() + box.winfo_height() + 2
        if y + rows_h > menu.winfo_screenheight():
            y = box.winfo_rooty() - rows_h - 2
        menu.geometry(f"+{x}+{y}")
        lst = ctk.CTkScrollableFrame(
            menu, fg_color=p["card"], border_width=1,
            border_color=p["border"], corner_radius=10,
            width=width, height=rows_h)
        lst.pack(padx=3, pady=3)

        def pick(value: str) -> None:
            _close()
            btn.configure(text=f"{value}  \u25be")
            if command is not None:
                command(value)

        for value in values:
            row = ctk.CTkLabel(lst, text=value, font=F_BODY,
                               text_color=p["text"],
                               fg_color="transparent", anchor="w",
                               padx=10, pady=5)
            row.bind("<Button-1>", lambda e, v=value: pick(v))
            # Hover feedback, by hand: CTkLabel has no hover_color.
            row.bind("<Enter>", lambda e, r=row:
                     r.configure(fg_color=p["hover"]))
            row.bind("<Leave>", lambda e, r=row:
                     r.configure(fg_color="transparent"))
            row.pack(fill="x")

        # Wheel scrolling uses the very same impulse + momentum machinery
        # as the sidebar (one wheel_impulse/animate_wheel pair, shared
        # constants), so every list in the app moves at exactly the same
        # speed.  Binding on the menu itself catches the wheel over any
        # widget inside the list, and the "break" stops CTk's own slower
        # bind_all handler from firing on top.
        def on_wheel(e) -> str:
            delta = getattr(e, "delta", 0) or 0
            if not delta:
                # X11 reports the wheel as Button-4/5 with no delta.
                delta = 120 if getattr(e, "num", None) == 4 else -120
            wheel_impulse(lst._parent_canvas, mo, delta)
            return "break"

        menu.bind("<MouseWheel>", on_wheel)
        menu.bind("<Button-4>", on_wheel)
        menu.bind("<Button-5>", on_wheel)
        root = box.winfo_toplevel()
        state["binding"] = root.bind_all("<Button-1>", _close_outside,
                                         add=True)
        root.bind_all("<Escape>", _close, add=True)

    return box


def _round_rect(cv: tk.Canvas, x0: float, y0: float, x1: float, y1: float,
                r: int, **kw):
    """Draw a rounded rectangle on a canvas.

    Each corner is sampled every 15 degrees so the straight edges stay
    straight and the corners crisp.  Tk's smoothed-polygon spline used to
    bulge at the sparse control points, which made the chip outlines look
    wiggly.
    """
    pts: list[float] = []
    # Clockwise from the top-right corner; consecutive arcs share endpoints.
    for cx, cy, a0 in ((x1 - r, y0 + r, 270), (x1 - r, y1 - r, 0),
                       (x0 + r, y1 - r, 90), (x0 + r, y0 + r, 180)):
        for a in range(a0, a0 + 91, 15):
            rad = math.radians(a)
            pts.extend((cx + r * math.cos(rad), cy + r * math.sin(rad)))
    return cv.create_polygon(pts, **kw)


def _dpi_scale() -> float:
    """Physical pixels per logical pixel on Windows, else 1.0.

    A DPI-unaware process sees virtualised (logical) coordinates from Tk
    and Win32 alike, while DWM reports true physical pixels; this ratio
    is what lets the centring maths bridge the two worlds.  Falls back to
    1.0 when the DPI cannot be determined (older Windows, other
    platforms).
    """
    if sys.platform != "win32":
        return 1.0
    import ctypes
    shcore = ctypes.windll.shcore
    try:
        # The primary monitor's scale factor, in percent (150 for the
        # usual 150 % scaling).  A NULL monitor handle silently reports
        # 100, so ask Win32 for the primary monitor first.
        mon = ctypes.windll.user32.MonitorFromWindow(0, 1)   # primary
        pct = ctypes.c_uint(0)
        hr = shcore.GetScaleFactorForMonitor(mon, ctypes.byref(pct))
        if hr == 0 and pct.value:
            return pct.value / 100.0
    except (OSError, AttributeError):
        pass
    try:
        # Fallback for builds without GetScaleFactorForMonitor.
        dpi = shcore.GetDpiForSystem()
        return dpi / 96 if dpi else 1.0
    except (OSError, AttributeError):
        pass
    return 1.0


def _dwm_frame_rect(hwnd: int) -> tuple[int, int, int, int] | None:
    """The window's visible frame rectangle in physical pixels, via DWM.

    DWM keeps the real frame bounds regardless of the process's DPI
    awareness, so this is the ground truth for "where is the window on
    the screen".  Returns ``None`` when DWM has no data yet (the window
    is not composed) or on platforms without DWM.
    """
    if sys.platform != "win32":
        return None
    import ctypes
    import ctypes.wintypes
    try:
        # winfo_id() can be a child of the real top-level frame (the
        # window manager reparents it), and DWM only tracks top-levels,
        # so walk up to the root ancestor first (GA_ROOT = 2).
        hwnd = ctypes.windll.user32.GetAncestor(hwnd, 2) or hwnd
        r = ctypes.wintypes.RECT()
        hr = ctypes.windll.dwmapi.DwmGetWindowAttribute(
            ctypes.c_void_p(hwnd), 9,          # DWMWA_EXTENDED_FRAME_BOUNDS
            ctypes.byref(r), ctypes.sizeof(r))
        if hr == 0 and (r.right - r.left) > 1 and (r.bottom - r.top) > 1:
            return (r.left, r.top, r.right - r.left, r.bottom - r.top)
    except (OSError, AttributeError):
        pass
    return None


def screen_centre(win: tk.Misc) -> tuple[float, float]:
    """The screen's centre in the units geometry positions use.

    Geometry positions are physical pixels on Windows, so the logical
    screen size Tk reports is scaled by the display factor before
    halving; elsewhere Tk's units are self-consistent and no scaling
    applies.
    """
    s = _dpi_scale()
    return (win.winfo_screenwidth() * s / 2.0,
            win.winfo_screenheight() * s / 2.0)


def visible_centre(win: tk.Misc) -> tuple[float, float] | None:
    """The centre of the window's visible frame, in geometry-position
    units; ``None`` while the window is not yet composed.

    On Windows this reads DWM's extended frame bounds, which exclude the
    invisible resize borders, so the centre matches what the eye sees.
    Elsewhere it falls back to Tk's own geometry, which is consistent.
    """
    rect = _dwm_frame_rect(win.winfo_id())
    if rect is not None:
        left, top, w, h = rect
        return (left + w / 2.0, top + h / 2.0)
    if sys.platform == "win32":
        return None              # DWM has no frame yet; the caller retries
    if win.winfo_width() <= 1:
        return None
    # winfo_x/y are parent-relative (a Toplevel is parented to the main
    # window), so the screen-absolute rootx/rooty are the ones that
    # match screen_centre's screen coordinates.
    return (win.winfo_rootx() + win.winfo_width() / 2.0,
            win.winfo_rooty() + win.winfo_height() / 2.0)


def centre_on_screen(win: tk.Tk | tk.Toplevel) -> None:
    """Centre ``win`` on its screen as it opens, with no visible hop.

    Off Windows one placement is exact: Tk's geometry positions and
    screen sizes share units there, so the window is simply placed
    centred at creation and no correction machinery is involved.  (The
    correction loop this replaces made the window appear and then hop
    into place, which was never wanted.)

    On Windows a DPI-unaware Tk process reports a logical screen size
    while the window manager places frames in physical pixels, so
    centre maths done purely inside Tk lands up and left of the true
    centre.  There the window is parked off-screen and moved to centre
    on its own ``<Map>`` event, measured against DWM's real frame
    bounds; the correction happens while the window is off the visible
    area, so it *appears* centred instead of hopping into place.

    Guards against stale asynchronous position reads (DWM and rootx lag
    the real position): a toplevel binding also receives ``<Map>`` from
    every descendant widget (Tk bindtags), so only this window's own map
    is acted on; corrections are rate-limited to one per 0.4 s; and a
    frame rect already applied is not applied twice.  If DWM never
    composes (headless or legacy session), a best-guess logical-centred
    position is applied after ~2 s so the parked window is never left
    off-screen forever.
    """
    def place() -> None:
        """Place ``win`` at the screen centre from its own geometry.

        Exact wherever Tk's units are self-consistent (everywhere off
        Windows), and a best guess on Windows, where it lands within
        the frame border instead of off-screen.
        """
        try:
            # A freshly created window has not been laid out yet, so
            # geometry() still reports the placeholder "1x1+0+0"; pump
            # the idle tasks first so the real size is known, otherwise
            # the window's top-left corner lands on the screen centre
            # and it opens in the bottom-right quadrant.
            win.update_idletasks()
            wh = win.geometry().partition("+")[0]
            w_text, _, h_text = wh.partition("x")
            w, h = int(w_text), int(h_text)
            if w <= 1 or h <= 1:
                # Nothing laid out after all: fall back to the requested
                # size rather than a bogus 1 px centre.
                w = max(1, win.winfo_reqwidth())
                h = max(1, win.winfo_reqheight())
            x = int(win.winfo_screenwidth() / 2.0 - w / 2.0)
            y = int(win.winfo_screenheight() / 2.0 - h / 2.0)
            win.geometry(f"+{x}+{y}")
        except (tk.TclError, ValueError):
            pass

    if sys.platform != "win32":
        # One placement is exact off Windows: Tk's geometry and screen
        # size share units there, so no correction is ever needed, and
        # skipping the correction machinery removes the visible hop.
        place()
        return

    last_applied = 0.0                                   # monotonic time
    rect_applied: tuple[int, int, int, int] | None = None
    retries = 0

    def centre(_event=None) -> None:
        nonlocal last_applied, rect_applied, retries
        # A toplevel binding also receives <Map> events from every
        # descendant widget (Tk bindtags), so ignore anything that is
        # not this window's own map: redrawing sidebar rows would
        # otherwise re-run the DWM check on every child map.
        if _event is not None and getattr(_event, "widget", win) is not win:
            return
        try:
            c = visible_centre(win)
            if c is None:
                # DWM has no frame yet.  Retry briefly; if it never
                # composes, apply the best guess so the parked window is
                # not left off-screen forever.
                retries += 1
                if retries < 12:
                    win.after(150, centre)
                else:
                    place()          # never leave the parked window off
                return
            cx, cy = screen_centre(win)
            # DWM reports physical pixels, and a geometry position maps
            # 1:1 onto them (even for a DPI-unaware process, the WM
            # places the frame at the physical position asked for), so
            # the physical delta goes into the geometry string as-is.
            # Dividing it by the display factor instead made every
            # correction cover only a third of the remaining distance,
            # and the 0.4 s cooldown stretched that crawl into the
            # visible hops the window used to make.
            tx, ty = int(cx - c[0]), int(cy - c[1])
            if tx == 0 and ty == 0:
                return                      # already centred
            # Position reads (rootx, DWM) update asynchronously, so a
            # correction applied now would be re-applied against stale
            # data on the next trigger and the window would drift.  Give
            # the reads a moment to catch up before any further shift.
            now = time.monotonic()
            if now - last_applied < 0.4:
                win.after(150, centre)
                return
            last_applied = now
            _, _, pos = win.geometry().partition("+")
            rect = _dwm_frame_rect(win.winfo_id())
            if rect is not None and rect_applied == rect:
                # Correction already applied for this frame position but
                # DWM has not caught up; retry later, do not loop.
                win.after(150, centre)
                return
            rect_applied = rect
            if pos:
                x_text, _, y_text = pos.partition("+")
                win.geometry(f"{int(x_text) + tx:+d}{int(y_text) + ty:+d}")
                # Position reads update asynchronously, so verify once
                # they have caught up; the guards above stop the retries
                # from looping while they are still stale.
                win.after(150, centre)
            else:
                win.after(150, centre)      # WM has not placed it yet
        except (tk.TclError, ValueError):
            pass                          # window already closed

    # Park off-screen: the window is created here, corrected to centre
    # on its own <Map> event while still hidden, and only then appears
    # on screen -- in one move, never hopping into position.
    win.geometry("+-32000+-32000")
    win.bind("<Map>", centre, add=True)
    centre()


class SlideRuleApp:
    def __init__(self, root: ctk.CTk) -> None:
        self.root = root
        self._key_idx = 3                      # C major
        self._key_pos = float(self._key_idx)   # knob position (animated)
        self._knob_anim: str | None = None     # pending knob-glide frame
        self._dragging = False                 # knob grabbed by the pointer
        self._sel = 0                          # selected item (Ionian first)
        self._cells_cache: list[music.Cell] | None = None   # memoised row_cells
        self._track_canvas: tk.Canvas | None = None
        self._key_canvas: tk.Canvas | None = None
        self._circle_canvas: tk.Canvas | None = None
        self._circle_nodes: list[tuple[float, float, int]] = []
        self._notch_xs: list[float] = []
        self._items: list[tuple[music.Row, music.Note]] = []
        self._item_labels: list[ctk.CTkLabel] = []
        self._sections: list[tuple] = []      # (header widget, [(label, hay)])
        self._no_match: ctk.CTkLabel | None = None
        self._sub_label: ctk.CTkLabel | None = None   # row subtitle readout
        self._speed = 1.0                     # playback speed multiplier (slider)
        self._octave = 4                      # playback octave of the tonic
        self._octave_labels: dict[str, int] = {}   # dropdown label -> octave
        self._playing = False                 # a row is currently sounding
        self._quiz_play_btn: ctk.CTkButton | None = None   # quiz Listen button
        self._active: list[int] | None = None   # semitone offsets sounding now
        self._updown = False                  # ↕ toggle: play up *and back down*
        self._loop = False                    # ⟳ toggle: repeat the row
        self._after_ids: list[str] = []       # pending highlight/stop timers
        self._hl_after: str | None = None     # pending single-note fade timer
        self._scroll = WheelMomentum()        # sidebar wheel-scroll momentum
        self._player = audio.Player()         # async output + temp wav pool

        # -- circle of keys (header button) ---------------------------------------
        self._circle = False                  # the wheel replaces the track view
        self._circle_mode = "fifths"          # fifths|fourths|minors wheel
        self._circle_hint: ctk.CTkLabel | None = None   # the wheel's hint line

        # -- quiz mode (header button) -------------------------------------------
        self._quiz = False
        self._quiz_mode = "simple"   # simple|advanced|chords|key|intervals|
        #                             # notes|build|adaptive (see _quiz_pools)
        self._quiz_row: music.Row | None = None
        self._quiz_root: music.Note | None = None   # the note the quiz plays from
        self._quiz_correct: music.Row | music.Key | _NamedOption | None = None
        #                            winning option: a Row, a Key, or a name
        self._quiz_row_end = 0.0              # when the mystery row stops sounding
        self._strum_s = STRUM_S               # strum-note gap, shared by
        self._strum_slider: ctk.CTkSlider | None = None   # chord rows & quiz
        self._strum_label: ctk.CTkLabel | None = None
        self._tweens: dict = {}     # running colour tweens: (id, attr) -> after id
        self._quiz_options: list = []         # Rows, or Keys in key mode
        self._quiz_option_btns: list[ctk.CTkButton] = []
        self._quiz_answered = False
        self._quiz_score = 0
        self._quiz_total = 0
        self._streak = 0                     # consecutive right answers
        # High score: best run in a row, restored from (and written back
        # to) the per-user settings file, so it survives between launches.
        self._best_streak = i18n.load_best_streak()
        self._quiz_interval: int | None = None   # interval-quiz question
        self._quiz_note: music.Note | None = None    # note/interval-quiz root
        self._quiz_asked_mode = "simple"        # the mode the current
        #                                         # question asks in

        # -- compare & statistics views (header buttons) --------------------------
        self._compare = False                   # the ⇄ comparison panel
        self._stats = False                     # the ∑ statistics dashboard
        self._compare_a = 0                     # item indices the panel
        self._compare_b = 1                     #     compares
        self._compare_tracks: dict = {}         # side -> mini-track canvas
        self._compare_summary: ctk.CTkLabel | None = None
        self._stats_data: dict = i18n.load_stats()
        self._hint_label: ctk.CTkLabel | None = None   # row-view hint line

        # -- optional MIDI input (python-rtmidi) -----------------------------------
        self._midi_in = None                    # rtmidi.MidiIn once a port opens
        self._midi_poll_id: str | None = None   # pending poll callback

        root.title("Musical Slide Rule")
        root.geometry("1280x800")
        root.minsize(920, 560)
        # Open centred on the screen every time (never wherever it last
        # was); the WM may place the window after map, so the correction
        # repeats until it sticks.
        centre_on_screen(root)

        self._build()
        self._select(self._sel)

    # -- building ---------------------------------------------------------------

    def _build(self) -> None:
        """Create the whole UI: header, key slider, sidebar and main panel."""
        for child in self.root.winfo_children():
            child.destroy()
        # The track/circle canvases just died with their parent; clear the
        # references so _stop_play/_draw_track (called before _render_main
        # rebuilds them) see None instead of destroyed widgets.
        self._track_canvas = None
        self._circle_canvas = None
        p = PALETTE
        self.root.configure(fg_color=p["bg"])

        # -- header -------------------------------------------------------------
        header = ctk.CTkFrame(self.root, fg_color=p["bg"], corner_radius=0)
        header.pack(side="top", fill="x")
        inner = ctk.CTkFrame(header, fg_color="transparent")
        inner.pack(fill="x", padx=PAD_PANEL, pady=(12, 4))

        # Every header button carries its drawn icon: each button's face
        # is a Pillow drawing (see _header_icon), all at one fixed size
        # and perfectly centred, instead of font glyphs of differing
        # heights, widths and baselines.  The glyph's name rides on the
        # button in _icon_name so _style_toggle can redraw it (white
        # while tinted, muted at rest) whenever the toggle flips.
        self._sidebar_btn = _action_button(inner, "", self._toggle_sidebar,
                                           width=38)
        self._sidebar_btn._icon_name = "menu"
        self._sidebar_btn.pack(side="left", padx=(0, PAD_ICON))
        # ◉ swaps the main panel for a circle of keys (an alternative way
        # to pick a key); it sits beside ☰ so both toggles group.  Its
        # icon is a tiny drawn wheel, a thin ring with a hub and a single
        # spoke, drawn white while the wheel is showing.
        self._circle_btn = _action_button(inner, "", self._toggle_circle,
                                          width=38)
        self._circle_btn._icon_name = "circle"
        self._circle_btn.pack(side="left", padx=(0, PAD_ICON))
        # The three view toggles (?, ⇄, ∑) share one small icon size and
        # are mutually exclusive: entering one folds the others away (see
        # the _toggle_* methods).  ? opens the quiz, ⇄ swaps the main
        # panel for the comparison panel (two structures side by side)
        # and ∑ opens the learning-statistics dashboard; all three follow
        # the same toggle-button tinting.
        self._quiz_btn = _action_button(inner, "", self._toggle_quiz,
                                        width=38)
        self._quiz_btn._icon_name = "quiz"
        self._quiz_btn.pack(side="left", padx=(0, PAD_ICON))
        self._compare_btn = _action_button(inner, "", self._toggle_compare,
                                           width=38)
        self._compare_btn._icon_name = "compare"
        self._compare_btn.pack(side="left", padx=(0, PAD_ICON))
        self._stats_btn = _action_button(inner, "", self._toggle_stats,
                                         width=38)
        self._stats_btn._icon_name = "stats"
        self._stats_btn.pack(side="left", padx=(0, PAD_ICON))
        self._refresh_header_icons()

        # The title keeps a full control-gap away from the Quiz button so
        # it never reads as clamped against it.
        ctk.CTkLabel(inner, text="Musical Slide Rule", font=F_APP,
                     text_color=p["text"]).pack(side="left",
                                                padx=(PAD_GROUP, 0))

        # Language picker: every language by its own name.  Choosing one
        # re-renders the whole UI in that language (see _set_language).
        self._lang_var = tk.StringVar(
            value=i18n.LANGUAGE_NAMES.get(i18n.LANGUAGE, "English"))
        self._lang_menu = _dropdown(
            inner, i18n.language_options(), self._on_language_pick,
            width=170, variable=self._lang_var)
        self._lang_menu.pack(side="right")

        # Octave picker: which octave the key's tonic sounds from.  Its
        # entries name the note you will actually hear (``C4``, ``B♭3`` …)
        # rather than showing a bare number, and they follow the key, so
        # the picker always reads like the note on the slider.
        oct_row = ctk.CTkFrame(inner, fg_color="transparent")
        oct_row.pack(side="right", padx=(0, PAD_GROUP))
        ctk.CTkLabel(oct_row, text=S["octave"], font=F_DEGREE,
                     text_color=p["muted"]).pack(side="left", padx=(0, 6))
        self._octave_var = tk.StringVar()
        self._octave_menu = _dropdown(
            oct_row, [], self._on_octave_pick, width=76,
            variable=self._octave_var)
        self._octave_menu.pack(side="left")
        self._refresh_octave_menu()   # entries name the current key's tonic

        # Key-signature readout: packed *last* of the right-hand group so
        # it is the leftmost element there.  Its text length changes with
        # the key (\"Key signature: none\" → \"Key signature: 1♯\", and
        # every language phrases it differently); packed last, a longer
        # text only reaches further towards the title instead of shoving
        # the octave picker and language menu sideways on every key change.
        self._sig_label = ctk.CTkLabel(inner, text="", font=F_DEGREE,
                                       text_color=p["muted"])
        self._sig_label.pack(side="right", padx=(0, PAD_GROUP))

        # -- key slider: a physical-looking rule with one notch per key ----------
        self._key_canvas = tk.Canvas(header, bg=p["bg"], height=56,
                                     highlightthickness=0, cursor="fleur")
        self._key_canvas.pack(fill="x", padx=PAD_PANEL, pady=(2, 10))
        self._key_canvas.bind("<Configure>", lambda e: self._draw_key_slider())
        self._key_canvas.bind("<ButtonPress-1>", self._slider_press)
        self._key_canvas.bind("<B1-Motion>", self._slider_drag)
        self._key_canvas.bind("<ButtonRelease-1>", self._slider_release)
        self._key_canvas.bind("<MouseWheel>", self._slider_wheel)
        # X11 reports the wheel as Button-4/5 instead of MouseWheel.
        self._key_canvas.bind("<Button-4>", lambda e: self._slider_wheel(e, 120))
        self._key_canvas.bind("<Button-5>", lambda e: self._slider_wheel(e, -120))
        self._draw_key_slider()
        self._update_sig()

        # -- body: sidebar (search box + list) + main panel -----------------------
        body = ctk.CTkFrame(self.root, fg_color="transparent")
        body.pack(fill="both", expand=True)

        side = ctk.CTkFrame(body, width=236, fg_color=p["sidebar"],
                            corner_radius=0)
        side.pack(side="left", fill="y")
        self._sidebar_frame = side

        search_row = ctk.CTkFrame(side, fg_color=p["sidebar"], corner_radius=0)
        search_row.pack(fill="x", padx=10, pady=(12, 6))
        self._search_var = tk.StringVar()
        self._search_entry = ctk.CTkEntry(
            search_row, textvariable=self._search_var, height=30,
            placeholder_text=S["search"],
            fg_color=p["card"], border_color=p["border"],
            text_color=p["text"], corner_radius=8)
        self._search_entry.pack(fill="x")
        self._search_var.trace_add("write", lambda *a: self._apply_filter())
        self._search_entry.bind("<Return>",
                                lambda e: self._select_first_match())

        self._sidebar = ctk.CTkScrollableFrame(
            side, fg_color=p["sidebar"], corner_radius=0)
        self._sidebar.pack(fill="both", expand=True)

        self._main = ctk.CTkFrame(body, fg_color=p["bg"], corner_radius=0)
        self._main.pack(side="left", fill="both", expand=True)

        self._build_sidebar()

        # -- keyboard navigation ---------------------------------------------------
        self.root.bind("<Up>", lambda e: self._step(-1))
        self.root.bind("<Down>", lambda e: self._step(1))
        self.root.bind("<Left>", lambda e: self._cycle_key(-1))
        self.root.bind("<Right>", lambda e: self._cycle_key(1))
        self.root.bind("<Control-b>", lambda e: self._toggle_sidebar())
        self.root.bind("<Control-f>", lambda e: self._focus_search())
        self.root.bind("<space>", self._on_space)
        for digit in "0123456789":
            self.root.bind(digit, lambda e, d=digit: self._play_digit(d))

    # -- language ----------------------------------------------------------------

    # -- octave ------------------------------------------------------------------

    def _octave_entries(self) -> list[tuple[str, int]]:
        """(display label, octave) pairs for the octave picker.  Each entry
        names the key's tonic at that octave (``C4``, ``B♭3`` …), so the
        picker shows the note you will actually hear instead of a bare
        number, and it follows the key like the slider labels do."""
        tonic = music.KEYS[self._key_idx].tonic.name
        return [(f"{tonic}{o}", o) for o in range(2, 7)]

    def _refresh_octave_menu(self) -> None:
        """Re-point the octave picker at the current key: its entries name
        the new tonic, and the shown selection follows.  Called whenever
        the key changes, including mid-drag, so the picker tracks the
        knob exactly like the key-signature readout does."""
        entries = self._octave_entries()
        self._octave_labels = dict(entries)
        self._octave_menu.configure(values=[lbl for lbl, _ in entries])
        self._octave_var.set(entries[0][0].replace(
            entries[0][0][-1], "") + str(self._octave))

    def _on_octave_pick(self, value: str) -> None:
        """Octave picker changed: play the key's tonic (and every row)
        from that octave.  Only playback depends on it (the drawn rule shows
        pitch classes), plus the row subtitle, which names the sounding
        tonic (``C4``) so it refreshes to give instant feedback."""
        octave = self._octave_labels.get(value)
        if octave is None:
            return
        self._octave = octave
        if (self._sub_label is not None
                and self._sub_label.winfo_exists()):
            self._sub_label.configure(text=self._sub_bits())

    def _on_language_pick(self, name: str) -> None:
        """The language dropdown changed: re-render the whole UI in the picked
        language.  The rebuild is deferred to the next idle step so the
        dropdown is never destroyed inside its own click handler."""
        # The dropdown is a posted tk.Menu: picking an entry runs this
        # command but never unposts the menu itself, and CustomTkinter's
        # "next click closes it" latch stays armed.  Dismiss the popup here
        # (a stale language list would otherwise linger over the new UI
        # until the next click), and clear the latch so the next click
        # reopens the menu instead of being swallowed by it.
        self._lang_menu._dropdown_menu.close()
        self._lang_menu._close_on_next_click = False
        code = i18n.code_for_name(name)
        if code == i18n.LANGUAGE:
            return
        self.root.after_idle(lambda: self._set_language(code))

    def _set_language(self, code: str) -> None:
        """Switch the active language and rebuild the UI around it.

        All app state (selected row, key, quiz mode, score, strum speed, …)
        lives on ``self``, so it survives the rebuild; only the on-screen
        strings change.  Transient UI state (the search query, sidebar
        visibility) is captured and restored around the rebuild, and the
        quiz button's accent tint is re-applied from ``self._quiz``.
        """
        i18n.LANGUAGE = code
        i18n.save_language(code)      # remembered for the next launch
        i18n.STRINGS = i18n.LANGUAGES[code]
        global S
        S = i18n.STRINGS

        search_text = self._search_var.get()
        sidebar_visible = self._sidebar_frame.winfo_ismapped()
        key_canvas = self._key_canvas
        key_visible = key_canvas is not None and key_canvas.winfo_ismapped()

        self._build()
        self._style_toggle(self._quiz_btn, self._quiz)
        self._style_toggle(self._circle_btn, self._circle)
        self._style_toggle(self._compare_btn, self._compare)
        self._style_toggle(self._stats_btn, self._stats)
        if search_text:
            self._search_var.set(search_text)   # its trace re-filters the list
        if not sidebar_visible:
            self._sidebar_frame.pack_forget()
        if not key_visible and key_canvas is not None:
            key_canvas.pack_forget()            # quiz mode hides the key rule
        self._select(self._sel)

    def _first_launch_dialog(self) -> None:
        """First launch with no saved language: ask which language to use
        before the main UI takes over.  The dialog lists every language by
        its own name, pre-set to the auto-detected one.  Picking a language
        only selects it in the list; the **Use** button (or Return) is what
        confirms, saving the choice and re-rendering the UI.  Closing
        without confirming simply remembers the auto-detected language so
        the dialog never nags again."""
        dlg = ctk.CTkToplevel(self.root)
        dlg.title("Musical Slide Rule")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        set_window_icon(dlg)      # app icon, not Tk's default feather
        p = PALETTE
        frame = ctk.CTkFrame(dlg, fg_color="transparent")
        frame.pack(padx=36, pady=(28, 24))
        ctk.CTkLabel(frame, text=S["choose_language"], font=F_APP,
                     text_color=p["text"]).pack(pady=(0, 14))
        var = tk.StringVar(
            value=i18n.LANGUAGE_NAMES.get(i18n.LANGUAGE, "English"))

        def apply(name: str | None = None) -> None:
            code = i18n.code_for_name(name or var.get())
            i18n.save_language(code)          # remembered from here on
            dlg.destroy()
            if code != i18n.LANGUAGE:
                # Defer the rebuild so the dropdown's own handler finishes
                # before the rebuild destroys its widget.
                self.root.after_idle(lambda: self._set_language(code))

        # Picking a language only selects it: the Use button (or Return)
        # is what confirms, so the choice can be changed before it sticks.
        _dropdown(frame, i18n.language_options(),
                  lambda name: var.set(name), width=220,
                  variable=var).pack()
        _action_button(frame, S["use_language"], apply, font=F_ACTION,
                       accent=True).pack(pady=(16, 0))
        dlg.bind("<Return>", lambda e: apply())

        def on_close() -> None:
            i18n.save_language(i18n.LANGUAGE)   # keep the auto-pick
            dlg.destroy()

        dlg.protocol("WM_DELETE_WINDOW", on_close)

        # Centre on the screen like the main window: park off-screen
        # and move to centre on the dialog's own Map event, so it
        # appears centred with no visible self-correction.
        centre_on_screen(dlg)

    def _build_sidebar(self) -> None:
        p = PALETTE
        for child in self._sidebar.winfo_children():
            child.destroy()
        self._items = []
        self._item_labels = []
        self._sections = []

        roots = self._roots()

        sections = [
            (S["sec_major"], music.MODE_ROWS),
            (S["sec_harmonic"], music.HARMONIC_ROWS),
            (S["sec_melodic"],
             [music.MELODIC_MINOR, music.LYDIAN_AUGMENTED,
              music.LYDIAN_DOMINANT, music.MIXOLYDIAN_FLAT6,
              music.ALTERED, music.BEBOP_MAJOR, music.BEBOP_DOMINANT,
              music.BEBOP_MELODIC_MINOR]),
            (S["sec_other"],
             [music.PROGRESSION, music.MAJOR_PENTATONIC,
              music.MINOR_PENTATONIC, music.BLUES, music.MAJOR_BLUES,
              music.HARMONIC_MAJOR, music.NEAPOLITAN_MAJOR,
              music.NEAPOLITAN_MINOR, music.WHOLE_TONE,
              music.DIMINISHED, music.OCTATONIC_WHOLE_HALF,
              music.OCTATONIC_HALF_WHOLE, music.CHROMATIC]),
            (S["sec_world"],
             [music.DOUBLE_HARMONIC, music.HUNGARIAN_MINOR,
              music.HUNGARIAN_MAJOR, music.ROMANIAN_MINOR,
              music.ENIGMATIC, music.PROMETHEUS]),
            (S["sec_cultural"],
             # Japan
             [music.HIRAJOSHI, music.IN_SCALE, music.YO, music.IWATO,
              music.KUMOI, music.RYUKYU,
              # Indonesia (gamelan)
              music.SLENDRO, music.PELOG,
              # India: the thaat parents; kafi and asavari share their
              # shapes with dorian/aeolian above but keep their raga names.
              music.TODI, music.BHAIRAV, music.BHAIRAVI, music.MARVA,
              music.PURVI, music.KAFI, music.ASAVARI,
              # Jewish / klezmer
              music.AHAVA_RABBA]),
            (S["sec_messiaen"],
             [music.MESSIAEN_3, music.MESSIAEN_4, music.MESSIAEN_5,
              music.MESSIAEN_6, music.MESSIAEN_7]),
            (S["sec_chords"], music.CHORDS),
        ]
        for title, rows in sections:
            header = ctk.CTkLabel(self._sidebar, text=title.upper(),
                                  font=F_SECTION, text_color=p["muted"],
                                  anchor="w")
            header.pack(fill="x", padx=14, pady=(16, 4))
            entries: list[tuple[ctk.CTkLabel, str]] = []
            self._sections.append((header, entries))
            for row in rows:
                idx = len(self._items)
                self._items.append((row, roots[id(row)]))
                label = ctk.CTkLabel(
                    self._sidebar, text=pretty_title(row), anchor="w",
                    font=F_BODY, text_color=p["text"],
                    fg_color="transparent", corner_radius=8, padx=10, pady=5,
                    # Long titles (e.g. "Harmonic Minor - Aeolian Major
                    # Seventh") would clip at the fixed sidebar width; wrap
                    # them instead.  The sidebar scrolls, so wrapped rows
                    # are harmless.
                    wraplength=200, justify="left")
                label.pack(fill="x", padx=8, pady=1)
                label.bind("<Button-1>", lambda e, i=idx: self._select(i))
                self._item_labels.append(label)
                # Search haystack: readable title + the raw row title +
                # the explanation, so words like "flamenco" or "raga"
                # find their row.
                entries.append((label,
                                (pretty_title(row) + " " + row.title
                                 + " " + row.description).lower()))

        hint = ctk.CTkLabel(
            self._sidebar,
            text=S["sidebar_hint"],
            font=F_HINT, text_color=p["muted"])
        hint.pack(side="bottom", pady=(8, 10))

        # Shown only while a query matches nothing (packed by _apply_filter).
        self._no_match = ctk.CTkLabel(
            self._sidebar, text=S["no_matches"],
            font=F_HINT, text_color=p["muted"])

        self._bind_sidebar_wheel()   # faster wheel scrolling (rebuilt with list)
        self._apply_filter()      # honour an active query after a rebuild

    def _apply_filter(self) -> None:
        """Live-filter the sidebar list against the search box."""
        q = self._search_var.get().strip().lower()
        total = 0
        for header, entries in self._sections:
            vis = [lab for lab, hay in entries if not q or q in hay]
            total += len(vis)
            # Forget everything first so re-packing restores document order.
            header.pack_forget()
            for lab, _hay in entries:
                lab.pack_forget()
            if vis:
                header.pack(fill="x", padx=14, pady=(16, 4))
                for lab in vis:
                    lab.pack(fill="x", padx=8, pady=1)
        if self._no_match is not None:
            self._no_match.pack_forget()
            if q and total == 0:
                self._no_match.pack(fill="x", padx=14, pady=(6, 2))

    def _select_first_match(self) -> None:
        """Enter in the search box: open the first visible item."""
        for i, lab in enumerate(self._item_labels):
            if lab.winfo_ismapped():
                self._select(i)
                return

    def _show_sidebar(self) -> None:
        """Reveal the sidebar, re-packed *before* the main panel so it
        docks back on the left edge."""
        if not self._sidebar_frame.winfo_ismapped():
            self._sidebar_frame.pack(side="left", fill="y", before=self._main)

    def _hide_sidebar(self) -> None:
        """Fold the browsing sidebar away (☰ button or ``Ctrl+B``)."""
        if self._sidebar_frame.winfo_ismapped():
            self._sidebar_frame.pack_forget()

    def _toggle_sidebar(self) -> None:
        """Hide/show the sidebar (☰ button or ``Ctrl+B``)."""
        if self._sidebar_frame.winfo_ismapped():
            self._hide_sidebar()
        else:
            self._show_sidebar()

    def _focus_search(self) -> None:
        """``Ctrl+F``: reveal the sidebar and focus its search box."""
        if not self._sidebar_frame.winfo_ismapped():
            self._toggle_sidebar()
        self._search_entry.focus_set()

    # -- sidebar wheel scrolling ---------------------------------------------------

    def _bind_sidebar_wheel(self) -> None:
        """Give every widget inside the sidebar our faster wheel handler
        (see :meth:`_wheel_scroll`).  Binding each widget directly (and
        returning ``"break"``) also stops CTk's slower handler firing on
        top.
        """
        def bind_wheel(w):
            w.bind("<MouseWheel>", self._wheel_scroll)
            # X11 reports the wheel as Button-4/5 instead of MouseWheel.
            w.bind("<Button-4>", lambda e: self._wheel_scroll(e, 120))
            w.bind("<Button-5>", lambda e: self._wheel_scroll(e, -120))
            for child in w.winfo_children():
                bind_wheel(child)

        bind_wheel(self._sidebar)

    def _wheel_scroll(self, event, delta: int | None = None):
        """Add a wheel impulse and let momentum carry the sidebar to rest.

        CTk's own ``MouseWheel`` binding moves only ``delta / 6`` pixels per
        notch (~20 px on Windows), which crawls through a 90-item list; ours
        adds a momentum impulse per notch that coasts to ~9 px of travel,
        about a third of one item, so spins feel controlled, not twitchy.
        But moving the canvas on *every* event made fast spins re-layout ~90
        widget children per event: the text pixelated, flickered and even
        vanished mid-scroll, and chasing a queued target made quick spins
        overshoot.
        So each event now only adds **velocity**, and :meth:`_animate_scroll`
        integrates it at ~60 fps with friction: spins coast smoothly and
        settle where momentum says they should.  Sub-pixel impulses
        accumulate in the float velocity, so high-resolution wheels and
        trackpads stay precise.  ``delta`` defaults to the event's own
        (X11 Button-4/5 events carry none)."""
        if delta is None:
            delta = getattr(event, "delta", 0) or 0
        wheel_impulse(self._sidebar._parent_canvas, self._scroll, delta)
        return "break"

    def _animate_scroll(self) -> None:
        """Integrate the sidebar's wheel momentum (see
        :func:`animate_wheel`)."""
        animate_wheel(self._sidebar._parent_canvas, self._scroll)

    # -- keyboard playback ---------------------------------------------------------

    def _typing_in_box(self) -> bool:
        """True while a text box (the search field) holds keyboard focus, so
        Space and the number keys type into it instead of playing notes."""
        w = self.root.focus_get()
        return isinstance(w, tk.Entry)

    def _on_space(self, event):
        """``Space`` plays/pauses the selected row, same as the ▶ button."""
        if self._typing_in_box():
            return None                      # type a space in the search box
        if self._quiz:
            self._play_quiz_row()             # replay the mystery scale
            return "break"
        self._toggle_play()
        return "break"

    def _play_digit(self, digit: str) -> str | None:
        """Number keys pluck scale notes one by one: ``1`` plays the first
        note of the selected row, …, ``9`` the ninth and ``0`` the tenth."""
        if self._typing_in_box():
            return None                      # type digits in the search box
        idx = 9 if digit == "0" else int(digit) - 1
        if self._quiz:
            # In quiz mode the number keys answer: 1–4 pick an option.
            if idx < len(self._quiz_options):
                self._answer(self._quiz_options[idx])
            return "break"
        self._play_note(idx)
        return None

    # -- selection ---------------------------------------------------------------

    def _select(self, idx: int) -> None:
        """Highlight the chosen sidebar item and render its row in the main panel."""
        new = max(0, min(idx, len(self._items) - 1))
        old = self._sel
        self._sel = new
        self._tint_item(old, False)          # deselect the previous item
        self._tint_item(new, True)
        if not self._quiz:                   # quiz mode keeps its own title
            self._update_title()
        self._render_main()

    def _tint_item(self, i: int, selected: bool) -> None:
        """Glide one sidebar item's colours between selected and plain."""
        if not 0 <= i < len(self._item_labels):
            return
        p = PALETTE
        label = self._item_labels[i]
        if selected:
            self._tween_color(label, "fg_color", p["accent"],
                              base=p["sidebar"])
            self._tween_color(label, "text_color", "#FFFFFF")
        else:
            self._tween_color(label, "fg_color", p["sidebar"],
                              base=p["sidebar"])
            self._tween_color(label, "text_color", p["text"])

    def _update_title(self) -> None:
        """Window title: the selected row in the current key."""
        row = self._items[self._sel][0]
        key = music.KEYS[self._key_idx]
        self.root.title(f"Musical Slide Rule: {key.name} / {pretty_title(row)}")

    def _roots(self) -> dict[int, music.Note]:
        """``id(row) -> root note`` for every row, in the current key."""
        return {id(row): root
                for row, root in music.frame_rows(music.KEYS[self._key_idx])}

    def _step(self, delta: int) -> None:
        self._select(self._sel + delta)

    def _cycle_key(self, delta: int) -> None:
        n = len(music.KEYS)
        self._set_key((self._key_idx + delta) % n)

    def _set_key(self, idx: int) -> None:
        """Select key *idx*: commit it to the app logic and glide the knob
        to it over ~:data:`ANIM_MS` eased frames: an animated move, not a
        snap.  Re-targeting mid-glide is safe (the new glide replaces the
        old one), so rapid wheel spins and clicks stay smooth."""
        idx = max(0, min(idx, len(music.KEYS) - 1))
        if idx != self._key_idx:
            self._commit_key(idx)
        self._glide_knob(float(idx))

    def _commit_key(self, idx: int) -> None:
        """Commit key *idx* to the app logic: signature readout, the cached
        root notes, window title and track.  The knob itself is drawn from
        :attr:`_key_pos`, so it can lag behind the logic while it glides.

        Only what depends on the key is touched.  Sidebar *labels* are
        key-independent (row titles never contain the root), so a key change
        refreshes the cached roots in place instead of rebuilding ~100
        widgets and re-tweening all 92 labels.  That rebuild was the lag
        when changing keys.  The quiz view never shows a root, so it is
        left alone entirely."""
        self._key_idx = max(0, min(idx, len(music.KEYS) - 1))
        self._update_sig()
        self._refresh_octave_menu()   # entries name the new key's tonic
        roots = self._roots()
        self._items = [(row, roots[id(row)]) for row, _ in self._items]
        self._cells_cache = None
        if self._quiz:
            return
        if self._compare:
            # The comparison panel is showing: its tracks and summary
            # were built from the old roots, so redraw them at the new
            # key while the panel stays open.
            for side in ("a", "b"):
                self._draw_compare_track(side)
            self._update_compare_summary()
            return
        if (self._circle and self._circle_canvas is not None
                and self._circle_canvas.winfo_exists()):
            self._draw_circle()        # wheel is showing: move the accent
            return
        self._update_title()
        if self._sub_label is not None and self._sub_label.winfo_exists():
            self._sub_label.configure(text=self._sub_bits())
        self._draw_track()

    def _glide_knob(self, target: float) -> None:
        """Glide the knob from its current position to *target* over a few
        eased frames (~:data:`ANIM_MS`, the same ease-out as the colour
        tweens), redrawing each one.  A running glide is cancelled, so
        re-targeting mid-flight just redirects the knob."""
        cv = self._key_canvas
        if cv is None:                        # widget already destroyed
            return
        self._cancel_knob_glide()
        if abs(target - self._key_pos) < 0.001:    # already there: draw once
            self._key_pos = target
            self._draw_key_slider()
            return
        start = self._key_pos
        t0 = time.monotonic()

        def tick() -> None:
            self._knob_anim = None
            t = min(1.0, (time.monotonic() - t0) / (ANIM_MS / 1000.0))
            eased = t * (2.0 - t)                 # ease-out, as colour tweens
            self._key_pos = start + (target - start) * eased
            self._draw_key_slider()
            if t < 1.0:
                self._knob_anim = cv.after(ANIM_STEP_MS, tick)

        self._knob_anim = cv.after(ANIM_STEP_MS, tick)

    def _cancel_knob_glide(self) -> None:
        """Stop any running knob glide (e.g. while the pointer holds the
        knob, so the animation never fights the mouse)."""
        if self._knob_anim is not None and self._key_canvas is not None:
            self._key_canvas.after_cancel(self._knob_anim)
            self._knob_anim = None

    def _update_sig(self) -> None:
        sig = music.KEYS[self._key_idx].signature
        self._sig_label.configure(
            text=S["key_signature"] + (S["sig_none"] if sig == 0 else
                                       f"{abs(sig)} {'♯' if sig > 0 else '♭'}"))

    # -- key slider -----------------------------------------------------------------

    def _draw_key_slider(self) -> None:
        cv = self._key_canvas
        if not cv or cv.winfo_width() <= 1:
            return
        p = PALETTE
        cv.delete("all")
        n = len(music.KEYS)
        m0, m1 = 40, 40                 # side margins so end labels fit
        span = max(1.0, cv.winfo_width() - m0 - m1)
        xs = [m0 + i * span / (n - 1) for i in range(n)]
        self._notch_xs = xs
        y = 16

        # track line through every notch
        cv.create_line(xs[0], y, xs[-1], y, fill=p["border"], width=3,
                       capstyle="round")

        # unselected notches + labels under each one
        for i, (x, key) in enumerate(zip(xs, music.KEYS, strict=True)):
            sel = i == self._key_idx
            if not sel:
                cv.create_oval(x - 3, y - 3, x + 3, y + 3,
                               fill=p["border"], outline="")
            cv.create_text(x, y + 24, text=key.name.replace(" major", ""),
                           font=(_UI_FONT, 9, "bold" if sel else "normal"),
                           fill=p["accent"] if sel else p["muted"])

        # the knob, drawn last so it sits on top of everything.  Its x is
        # interpolated from the animated _key_pos, so every knob move
        # glides between notches instead of teleporting.
        pos = min(max(self._key_pos, 0.0), n - 1.0)
        lo = int(math.floor(pos))
        hi = min(lo + 1, n - 1)
        xh = xs[lo] + (xs[hi] - xs[lo]) * (pos - lo)
        cv.create_oval(xh - 10, y - 10, xh + 10, y + 10,
                       fill=p["accent"], outline="")
        cv.create_oval(xh - 3.5, y - 3.5, xh + 3.5, y + 3.5,
                       fill="#FFFFFF", outline="")

    def _nearest_notch(self, x: float) -> int:
        return min(range(len(self._notch_xs)),
                   key=lambda i: abs(self._notch_xs[i] - x))

    def _slider_press(self, event) -> None:
        """Press on the rule: grab the knob.  It follows the pointer 1:1
        while held (the glide is cancelled so it never fights the mouse), and
        each notch crossed commits live, so the readout tracks the drag."""
        self._dragging = True
        self._cancel_knob_glide()
        self._knob_follow(event.x)

    def _slider_drag(self, event) -> None:
        """Drag the knob: 1:1 with the pointer, committing each notch as it
        is crossed."""
        if self._dragging:
            self._knob_follow(event.x)

    def _slider_release(self, event) -> None:
        """Let go: the knob glides to the nearest notch and commits it.
        Ties go to the lower notch, matching :meth:`_nearest_notch` (the
        live drag commits the same choice)."""
        self._dragging = False
        lo = math.floor(self._key_pos)
        # The +1e-9 absorbs float dust in the knob position (it comes from a
        # division), so an exact half-notch tie still goes to the lower notch
        # the way the docstring promises, on every machine and canvas width.
        idx = lo if self._key_pos - lo <= 0.5 + 1e-9 else lo + 1
        self._set_key(min(max(idx, 0), len(music.KEYS) - 1))

    def _knob_follow(self, x: float) -> None:
        """Move the knob to pointer *x* immediately (no glide while grabbed)
        and commit the nearest notch."""
        xs = self._notch_xs
        if not xs or len(xs) < 2:
            return
        spacing = (xs[-1] - xs[0]) / (len(xs) - 1)
        self._key_pos = min(max((x - xs[0]) / spacing, 0.0),
                            float(len(xs) - 1))
        nearest = self._nearest_notch(x)
        if nearest != self._key_idx:
            self._commit_key(nearest)
        self._draw_key_slider()

    def _slider_wheel(self, event, delta: int | None = None) -> None:
        """Wheel on the rule: step to the next/previous key, with the knob
        gliding there instead of snapping.  *delta* defaults to the event's
        own (X11's Button-4/5 events carry none).  A sub-notch delta (macOS
        Tk can report ±1 per line rather than ±120) still steps a whole
        key instead of doing nothing."""
        if delta is None:
            delta = getattr(event, "delta", 0) or 0
        if not delta:
            return
        step = -int(delta / 120)
        if not step:
            step = -int(math.copysign(1.0, delta))   # sub-notch delta: one key
        self._set_key(self._key_idx + step)

    # -- playback ------------------------------------------------------------------

    def _on_speed(self, value: float) -> None:
        """Speed slider moved: remember the multiplier and update its readout.

        The value persists across row selections (the main panel is rebuilt on
        every selection), so one drag sets the speed for the whole session."""
        self._speed = float(value)
        if hasattr(self, "_speed_label") and self._speed_label.winfo_exists():
            self._speed_label.configure(text=f"{self._speed:.1f}\u00d7")

    def _toggle_play(self) -> None:
        """▶ / ■ button: play the selected row, or stop mid-play.

        While the row sounds the button stays tinted with the accent colour,
        so it doubles as a "now playing" light."""
        if self._playing:
            self._stop_play()
        else:
            self._play_scale()

    def _toggle_updown(self) -> None:
        """↕ button: play the row up *and back down* instead of just up.

        If a row is already sounding it restarts immediately in the new mode.
        """
        self._updown = not self._updown
        if hasattr(self, "_updown_btn") and self._updown_btn.winfo_exists():
            self._style_toggle(self._updown_btn, self._updown)
        if self._playing:
            self._stop_play()
            self._play_scale()

    def _toggle_loop(self) -> None:
        """⟳ button: repeat the row until stopped (space or ■ again)."""
        self._loop = not self._loop
        if hasattr(self, "_loop_btn") and self._loop_btn.winfo_exists():
            self._style_toggle(self._loop_btn, self._loop)
        if self._playing:
            self._stop_play()
            self._play_scale()

    def _tween_color(self, widget, attr: str, target: str,
                     base: str | None = None, ms: int = ANIM_MS) -> None:
        """Glide a colour attribute (``fg_color``, ``text_color``, ...) toward
        *target* over a few frames instead of snapping to it.

        A new tween replaces any running one for the same widget+attribute,
        so rapid clicking glides between states rather than flickering.
        *base* is the colour a ``"transparent"`` current value should be
        read as (sidebar items sit on the sidebar colour, so fading them
        "out" means fading to that).
        """
        current = widget.cget(attr)
        if not current or current == "transparent":
            current = base if base is not None else target
        if current == target:
            return
        start, end = _hex_rgb(current), _hex_rgb(target)
        key = (id(widget), attr)
        prev = self._tweens.pop(key, None)
        if prev:
            self.root.after_cancel(prev)
        t0 = time.monotonic()

        def tick() -> None:
            self._tweens.pop(key, None)
            t = min(1.0, (time.monotonic() - t0) / (ms / 1000.0))
            eased = t * (2.0 - t)                 # ease-out
            try:
                widget.configure(**{attr: _mix_rgb(start, end, eased)})
            except tk.TclError:                   # widget destroyed mid-tween
                return
            if t < 1.0:
                self._tweens[key] = self.root.after(ANIM_STEP_MS, tick)

        self._tweens[key] = self.root.after(ANIM_STEP_MS, tick)

    def _style_toggle(self, btn: ctk.CTkButton, active: bool) -> None:
        """Tint an on/off toggle button with the accent colour while active,
        gliding between the two states.

        The hover tint follows the same state: hovering an *active* toggle
        deepens its accent instead of flipping it to the plain dark hover
        colour (which made the button look switched off under the cursor).

        Image-drawn toggles carry their glyph's name in ``_icon_name``;
        their icon is redrawn here too, white while the button is tinted
        (so the glyph stays visible against the accent colour) and muted
        at rest.
        """
        p = PALETTE
        if active:
            self._tween_color(btn, "fg_color", p["accent"])
            self._tween_color(btn, "hover_color", "#756EE0")
            self._tween_color(btn, "text_color", "#FFFFFF")
        else:
            self._tween_color(btn, "fg_color", p["card"])
            self._tween_color(btn, "hover_color", p["hover"])
            self._tween_color(btn, "text_color", p["text"])
        name = getattr(btn, "_icon_name", None)
        if name is not None:
            btn.configure(image=_header_icon(str(name), active))

    @staticmethod
    def _is_chord_row(row: music.Row) -> bool:
        """True for bottom-half chord rows: those strum, scales arpeggiate.

        Identity-set membership rather than a scan of :data:`music.CHORDS`:
        this runs inside loops over the whole catalogue (quiz pools, MIDI
        export, every playback), so the lookup stays O(1).  Rows are frozen
        module constants, so their identities are stable for the session."""
        return id(row) in _CHORD_IDS

    def _note_freqs(self, row: music.Row, root_note: music.Note) -> list[float]:
        """Frequencies for every note of *row* rooted at *root_note*, ascending.

        Playback starts on the row's own root (the note shown in the
        subtitle and tinted on the track), placed at the octave chosen in
        the header (octave 4 by default), so selecting A major really
        sounds an A-major scale.  Scale rows close with the
        octave repeat *an octave above* the start (C4 -> C5), matching the
        final chip on the track.
        """
        offsets = self._row_offsets(row)
        base = self._tonic_midi(root_note)
        return [440.0 * 2 ** ((base + off - 69) / 12) for off in offsets]

    def _tonic_midi(self, root_note: music.Note) -> int:
        """MIDI number of *root_note* sounding as a tonic at the chosen
        octave.

        The register wraps at A (the slider's first key), so A, B♭ and B
        tonics sit *below* C of the chosen octave (B3 under C4, like a
        keyboard).  Every key-slider notch then sounds strictly higher
        than the one to its left: sliding left lowers the pitch, sliding
        right raises it, and no key jumps an octave out of place."""
        pc = root_note.pc
        semi = pc if pc < 9 else pc - 12        # A / B♭ / B wrap below C
        return 12 * (self._octave + 1) + semi

    def _play_sequence(self, row: music.Row,
                       root_note: music.Note) -> list[float]:
        """Frequencies in playback order.  With the ↕ toggle on, the row goes
        up *and back down*: the top note sounds once at the turn, then the
        descent repeats it (C4→C5, C5→…→C4)."""
        freqs = self._note_freqs(row, root_note)
        if self._updown and len(freqs) > 1:
            return list(freqs) + list(reversed(freqs[:-1]))
        return list(freqs)

    def _play_offsets(self, row: music.Row,
                      root_note: music.Note) -> list[int]:
        """Semitone offset of every note in playback order.  This mirrors
        :meth:`_play_sequence`, so chip highlights follow the audible notes on
        the descent too (an index-based lookup would run past ``row.pattern``
        and mislabel them all as the octave chip)."""
        base = self._row_offsets(row)
        if self._updown and len(base) > 1:
            return base + list(reversed(base[:-1]))
        return base

    @staticmethod
    def _row_offsets(row: music.Row) -> list[int]:
        """Semitone offset of every note of *row* in playback order: the
        pattern's own offsets plus the closing octave repeat (12) when the
        row gets one.  This is the single place the octave-repeat rule is
        applied on the GUI side.  :func:`music.has_octave_repeat` owns the
        rule itself, so chips, highlights and sounded notes stay in step.
        """
        offsets = list(row.pattern)
        if music.has_octave_repeat(row):
            offsets.append(12)
        return offsets

    @staticmethod
    def _offset_at(row: music.Row, i: int) -> int:
        """Semitone offset of note *i*: its pattern entry, or the octave
        repeat (12) for the appended closing note."""
        return SlideRuleApp._row_offsets(row)[i]

    def _arp_buffer(self, freqs: list[float], dur: float,
                    gap: float) -> array:
        """Arpeggiate *freqs* into one buffer (see :func:`audio.arp_buffer`).

        Kept as a method so the GUI's playback path has one obvious place
        to reach for, and so tests can intercept it.
        """
        return audio.arp_buffer(freqs, dur, gap)

    def _strum_buffer(self, freqs: list[float], dur: float,
                      step_s: float) -> array:
        """Mix *freqs* into one strummed-chord buffer (see
        :func:`audio.strum_buffer`).  Kept as a method for the same reason
        as :meth:`_arp_buffer`."""
        return audio.strum_buffer(freqs, dur, step_s)

    def _sequence_audio(self, seq: list[float],
                        is_chord: bool) -> tuple[array, int]:
        """Mix a playback *sequence* into one buffer and report its duration
        in milliseconds.

        Chord sequences strum (notes sweep in strum-speed steps; the gap is
        used *as shown*, i.e. the slider's ms is the real gap, not divided
        by the playback speed, same semantics as the chord quiz's slider);
        scale sequences arpeggiate note by note, each note plucking for
        ``NOTE_DUR / speed`` with ``NOTE_GAP / speed`` of silence between, so
        the speed slider scales the timing of scale playback only.
        """
        dur = NOTE_DUR / self._speed          # the speed slider scales timing
        gap = NOTE_GAP / self._speed
        if is_chord:
            buf = self._strum_buffer(seq, dur, self._strum_s)
            return buf, int((self._strum_s * (len(seq) - 1) + dur) * 1000)
        buf = self._arp_buffer(seq, dur, gap)
        return buf, len(seq) * int((dur + gap) * 1000)

    def _play_scale(self) -> None:
        """Synthesise the whole row and play it asynchronously.

        :class:`audio.Player` owns the device plumbing: on Windows the
        samples are wrapped in a minimal RIFF/WAVE header and written to a
        rotating temp-file pool (``winsound`` cannot play *asynchronously*
        from an in-memory buffer) before being handed to the sound card.

        Chord rows strum (notes sweep in ~100 ms steps, slow enough that each
        pluck reads as its own event); scale rows arpeggiate note by note (see
        :meth:`_sequence_audio`).  With ↕ on, the sequence goes up then back
        down; with ⟳ on, playback restarts after a short pause instead of
        stopping.
        """
        row, root_note = self._items[self._sel]
        chord = self._is_chord_row(row)
        seq = self._play_sequence(row, root_note)
        buf, total_ms = self._sequence_audio(seq, chord)
        if chord:
            # Every chip lights together once the chord sounds.
            offsets = self._play_offsets(row, root_note)
            self._after_ids.append(self.root.after(
                PLAY_LEAD_MS, lambda: self._set_active(offsets)))
        else:
            # Highlight each chip as its note sounds; clear when the row ends.
            # The lead keeps highlights aligned with the audible onset despite
            # the sound device's start-up latency.
            step_ms = int((NOTE_DUR / self._speed + NOTE_GAP / self._speed)
                          * 1000)
            for i, off in enumerate(self._play_offsets(row, root_note)):
                self._after_ids.append(self.root.after(
                    PLAY_LEAD_MS + i * step_ms,
                    lambda off=off: self._set_active([off])))
        self._player.play(buf.tobytes())
        self._playing = True
        self._play_btn.configure(text="■")
        self._style_toggle(self._play_btn, True)
        end_ms = PLAY_LEAD_MS + total_ms + 120
        if self._loop:
            self._after_ids.append(self.root.after(
                end_ms + LOOP_PAUSE_MS, self._play_scale))
        else:
            self._after_ids.append(self.root.after(end_ms, self._stop_play))

    def _set_active(self, offsets: list[int]) -> None:
        """Highlight the chips at these semitone offsets and redraw."""
        self._active = offsets
        self._draw_track()

    def _stop_play(self) -> None:
        # Closing the window destroys the Tk interpreter before mainloop
        # returns, and main()'s finally block then calls shutdown() with
        # playback still running: every widget touch below must tolerate
        # a dead interpreter (the TclError users saw on close).
        if self._hl_after is not None:
            with contextlib.suppress(ValueError, tk.TclError):
                self.root.after_cancel(self._hl_after)
            self._hl_after = None
        for aid in self._after_ids:
            # An already-fired callback raises ValueError; a destroyed
            # interpreter raises TclError; neither needs doing.
            with contextlib.suppress(ValueError, tk.TclError):
                self.root.after_cancel(aid)
        self._after_ids.clear()
        self._playing = False
        self._active = None
        self._player.stop()
        try:
            alive = self.root.winfo_exists()
        except tk.TclError:
            alive = False
        if not alive:
            return
        if hasattr(self, "_play_btn") and self._play_btn.winfo_exists():
            self._play_btn.configure(text="▶")
            self._style_toggle(self._play_btn, False)
        self._set_listen_lit(False)
        self._draw_track()

    # -- quiz mode ------------------------------------------------------------------

    def _toggle_quiz(self) -> None:
        """**Quiz** button: enter/leave quiz mode.  A random row becomes the
        question: it stays silent until you press ▶ (or Space) to hear it,
        and you name it from four options below."""
        self._quiz = not self._quiz
        self._style_toggle(self._quiz_btn, self._quiz)
        if self._quiz:
            # One view at a time: the comparison panel and the dashboard
            # fold away as the quiz takes the whole window.
            if self._compare:
                self._compare = False
                self._style_toggle(self._compare_btn, False)
            if self._stats:
                self._stats = False
                self._style_toggle(self._stats_btn, False)
            self._new_question()
            # The quiz gets the whole window: fold the browsing sidebar
            # and the key rule away while a question is on screen.
            self._hide_sidebar()
            if self._key_canvas is not None:
                self._key_canvas.pack_forget()
            if self._circle:                 # the two views share the panel
                self._circle = False
                self._style_toggle(self._circle_btn, self._circle)
        else:
            self._show_sidebar()
            cv = self._key_canvas
            if cv is not None and not cv.winfo_ismapped():
                cv.pack(fill="x", padx=PAD_PANEL, pady=(2, 10))
            self._select(self._sel)       # back to the slide-rule view

    def _refresh_header_icons(self) -> None:
        """Set every header button's drawn icon to match its state.

        Each header button carries its glyph's name in ``_icon_name``;
        ``_style_toggle`` redraws the icon whenever a toggle's tint
        changes, so this is only needed once the buttons exist: after a
        rebuild, which creates fresh, untinted buttons."""
        states = {"menu": False, "circle": self._circle,
                  "quiz": self._quiz, "compare": self._compare,
                  "stats": self._stats}
        for btn in (self._sidebar_btn, self._circle_btn, self._quiz_btn,
                    self._compare_btn, self._stats_btn):
            name = getattr(btn, "_icon_name", None)
            if name is not None:
                btn.configure(image=_header_icon(str(name),
                                                 states[str(name)]))

    def _toggle_circle(self) -> None:
        """**◉** button: enter/leave a circle of keys, the twelve keys as
        a clickable wheel that retunes the rule when a node is clicked.
        The sidebar and the key rule stay put: this is an alternative way
        to pick a key, not a full-screen mode.  The circle and the quiz
        share the main panel, so entering one folds the other away."""
        self._circle = not self._circle
        self._style_toggle(self._circle_btn, self._circle)
        if self._circle and (self._compare or self._stats):
            # The comparison panel and the dashboard fold themselves away
            # when the wheel takes the main panel, and whatever they hid
            # (the sidebar for both, the key rule for the dashboard)
            # comes back around the wheel.
            self._compare = False
            self._stats = False
            self._style_toggle(self._compare_btn, self._compare)
            self._style_toggle(self._stats_btn, self._stats)
            if not self._sidebar_frame.winfo_ismapped():
                self._leave_fullscreen()
        if self._circle and self._quiz:
            self._quiz = False
            self._style_toggle(self._quiz_btn, self._quiz)
            # The quiz had folded the browsing view away; the circle is
            # *not* a full-screen mode, so restore what the quiz hid;
            # the sidebar and key rule stay put around the wheel.
            self._show_sidebar()
            cv = self._key_canvas
            if cv is not None and not cv.winfo_ismapped():
                cv.pack(fill="x", padx=PAD_PANEL, pady=(2, 10))
        self._render_main()

    def _enter_fullscreen(self) -> None:
        """Fold the browsing sidebar and the key rule away: the statistics
        dashboard, like the quiz, takes the whole window while it is
        showing."""
        self._hide_sidebar()
        if self._key_canvas is not None:
            self._key_canvas.pack_forget()

    def _leave_fullscreen(self) -> None:
        """Restore what :meth:`_enter_fullscreen` folded away."""
        self._show_sidebar()
        cv = self._key_canvas
        if cv is not None and not cv.winfo_ismapped():
            cv.pack(fill="x", padx=PAD_PANEL, pady=(2, 10))

    def _toggle_compare(self) -> None:
        """**⇄** button: enter/leave the comparison panel, showing two
        structures side by side.  Shared notes glow in the accent colour on both
        tracks; each structure's own notes carry that side's colour, and a
        text summary names the shared, exclusive, semitone and spelling
        differences below the tracks.  The sidebar folds away, but the key
        rule stays visible so the key can be changed while comparing."""
        self._compare = not self._compare
        self._style_toggle(self._compare_btn, self._compare)
        if self._compare:
            # One view at a time: the quiz and the dashboard fold away.
            if self._quiz:
                self._quiz = False
                self._style_toggle(self._quiz_btn, False)
            self._stats = False
            self._style_toggle(self._stats_btn, self._stats)
            if self._circle:
                self._circle = False
                self._style_toggle(self._circle_btn, self._circle)
            # Only the sidebar folds: the key rule stays on screen so a
            # key can be changed while comparing structures.
            self._hide_sidebar()
            self._render_compare()
        else:
            self._leave_fullscreen()
            self._render_main()

    def _toggle_stats(self) -> None:
        """**∑** button: enter/leave the learning-statistics dashboard:
        per-category accuracy from the locally saved stats, with a reset
        button.  No cloud and no analytics: everything lives in the same
        per-user settings file as the language and the best streak."""
        self._stats = not self._stats
        self._style_toggle(self._stats_btn, self._stats)
        if self._stats:
            # One view at a time: the quiz and the comparison panel fold
            # away.
            if self._quiz:
                self._quiz = False
                self._style_toggle(self._quiz_btn, False)
            self._compare = False
            self._style_toggle(self._compare_btn, self._compare)
            if self._circle:
                self._circle = False
                self._style_toggle(self._circle_btn, self._circle)
            self._enter_fullscreen()
            self._render_stats()
        else:
            self._leave_fullscreen()
            self._render_main()

    def _set_quiz_mode(self, mode: str) -> None:
        """Switch the question pool (simple/advanced/chords/key) and draw
        anew."""
        if mode == self._quiz_mode:
            return
        self._quiz_mode = mode
        self._new_question()        # _render_quiz rebuilds the pool picker

    def _on_quiz_pool_pick(self, name: str) -> None:
        """The question-pool dropdown changed: switch pools.  The dropdown
        shows localised names, so the display name maps back to its pool
        id here before handing over to :meth:`_set_quiz_mode`."""
        mode = getattr(self, "_quiz_pool_labels", {}).get(name)
        if mode:
            self._set_quiz_mode(mode)

    def _quiz_pools(self) -> tuple[tuple[str, str], ...]:
        """(localised pool name, pool id) pairs for the question-pool
        picker, in picker order.  One source of truth: both the quiz
        card's build and its refresh read the pools from here, so they
        can never drift apart."""
        return ((S["quiz_simple"], "simple"),
                (S["quiz_advanced"], "advanced"),
                (S["quiz_chords"], "chords"),
                (S["quiz_key"], "key"),
                (S["quiz_intervals"], "intervals"),
                (S["quiz_notes"], "notes"),
                (S["quiz_build"], "build"),
                (S["quiz_adaptive"], "adaptive"))

    def _effective_quiz_mode(self) -> str:
        """The mode a question is actually asked in: the picked pool,
        or, for the Adaptive pool, whatever tier the current streak has
        unlocked.  Adaptive starts on the basic scales, promotes to every
        scale plus chords after three in a row, and opens everything
        (intervals, keys) after six."""
        if self._quiz_mode != "adaptive":
            return self._quiz_mode
        if self._streak >= 6:
            return random.choice(("advanced", "chords", "intervals", "key"))
        if self._streak >= 3:
            return random.choice(("advanced", "chords"))
        return "simple"

    def _scale_pool(self, mode: str) -> list[music.Row]:
        """The rows the *mode* may ask about.  Scale quizzes exclude chord
        rows (they strum rather than arpeggiate and would give the
        question away); the chord quiz asks about basic triads and
        sevenths instead.  Simple restricts further to the basic scales,
        advanced draws on everything."""
        if mode == "chords":
            return [row for row in music.CHORDS
                    if row.title in CHORD_QUIZ_TITLES]
        rows = [row for row, _ in self._items
                if not self._is_chord_row(row)]
        if mode == "simple":
            common = {id(r) for r in SIMPLE_ROWS}
            rows = [row for row in rows if id(row) in common]
        return rows

    def _new_question(self) -> None:
        """Pick a random question and offer its name among distractors.
        The question stays silent until the ▶ button (or Space) sounds it,
        so listening is always a deliberate act.  Which question depends
        on the picked pool; the Adaptive pool grows with the streak."""
        self._stop_play()
        self._quiz_row_end = 0.0           # nothing sounds until ▶ is pressed
        self._quiz_interval = None
        self._quiz_note = None
        # The row is cleared too: a stale row from an earlier scale or
        # chord question would otherwise keep playing instead of the
        # note or dyad the note/interval questions need (and the answer
        # reveal would append the wrong row's explanation).
        self._quiz_row = None
        self._quiz_root = None
        mode = self._effective_quiz_mode()
        self._quiz_asked_mode = mode
        if mode == "key":
            self._new_key_question()
            return
        if mode == "intervals":
            self._new_interval_question()
            return
        if mode == "notes":
            self._new_note_question()
            return
        if mode == "build":
            self._new_build_question()
            return
        pool = self._scale_pool(mode)
        self._quiz_row = random.choice(pool)
        self._quiz_root = next((r for r0, r in self._items
                                if r0 is self._quiz_row), None)
        others = [r for r in pool if r is not self._quiz_row]
        self._quiz_options = ([self._quiz_row]
                              + random.sample(others, min(3, len(others))))
        random.shuffle(self._quiz_options)
        self._quiz_correct = self._quiz_row
        self._quiz_answered = False
        self._render_quiz()

    def _new_key_question(self) -> None:
        """**Key mode**: sound the major scale rooted at a random key's
        tonic and ask which of four keys it is.  The tonic is the one thing
        every major scale announces outright, so this trains hearing the
        key itself instead of naming the scale."""
        key = random.choice(music.KEYS)
        self._quiz_row = music.MODE_ROWS[0]      # the major scale
        self._quiz_root = key.tonic
        others = [k for k in music.KEYS if k is not key]
        self._quiz_options = [key] + random.sample(others, 3)
        random.shuffle(self._quiz_options)
        self._quiz_correct = key
        self._quiz_answered = False
        self._render_quiz()

    def _new_interval_question(self) -> None:
        """**Interval mode**: sound two notes a random interval apart and
        ask which interval was heard.  The notes sound together, a dyad,
        the way intervals are trained in class, so the question is about
        the *distance*, not the timing."""
        key = random.choice(music.KEYS)
        semi = random.randint(1, 12)
        self._quiz_note = key.tonic
        self._quiz_interval = semi
        correct = _NamedOption(music.interval_name(semi))
        others = [n for n in range(1, 13) if n != semi]
        self._quiz_options = ([correct]
                              + [_NamedOption(music.interval_name(n))
                                 for n in random.sample(others, 3)])
        random.shuffle(self._quiz_options)
        self._quiz_correct = correct
        self._quiz_answered = False
        self._render_quiz()

    def _new_note_question(self) -> None:
        """**Note mode**: sound one note and ask which of four names it
        carries.  The note is a random pitch class, spelled conventionally
        (sharps above the naturals, per the app's glyph convention)."""
        pc = random.randrange(12)
        note = music.Note(*_CHROMATIC[pc])
        self._quiz_note = note
        correct = _NamedOption(note.name)
        others = [p for p in range(12) if p != pc]
        self._quiz_options = ([correct]
                              + [_NamedOption(music.Note(*_CHROMATIC[p]).name)
                                 for p in random.sample(others, 3)])
        random.shuffle(self._quiz_options)
        self._quiz_correct = correct
        self._quiz_answered = False
        self._render_quiz()

    def _new_build_question(self) -> None:
        """**Build mode**: sound a row and ask which set of note names
        builds it.  The options are note-name sets: the correct row's
        spelling among three other rows', so the question trains the
        pattern-to-notes mapping, not the row's name."""
        rows = [(row, root) for row, root in self._items
                if not self._is_chord_row(row)]
        row, root = random.choice(rows)
        self._quiz_row = row
        self._quiz_root = root

        def set_name(r: music.Row, rt: music.Note) -> str:
            notes = music.spell(rt, list(r.pattern))
            return ", ".join(_display_note_name(n) for n in notes)

        correct = _NamedOption(set_name(row, root))
        seen = {correct.name}
        pool: list[str] = []
        for r0, rt in rows:
            if r0 is row:
                continue
            name = set_name(r0, rt)
            if name not in seen:
                seen.add(name)
                pool.append(name)
        self._quiz_options = ([correct]
                              + [_NamedOption(n)
                                 for n in random.sample(pool, min(3, len(pool)))])
        random.shuffle(self._quiz_options)
        self._quiz_correct = correct
        self._quiz_answered = False
        self._render_quiz()

    def _play_quiz_row(self) -> None:
        """Sound the current quiz row (same synthesis as normal playback):
        scale rows arpeggiate note by note, chord rows strum.  The ↕ toggle
        does not apply here: the quiz always asks for the row as drawn.
        """
        row = self._quiz_row
        root_note = self._quiz_root     # set by _new_question / _new_key_question
        if row is None and self._quiz_note is not None:
            # Note & interval questions: sound the note alone, or the note
            # plus its interval note *together* (a dyad).  These questions
            # have no row, so the row machinery below does not apply.
            base = self._tonic_midi(self._quiz_note)
            buf = array("h")
            buf.extend(audio.pluck(440.0 * 2 ** ((base - 69) / 12), NOTE_DUR))
            if self._quiz_interval is not None:
                f2 = 440.0 * 2 ** ((base + self._quiz_interval - 69) / 12)
                b2 = audio.pluck(f2, NOTE_DUR)
                mixed = array("h")
                for x, y in zip(buf, b2, strict=True):
                    mixed.append(max(-32768, min(32767, x + y)))
                buf = mixed
            self._player.play(buf.tobytes())
            total_ms = int(NOTE_DUR * 1000)
            self._quiz_row_end = (time.monotonic()
                                  + (total_ms + PLAY_LEAD_MS + 120) / 1000.0)
            self._set_listen_lit(True)
            self._after_ids.append(self.root.after(
                total_ms + PLAY_LEAD_MS + 120,
                lambda: self._set_listen_lit(False)))
            return
        if row is None or root_note is None:
            return
        freqs = self._note_freqs(row, root_note)
        buf, total_ms = self._sequence_audio(freqs, self._is_chord_row(row))
        self._player.play(buf.tobytes())
        # Remember when the row stops sounding: an answer clicked while the
        # row still plays queues its jingle for this moment instead of
        # cutting the row off (the output channel is single).
        self._quiz_row_end = (time.monotonic()
                              + (total_ms + PLAY_LEAD_MS + 120) / 1000.0)
        # Light the Listen button for the duration of the sound, then
        # glide it back down (the timer rides _after_ids so a new question
        # cancels it).
        self._set_listen_lit(True)
        self._after_ids.append(self.root.after(
            total_ms + PLAY_LEAD_MS + 120,
            lambda: self._set_listen_lit(False)))

    def _set_listen_lit(self, lit: bool) -> None:
        """Light the quiz's Listen button while the mystery row sounds:
        an accent-filled look that glides back to the resting bordered
        button, so the sound's duration is visible at a glance."""
        btn = self._quiz_play_btn
        if btn is None or not btn.winfo_exists():
            return
        p = PALETTE
        self._tween_color(btn, "fg_color", p["accent"] if lit else p["card"])
        # Keep the hover colour locked to the fill in both states: the
        # button must not flash a highlight when the pointer passes over
        # it, lit or resting.
        self._tween_color(btn, "hover_color",
                          "#756EE0" if lit else p["card"])
        self._tween_color(btn, "text_color",
                          "#FFFFFF" if lit else p["accent"])

    def _build_strum_controls(self, parent) -> None:
        """Build the strum-speed slider + readout inside *parent* (a chord
        row's title bar in the main view, or the chord quiz).  Both views
        share one speed (:attr:`_strum_s`), so moving the slider here also
        changes the strum there.  The readout packs first so it sits at the
        far right with the slider to its left, matching the playback-speed
        pair."""
        p = PALETTE
        self._strum_label = ctk.CTkLabel(
            parent, font=F_DEGREE, text_color=p["muted"],
            text=S["strum_speed"].format(round(self._strum_s * 1000)))
        self._strum_label.pack(side="right")
        self._strum_slider = self._new_slider(parent, 0.40, 0.02, 38,
                                              self._strum_s)
        self._strum_slider.pack(side="right", padx=(0, 8))
        self._strum_slider.configure(command=self._on_strum_speed)

    def _new_slider(self, parent, lo: float, hi: float, steps: int,
                    value: float) -> ctk.CTkSlider:
        """The app's one slider look (border-coloured track, accent fill and
        knob, hand cursor), set to *value*.  Both speed sliders (playback ×,
        strum ms) go through here so they can never drift apart visually."""
        p = PALETTE
        s = ctk.CTkSlider(parent, from_=lo, to=hi, number_of_steps=steps,
                          width=120, fg_color=p["border"],
                          progress_color=p["accent"],
                          button_color=p["accent"],
                          button_hover_color=p["hover"], cursor="hand2")
        s.set(value)
        return s

    def _on_strum_speed(self, value: float) -> None:
        """Strum-speed slider moved (chord rows and the chord quiz share
        this speed): set the gap between strummed notes and update the
        readout."""
        self._strum_s = float(value)
        if (self._strum_label is not None
                and self._strum_label.winfo_exists()):
            self._strum_label.configure(
                text=S["strum_speed"].format(round(self._strum_s * 1000)))

    def _score_text(self) -> str:
        return "   ·   ".join((
            S["score"].format(self._quiz_score, self._quiz_total),
            S["streak_best"].format(self._streak, self._best_streak)))

    def _sfx(self, correct: bool) -> None:
        """Answer sound effect, synthesised like every other sound.  A right
        answer plays the short jingle: the chime's top two notes (G5 -> C6,
        a clean rising fifth) on bell partials with tight gaps, sleek rather
        than kiddish, and the *same* sound every time, whether or
        not it beats the high score.  A miss gets a two-note descending
        "bonk" whose low tail wobbles for a comic deflating effect."""
        buf = array("h")
        if correct:
            for f, vol in ((783.99, 0.85), (1046.50, 1.00)):
                buf.extend(audio.bell(f, 0.38, vol))
                buf.extend(array("h", bytes(2 * int(SAMPLE_RATE * 0.05))))
        else:
            buf.extend(audio.bonk(233.08, 185.00, 0.17))   # B♭3 → F♯3
            buf.extend(array("h", bytes(2 * int(SAMPLE_RATE * 0.03))))
            buf.extend(audio.bonk(185.00, 138.59, 0.42, wobble=0.035))
        self._player.play(buf.tobytes())

    def _sfx_later(self, correct: bool) -> None:
        """Play the answer jingle: now, or once the mystery row ends.

        An answer can be clicked while the row still sounds (the click
        registers at once and the reveal snaps), but the single output
        channel would cut the row off mid-note; so while the row plays the
        jingle waits for its end instead of interrupting it."""
        if self._quiz_row_end and time.monotonic() < self._quiz_row_end:
            delay_ms = int((self._quiz_row_end - time.monotonic()) * 1000)
            self._after_ids.append(
                self.root.after(delay_ms, lambda: self._sfx(correct)))
        else:
            self._sfx(correct)

    def _answer(self, opt) -> None:
        """An option was clicked (or a number key pressed): score it, play the
        answer sound, and reveal.  A right pick grows the streak (and the
        best-run high score); one miss resets the streak.  *opt* is a Row
        (scale/chord modes) or a Key (key mode)."""
        if self._quiz_answered or self._quiz_correct is None:
            return
        self._quiz_answered = True
        self._quiz_total += 1
        p = PALETTE
        correct = opt is self._quiz_correct
        self._record_stats(correct)
        if correct:
            self._quiz_score += 1
            self._streak += 1
            if self._streak > self._best_streak:
                self._best_streak = self._streak
                i18n.save_best_streak(self._best_streak)
            self._quiz_feedback.configure(
                text=S["correct"].format(self._option_name(opt)),
                text_color=p["correct"])
        else:
            self._streak = 0                 # one miss resets the run
            self._quiz_feedback.configure(
                text=S["not_quite"].format(
                    self._option_name(self._quiz_correct)),
                text_color=p["wrong"])
        row = self._quiz_row
        if row is not None and row.description:
            # The musical explanation: every row carries a short theory
            # note, and the reveal is exactly the moment to read it.
            text = self._quiz_feedback.cget("text")
            self._quiz_feedback.configure(text=text + "\n" + row.description)
        self._sfx_later(correct)
        for o, btn in zip(self._quiz_options, self._quiz_option_btns,
                          strict=True):
            if not btn.winfo_exists():
                continue
            if o is self._quiz_correct or o is opt:
                colour = p["correct"] if o is self._quiz_correct else p["wrong"]
                # Snap, don't tween: the reveal should land the instant you
                # click, and eight simultaneous colour glides made the
                # answer feel mushy.
                btn.configure(fg_color=colour, hover_color=colour,
                              text_color="#FFFFFF")
        self._quiz_score_label.configure(text=self._score_text())

    def _option_name(self, opt) -> str:
        """Display name of an answer option: a key's name in key mode, a
        name's own text for name options (intervals, notes, note sets), a
        row's pretty title otherwise."""
        if isinstance(opt, music.Key):
            return opt.name
        if isinstance(opt, _NamedOption):
            return opt.name
        return pretty_title(opt)

    def _record_stats(self, correct: bool) -> None:
        """One answered question goes into the local learning statistics,
        keyed by the mode the question was actually asked in (so the
        Adaptive pool's promotions show up where they belong), and the
        file is written back so the dashboard survives between launches."""
        cat = self._quiz_asked_mode
        entry = self._stats_data.get(cat)
        if not isinstance(entry, dict):
            entry = {"asked": 0, "right": 0}
            self._stats_data[cat] = entry
        entry["asked"] = int(entry.get("asked", 0)) + 1
        if correct:
            entry["right"] = int(entry.get("right", 0)) + 1
        i18n.save_stats(self._stats_data)

    def _render_quiz(self) -> None:
        """Quiz view: one centred question card holds everything the
        question needs: the pool picker, the live score, the big ▶ Listen
        button, the feedback line and four numbered options.

        The card is built **once**; every later question just refreshes it
        in place (:meth:`_update_quiz_view`).  Tearing the whole view down
        per question flickered and lagged, and the variable-height feedback
        and hint lines used to resize the card and re-centre every element
        mid-play, so those lines live in height-locked boxes
        (``pack_propagate(False)``) and the card never changes size.
        Leaving quiz mode (or switching language) destroys the card with
        its parent; the ``winfo_exists`` guard rebuilds it on next entry."""
        p = PALETTE
        self._stop_play()
        self._cells_cache = None
        self._track_canvas = None          # the row-view track is gone
        self._circle_canvas = None         # the wheel view is gone too
        self._circle_hint = None
        card = getattr(self, "_quiz_card", None)
        if card is not None and card.winfo_exists():
            self._update_quiz_view()
            return
        for child in self._main.winfo_children():
            child.destroy()

        wrap = ctk.CTkFrame(self._main, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=PAD_PANEL, pady=(24, 18))

        # Footer first (side="bottom") so the card centres in the space
        # above it.  Exit quiz (plain, left) restores the browsing view;
        # Next question (accent, right) also serves as "skip".
        foot = ctk.CTkFrame(wrap, fg_color="transparent")
        foot.pack(side="bottom", fill="x")
        _action_button(foot, S["exit_quiz"], self._toggle_quiz,
                       font=F_ACTION).pack(side="left")
        _action_button(foot, S["next_question"], self._new_question,
                       font=F_ACTION, accent=True).pack(side="right")

        # -- the question card -----------------------------------------------------
        card = ctk.CTkFrame(wrap, fg_color=p["card"], border_width=1,
                            border_color=p["border"], corner_radius=14)
        card.pack(expand=True)             # centres the card in the window
        self._quiz_card = card
        # Wide enough that the two option columns fit the longest possible
        # option name ("Harmonic Minor - Aeolian Major Seventh - arabic"
        # needs ~305px at 13pt; CTkButton has no text wrapping, so a narrow
        # card clips the option text silently).
        inner = ctk.CTkFrame(card, fg_color="transparent", width=680)
        inner.pack(padx=30, pady=(20, 22))

        # Card header: the question-pool picker (left) and the live score
        # (right) in a bordered chip, so the score reads as a stat rather
        # than stray text.
        top = ctk.CTkFrame(inner, fg_color="transparent")
        top.pack(fill="x")
        pools = self._quiz_pools()
        self._quiz_pool_labels = dict(pools)
        current = next(lbl for lbl, mo in pools if mo == self._quiz_mode)
        self._quiz_pool_var = tk.StringVar(value=current)
        _dropdown(top, [lbl for lbl, _ in pools],
                  self._on_quiz_pool_pick, width=210,
                  variable=self._quiz_pool_var).pack(side="left")
        chip = ctk.CTkFrame(top, fg_color=p["bg"], border_width=1,
                            border_color=p["border"], corner_radius=10)
        chip.pack(side="right")
        self._quiz_score_label = ctk.CTkLabel(
            chip, text=self._score_text(), font=F_BODY,
            text_color=p["muted"])
        self._quiz_score_label.pack(padx=12, pady=6)

        # The pool explanation sits under the picker it describes.  It
        # wraps to as many lines as the language needs (three in English,
        # four in some), so the box follows its content instead of being
        # height-locked: a locked box clipped the last line.
        hint_box = ctk.CTkFrame(inner, fg_color="transparent")
        hint_box.pack(fill="x", pady=(8, 0))
        self._quiz_hint_label = ctk.CTkLabel(
            hint_box, text=S["quiz_mode_hint"], font=F_DEGREE,
            text_color=p["muted"], anchor="w", justify="left",
            wraplength=640)
        self._quiz_hint_label.pack(anchor="w", pady=(2, 0))

        # -- the question ---------------------------------------------------------
        self._quiz_title_label = ctk.CTkLabel(
            inner, text="", font=F_TITLE, text_color=p["text"],
            anchor="center")
        self._quiz_title_label.pack(fill="x", pady=(14, 0))

        # -- listen control: the card's hero button, lit while it sounds ----
        play_row = ctk.CTkFrame(inner, fg_color="transparent")
        play_row.pack(pady=(12, 0))
        play_btn = _action_button(play_row, S["play"], self._play_quiz_row,
                                  font=F_ACTION, width=170, height=46,
                                  corner=12)
        # hover_color tracks fg_color in both states (see
        # _set_listen_lit), so hovering the button never tints it, which
        # is the click-and-hover highlight the user asked to get rid of.
        play_btn.configure(border_width=1, border_color=p["accent"],
                           text_color=p["accent"], hover_color=p["card"])
        play_btn.pack()
        self._quiz_play_btn = play_btn
        ctk.CTkLabel(play_row, text=S["listen_hint"].strip(),
                     font=F_DEGREE, text_color=p["muted"]).pack(pady=(8, 0))

        # Strum-speed controls (chord mode only), shared with chord rows in
        # the main view.  Built once here and shown/hidden per mode by
        # _update_quiz_view, so switching modes never rebuilds them.
        self._strum_box = ctk.CTkFrame(inner, fg_color="transparent")
        self._build_strum_controls(self._strum_box)

        # -- feedback line: the verdict plus the row's musical explanation
        # can run to four or five lines at this font (a 157-character
        # description over a two-line "Not quite…"), so the box follows
        # its content rather than a fixed height, which clipped the last
        # line of the longer explanations ---------------------------------
        fb_box = ctk.CTkFrame(inner, fg_color="transparent")
        fb_box.pack(fill="x", pady=(10, 0))
        self._fb_box = fb_box               # anchor for the strum box's
        # pack(before=...), because a re-packed strum box would otherwise
        # land at the end of the pack order, i.e. below the options.
        self._quiz_feedback = ctk.CTkLabel(
            fb_box, text=S["feedback_default"], font=F_ACTION,
            text_color=p["muted"], anchor="center", wraplength=640,
            justify="center")
        self._quiz_feedback.pack(expand=True)

        # -- the four options: numbered, so the 1–4 answer keys are
        # discoverable from the button faces themselves.  The buttons
        # persist across questions, so each click refers to its *slot*,
        # never to a captured option (see _answer_by_index). -----------
        grid = ctk.CTkFrame(inner, fg_color="transparent")
        grid.pack(fill="x", pady=(10, 0))
        self._quiz_option_btns = []
        for i in range(4):
            btn = _action_button(
                grid, "", lambda i=i: self._answer_by_index(i),
                font=F_ACTION, height=48, corner=10)
            btn.grid(row=i // 2, column=i % 2, sticky="ew", padx=6, pady=6)
            grid.grid_columnconfigure(i % 2, weight=1)
            self._quiz_option_btns.append(btn)

        self._update_quiz_view()

    def _update_quiz_view(self) -> None:
        """Refresh the built quiz card for the current question and mode:
        the title, pool picker and its hint, the score chip, the feedback
        line, and the four numbered option buttons.  Any answer tint left
        on an option from the previous question glides back to the resting
        card colour.  Called after every build and every new question, so
        the view never needs tearing down."""
        p = PALETTE
        mode = self._quiz_asked_mode     # the mode the question asks in
        if mode == "chords":
            title = S["which_chord"]
        elif mode == "key":
            title = S["which_key"]
        elif mode == "intervals":
            title = S["which_interval"]
        elif mode == "notes":
            title = S["which_note"]
        elif mode == "build":
            title = S["which_note_set"]
        else:
            title = S["which_scale"]
        self._quiz_title_label.configure(text=title)
        self._quiz_hint_label.configure(text=S["quiz_mode_hint"])
        pools = self._quiz_pools()
        self._quiz_pool_labels = dict(pools)
        self._quiz_pool_var.set(
            next(lbl for lbl, mo in pools if mo == self._quiz_mode))
        self._quiz_score_label.configure(text=self._score_text())
        self._quiz_feedback.configure(text=S["feedback_default"],
                                      text_color=p["muted"])
        if mode == "chords":
            self._strum_box.pack(pady=(10, 0), before=self._fb_box)
        else:
            self._strum_box.pack_forget()
        # CTkButton never resizes to its text (and has no wrapping), so a
        # long option name ("Harmonic Minor - Aeolian Major Seventh -
        # arabic") would clip inside a default-width button.  Size all
        # four buttons to the widest option of this question: uniform
        # widths keep the 2x2 grid tidy and nothing clips.
        widest = (max(_text_width(f"{i + 1}.  {self._option_name(o)}",
                                  F_ACTION)
                      for i, o in enumerate(self._quiz_options))
                  if self._quiz_options else 0)
        for i, (o, btn) in enumerate(zip(self._quiz_options,
                                         self._quiz_option_btns,
                                         strict=True)):
            btn.configure(text=f"{i + 1}.  {self._option_name(o)}",
                          width=widest + 12 if widest else None)
            # Glide any previous question's answer tint back off.
            self._tween_color(btn, "fg_color", p["card"])
            self._tween_color(btn, "hover_color", p["hover"])
            self._tween_color(btn, "text_color", p["text"])

    def _answer_by_index(self, i: int) -> None:
        """An option button was clicked: answer with the option now in
        slot *i*.  The buttons persist across questions, so a click
        refers to its slot, not to a captured option object."""
        if i < len(self._quiz_options):
            self._answer(self._quiz_options[i])

    # -- main panel ---------------------------------------------------------------

    def _render_main(self) -> None:
        if self._quiz:
            self._render_quiz()
            return
        if self._compare:
            self._render_compare()
            return
        if self._stats:
            self._render_stats()
            return
        if self._circle:
            self._render_circle()
            return
        p = PALETTE
        self._cells_cache = None              # new selection -> recompute cells
        self._stop_play()                     # switching rows stops the sound
        for child in self._main.winfo_children():
            child.destroy()
        row, root_note = self._items[self._sel]

        wrap = ctk.CTkFrame(self._main, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=PAD_PANEL, pady=(24, 18))

        # -- title + descriptor ---------------------------------------------------
        # The descriptor after the dash goes to the subtitle (_sub_bits);
        # only the name part belongs in the big title.
        name = pretty_title(row).partition(" - ")[0]
        title_row = ctk.CTkFrame(wrap, fg_color="transparent")
        title_row.pack(fill="x")
        self._play_btn = _action_button(title_row, "▶", self._toggle_play,
                                        font=F_ICON, width=42)
        self._play_btn.pack(side="left", padx=(0, 8))

        # ↕ up-and-down toggle + ⟳ loop toggle, tinted while active (hover
        # tint is state-aware via _style_toggle).
        self._updown_btn = _action_button(title_row, "↕", self._toggle_updown,
                                          font=F_ICON, width=42)
        self._updown_btn.pack(side="left", padx=(0, 8))
        self._style_toggle(self._updown_btn, self._updown)

        self._loop_btn = _action_button(title_row, "⟳", self._toggle_loop,
                                        font=F_ICON, width=42)
        self._loop_btn.pack(side="left", padx=(0, 12))
        self._style_toggle(self._loop_btn, self._loop)

        ctk.CTkLabel(title_row, text=name.strip(), font=F_TITLE,
                     text_color=p["text"], anchor="w"
                     ).pack(side="left", fill="x")

        # -- the title row's single speed slider ----------------------------------
        # Chord rows get the strum-speed slider (the chord's real timing
        # control, shared with the chord quiz); scale rows get the playback
        # speed (×) slider.  One slider per row, never both, because two
        # sliders side by side read as two strum controls and cluttered
        # the title.
        if self._is_chord_row(row):
            self._build_strum_controls(title_row)
        else:
            self._speed_slider = self._new_slider(title_row, 0.5, 2.0, 15,
                                                  self._speed)
            self._speed_label = ctk.CTkLabel(
                title_row, text=f"{self._speed:.1f}\u00d7", font=F_DEGREE,
                text_color=p["muted"])
            # Pack the readout first so it sits at the far right with the
            # slider to its left.  Wire the command only after the initial
            # set() above so the label exists when the callback fires.
            self._speed_label.pack(side="right")
            self._speed_slider.pack(side="right", padx=(0, 8))
            self._speed_slider.configure(command=self._on_speed)

        # MIDI export: one click writes every catalogue row out as its
        # own Standard MIDI File into a folder of the user's choosing.
        # Packed last of the right-hand group, so it sits left of the
        # speed slider.
        self._export_all_btn = _action_button(
            title_row, S["export_midi"], self._export_all_midi,
            font=F_DEGREE, height=28)   # width auto-sizes: "MIDI olarak
        # dışa aktar" and friends are wider than any fixed width fits.
        self._export_all_btn.pack(side="right", padx=(0, 10))

        self._sub_label = ctk.CTkLabel(
            wrap, text=self._sub_bits(), font=F_SUBTITLE,
            text_color=p["muted"], anchor="w")
        self._sub_label.pack(fill="x", pady=(2, 0))

        if row.description:
            # A short educational note under the subtitle: shown only on
            # rows that carry one, so the interface never gains clutter.
            ctk.CTkLabel(wrap, text=row.description, font=F_HINT,
                         text_color=p["muted"], anchor="w",
                         wraplength=700, justify="left").pack(
                fill="x", pady=(4, 0))

        # -- the slide rule track ---------------------------------------------------
        cv = tk.Canvas(wrap, bg=p["bg"], highlightthickness=0)
        self._track_canvas = cv
        cv.pack(fill="both", expand=True, pady=(18, 0))
        cv.bind("<Configure>", lambda e: self._draw_track())
        cv.bind("<ButtonRelease-1>", self._click_track)
        cv.bind("<Motion>", self._hover_cursor)

        hint = ctk.CTkLabel(
            wrap,
            text=S["main_hint"],
            font=F_HINT, text_color=p["muted"])
        hint.pack(anchor="e", pady=(6, 0))
        self._hint_label = hint       # anchor for _flash_hint (MIDI export)

        self._draw_track()

    def _export_all_midi(self) -> None:
        """Write every catalogue row out as its own Standard MIDI File into
        a folder of the user's choosing: scale rows become practice
        exercises, chord rows strums.  One click for the whole library."""
        folder = filedialog.askdirectory(title=S["export_all_midi"])
        if not folder:
            return
        saved = 0
        used: set[str] = set()
        try:
            for row, root_note in self._items:
                if self._is_chord_row(row):
                    events = midi.chord_events(root_note,
                                               list(row.pattern),
                                               octave=self._octave)
                else:
                    events = midi.exercise_events(root_note,
                                                  list(row.pattern),
                                                  octave=self._octave)
                # Sanitise for the filesystem: chord codes like ``m6/9``
                # carry a ``/`` that would otherwise split the path into a
                # missing subdirectory, and Windows forbids ``:*?"<>|`` too.
                base = re.sub(r'[\\/:*?"<>|]', "_",
                              pretty_title(row)).replace(" ", "_")
                name, n = base, 2
                while name in used:            # never let two rows overwrite
                    name = f"{base}_{n}"       # each other's file
                    n += 1
                used.add(name)
                midi.write_midi(
                    os.path.join(folder, name + ".mid"),
                    events, track_name=pretty_title(row))
                saved += 1
        except OSError as exc:
            self._flash_hint(S["midi_error"].format(exc))
        else:
            self._flash_hint(S["midi_all_saved"].format(saved, folder))

    def _flash_hint(self, text: str) -> None:
        """Show *text* in the row view's hint line for a moment (the MIDI
        export's feedback), then restore the default hint."""
        hint = self._hint_label
        if hint is None or not hint.winfo_exists():
            return
        hint.configure(text=text, text_color=PALETTE["accent"])

        def restore() -> None:
            if hint.winfo_exists():
                hint.configure(text=S["main_hint"],
                               text_color=PALETTE["muted"])

        self._after_ids.append(self.root.after(2600, restore))

    # -- circle of keys -----------------------------------------------------------

    # The three circles, in wheel order: each entry is (mode id, i18n key).
    _CIRCLE_MODES = (("fifths", "circle_fifths"),
                     ("fourths", "circle_fourths"),
                     ("minors", "circle_minors"))

    def _render_circle(self) -> None:
        """A circle-of-keys view: the twelve keys as a clickable wheel,
        the current key lit in the accent colour.  Clicking a node retunes
        the rule to that key, with the header knob gliding there exactly like
        a slider drag.  A picker above the wheel switches between the three
        circles: **fifths** (C at twelve o'clock, clockwise by fifths),
        **fourths** (the mirror: clockwise by fourths, F at the top) and
        **minors** (each node labelled with the key's relative minor).
        The sidebar and the key rule stay put: this is an alternative way
        to pick a key, not a full-screen mode."""
        p = PALETTE
        self._cells_cache = None
        self._stop_play()
        self._track_canvas = None          # the row-view track is gone
        for child in self._main.winfo_children():
            child.destroy()
        wrap = ctk.CTkFrame(self._main, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=PAD_PANEL, pady=(24, 18))
        # Wheel picker: the app's one control look, centred above the wheel.
        labels = [S[key] for _, key in self._CIRCLE_MODES]
        picker = ctk.CTkSegmentedButton(
            wrap, values=labels, command=self._on_circle_mode)
        picker.configure(fg_color=p["card"], selected_color=p["accent"],
                         selected_hover_color="#756EE0",
                         unselected_color=p["card"],
                         unselected_hover_color=p["hover"],
                         text_color=p["text"], font=F_BODY, height=30,
                         corner_radius=8)
        picker.set(labels[[m for m, _ in self._CIRCLE_MODES]
                          .index(self._circle_mode)])
        picker.pack(anchor="center")
        cv = tk.Canvas(wrap, bg=p["bg"], highlightthickness=0)
        self._circle_canvas = cv
        cv.pack(fill="both", expand=True, pady=(10, 0))
        cv.bind("<Configure>", lambda e: self._draw_circle())
        cv.bind("<ButtonRelease-1>", self._click_circle)
        cv.bind("<Motion>", self._hover_circle)
        hint_key = dict(self._CIRCLE_MODES)[self._circle_mode]
        hint = ctk.CTkLabel(wrap, text=S[hint_key + "_hint"],
                            font=F_HINT, text_color=p["muted"])
        hint.pack(anchor="e", pady=(6, 0))
        self._circle_hint = hint
        self._draw_circle()

    def _on_circle_mode(self, label: str) -> None:
        """The wheel picker changed: redraw the wheel in that circle."""
        ids = [m for m, _ in self._CIRCLE_MODES]
        labels = [S[key] for _, key in self._CIRCLE_MODES]
        self._circle_mode = ids[labels.index(label)]
        hint = self._circle_hint
        if hint is not None and hint.winfo_exists():
            hint.configure(
                text=S[dict(self._CIRCLE_MODES)[self._circle_mode] + "_hint"])
        self._draw_circle()

    def _wheel_geometry(self) -> tuple[float, float, float] | None:
        """The wheel's (centre-x, centre-y, radius), or ``None`` when the
        circle canvas is absent or not laid out yet.  The radius leaves
        room for the outer key labels."""
        cv = self._circle_canvas
        if cv is None or cv.winfo_width() <= 1:
            return None
        w, h = cv.winfo_width(), cv.winfo_height()
        return w / 2.0, h / 2.0, max(60.0, min(w, h) / 2.0 - 84)

    def _circle_pos(self, pc: int) -> int:
        """The clockwise slot (0–11) a pitch class occupies on the current
        wheel: the fifths and minors wheels run C-at-twelve-o'clock
        clockwise by fifths (the minors wheel is the same circle read from
        the minor side), while the fourths wheel mirrors that, putting F (a
        fourth above C) at the top (the +11)."""
        return ((pc * 5 + 11) % 12 if self._circle_mode == "fourths"
                else (pc * 7) % 12)

    def _draw_circle(self) -> None:
        """Draw the wheel: a faint ring, one node + key name per key (the
        current key's node and name in the accent colour, with a spoke from
        the centre), and each key's relative minor muted inside the ring."""
        cv = self._circle_canvas
        geo = self._wheel_geometry()
        if cv is None or geo is None:
            return
        p = PALETTE
        cv.delete("all")
        self._circle_nodes = []
        cx, cy, R = geo
        cv.create_oval(cx - R, cy - R, cx + R, cy + R,
                       outline=p["border"], width=1)
        mode = self._circle_mode
        for i, key in enumerate(music.KEYS):
            ang = math.radians(-90 + self._circle_pos(key.tonic.pc) * 30)
            x = cx + R * math.cos(ang)
            y = cy + R * math.sin(ang)
            sel = i == self._key_idx
            if sel:
                cv.create_line(cx, cy, x, y, fill=p["accent_soft"], width=2)
            cv.create_oval(x - 4, y - 4, x + 4, y + 4,
                           fill=p["accent"] if sel else p["border"],
                           outline="")
            major = key.name.replace(" major", "")
            minor = _REL_MINOR[key.tonic.pc]
            outer, inner = ((minor, major) if mode == "minors"
                            else (major, minor))
            # Outer label: the clickable target.
            lx = cx + (R + 34) * math.cos(ang)
            ly = cy + (R + 34) * math.sin(ang)
            cv.create_text(lx, ly, text=outer,
                           font=(_UI_FONT, 10, "bold" if sel else "normal"),
                           fill=p["accent"] if sel else p["text"])
            # Inner label: the circle's other side, muted, not clickable.
            ix = cx + (R - 46) * math.cos(ang)
            iy = cy + (R - 46) * math.sin(ang)
            cv.create_text(ix, iy, text=inner,
                           font=F_DEGREE, fill=p["muted"])
            self._circle_nodes.append((lx, ly, i))

    def _circle_node_at(self, x: float, y: float) -> int | None:
        """Index of the key whose *slice* of the wheel contains canvas point
        (x, y), else ``None``.

        Each key owns a 30° pie slice running from the hub out past its
        label, so a click anywhere inside the wheel, whether on a node, on a
        key name, or on the empty ring between them, retunes to the key
        whose slice it landed in.  Only a click well outside the wheel (more than
        60 px past the rim) misses."""
        geo = self._wheel_geometry()
        if geo is None:
            return None
        cx, cy, R = geo
        dx, dy = x - cx, y - cy
        if math.hypot(dx, dy) > R + 60:
            return None
        ang = math.degrees(math.atan2(dy, dx))
        best: int | None = None
        best_d = 15.0001                    # half a slice: every angle
        for i, key in enumerate(music.KEYS):   # falls in exactly one slice
            pos = self._circle_pos(key.tonic.pc)
            diff = abs((ang - (-90 + pos * 30) + 180) % 360 - 180)
            if diff < best_d:
                best, best_d = i, diff
        return best

    def _click_circle(self, event) -> None:
        """Click anywhere in a key's slice of the wheel: retune the rule to
        that key (the header knob glides there, exactly like dragging it)."""
        idx = self._circle_node_at(event.x, event.y)
        if idx is not None:
            self._set_key(idx)

    def _hover_circle(self, event) -> None:
        """Hand cursor over any slice of the wheel so it reads as
        clickable."""
        cv = self._circle_canvas
        if not cv or cv.winfo_width() <= 1:
            return
        want = ("hand2"
                if self._circle_node_at(event.x, event.y) is not None
                else "arrow")
        if cv.cget("cursor") != want:
            cv.configure(cursor=want)

    # -- comparison panel ----------------------------------------------------------

    def _compare_pair(self) -> tuple[tuple[music.Row, music.Note],
                                      tuple[music.Row, music.Note]]:
        """The two (row, root) pairs the comparison panel currently shows,
        with the remembered indices clamped into range (a key change or a
        shorter list can never leave them dangling)."""
        last = max(0, len(self._items) - 1)
        a = min(max(self._compare_a, 0), last)
        b = min(max(self._compare_b, 0), last)
        return self._items[a], self._items[b]

    def _render_compare(self) -> None:
        """The comparison panel: two structures side by side.  Shared notes
        glow in the accent colour on *both* tracks; each structure's own
        notes carry that side's colour (blue for A, amber for B).  A text
        summary below names the shared notes, each side's exclusive notes
        and the semitone and spelling differences, every calculation
        through :func:`music.compare_rows`, so the model stays the single
        source of truth."""
        p = PALETTE
        self._stop_play()
        self._cells_cache = None
        self._track_canvas = None
        self._circle_canvas = None
        self._circle_hint = None
        for child in self._main.winfo_children():
            child.destroy()
        wrap = ctk.CTkFrame(self._main, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=PAD_PANEL, pady=(20, 16))
        card = ctk.CTkFrame(wrap, fg_color=p["card"], border_width=1,
                            border_color=p["border"], corner_radius=14)
        card.pack(fill="both", expand=True)
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=26, pady=(18, 16))

        ctk.CTkLabel(inner, text=S["compare_title"], font=F_TITLE,
                     text_color=p["text"]).pack(anchor="w")
        ctk.CTkLabel(inner, text=S["compare_hint"], font=F_HINT,
                     text_color=p["muted"], anchor="w", wraplength=860,
                     justify="left").pack(anchor="w", pady=(2, 10))

        # -- the two structure pickers ------------------------------------------------
        titles = [pretty_title(row) for row, _ in self._items]
        # The longest title sets the button width: "Harmonic Minor -
        # Aeolian Major Seventh - arabic" is 49 characters, and a narrow
        # button clips its text silently.  The +36 also leaves room for
        # the dropdown caret the scrollable picker appends.
        widest = max(_text_width(t, F_BODY) for t in titles) + 36
        pick = ctk.CTkFrame(inner, fg_color="transparent")
        pick.pack(fill="x")
        for side, idx in (("a", self._compare_a), ("b", self._compare_b)):
            col = ctk.CTkFrame(pick, fg_color="transparent")
            col.pack(side="left", expand=True, fill="x",
                     padx=(0, 10) if side == "a" else 0)
            ctk.CTkLabel(col, text=side.upper(), font=F_ACTION,
                         text_color=p["compare_" + side]).pack(anchor="w")
            # The list offers the whole catalogue, so these pickers use
            # the scrollable variant: a native dropdown menu would clip
            # the list at the screen edge with no way to reach the rest.
            _scroll_dropdown(
                col, titles,
                lambda v, s=side: self._on_compare_pick(s, v),
                width=widest,
                current=titles[min(max(idx, 0), len(titles) - 1)],
            ).pack(anchor="w")

        # -- the two mini tracks -------------------------------------------------------
        tracks = ctk.CTkFrame(inner, fg_color="transparent")
        tracks.pack(fill="both", expand=True, pady=(10, 0))
        self._compare_tracks = {}
        for side in ("a", "b"):
            row_frame = ctk.CTkFrame(tracks, fg_color="transparent")
            row_frame.pack(fill="x", pady=(0, 6))
            play = _action_button(row_frame, "▶",
                                  lambda s=side: self._play_compare(s),
                                  font=F_ICON, width=36)
            play.pack(side="left", padx=(0, 8))
            cv = tk.Canvas(row_frame, bg=p["bg"], height=88,
                           highlightthickness=0)
            cv.pack(side="left", fill="x", expand=True)

            def redraw(_e: object = None, s: str = side) -> None:
                self._draw_compare_track(s)

            cv.bind("<Configure>", redraw)
            self._compare_tracks[side] = cv

        # -- the text summary -----------------------------------------------------------
        self._compare_summary = ctk.CTkLabel(
            inner, text="", font=F_BODY, text_color=p["text"],
            anchor="w", justify="left", wraplength=880)
        self._compare_summary.pack(fill="x", pady=(8, 0))

        self._update_compare_summary()

    def _on_compare_pick(self, side: str, title: str) -> None:
        """A structure picker changed: remember the chosen item (by title,
        which is unique enough for the lookup) and redraw both tracks and
        the summary."""
        for i, (row, _) in enumerate(self._items):
            if pretty_title(row) == title:
                setattr(self, f"_compare_{side}", i)
                break
        self._draw_compare()

    def _draw_compare(self) -> None:
        """Redraw both mini tracks and the summary for the current picks."""
        (a_row, a_root), (b_row, b_root) = self._compare_pair()
        cmp_ = music.compare_rows(a_row, b_row, a_root, b_root)
        common_pcs = {n.pc for n in cmp_.common}
        for side, pair in (("a", (a_row, a_root)),
                           ("b", (b_row, b_root))):
            self._draw_compare_track(side, pair[0], pair[1], common_pcs)
        self._update_compare_summary(cmp_)

    def _draw_compare_track(self, side: str,
                            row: music.Row | None = None,
                            root: music.Note | None = None,
                            common_pcs: set | None = None) -> None:
        """One mini track: the structure's chips, shared notes in the
        accent colour, exclusive notes in the side's colour.  Called both
        from :meth:`_draw_compare` (full redraw) and from the canvas's
        ``<Configure>`` binding (first layout), hence the optional args."""
        cv = self._compare_tracks.get(side)
        if cv is None or cv.winfo_width() <= 1:
            return
        p = PALETTE
        cv.delete("all")
        if row is None or root is None:
            (pair_a, pair_b) = self._compare_pair()
            row, root = pair_a if side == "a" else pair_b
            cmp_ = music.compare_rows(pair_a[0], pair_b[0],
                                      pair_a[1], pair_b[1])
            common_pcs = {n.pc for n in cmp_.common}
        if common_pcs is None:
            common_pcs = set()
        cells = music.row_cells(row, root)
        max_off = max((c.offset for c in cells), default=0) or 1
        w, h = cv.winfo_width(), cv.winfo_height()
        semi_px = min(SEMI_PX, (w - 2 * TRACK_PAD) / (max_off + 1))
        chip_hw = min(24, max(15, int(semi_px * 0.46)))
        x0 = (w - max_off * semi_px) / 2       # centred, like the main track
        cy = h // 2
        own_col = p["compare_" + side]
        for cell in cells:
            x = x0 + cell.offset * semi_px
            pc = (root.pc + cell.offset) % 12
            fill = p["accent"] if pc in common_pcs else own_col
            _round_rect(cv, x - chip_hw, cy - 24, x + chip_hw, cy + 24, 10,
                        fill=fill, outline="")
            cv.create_text(x, cy, text="\n".join(cell.halves[0]),
                           font=F_CHIP, fill="#FFFFFF", justify="center")

    def _update_compare_summary(self,
                                cmp_: music.Comparison | None = None) -> None:
        """The panel's text summary: shared notes, each side's exclusive
        notes, semitone differences and spelling differences, so nothing
        is communicated by colour alone."""
        lab = self._compare_summary
        if lab is None or not lab.winfo_exists():
            return
        if cmp_ is None:
            (a_row, a_root), (b_row, b_root) = self._compare_pair()
            cmp_ = music.compare_rows(a_row, b_row, a_root, b_root)
        lines: list[str] = []
        if cmp_.common:
            lines.append(S["compare_common"].format(
                ", ".join(_display_note_name(n) for n in cmp_.common)))
        if cmp_.a_only:
            lines.append(S["compare_a_only"].format(
                ", ".join(_display_note_name(n) for n in cmp_.a_only)))
        if cmp_.b_only:
            lines.append(S["compare_b_only"].format(
                ", ".join(_display_note_name(n) for n in cmp_.b_only)))
        if cmp_.semitone_diffs:
            lines.append(S["compare_semitone_diffs"].format(
                "; ".join(f"#{i}: {a} \u2192 {b}"
                          for i, a, b in cmp_.semitone_diffs)))
        if cmp_.spelling_diffs:
            lines.append(S["compare_spelling_diffs"].format(
                "; ".join(f"#{i}: {na} vs {nb}"
                          for i, na, nb in cmp_.spelling_diffs)))
        lab.configure(text="\n".join(lines))

    def _play_compare(self, side: str) -> None:
        """Sound one of the two compared structures (same synthesis as the
        row view: scales arpeggiate, chords strum)."""
        (pair_a, pair_b) = self._compare_pair()
        row, root = pair_a if side == "a" else pair_b
        freqs = self._note_freqs(row, root)
        buf, _total = self._sequence_audio(freqs, self._is_chord_row(row))
        self._player.play(buf.tobytes())

    # -- learning statistics ---------------------------------------------------------

    def _render_stats(self) -> None:
        """The learning-statistics dashboard: per-category accuracy from
        the locally saved stats file, with a reset button.  No cloud and
        no analytics: the data lives in the same per-user settings file
        as the language and the best streak."""
        p = PALETTE
        self._stop_play()
        self._cells_cache = None
        self._track_canvas = None
        self._circle_canvas = None
        self._circle_hint = None
        for child in self._main.winfo_children():
            child.destroy()
        wrap = ctk.CTkFrame(self._main, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=PAD_PANEL, pady=(20, 16))
        card = ctk.CTkFrame(wrap, fg_color=p["card"], border_width=1,
                            border_color=p["border"], corner_radius=14)
        card.pack(expand=True)                 # centres the card
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(padx=40, pady=(22, 20))
        ctk.CTkLabel(inner, text=S["stats_title"], font=F_TITLE,
                     text_color=p["text"]).pack(anchor="w")
        if not self._stats_data:
            ctk.CTkLabel(inner, text=S["stats_empty"], font=F_BODY,
                         text_color=p["muted"]).pack(anchor="w", pady=(12, 0))
        else:
            labels = {mo: lbl for lbl, mo in self._quiz_pools()}
            rows_box = ctk.CTkFrame(inner, fg_color="transparent")
            rows_box.pack(anchor="w", pady=(12, 0))
            for cat in sorted(self._stats_data,
                              key=lambda c: -self._stats_data[c]["asked"]):
                entry = self._stats_data[cat]
                asked = max(1, int(entry.get("asked", 0)))
                right = int(entry.get("right", 0))
                pct = round(100 * right / asked)
                ctk.CTkLabel(
                    rows_box, font=F_BODY, text_color=p["text"],
                    text=S["stats_row"].format(labels.get(cat, cat), right,
                                               entry.get("asked", 0), pct)
                    ).pack(anchor="w", pady=1)
        _action_button(inner, S["stats_reset"], self._reset_stats,
                       font=F_ACTION).pack(anchor="w", pady=(16, 0))

    def _reset_stats(self) -> None:
        """Empty the learning statistics, in memory and in the settings
        file, and redraw the dashboard."""
        self._stats_data = {}
        i18n.save_stats(self._stats_data)
        self._render_stats()

    # -- optional MIDI input ---------------------------------------------------------

    def _start_midi_input(self) -> None:
        """Open the first MIDI input port, when python-rtmidi is installed
        and a port exists.  Everything here is best-effort: no library, no
        hardware and a failed open all leave the app exactly as it was.
        Played notes light the matching chip(s) on the current row."""
        if not midi.input_available():
            return
        try:
            import rtmidi
            mi = rtmidi.MidiIn()
            if not mi.get_ports():
                return
            mi.open_port(0)
        except Exception:
            return
        self._midi_in = mi
        self._poll_midi()

    def _poll_midi(self) -> None:
        """Drain the MIDI input queue (~12×/s) and handle note-ons.  Runs
        off the mainloop's ``after`` chain, so a slow or missing device
        never blocks the GUI."""
        mi = self._midi_in
        if mi is None:
            return
        try:
            while True:
                msg, _delta = mi.get_message()
                if msg is None:
                    break
                if len(msg) >= 3 and (msg[0] & 0xF0) == 0x90 and msg[2]:
                    self._midi_note_on(int(msg[1]))
        except Exception:
            pass
        self._midi_poll_id = self.root.after(80, self._poll_midi)

    def _midi_note_on(self, pitch: int) -> None:
        """A note sounded on the MIDI keyboard: light the chip(s) on the
        current row whose pitch class matches, and let them fade like a
        chip-click highlight."""
        if not self._items or self._track_canvas is None:
            return
        row, root = self._items[self._sel]
        pc = pitch % 12
        offs = [i for i, off in enumerate(self._row_offsets(row))
                if (root.pc + off) % 12 == pc]
        if not offs:
            return
        self._active = offs
        self._draw_track()
        if self._hl_after is not None:         # cancel a pending fade
            with contextlib.suppress(ValueError):
                self.root.after_cancel(self._hl_after)
        self._hl_after = self.root.after(900, self._fade_highlight)

    # -- track geometry -----------------------------------------------------------

    def _sub_bits(self) -> str:
        """Subtitle under the row title: the root note plus any descriptor
        the row's title carries after its dash."""
        row, root_note = self._items[self._sel]
        _, _, descriptor = pretty_title(row).partition(" - ")
        # Name the sounding tonic *with its octave* (``C4``, ``B3``), so
        # the octave picker's effect is visible on screen too.
        bits = [f"{root_note.name}{self._tonic_midi(root_note) // 12 - 1}"]
        if descriptor.strip():
            bits.append(descriptor.strip())
        return "   ·   ".join(bits)

    def _cells(self) -> list[music.Cell]:
        """Cells for the selected row, memoised until the selection changes.

        Hit-testing runs on every mouse move and playback redraws once per
        note highlight, so recomputing ``row_cells`` each time is wasted work;
        ``_render_main`` clears the cache whenever a new row is opened.
        """
        if self._cells_cache is None:
            row, root_note = self._items[self._sel]
            self._cells_cache = music.row_cells(row, root_note)
        return self._cells_cache

    def _layout(self):
        """Geometry for the selected row's chips: fitted to the window and
        centred, so every note is visible without dragging.

        Returns ``(cells, row, root_note, semi_px, chip_hw, x_root, cy)``.
        ``semi_px`` shrinks only when a dense row (chromatic, 13th chord)
        would otherwise overflow; ``chip_hw`` scales with it so neighbouring
        chips never collide."""
        cv = self._track_canvas
        row, root_note = self._items[self._sel]
        cells = self._cells()
        w = cv.winfo_width() if cv else 0
        h = cv.winfo_height() if cv else 0
        max_off = max((c.offset + (1 if c.split else 0) for c in cells),
                      default=0) or 1
        semi_px = min(SEMI_PX, (w - 2 * TRACK_PAD) / max_off) if w > 1 \
            else float(SEMI_PX)
        chip_hw = min(CHIP_HH, max(22, int(semi_px * 0.46)))
        x_root = (w - max_off * semi_px) / 2   # centred on the canvas
        cy = (h + 12) // 2                     # rule-body centre, labels below
        return cells, row, root_note, semi_px, chip_hw, x_root, cy

    def _click_track(self, event) -> None:
        """Click a chip to pluck its note."""
        idx = self._note_index_at(event.x, event.y)
        if idx is not None:
            self._play_note(idx)

    def _hover_cursor(self, event) -> None:
        """Hand cursor over a chip so clickable squares are discoverable."""
        cv = self._track_canvas
        if not cv or cv.winfo_width() <= 1:
            return
        want = ("hand2" if self._note_index_at(event.x, event.y) is not None
                else "arrow")
        if cv.cget("cursor") != want:
            cv.configure(cursor=want)

    def _note_index_at(self, x: float, y: float) -> int | None:
        """Index of the note whose chip contains canvas point (x, y).

        Split chips are hit-tested per half, so clicking E|F plays whichever
        glyph you aimed at.  Returns ``None`` when nothing was clicked.
        """
        cv = self._track_canvas
        if not cv or cv.winfo_width() <= 1:
            return None
        cells, _row, _root, semi_px, chip_hw, x_root, cy = self._layout()
        if not (cy - CHIP_HH <= y <= cy + CHIP_HH):
            return None
        # Note indices follow cell order: a split chip covers two notes.
        i = 0
        for cell in cells:
            x1 = x_root + cell.offset * semi_px
            if cell.split:
                mid = x1 + semi_px / 2
                spans = [(x1 - chip_hw, mid), (mid, x1 + semi_px + chip_hw)]
            else:
                spans = [(x1 - chip_hw, x1 + chip_hw)]
            for lo, hi in spans:
                if lo <= x <= hi:
                    return i
                i += 1
        return None

    def _play_note(self, i: int) -> None:
        """Pluck a single note (a chip click) and light it while it rings."""
        row, root_note = self._items[self._sel]
        freqs = self._note_freqs(row, root_note)
        if not 0 <= i < len(freqs):
            return
        buf = array("h")
        buf.extend(audio.pluck(freqs[i], NOTE_DUR))
        self._player.play(buf.tobytes())
        if self._hl_after is not None:         # cancel a pending fade
            with contextlib.suppress(ValueError):
                self.root.after_cancel(self._hl_after)
        off = self._offset_at(row, i)
        self._active = [off]
        self._draw_track()
        self._hl_after = self.root.after(
            int(NOTE_DUR * 1000) + 80, self._fade_highlight)

    def _fade_highlight(self) -> None:
        """A single-note highlight dims once its pluck has rung out."""
        self._hl_after = None
        if not self._playing:                  # row playback owns it otherwise
            self._active = None
            self._draw_track()

    # -- shutdown -----------------------------------------------------------------

    def _cancel_after(self, aid: str | None) -> None:
        """Cancel one pending ``after`` callback, if still pending.

        Tolerates both an already-fired callback (``ValueError``) and a
        destroyed interpreter (``TclError``), so shutdown is safe from any
        point in the lifecycle.
        """
        if aid is None:
            return
        with contextlib.suppress(ValueError, tk.TclError):
            self.root.after_cancel(aid)

    def shutdown(self) -> None:
        """Release everything the app scheduled or opened.  Idempotent.

        Called when the window closes (and by the GUI tests mid-playback):
        every pending colour tween, knob glide, scroll glide and playback
        timer is cancelled *first*, so no late frame ever touches a widget
        that is on its way out; active audio is then stopped via
        :meth:`_stop_play`.  The temp WAV files are removed separately by
        :meth:`audio.Player.cleanup` in ``main()``.
        """
        for aid in self._tweens.values():
            self._cancel_after(aid)
        self._tweens.clear()
        self._cancel_after(self._knob_anim)
        self._knob_anim = None
        self._cancel_after(self._scroll.anim)
        self._scroll.anim = None
        self._cancel_after(self._midi_poll_id)
        self._midi_poll_id = None
        self._stop_play()          # cancels _after_ids/_hl_after, stops audio

    # -- drawing ------------------------------------------------------------------

    def _draw_track(self) -> None:
        cv = self._track_canvas
        if not cv or cv.winfo_width() <= 1:
            return
        p = PALETTE
        cv.delete("all")
        cells, row, root_note, semi_px, chip_hw, x_root, cy = self._layout()
        w, h = cv.winfo_width(), cv.winfo_height()

        def X(off: int) -> float:
            return x_root + off * semi_px

        max_off = max((c.offset + (1 if c.split else 0) for c in cells),
                      default=0)

        # semitone offsets of the notes currently sounding, for highlighting
        active_set = set(self._active) if self._active else None

        # -- rule body -------------------------------------------------------------
        _round_rect(cv, 10, 26, w - 10, h - 26, 14,
                    fill=p["card"], outline=p["border"])

        # -- semitone ticks along the top edge ---------------------------------------
        for s in range(max_off + 1):
            x = X(s)
            if not (16 < x < w - 16):
                continue
            octave = s % 12 == 0
            cv.create_line(x, 38, x, 38 + (11 if octave else 6),
                           fill=p["muted"] if octave else p["border"])

        # -- root cursor line ---------------------------------------------------------
        xr = X(0)
        if 16 < xr < w - 16:
            cv.create_line(xr, 49, xr, h - 38, fill=p["accent_soft"], width=2)

        # -- note chips -----------------------------------------------------------------
        for cell in cells:
            x1 = X(cell.offset)
            is_root = cell.offset == 0 and not cell.split
            is_active = (active_set is not None and
                         (cell.offset in active_set or
                          (cell.split and cell.offset + 1 in active_set)))
            if is_active:
                fill, outline, text_col = p["accent"], "#FFFFFF", "#FFFFFF"
            elif is_root:
                fill, outline, text_col = p["accent_soft"], p["accent"], p["text"]
            else:
                fill, outline, text_col = p["card"], p["border"], p["text"]

            if cell.split:
                x2 = X(cell.offset + 1)
                _round_rect(cv, x1 - chip_hw, cy - CHIP_HH, x2 + chip_hw,
                            cy + CHIP_HH, 12, fill=fill, outline=outline)
                # Split cells carry one or two halves; (x1, x2) always has
                # two slots, so the zip is deliberately not strict.
                for half, hx in zip(cell.halves, (x1, x2), strict=False):
                    cv.create_text(hx, cy, text="\n".join(half), font=F_CHIP,
                                   fill=text_col, justify="center")
                cv.create_line((x1 + x2) / 2, cy - CHIP_HH + 14,
                               (x1 + x2) / 2, cy + CHIP_HH - 14,
                               fill=p["border"])
                label_x = (x1 + x2) / 2
            else:
                _round_rect(cv, x1 - chip_hw, cy - CHIP_HH, x1 + chip_hw,
                            cy + CHIP_HH, 12, fill=fill, outline=outline)
                cv.create_text(x1, cy, text="\n".join(cell.halves[0]),
                               font=F_CHIP, fill=text_col, justify="center")
                label_x = x1

            # degree label under the chip
            if 16 < label_x < w - 16:
                cv.create_text(label_x, cy + CHIP_HH + 16,
                               text="/".join(cell.labels), font=F_DEGREE,
                               fill=p["muted"])


def main() -> None:
    # NOTE: this file is ``main.pyw`` so Windows launches it with pythonw.exe
    # and no terminal window ever appears.  Run ``python main.pyw`` from a
    # shell when you want console output / tracebacks.
    #
    # ``--smoke`` builds the whole UI, pumps one event turn, verifies the
    # essentials and exits.  The release workflow runs the *packaged
    # executable* with this flag on every target platform, so a successful
    # build is proven to start, not merely to exist.
    smoke = "--smoke" in sys.argv
    ctk.set_appearance_mode("dark")
    root = ctk.CTk()
    set_window_icon(root)
    app = SlideRuleApp(root)
    app._start_midi_input()     # optional: opens the first MIDI port if any
    try:
        if smoke:
            root.update()                   # let every widget materialise
            assert app._items, "smoke: no rows built"
            assert app._track_canvas is not None, "smoke: no track canvas"
        else:
            if i18n.load_saved_language() is None:
                app._first_launch_dialog()   # first launch: ask, then save
            root.mainloop()
    finally:
        # Cancel every pending callback and stop audio, then remove the wav
        # pool's temp files so repeated launches do not leave hundreds of
        # clips in the system temp folder, even on an error exit.
        app.shutdown()
        app._player.cleanup()
        with contextlib.suppress(tk.TclError):
            root.destroy()                  # no-op if mainloop already did


if __name__ == "__main__":
    main()
