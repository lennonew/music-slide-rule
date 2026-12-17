"""Musical Slide Rule -- a minimal customtkinter GUI over the model in music.py.

Layout:
* **Header**  -- app title, key signature readout, and the *key slider*:
  a physical-looking rule with one notch per key (in slider order) whose
  knob you drag, click or scroll to change key.
* **Sidebar** -- every scale and chord grouped into sections; click an item to
  open it.  Selected items are tinted with the accent colour; hovering gives
  subtle feedback.  A search box at its top filters the list live (Enter jumps
  to the first match).  The ☰ button (or ``Ctrl+B``) hides/shows it;
  ``Ctrl+F`` jumps straight to its search box.
* **Main panel** -- the selected row as an actual slide rule: a horizontal
  track whose note chips sit at positions proportional to their semitone
  distance from the root (intervals are visible), with tick marks along the
  top edge, the root chip tinted with the accent colour, and degree labels
  underneath.  The whole row is fitted to the window and centred -- big
  chips, no dragging needed.  Clicking a chip plucks that note.

Keyboard: ``Up`` / ``Down`` move through scales & chords, ``Left`` / ``Right``
change the key, ``Space`` plays/pauses the selected row, number keys pluck
individual notes (``1`` = first note … ``0`` = tenth), ``Ctrl+B`` toggles the
sidebar and ``Ctrl+F`` jumps to search.  Everything on screen is derived from
:mod:`music` at run time.

The ▶ button next to a row's title plays that scale (or chord)
(:mod:`winsound` on Windows, :mod:`sounddevice` elsewhere), highlighting each
note chip as it sounds; a slider at the right of that row sets playback speed
(0.5×–2×); click again to stop.  Two more toggles sit beside ▶: **↕** plays
the row up *and back down* (how scales are actually practised), and **⟳**
loops the row until stopped.  Chord rows strum -- notes sweep in ~60 ms
steps instead of arpeggiating one by one.  Clicking any chip
on the track plucks just that note and lights it while it rings.
"""
from __future__ import annotations

import math
import os
import random
import re
import struct
import sys
import tempfile
import tkinter as tk
from array import array

try:
    import winsound          # preferred playback backend on Windows
except ModuleNotFoundError:
    winsound = None          # type: ignore[assignment]

try:
    import sounddevice as sd  # macOS/Linux playback backend (PortAudio)
except Exception:             # no audio device or missing shared library
    sd = None                 # type: ignore[assignment]

import customtkinter as ctk

import music

SEMI_PX = 64          # max pixels per semitone; dense rows shrink to fit
TRACK_PAD = 46        # breathing room kept at both ends of a fitted row
CHIP_HH = 34          # chip half-height (px) -- notes are deliberately big

SAMPLE_RATE = 44_100   # Hz for the synthesized playback buffer
NOTE_DUR = 0.42        # seconds per note when playing a row (pluck ring-out)
NOTE_GAP = 0.05        # silence between notes
PLAY_LEAD_MS = 60      # highlights trail the audible onset by this much
STRUM_S = 0.06         # seconds between chord-note onsets when strumming
LOOP_PAUSE_MS = 400    # breath between looped repetitions

# Chord codes that must keep their lowercase form after title-casing.
_CODES = ("Sus4", "Sus2", "7Sus4", "Add9", "Addb9", "Adds9",
          "Dim7", "Maj7", "Maj7#5", "Maj9")


def pretty_title(row: music.Row) -> str:
    """ALL-CAPS row title -> readable Title Case, keeping chord codes like
    ``m7``, ``7b5`` or ``sus4`` in their conventional casing."""
    def fix(word: str) -> str:
        if (re.match(r"^[Mm]\d", word) or re.match(r"^\d[bB]", word)
                or word in _CODES):
            return word.lower()
        return word
    return " ".join(fix(w) for w in row.title.rstrip("-").strip().title().split(" "))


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
}

F_SECTION = ("Segoe UI", 9, "bold")
F_TITLE = ("Segoe UI", 20, "bold")
F_SUBTITLE = ("Segoe UI", 12)
F_CHIP = ("Segoe UI", 16, "bold")
F_DEGREE = ("Segoe UI", 9)
F_HINT = ("Segoe UI", 8)


