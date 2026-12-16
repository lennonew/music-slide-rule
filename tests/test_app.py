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

    root.destroy()
    print("\nALL TESTS PASSED")


if __name__ == "__main__":
    sys.exit(run_tests())