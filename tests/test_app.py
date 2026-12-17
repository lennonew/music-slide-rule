"""Functional smoke tests for the Musical Slide Rule GUI.

Drives the real CustomTkinter application headlessly: builds the window,
renders every sidebar item in several keys, and exercises search, key
cycling, playback synthesis and the speed control.  No pytest required --
run it directly::

    python tests/test_app.py            # Windows / macOS
    xvfb-run -a python tests/test_app.py   # Linux (needs a display)

The release workflow runs this on every target OS *before* packaging, so a
broken build never reaches the GitHub Release.  ``winsound`` is optional:
on Linux/macOS the audio assertions are skipped and playback simply stays
silent (see the guarded import in main.pyw).
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_main():
    """Import main.pyw as a module (SourceFileLoader handles .pyw)."""
    if ROOT not in sys.path:      # so `import music` inside main.pyw works
        sys.path.insert(0, ROOT)
    loader = importlib.machinery.SourceFileLoader(
        "mainmod", os.path.join(ROOT, "main.pyw"))
    spec = importlib.util.spec_from_loader("mainmod", loader)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


def run_tests() -> None:
    # Windows consoles default to cp1252, which cannot encode the ♯/♭ glyphs
    # the app prints; force UTF-8 so test output never dies on encoding.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    m = load_main()

    import customtkinter as ctk
    ctk.set_appearance_mode("dark")
    root = ctk.CTk()
    m.set_window_icon(root)              # exercises iconbitmap / png fallback
    app = m.SlideRuleApp(root)
    root.update()
    assert "Musical Slide Rule" in root.title(), root.title()
    print("PASS  window builds, title + icon set")

    # Render every sidebar item in three keys (incl. the tricky F#/Gb key).
    for kidx in (0, 3, 9):
        app._set_key(kidx)
        for i in range(len(app._items)):
            app._select(i)
            root.update()
    print(f"PASS  rendered all {len(app._items)} items x 3 keys")

    # Key slider helpers.
    before = app._key_idx
    app._cycle_key(1)
    app._cycle_key(-1)
    assert app._key_idx == before, (before, app._key_idx)
    print("PASS  key cycling + signature readout:",
          app._sig_label.cget("text"))

    # Search filter: match, no-match label, clear.
    app._search_var.set("dorian")
    root.update()
    vis = sum(1 for lab in app._item_labels if lab.winfo_ismapped())
    assert vis > 0, "search 'dorian' should match rows"
    app._search_var.set("zzz-nothing")
    root.update()
    assert app._no_match is not None and app._no_match.winfo_ismapped(), \
        "no-match label should show for an empty result"
    app._search_var.set("")
    root.update()
    vis = sum(1 for lab in app._item_labels if lab.winfo_ismapped())
    assert vis == len(app._items), (vis, len(app._items))
    print(f"PASS  search filter ({vis} items restored)")

    # Sidebar toggle + search focus (Ctrl+B / Ctrl+F paths).
    app._toggle_sidebar()
    root.update()
    app._focus_search()
    root.update()
    assert app._sidebar_frame.winfo_ismapped()
    print("PASS  sidebar toggle + search focus")

    # Audio synthesis: pluck buffer length + full WAV write.
    row, rn = app._items[0]
    freqs = app._note_freqs(row, rn)
    buf = m.array("h")
    buf.extend(app._pluck(freqs[0], 0.42))
    assert len(buf) == int(44100 * 0.42), len(buf)
    path = app._write_wav(buf.tobytes())
    assert os.path.getsize(path) > 37_000, os.path.getsize(path)
    print("PASS  pluck synthesis + WAV write")

    # Row playback start/stop (silent when winsound is unavailable).
    app._toggle_play()
    root.update()
    assert app._playing
    app._stop_play()
    root.update()
    assert not app._playing
    print("PASS  row playback toggle" +
          ("" if m.winsound is not None else " (silent: no winsound)"))

    # Speed slider callback.
    app._on_speed(1.5)
    assert app._speed == 1.5 and "1.5" in app._speed_label.cget("text")
    print("PASS  speed slider")

    # Space plays/pauses the selected row (same path as the ▶ button).
    root.focus_set()                         # leave the search box first
    result = app._on_space(None)
    assert result == "break" and app._playing, "space should start playback"
    result = app._on_space(None)
    assert not app._playing, "space again should stop playback"
    # While typing in the search box, space must fall through to the entry.
    app._search_entry.focus_set()
    for _ in range(50):                    # headless CI windows may never be
        root.update()                      # key, so focus can lag event turns
        if app._typing_in_box():
            break
    else:
        app._search_entry.focus_force()    # force it regardless of window state
        root.update()
    assert app._typing_in_box(), "search entry should hold focus"
    assert app._on_space(None) is None, "space in the search box types a space"
    print("PASS  space play/pause (+ types while searching)")

    # Number keys pluck individual notes: 1 = first note, 0 = tenth.
    root.focus_set()                         # leave the search box again
    app._play_digit("1")
    assert app._active == [app._items[app._sel][0].pattern[0]], app._active
    app._play_digit("3")
    assert app._active == [app._items[app._sel][0].pattern[2]], app._active
    app._play_digit("9")                     # beyond a short row: no crash
    root.update()
    print("PASS  number-key note plucking")

    # ↕ toggle: the playback sequence goes up *and back down*.
    app._toggle_updown()
    assert app._updown
    assert app._updown_btn.cget("fg_color").lower() == \
        m.PALETTE["accent"].lower(), app._updown_btn.cget("fg_color")
    # Hover tint follows the active state (no reverse-flash under cursor).
    assert app._updown_btn.cget("hover_color").lower() != \
        m.PALETTE["hover"], "active toggle should not hover back to dark"
    row, rn = app._items[app._sel]
    freqs = app._note_freqs(row, rn)
    seq = app._play_sequence(row, rn)
    assert seq == list(freqs) + list(reversed(freqs[:-1])), seq
    # Highlights must follow the descent too: offsets mirror the sequence,
    # including the octave-repeat chip (offset 12) at the turn.
    base = [row.pattern[i] if i < len(row.pattern) else 12
            for i in range(len(freqs))]
    offs = app._play_offsets(row, rn)
    assert offs == base + list(reversed(base[:-1])), offs
    app._toggle_updown()                     # back off
    assert not app._updown
    print("PASS  up-and-down playback toggle")

    # ⟳ loop toggle: tints while active; a looping play stays playing.
    app._toggle_loop()
    assert app._loop
    assert app._loop_btn.cget("fg_color").lower() == \
        m.PALETTE["accent"].lower(), app._loop_btn.cget("fg_color")
    assert app._loop_btn.cget("hover_color").lower() != \
        m.PALETTE["hover"], "active toggle should not hover back to dark"
    app._toggle_play()
    root.update()
    assert app._playing, "looping playback should be running"
    app._stop_play()
    app._toggle_loop()
    assert not app._loop
    print("PASS  loop toggle")

    # Chord rows strum: every chip lights together once the chord sounds.
    chord_idx = next(i for i, (r, _) in enumerate(app._items)
                     if m.SlideRuleApp._is_chord_row(r))
    app._select(chord_idx)
    chord_row, chord_root = app._items[chord_idx]
    assert m.SlideRuleApp._is_chord_row(chord_row)
    buf = app._strum_buffer(app._note_freqs(chord_row, chord_root), 0.42, 0.03)
    expected = int(44100 * (0.03 * (len(chord_row.pattern) - 1) + 0.42))
    assert abs(len(buf) - expected) <= 1, (len(buf), expected)
    # Regression: dense chords (e.g. the six-note 13th) used to overflow the
    # strum buffer by one sample at some speeds, silencing playback entirely.
    for i, (r, rt) in enumerate(app._items):
        if m.SlideRuleApp._is_chord_row(r):
            for speed in (0.5, 1.0, 2.0):
                app._strum_buffer(app._note_freqs(r, rt),
                                  0.42 / speed, 0.03 / speed)
    app._toggle_play()
    root.update()
    assert app._playing
    app._stop_play()
    print("PASS  chord strumming (all chords x speeds)")

    # Sidebar wheel scrolling: ~30 px (one item) per Windows notch,
    # sub-pixel remainders kept for fine trackpad ticks, X11 Button-4/5
    # supported.
    cv = app._sidebar._parent_canvas
    root.update()
    h = max(1, cv.winfo_height())
    top0 = cv.yview()[0]
    ev = type("WheelEvent", (), {"delta": -120})()
    assert app._wheel_scroll(ev) == "break"
    moved_px = (cv.yview()[0] - top0) * h
    assert abs(moved_px - 30) <= 1, moved_px
    app._wheel_scroll(type("WheelEvent", (), {"delta": -1})())
    assert abs(app._wheel_px - 0.25) < 1e-9, "fine tick should accumulate"
    app._wheel_px = 0.0                         # isolate from the remainder
    top1 = cv.yview()[0]
    app._wheel_scroll(type("WheelEvent", (), {})(), 120)   # Button-4: up
    back_px = (top1 - cv.yview()[0]) * h
    assert abs(back_px - 30) <= 1, back_px
    print("PASS  sidebar wheel scroll speed")

    root.destroy()
    print("\nALL TESTS PASSED")


if __name__ == "__main__":
    sys.exit(run_tests())