def asset_path(name: str) -> str:
    """Resolve a bundled asset path that works from source *and* frozen.

    PyInstaller unpacks ``--add-data`` files into ``sys._MEIPASS`` at run
    time; when running from source the assets sit next to this file.
    """
    base = (getattr(sys, "_MEIPASS", None)
            or os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, "assets", name)


def set_window_icon(root: ctk.CTk) -> None:
    """Set the window/taskbar icon.

    Windows prefers ``iconbitmap`` with a real .ico; other platforms (and
    any Tcl that rejects the ico) fall back to ``iconphoto`` with the PNG,
    which Tk 8.6+ can load natively.
    """
    try:
        root.iconbitmap(asset_path("icon.ico"))
    except tk.TclError:
        img = tk.PhotoImage(file=asset_path("icon.png"))
        root.iconphoto(True, img)
        root._icon_image = img   # keep a reference so Tk doesn't GC it


def _round_rect(cv: tk.Canvas, x0: float, y0: float, x1: float, y1: float,
                r: int, **kw):
    """Draw a rounded rectangle on a canvas.

    Each corner is sampled every 15 degrees so the straight edges stay
    straight and the corners crisp -- Tk's smoothed-polygon spline used to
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


class SlideRuleApp:
    def __init__(self, root: ctk.CTk) -> None:
        self.root = root
        self._key_idx = 3                      # C major
        self._sel = 0                          # selected item (Ionian first)
        self._cells_cache: list[music.Cell] | None = None   # memoised row_cells
        self._track_canvas: tk.Canvas | None = None
        self._key_canvas: tk.Canvas | None = None
        self._notch_xs: list[float] = []
        self._items: list[tuple[music.Row, music.Note]] = []
        self._item_labels: list[ctk.CTkLabel] = []
        self._sections: list[tuple] = []      # (header widget, [(label, hay)])
        self._no_match: ctk.CTkLabel | None = None
        self._speed = 1.0                     # playback speed multiplier (slider)
        self._playing = False                 # a row is currently sounding
        self._active: list[int] | None = None   # semitone offsets sounding now
        self._updown = False                  # ↕ toggle: play up *and back down*
        self._loop = False                    # ⟳ toggle: repeat the row
        self._after_ids: list[str] = []       # pending highlight/stop timers
        self._hl_after: str | None = None     # pending single-note fade timer
        self._wheel_px = 0.0                  # sub-pixel wheel-scroll remainder
        self._wav_pool: list[str] = []        # rotating temp-file pool
        self._wav_i = 0

        root.title("Musical Slide Rule")
        w, h = 1060, 680
        root.geometry(f"{w}x{h}")
        root.minsize(920, 560)
        # Open centred on the screen every time (never wherever it last was).
        sw = root.winfo_screenwidth()
        sh = root.winfo_screenheight()
        root.geometry(f"+{(sw - w) // 2}+{(sh - h) // 2}")

        self._build()
        self._select(self._sel)

    # -- building ---------------------------------------------------------------

    def _build(self) -> None:
        """Create the whole UI: header, key slider, sidebar and main panel."""
        for child in self.root.winfo_children():
            child.destroy()
        p = PALETTE
        self.root.configure(fg_color=p["bg"])

        # -- header -------------------------------------------------------------
        header = ctk.CTkFrame(self.root, fg_color=p["bg"], corner_radius=0)
        header.pack(side="top", fill="x")
        inner = ctk.CTkFrame(header, fg_color="transparent")
        inner.pack(fill="x", padx=18, pady=(12, 4))

        self._sidebar_btn = ctk.CTkButton(
            inner, width=38, text="☰", fg_color=p["card"],
            hover_color=p["hover"], text_color=p["text"], border_width=1,
            border_color=p["border"], corner_radius=8, cursor="hand2")
        self._sidebar_btn.pack(side="left", padx=(0, 12))
        # Bind the release directly rather than via ``command``: CTkButton's
        # own handler only fires while the pointer is inside *and* its click
        # animation clears that flag on every press -- so a second click
        # without moving the mouse (e.g. re-showing the sidebar) would be
        # swallowed.
        self._sidebar_btn.bind("<ButtonRelease-1>",
                               lambda e: self._toggle_sidebar())

        ctk.CTkLabel(inner, text="Musical Slide Rule",
                     font=("Segoe UI", 14, "bold"),
                     text_color=p["text"]).pack(side="left")

        self._sig_label = ctk.CTkLabel(inner, text="", font=F_DEGREE,
                                       text_color=p["muted"])
        self._sig_label.pack(side="right", padx=(0, 14))

        # -- key slider: a physical-looking rule with one notch per key ----------
        self._key_canvas = tk.Canvas(header, bg=p["bg"], height=56,
                                     highlightthickness=0, cursor="fleur")
        self._key_canvas.pack(fill="x", padx=18, pady=(2, 10))
        self._key_canvas.bind("<Configure>", lambda e: self._draw_key_slider())
        self._key_canvas.bind("<ButtonPress-1>", self._slider_drag)
        self._key_canvas.bind("<B1-Motion>", self._slider_drag)
        self._key_canvas.bind("<MouseWheel>", self._slider_wheel)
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
            placeholder_text="Search scales & chords…",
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

    def _build_sidebar(self) -> None:
        p = PALETTE
        for child in self._sidebar.winfo_children():
            child.destroy()
        self._items = []
        self._item_labels = []
        self._sections = []

        key = music.KEYS[self._key_idx]
        roots = {id(row): root for row, root in music.frame_rows(key)}

        sections = [
            ("Major diatonic modes", music.MODE_ROWS),
            ("Harmonic minor modes", music.HARMONIC_ROWS),
            ("Melodic minor & jazz",
             [music.MELODIC_MINOR, music.LYDIAN_AUGMENTED,
              music.LYDIAN_DOMINANT, music.MIXOLYDIAN_FLAT6,
              music.ALTERED, music.BEBOP_MAJOR, music.BEBOP_DOMINANT,
              music.BEBOP_MELODIC_MINOR]),
            ("Other scales",
             [music.PROGRESSION, music.MAJOR_PENTATONIC,
              music.MINOR_PENTATONIC, music.BLUES, music.MAJOR_BLUES,
              music.HARMONIC_MAJOR, music.NEAPOLITAN_MAJOR,
              music.NEAPOLITAN_MINOR, music.WHOLE_TONE,
              music.DIMINISHED, music.OCTATONIC_WHOLE_HALF,
              music.OCTATONIC_HALF_WHOLE, music.CHROMATIC]),
            ("World & exotic",
             [music.DOUBLE_HARMONIC, music.HUNGARIAN_MINOR,
              music.HUNGARIAN_MAJOR, music.ROMANIAN_MINOR,
              music.ENIGMATIC, music.PROMETHEUS]),
            ("Cultural scales",
             # Japan
             [music.HIRAJOSHI, music.IN_SCALE, music.YO, music.IWATO,
              music.KUMOI, music.RYUKYU,
              # Indonesia (gamelan)
              music.SLENDRO, music.PELOG,
              # India -- the thaat parents; kafi and asavari share their
              # shapes with dorian/aeolian above but keep their raga names.
              music.TODI, music.BHAIRAV, music.BHAIRAVI, music.MARVA,
              music.PURVI, music.KAFI, music.ASAVARI,
              # Jewish / klezmer
              music.AHAVA_RABBA]),
            ("Messiaen's modes",
             [music.MESSIAEN_3, music.MESSIAEN_4, music.MESSIAEN_5,
              music.MESSIAEN_6, music.MESSIAEN_7]),
            ("Chords & arpeggios", music.CHORDS),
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
                    font=("Segoe UI", 11), text_color=p["text"],
                    fg_color="transparent", corner_radius=8, padx=10, pady=5)
                label.pack(fill="x", padx=8, pady=1)
                label.bind("<Button-1>", lambda e, i=idx: self._select(i))
                label.bind("<Enter>", lambda e, i=idx: self._hover_item(i, True))
                label.bind("<Leave>", lambda e, i=idx: self._hover_item(i, False))
                self._item_labels.append(label)
                # Search haystack: readable title + the raw row title.
                entries.append((label,
                                (pretty_title(row) + " " + row.title).lower()))

        hint = ctk.CTkLabel(
            self._sidebar,
            text="↑ ↓  browse   ·   ← →  key\nspace  play/pause   ·   "
                 "1–0  play notes",
            font=F_HINT, text_color=p["muted"])
        hint.pack(side="bottom", pady=(8, 10))

        # Shown only while a query matches nothing (packed by _apply_filter).
        self._no_match = ctk.CTkLabel(
            self._sidebar, text="No matches — try another word.",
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

    def _toggle_sidebar(self) -> None:
        """Hide/show the sidebar (☰ button or ``Ctrl+B``)."""
        if self._sidebar_frame.winfo_ismapped():
            self._sidebar_frame.pack_forget()
        else:
            # Re-pack *before* the main panel so it returns to the left edge.
            self._sidebar_frame.pack(side="left", fill="y", before=self._main)

    def _focus_search(self) -> None:
        """``Ctrl+F``: reveal the sidebar and focus its search box."""
        if not self._sidebar_frame.winfo_ismapped():
            self._toggle_sidebar()
        self._search_entry.focus_set()

    # -- sidebar wheel scrolling ---------------------------------------------------

    def _bind_sidebar_wheel(self) -> None:
        """Give every widget inside the sidebar our faster wheel handler.

        CTk's own ``MouseWheel`` binding moves only ``delta / 6`` pixels per
        notch (~20 px on Windows), which crawls through a 90-item list; ours
        scrolls ~1 item per notch and keeps any sub-pixel remainder for the
        next event, so high-resolution wheels stay smooth.  Binding each
        widget directly (and returning ``"break"``) also stops CTk's slower
        handler from firing on top.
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
        """Scroll the sidebar by whole pixels.  ``delta`` defaults to the
        event's own (X11 Button-4/5 events carry none)."""
        if delta is None:
            delta = getattr(event, "delta", 0) or 0
        cv = self._sidebar._parent_canvas
        top, bottom = cv.yview()
        span = bottom - top
        if span >= 1.0:
            return "break"                    # everything already fits
        h = max(1, cv.winfo_height())
        self._wheel_px -= delta / 4.0         # ~30 px per Windows notch (~1 item)
        step = int(self._wheel_px)
        self._wheel_px -= step
        if step:
            new_top = min(max(top + step / h, 0.0), 1.0 - span)
            cv.yview_moveto(new_top)
        return "break"

    # -- keyboard playback ---------------------------------------------------------

    def _typing_in_box(self) -> bool:
        """True while a text box (the search field) holds keyboard focus, so
        Space and the number keys type into it instead of playing notes."""
        w = self.root.focus_get()
        return isinstance(w, tk.Entry)

    def _on_space(self, event):
        """``Space`` plays/pauses the selected row -- same as the ▶ button."""
        if self._typing_in_box():
            return None                      # type a space in the search box
        self._toggle_play()
        return "break"

    def _play_digit(self, digit: str) -> None:
        """Number keys pluck scale notes one by one: ``1`` plays the first
        note of the selected row, …, ``9`` the ninth and ``0`` the tenth."""
        if self._typing_in_box():
            return None                      # type digits in the search box
        idx = 9 if digit == "0" else int(digit) - 1
        self._play_note(idx)

    # -- selection ---------------------------------------------------------------

    def _select(self, idx: int) -> None:
        """Highlight the chosen sidebar item and render its row in the main panel."""
        self._sel = max(0, min(idx, len(self._items) - 1))
        p = PALETTE
        for i, label in enumerate(self._item_labels):
            if i == self._sel:
                label.configure(fg_color=p["accent"], text_color="#FFFFFF")
            else:
                label.configure(fg_color="transparent", text_color=p["text"])
        row, root = self._items[self._sel]
        key = music.KEYS[self._key_idx]
        self.root.title(f"Musical Slide Rule — {key.name} / {pretty_title(row)}")
        self._render_main()

    def _hover_item(self, idx: int, entering: bool) -> None:
        if idx == self._sel or not self._item_labels:
            return
        p = PALETTE
        self._item_labels[idx].configure(
            fg_color=p["hover"] if entering else "transparent")

    def _step(self, delta: int) -> None:
        self._select(self._sel + delta)

    def _cycle_key(self, delta: int) -> None:
        n = len(music.KEYS)
        self._set_key((self._key_idx + delta) % n)

    def _set_key(self, idx: int) -> None:
        """Select key *idx*: move the slider knob and refresh everything."""
        if idx == self._key_idx:
            return
        self._key_idx = max(0, min(idx, len(music.KEYS) - 1))
        self._draw_key_slider()
        self._update_sig()
        # Roots change with the key -- rebuild sidebar bindings and re-render.
        self._build_sidebar()
        self._select(self._sel)

    def _update_sig(self) -> None:
        sig = music.KEYS[self._key_idx].signature
        self._sig_label.configure(
            text="Key signature: " + ("none" if sig == 0 else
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
        for i, (x, key) in enumerate(zip(xs, music.KEYS)):
            sel = i == self._key_idx
            if not sel:
                cv.create_oval(x - 3, y - 3, x + 3, y + 3,
                               fill=p["border"], outline="")
            cv.create_text(x, y + 24, text=key.name.replace(" major", ""),
                           font=("Segoe UI", 9, "bold" if sel else "normal"),
                           fill=p["accent"] if sel else p["muted"])

        # the knob, drawn last so it sits on top of everything
        xh = xs[self._key_idx]
        cv.create_oval(xh - 10, y - 10, xh + 10, y + 10,
                       fill=p["accent"], outline="")
        cv.create_oval(xh - 3.5, y - 3.5, xh + 3.5, y + 3.5,
                       fill="#FFFFFF", outline="")

    def _nearest_notch(self, x: float) -> int:
        return min(range(len(self._notch_xs)),
                   key=lambda i: abs(self._notch_xs[i] - x))

    def _slider_drag(self, event) -> None:
        """Drag or click on the rule: snap to the nearest key notch."""
        self._set_key(self._nearest_notch(event.x))

    def _slider_wheel(self, event) -> None:
        step = -int(event.delta / 120)
        if step:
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
        """▶ / ■ button: play the selected row, or stop mid-play."""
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

    @staticmethod
    def _style_toggle(btn: ctk.CTkButton, active: bool) -> None:
        """Tint an on/off toggle button with the accent colour while active.

        The hover tint follows the same state: hovering an *active* toggle
        deepens its accent instead of flipping it to the plain dark hover
        colour (which made the button look switched off under the cursor).
        """
        p = PALETTE
        if active:
            btn.configure(fg_color=p["accent"], hover_color="#756EE0",
                          text_color="#FFFFFF")
        else:
            btn.configure(fg_color=p["card"], hover_color=p["hover"],
                          text_color=p["text"])

    @staticmethod
    def _is_chord_row(row: music.Row) -> bool:
        """True for bottom-half chord rows -- those strum, scales arpeggiate."""
        return any(row is c for c in music.CHORDS)

    def _note_freqs(self, row: music.Row, root_note: music.Note) -> list[float]:
        """Frequencies for every note of *row* rooted at *root_note*, ascending.

        Playback starts on the row's own root -- the note shown in the
        subtitle and tinted on the track -- placed in octave 4/5, so selecting
        A major really sounds an A-major scale.  Scale rows close with the
        octave repeat *an octave above* the start (C4 -> C5), matching the
        final chip on the track.
        """
        offsets = list(row.pattern)
        if row.labels is None and len(row.pattern) <= 7:
            offsets.append(12)                 # the octave repeat, one up
        base = 60 + root_note.pc               # the tonic, in octave 4/5
        return [440.0 * 2 ** ((base + off - 69) / 12) for off in offsets]

    def _write_wav(self, data: bytes) -> str:
        """Write samples into the next slot of a small rotating temp-file pool.

        ``winsound`` cannot play *asynchronously* from memory, and reusing one
        file could overwrite audio that is still sounding -- so each write goes
        to the next free slot in a round-robin pool.
        """
        if not self._wav_pool:
            for _ in range(6):
                fd, path = tempfile.mkstemp(suffix=".wav", prefix="slide_rule_")
                os.close(fd)
                self._wav_pool.append(path)
        path = self._wav_pool[self._wav_i % len(self._wav_pool)]
        self._wav_i += 1
        wav = (b"RIFF" + struct.pack("<I", 36 + len(data)) + b"WAVEfmt "
               + struct.pack("<IHHIIHH", 16, 1, 1, SAMPLE_RATE,
                             SAMPLE_RATE * 2, 2, 16)
               + b"data" + struct.pack("<I", len(data)) + data)
        with open(path, "wb") as f:
            f.write(wav)
        return path

    def _play_async(self, data: bytes) -> None:
        """Play 16-bit mono samples asynchronously on any platform.

        Windows uses ``winsound`` (which needs a file, hence the temp-file
        pool); macOS/Linux use ``sounddevice``, which plays straight from
        memory.  If neither backend is available -- or no audio device exists,
        as on headless CI runners -- playback degrades to silent.
        """
        if winsound is not None:
            winsound.PlaySound(self._write_wav(data),
                               winsound.SND_FILENAME | winsound.SND_ASYNC)
        elif sd is not None:
            try:
                # sounddevice wants an array/numpy buffer, not raw bytes.
                sd.play(array("h", data), SAMPLE_RATE)  # from memory
            except Exception:                 # e.g. headless runner, no device
                pass

    @staticmethod
    def _pluck(freq: float, dur: float, scale: float = 1.0) -> array:
        """Karplus-Strong plucked string, voiced for a warm tone.

        The delay line starts with *softened* noise plus a touch of the
        fundamental sine -- the sine is an exact eigenmode of the recirculating
        average filter, so it sustains at full pitch while the noise supplies
        the pick transient: a clear, harp-like pluck instead of buzzy hiss.
        The output is peak-normalised (every note rings at an even level)
        and gets a few milliseconds of fade-in/out to kill any click."""
        n = int(SAMPLE_RATE * dur)
        period = max(2, round(SAMPLE_RATE / freq))
        # Each delay-line entry is rewritten once per period samples, i.e.
        # about ``freq * dur`` times over the pluck.  Scale that decay so the
        # string falls to ~0.1% amplitude exactly by the end of *dur* -- a
        # fixed factor would leave low notes still ringing when the buffer
        # ends, which sounds like the note being cut off mid-ring.
        loss = 0.001 ** (1.0 / max(2.0, freq * dur))
        line: list[float] = []
        prev = 0.0
        for k in range(period):
            prev = 0.5 * prev + 0.5 * random.uniform(-1.0, 1.0)   # soften hiss
            line.append(prev + 0.4 * math.sin(2 * math.pi * k / period))
        samples: list[float] = []
        idx, nxt = 0, 1 % period
        for _ in range(n):
            cur = line[idx]
            samples.append(cur)
            # average with the neighbour (low-pass) + loss -> decay
            line[idx] = 0.5 * (cur + line[nxt]) * loss
            idx, nxt = nxt, (nxt + 1) % period
        peak = max(abs(v) for v in samples) or 1.0
        gain = 28_000 * scale / peak            # even loudness across notes
        fade_in = int(SAMPLE_RATE * 0.003)      # ~3 ms de-click ramps
        fade_out = min(n // 2, int(SAMPLE_RATE * 0.01))
        out = array("h")
        for i, v in enumerate(samples):
            env = 1.0
            if i < fade_in:
                env = i / max(1, fade_in)
            elif i > n - fade_out:
                env = max(0.0, (n - i) / fade_out)
            out.append(max(-32_768, min(32_767, int(v * gain * env))))
        return out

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
        """Semitone offset of every note in playback order -- mirrors
        :meth:`_play_sequence`, so chip highlights follow the audible notes on
        the descent too (an index-based lookup would run past ``row.pattern``
        and mislabel them all as the octave chip)."""
        base = [row.pattern[i] if i < len(row.pattern) else 12
                for i in range(len(self._note_freqs(row, root_note)))]
        if self._updown and len(base) > 1:
            return base + list(reversed(base[:-1]))
        return base

    def _strum_buffer(self, freqs: list[float], dur: float,
                      step_s: float) -> array:
        """Mix *freqs* into one buffer with each note starting ``step_s`` after
        the previous -- a strummed chord.  Per-note gain is scaled down so the
        summed plucks stay inside int16 range."""
        n = max(1, len(freqs))
        # Size the buffer from each note's actual placement: truncating the
        # summed duration can leave the last pluck one sample short of room
        # (int(a)+int(b) > int(a+b)), which raised IndexError and silenced
        # playback for dense chords like the 13th.
        total = int((n - 1) * SAMPLE_RATE * step_s) + int(SAMPLE_RATE * dur)
        acc = [0.0] * total
        scale = min(1.0, 3.0 / n)
        for i, f in enumerate(freqs):
            pluck = self._pluck(f, dur, scale=scale)
            start = int(i * SAMPLE_RATE * step_s)
            for j, v in enumerate(pluck):
                acc[start + j] += v
        out = array("h")
        for v in acc:
            out.append(max(-32_768, min(32_767, int(v))))
        return out

    def _play_scale(self) -> None:
        """Synthesise the whole row into a WAV file and play it asynchronously.

        ``winsound`` cannot play *asynchronously* from an in-memory buffer, so
        the samples are wrapped in a minimal RIFF/WAVE header and written to a
        temp file (reused across plays) before being handed to the sound card.

        Chord rows strum (notes sweep in ~60 ms steps, slow enough that each
        pluck reads as its own event); scale rows arpeggiate note by note.  With ↕ on, the sequence goes up then back
        down; with ⟳ on, playback restarts after a short pause instead of
        stopping.
        """
        row, root_note = self._items[self._sel]
        seq = self._play_sequence(row, root_note)
        dur = NOTE_DUR / self._speed          # the speed slider scales timing
        gap = NOTE_GAP / self._speed
        if self._is_chord_row(row):
            step_s = STRUM_S / self._speed
            buf = self._strum_buffer(seq, dur, step_s)
            total_ms = int((step_s * (len(seq) - 1) + dur) * 1000)
            # Every chip lights together once the chord sounds.
            offsets = self._play_offsets(row, root_note)
            self._after_ids.append(self.root.after(
                PLAY_LEAD_MS, lambda: self._set_active(offsets)))
        else:
            buf = array("h")
            for f in seq:
                buf.extend(self._pluck(f, dur))
                buf.extend(array("h", bytes(2 * int(SAMPLE_RATE * gap))))
            total_ms = len(seq) * int((dur + gap) * 1000)
            # Highlight each chip as its note sounds; clear when the row ends.
            # The lead keeps highlights aligned with the audible onset despite
            # the sound device's start-up latency.
            step_ms = int((dur + gap) * 1000)
            for i, off in enumerate(self._play_offsets(row, root_note)):
                self._after_ids.append(self.root.after(
                    PLAY_LEAD_MS + i * step_ms,
                    lambda off=off: self._set_active([off])))
        self._play_async(buf.tobytes())
        self._playing = True
        self._play_btn.configure(text="■")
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
        if self._hl_after is not None:
            try:
                self.root.after_cancel(self._hl_after)
            except ValueError:
                pass
            self._hl_after = None
        for aid in self._after_ids:
            try:
                self.root.after_cancel(aid)
            except ValueError:
                pass                          # already fired
        self._after_ids.clear()
        self._playing = False
        self._active = None
        if winsound is not None:
            winsound.PlaySound(None, winsound.SND_PURGE)
        elif sd is not None:
            try:
                sd.stop()                     # safe even after natural end
            except Exception:
                pass
        if hasattr(self, "_play_btn") and self._play_btn.winfo_exists():
            self._play_btn.configure(text="▶")
        self._draw_track()

    # -- main panel ---------------------------------------------------------------

    def _render_main(self) -> None:
        p = PALETTE
        self._cells_cache = None              # new selection -> recompute cells
        self._stop_play()                     # switching rows stops the sound
        for child in self._main.winfo_children():
            child.destroy()
        row, root_note = self._items[self._sel]

        wrap = ctk.CTkFrame(self._main, fg_color="transparent")
        wrap.pack(fill="both", expand=True, padx=26, pady=(24, 18))

        # -- title + descriptor ---------------------------------------------------
        full = pretty_title(row)
        name, _, descriptor = full.partition(" - ")
        title_row = ctk.CTkFrame(wrap, fg_color="transparent")
        title_row.pack(fill="x")
        self._play_btn = ctk.CTkButton(
            title_row, width=42, text="▶", font=("Segoe UI", 15),
            fg_color=p["card"], hover_color=p["hover"], text_color=p["text"],
            border_width=1, border_color=p["border"], corner_radius=8,
            cursor="hand2")
        self._play_btn.pack(side="left", padx=(0, 8))
        self._play_btn.bind("<ButtonRelease-1>", lambda e: self._toggle_play())

        # ↕ up-and-down toggle + ⟳ loop toggle, tinted while active.
        self._updown_btn = ctk.CTkButton(
            title_row, width=42, text="↕", font=("Segoe UI", 15),
            fg_color=p["card"], hover_color=p["hover"], text_color=p["text"],
            border_width=1, border_color=p["border"], corner_radius=8,
            cursor="hand2")  # hover tint is state-aware via _style_toggle
        self._updown_btn.pack(side="left", padx=(0, 8))
        self._updown_btn.bind("<ButtonRelease-1>",
                              lambda e: self._toggle_updown())
        self._style_toggle(self._updown_btn, self._updown)

        self._loop_btn = ctk.CTkButton(
            title_row, width=42, text="⟳", font=("Segoe UI", 15),
            fg_color=p["card"], hover_color=p["hover"], text_color=p["text"],
            border_width=1, border_color=p["border"], corner_radius=8,
            cursor="hand2")  # hover tint is state-aware via _style_toggle
        self._loop_btn.pack(side="left", padx=(0, 12))
        self._loop_btn.bind("<ButtonRelease-1>", lambda e: self._toggle_loop())
        self._style_toggle(self._loop_btn, self._loop)

        ctk.CTkLabel(title_row, text=name.strip(), font=F_TITLE,
                     text_color=p["text"], anchor="w"
                     ).pack(side="left", fill="x")

        # -- playback speed (right edge of the title row) -------------------------
        self._speed_slider = ctk.CTkSlider(
            title_row, from_=0.5, to=2.0, number_of_steps=15, width=120,
            fg_color=p["border"], progress_color=p["accent"],
            button_color=p["accent"], button_hover_color=p["hover"],
            cursor="hand2")
        self._speed_slider.set(self._speed)
        self._speed_label = ctk.CTkLabel(
            title_row, text=f"{self._speed:.1f}\u00d7", font=F_DEGREE,
            text_color=p["muted"])
        # Pack the readout first so it sits at the far right with the slider
        # to its left.  Wire the command only after the initial set() above so
        # the label exists when the callback fires.
        self._speed_label.pack(side="right")
        self._speed_slider.pack(side="right", padx=(0, 8))
        self._speed_slider.configure(command=self._on_speed)

        sub_bits = [root_note.name]
        if descriptor.strip():
            sub_bits.append(descriptor.strip())
        ctk.CTkLabel(wrap, text="   ·   ".join(sub_bits), font=F_SUBTITLE,
                     text_color=p["muted"], anchor="w"
                     ).pack(fill="x", pady=(2, 0))

        # -- the slide rule track ---------------------------------------------------
        cv = tk.Canvas(wrap, bg=p["bg"], highlightthickness=0)
        self._track_canvas = cv
        cv.pack(fill="both", expand=True, pady=(18, 0))
        cv.bind("<Configure>", lambda e: self._draw_track())
        cv.bind("<ButtonRelease-1>", self._click_track)
        cv.bind("<Motion>", self._hover_cursor)

        hint = ctk.CTkLabel(
            wrap,
            text="click a square (or press 1–0) to play its note · "
                 "space plays the whole row",
            font=F_HINT, text_color=p["muted"])
        hint.pack(anchor="e", pady=(6, 0))

        self._draw_track()

    # -- track geometry -----------------------------------------------------------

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
        # Note indices follow cell order -- a split chip covers two notes.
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
        buf.extend(self._pluck(freqs[i], NOTE_DUR))
        self._play_async(buf.tobytes())
        if self._hl_after is not None:         # cancel a pending fade
            try:
                self.root.after_cancel(self._hl_after)
            except ValueError:
                pass
        off = row.pattern[i] if i < len(row.pattern) else 12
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
                for half, hx in zip(cell.halves, (x1, x2)):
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
    ctk.set_appearance_mode("dark")
    root = ctk.CTk()
    set_window_icon(root)
    SlideRuleApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()