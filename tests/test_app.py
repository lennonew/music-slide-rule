"""Functional smoke tests for the Musical Slide Rule GUI.

Drives the real CustomTkinter application headlessly: builds the window,
renders every sidebar item in several keys, and exercises search, key
cycling, playback synthesis and the speed control.  No pytest required;
run it directly::

    python tests/test_app.py            # Windows / macOS
    xvfb-run -a python tests/test_app.py   # Linux (needs a display)

Run it on every platform you ship to, so a broken commit is caught
straight away.  ``winsound`` is optional:
on Linux/macOS the audio assertions are skipped and playback simply stays
silent (see the guarded import in main.pyw).
"""
from __future__ import annotations

import faulthandler
import os
import sys
import tempfile
import time

from support import load_main       # imports main.pyw (handles .pyw)


def settle(root, app, limit_s=1.0) -> None:
    """Pump the event loop until every colour tween has finished, so
    assertions see final colours rather than mid-tween values."""
    end = time.time() + limit_s
    while app._tweens and time.time() < end:
        root.update()
        time.sleep(0.005)
    root.update()


def run_tests() -> None:
    # Windows consoles default to cp1252, which cannot encode the ♯/♭ glyphs
    # the app prints; force UTF-8 so test output never dies on encoding.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    # Watchdog: if some platform blocks (e.g. inside root.update() or a
    # sound call), dump the traceback after 20 minutes so the log shows
    # exactly where the suite is stuck instead of going silent until
    # something cancels the run.
    faulthandler.dump_traceback_later(1200)

    m = load_main()

    # Pin the language: the suite asserts English strings throughout, but a
    # previous launch may have saved another language in %APPDATA% (or the
    # system locale may differ).  Force English (UK) so the run is
    # deterministic.
    m.i18n.LANGUAGE = "en-gb"
    m.i18n.STRINGS = m.i18n.EN_GB
    m.S = m.i18n.STRINGS

    import customtkinter as ctk
    ctk.set_appearance_mode("dark")
    root = ctk.CTk()
    m.set_window_icon(root)              # exercises iconbitmap / png fallback
    app = m.SlideRuleApp(root)
    root.update()
    assert "Musical Slide Rule" in root.title(), root.title()
    # The best streak now persists between launches; pin it to zero so the
    # quiz's high-score assertions below are deterministic on every machine
    # (a developer whose saved best is 12 would otherwise start there).
    app._best_streak = 0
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

    # The knob glides between notches instead of teleporting.
    app._cycle_key(1)
    assert app._key_pos != float(app._key_idx), "knob should not teleport"
    end = time.time() + 1.0
    while app._knob_anim is not None and time.time() < end:
        root.update()
        time.sleep(0.005)
    assert abs(app._key_pos - float(app._key_idx)) < 0.011, app._key_pos

    # Drag grabs the knob 1:1 (no glide while held); release glides home.
    spacing = (app._notch_xs[-1] - app._notch_xs[0]) / (len(app._notch_xs) - 1)
    mid_x = app._notch_xs[7] + spacing / 2
    app._slider_press(type("Ev", (), {"x": mid_x})())
    assert abs(app._key_pos - 7.5) < 1e-6, app._key_pos
    app._slider_release(type("Ev", (), {})())
    end = time.time() + 1.0
    while app._knob_anim is not None and time.time() < end:
        root.update()
        time.sleep(0.005)
    assert abs(app._key_pos - 7.0) < 0.011, app._key_pos
    print("PASS  knob glide on key change + drag 1:1 + release glide")

    # A key change touches only what depends on the key: cached roots are
    # refreshed in place and the sidebar widgets are reused (the old rebuild
    # of ~100 widgets per key change was the lag), while selection tints
    # still glide to their targets.
    labels = list(app._item_labels)
    app._set_key(8)                          # F major
    assert app._item_labels == labels, "sidebar widgets should be reused"
    end = time.time() + 1.0
    while app._knob_anim is not None and time.time() < end:
        root.update()
        time.sleep(0.005)
    assert app._items[0][1].letter == "F", app._items[0][1]
    assert "F major" in root.title(), root.title()
    app._select(5)
    settle(root, app)
    assert app._item_labels[5].cget("fg_color").lower() == \
        m.PALETTE["accent"].lower(), app._item_labels[5].cget("fg_color")
    assert app._item_labels[0].cget("fg_color").lower() == \
        m.PALETTE["sidebar"].lower(), app._item_labels[0].cget("fg_color")
    print("PASS  key change refreshes roots in place; selection tint glides")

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

    # Audio synthesis: pluck buffer length + full WAV write through the
    # Player (the GUI's only path to the sound card).
    row, rn = app._items[0]
    freqs = app._note_freqs(row, rn)
    buf = m.array("h")
    buf.extend(m.audio.pluck(freqs[0], 0.42))
    assert len(buf) == int(44100 * 0.42), len(buf)
    path = app._player._write_wav(buf.tobytes())
    assert os.path.getsize(path) > 37_000, os.path.getsize(path)
    print("PASS  pluck synthesis + WAV write")

    # Row playback start/stop (silent when winsound is unavailable).
    # The ▶ button also tints with the accent colour while sounding.
    app._toggle_play()
    assert app._playing          # _play_scale sets it synchronously
    settle(root, app)            # let the highlight tween finish
    assert app._play_btn.cget("fg_color").lower() == \
        m.PALETTE["accent"].lower(), app._play_btn.cget("fg_color")
    app._stop_play()
    settle(root, app)
    assert not app._playing
    assert app._play_btn.cget("fg_color").lower() == \
        m.PALETTE["card"].lower(), app._play_btn.cget("fg_color")
    print("PASS  row playback toggle + now-playing highlight" +
          ("" if app._player.available else " (silent: no audio backend)"))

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
    end = time.time() + 5.0                # WSLg may deliver focus several
    while time.time() < end:               # event turns late, and a WM can
        root.update()                      # ignore a single focus request:
        if app._typing_in_box():           # keep forcing until it sticks.
            break
        root.focus_force()                 # force focus regardless of WM state
        app._search_entry.focus_force()
        time.sleep(0.005)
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
    settle(root, app)                        # let the colour tween finish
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
    settle(root, app)                        # let the colour tween finish
    assert app._loop
    assert app._loop_btn.cget("fg_color").lower() == \
        m.PALETTE["accent"].lower(), app._loop_btn.cget("fg_color")
    assert app._loop_btn.cget("hover_color").lower() != \
        m.PALETTE["hover"], "active toggle should not hover back to dark"
    app._toggle_play()
    assert app._playing, "looping playback should be running"  # sync
    root.update()
    app._stop_play()
    app._toggle_loop()
    assert not app._loop
    print("PASS  loop toggle")

    # Colour tweens: state changes glide and land exactly on the target.
    app._tween_color(app._updown_btn, "fg_color", "#123456")
    assert app._tweens, "a tween should be running"
    settle(root, app)
    assert app._updown_btn.cget("fg_color").lower() == "#123456"
    assert not app._tweens, "tween should finish and clean up"
    print("PASS  colour tween (smooth transitions)")

    # Quiz mode (sidebar button): a random scale becomes the question,
    # silent until ▶ (or Space) sounds it; answering scores once, and
    # toggling back restores the rule.
    app._toggle_quiz()
    assert app._quiz and len(app._quiz_option_btns) == 4
    assert app._quiz_row in app._quiz_options
    assert len({m.pretty_title(r) for r in app._quiz_options}) == 4
    # Option buttons must fit their text: CTkButton never wraps or
    # auto-resizes, so the app sizes each button to the widest option of
    # the question.  Force the catalogue's four longest titles through
    # and verify nothing clips.
    saved_options = list(app._quiz_options)
    long_rows = [r for r, _ in sorted(app._items,
                                      key=lambda it: m.pretty_title(it[0]),
                                      reverse=True)[:4]]
    app._quiz_options = long_rows
    app._update_quiz_view()
    root.update()
    for btn in app._quiz_option_btns:
        assert btn._text_label.winfo_reqwidth() <= \
            btn._canvas.winfo_reqwidth(), btn.cget("text")
    app._quiz_options = saved_options
    app._update_quiz_view()
    # No autoplay: the question waits for the play button.
    plays: list[bool] = []
    orig_play = app._play_quiz_row

    def record_play() -> None:
        plays.append(True)
        orig_play()

    app._play_quiz_row = record_play
    root.update()
    assert plays == [], "a new question must not autoplay"
    app._play_quiz_row()
    assert plays == [True], "the ▶ button sounds the question"
    settle(root, app)            # let the highlight tween finish
    assert app._quiz_play_btn.cget("fg_color").lower() == \
        m.PALETTE["accent"].lower(), "Listen lights up while the row sounds"
    # Record every sound effect: every right answer chimes the short
    # jingle, every miss bonks, with no win/normal split to get inconsistent.
    sfx_calls: list[bool] = []
    orig_sfx = app._sfx

    def record_sfx(correct: bool) -> None:
        sfx_calls.append(correct)
        orig_sfx(correct)

    app._sfx = record_sfx

    # An answer can be clicked while the mystery row still sounds: the
    # reveal lands at once, but the jingle waits for the row's end instead
    # of cutting it off (the single output channel would truncate it).
    wrong = next(r for r in app._quiz_options if r is not app._quiz_row)
    app._answer(wrong)                       # wrong pick: revealed, no point
    assert app._quiz_score == 0 and app._quiz_total == 1
    assert app._streak == 0, "a miss keeps the streak at zero"
    assert sfx_calls == [], "the jingle waits while the row still sounds"
    end = time.time() + max(0.0, app._quiz_row_end - time.monotonic()) + 0.3
    while not sfx_calls and time.time() < end:
        root.update()
        time.sleep(0.01)
    assert sfx_calls == [False], sfx_calls             # a miss just bonks
    app._answer(wrong)                       # locked after the first pick
    assert app._quiz_total == 1
    app._new_question()
    app._answer(app._quiz_row)               # correct pick scores
    assert app._quiz_score == 1 and app._quiz_total == 2
    assert app._streak == 1 and app._best_streak == 1
    # The high score is written to the per-user settings file, so it
    # survives the next launch instead of living in memory only.
    assert m.i18n.load_best_streak() >= 1, "best streak should be persisted"
    assert sfx_calls[-1] is True, sfx_calls
    # Streak resets on the next miss, but the high score survives it.
    app._new_question()
    app._answer(next(r for r in app._quiz_options
                     if r is not app._quiz_row))
    assert app._streak == 0 and app._best_streak == 1
    # Rebuilding the streak after a miss chimes the same short jingle;
    # the sound never changes shape with the score.
    app._new_question()
    app._answer(app._quiz_row)
    assert sfx_calls[-1] is True, sfx_calls
    # The score label shows score, streak and best.
    label = app._quiz_score_label.cget("text")
    assert "2 / 4" in label and "Streak 1" in label and "Best 1" in label
    # Simple/advanced/chord pools: simple covers just the basic scales
    # (major, natural minor, the pentatonics), advanced adds the cultural
    # and uncommon ones, and chords quizzes strummed triads & sevenths.
    simple_pool = app._scale_pool("simple")
    simple_ids = {id(r) for r in m.SIMPLE_ROWS}
    assert simple_pool and all(id(r) in simple_ids for r in simple_pool)
    assert not any(r is m.music.HIRAJOSHI for r in simple_pool)
    assert any(r is m.music.MAJOR_PENTATONIC for r in simple_pool)
    app._set_quiz_mode("advanced")
    assert app._quiz_mode == "advanced"
    adv_pool = app._scale_pool("advanced")
    assert len(adv_pool) > len(simple_pool)
    assert any(r is m.music.HIRAJOSHI for r in adv_pool)
    app._set_quiz_mode("chords")
    assert app._quiz_mode == "chords"
    chord_pool = app._scale_pool("chords")
    assert chord_pool and all(m.SlideRuleApp._is_chord_row(r)
                              for r in chord_pool)
    assert len(chord_pool) == len(m.CHORD_QUIZ_TITLES)
    app._new_question()                      # chord question, incl. strum play
    assert app._quiz_row in chord_pool
    assert app._quiz_row in app._quiz_options
    assert app._strum_slider is not None     # strum-speed slider shown
    app._on_strum_speed(0.30)                # slow the strum down
    assert abs(app._strum_s - 0.30) < 1e-9
    assert "300" in app._strum_label.cget("text")
    app._play_quiz_row()                     # exercises the strum branch
    # The quiz strum and the main view's chord rows share one speed: the
    # slider above just changed what a chord row plays too.
    assert abs(app._strum_s - 0.30) < 1e-9
    # Key mode: the major scale rooted at a random key's tonic is the
    # question, and the four options are key names.  Answering reveals the
    # key's name, and the play button sounds it from that key's tonic.
    app._set_quiz_mode("key")
    assert app._quiz_mode == "key"
    app._new_question()
    assert isinstance(app._quiz_correct, m.music.Key)
    assert app._quiz_row is m.music.MODE_ROWS[0]
    assert app._quiz_root is app._quiz_correct.tonic
    assert app._quiz_correct in app._quiz_options
    assert len(app._quiz_options) == 4
    assert len({k.name for k in app._quiz_options}) == 4
    # The option buttons are labelled with the key names, numbered so the
    # 1–4 answer keys are visible on the button faces themselves.
    for i, (btn, key) in enumerate(zip(app._quiz_option_btns,
                                       app._quiz_options, strict=True)):
        assert btn.cget("text") == f"{i + 1}.  {key.name}"
    app._play_quiz_row()                     # plays from the key's tonic
    app._answer(app._quiz_correct)           # right pick scores
    assert app._quiz_correct.name in app._quiz_feedback.cget("text")
    app._set_quiz_mode("simple")
    assert app._quiz_mode == "simple"
    # The four option buttons answer a real click, wherever the release
    # lands: CTkButton.bind() reaches only the canvas/text/image labels,
    # so the frame itself is bound too: a release on the frame (the
    # corner slivers outside the rounded canvas) must not be swallowed.
    btn = app._quiz_option_btns[0]
    app._quiz_answered = False
    btn._canvas.event_generate("<ButtonPress-1>")
    btn._canvas.event_generate("<ButtonRelease-1>")
    root.update()
    assert app._quiz_answered, "a click on the option canvas answers"
    app._new_question()
    root.update()
    btn = app._quiz_option_btns[2]
    btn.event_generate("<ButtonPress-1>")    # release on the frame itself
    btn.event_generate("<ButtonRelease-1>")
    root.update()
    assert app._quiz_answered, "a click on the option frame answers"
    # The option's text label is created *lazily* by configure(text=...),
    # and a real mouse click lands on it, because it covers the middle of
    # the button.  It must carry the release handler too, or the middle of
    # every option is a dead zone (the ◉ wheel's image label had the same
    # bug: its face is set by configure(image=...) after creation).
    app._new_question()
    root.update()
    btn = app._quiz_option_btns[1]
    app._quiz_answered = False
    btn._text_label.event_generate("<ButtonPress-1>")
    btn._text_label.event_generate("<ButtonRelease-1>")
    root.update()
    assert app._quiz_answered, "a click on the option's text label answers"
    app._toggle_quiz()                       # back to the slide-rule view
    assert not app._quiz and app._track_canvas is not None
    print("PASS  quiz mode (options, scoring, exit, mid-play answer)")

    # Circle of fifths (◉ button): the main panel becomes a clickable
    # wheel of the twelve keys; clicking a node retunes the rule and the
    # header knob glides there.  The circle and the quiz share the panel,
    # so entering one folds the other away.
    app._toggle_circle()
    root.update()
    assert app._circle and app._circle_canvas is not None
    # The ◉ button's image label is created lazily by configure(image=...);
    # real clicks land on it, so it must carry the release handler too.
    assert "_release_click" in app._circle_btn._image_label.bind(
        "<ButtonRelease-1>")
    assert app._circle_canvas.winfo_ismapped()
    assert len(app._circle_nodes) == len(m.music.KEYS)
    # Clicking the G-major node (KEYS index 10) retunes to G: the knob
    # glides to its notch exactly like a slider drag.
    lx, ly, _ = next(t for t in app._circle_nodes if t[2] == 10)
    before = app._circle_canvas.find_all()
    app._circle_canvas.event_generate("<ButtonRelease-1>", x=lx, y=ly)
    root.update()
    assert app._key_idx == 10, app._key_idx
    assert app._circle_canvas.find_all() != before  # wheel re-drew
    assert len(app._circle_nodes) == len(m.music.KEYS)
    end = time.time() + 1.0
    while app._knob_anim is not None and time.time() < end:
        root.update()
        time.sleep(0.005)
    assert abs(app._key_pos - 10.0) < 0.011, app._key_pos
    # Wedge hit-testing: the whole 30° slice is clickable, not just the
    # area around the key name: a click on the ring itself (between hub
    # and rim) retunes too, while a click well outside the wheel misses.
    app._set_key(0)
    root.update()
    cv = app._circle_canvas
    w, h = cv.winfo_width(), cv.winfo_height()
    cx, cy = w / 2.0, h / 2.0
    cv.event_generate("<ButtonRelease-1>",
                      x=(lx + cx) / 2.0, y=(ly + cy) / 2.0)
    root.update()
    assert app._key_idx == 10, "a click on the ring retunes too"
    cv.event_generate("<ButtonRelease-1>", x=4, y=4)
    root.update()
    assert app._key_idx == 10, "a click outside the wheel misses"
    # Entering the quiz folds the wheel away (and vice versa).
    app._toggle_quiz()
    root.update()
    assert app._quiz and not app._circle and app._circle_canvas is None
    app._toggle_circle()
    root.update()
    assert app._circle and not app._quiz
    assert app._circle_canvas is not None and app._circle_canvas.winfo_exists()
    # The circle is not a full-screen mode: entering it from the quiz
    # restores the browsing view (sidebar + key slider) around the wheel.
    assert app._sidebar_frame.winfo_ismapped()
    assert app._key_canvas is not None and app._key_canvas.winfo_ismapped()
    app._toggle_circle()                     # leaving restores the track view
    root.update()
    assert not app._circle and app._track_canvas is not None
    print("PASS  circle of fifths (node click, mutual exclusion)")

    # All three circles: the picker above the wheel redraws it.  The
    # fourths wheel mirrors the fifths (F at twelve o'clock); the minors
    # wheel labels each node with the key's relative minor.
    app._toggle_circle()
    root.update()
    app._on_circle_mode(m.S["circle_fourths"])
    root.update()
    assert app._circle_mode == "fourths"
    texts = [app._circle_canvas.itemcget(it, "text")
             for it in app._circle_canvas.find_all()
             if app._circle_canvas.type(it) == "text"]
    assert "F" in texts and "C" in texts      # F outside, majors inside
    f_item = next(it for it in app._circle_canvas.find_all()
                  if app._circle_canvas.type(it) == "text"
                  and app._circle_canvas.itemcget(it, "text") == "F")
    assert app._circle_canvas.coords(f_item)[1] == min(
        app._circle_canvas.coords(it)[1]
        for it in app._circle_canvas.find_all()
        if app._circle_canvas.type(it) == "text")   # F at twelve o'clock
    app._on_circle_mode(m.S["circle_minors"])
    root.update()
    assert app._circle_mode == "minors"
    texts = {app._circle_canvas.itemcget(it, "text")
             for it in app._circle_canvas.find_all()
             if app._circle_canvas.type(it) == "text"}
    assert "Am" in texts and "A" in texts      # minors outside, majors inside
    app._toggle_circle()                       # leave the wheel
    print("PASS  all three circles (picker, fourths mirror, minors wheel)")

    # Chord rows strum: every chip lights together once the chord sounds.
    chord_idx = next(i for i, (r, _) in enumerate(app._items)
                     if m.SlideRuleApp._is_chord_row(r))
    app._select(chord_idx)
    chord_row, chord_root = app._items[chord_idx]
    assert m.SlideRuleApp._is_chord_row(chord_row)
    # Chord rows carry the shared strum-speed slider in their title bar.
    assert app._strum_slider is not None and app._strum_slider.winfo_exists()
    assert app._strum_label is not None
    # The default strum gap is a comfortable 100 ms; 60 ms read as one
    # blur, and every strummed note should be audible on first play.
    assert abs(m.STRUM_S - 0.10) < 1e-9

    def count_sliders(frame):
        n = [0]
        def walk(w):
            for c in w.winfo_children():
                if isinstance(c, ctk.CTkSlider):
                    n[0] += 1
                walk(c)
        walk(frame)
        return n[0]

    # Exactly one slider per row: chord rows get the strum-speed slider,
    # scale rows the playback × slider, never both side by side.
    assert count_sliders(app._main) == 1, "chord row should have one slider"
    scale_idx = next(i for i, (r, _) in enumerate(app._items)
                     if not m.SlideRuleApp._is_chord_row(r))
    app._select(scale_idx)
    root.update()
    assert count_sliders(app._main) == 1, "scale row should have one slider"
    assert app._speed_label is not None and app._speed_label.winfo_exists()
    app._select(chord_idx)
    root.update()
    buf = app._strum_buffer(app._note_freqs(chord_row, chord_root), 0.42, 0.03)
    expected = int(44100 * (0.03 * (len(chord_row.pattern) - 1) + 0.42))
    assert abs(len(buf) - expected) <= 1, (len(buf), expected)
    # Regression: dense chords (e.g. the six-note 13th) used to overflow the
    # strum buffer by one sample at some speeds, silencing playback entirely.
    for r, rt in app._items:
        if m.SlideRuleApp._is_chord_row(r):
            for speed in (0.5, 1.0, 2.0):
                app._strum_buffer(app._note_freqs(r, rt),
                                  0.42 / speed, 0.03 / speed)
    app._toggle_play()
    assert app._playing          # _play_scale sets it synchronously
    root.update()
    app._stop_play()
    # The main view's strum slider shows the *exact* ms, same as the quiz
    # slider: the gap is used as-is, not divided by the playback speed.
    captured: dict = {}
    orig_strum = app._strum_buffer
    app._strum_buffer = lambda freqs, dur, step: (
        captured.update(step=step), orig_strum(freqs, dur, step))[1]
    app._speed = 2.0                      # would halve the gap if divided
    app._strum_s = 0.06
    app._toggle_play()
    root.update()
    app._stop_play()
    assert abs(captured.get("step", 0.0) - 0.06) < 1e-9, captured
    app._speed = 1.0
    print("PASS  chord strumming (all chords x speeds, exact-ms gap)")

    # Sidebar wheel scrolling: each notch adds a small impulse and momentum
    # carries the list to rest over ~60 fps frames, so fast spins coast
    # smoothly instead of redrawing per event (which pixelated the text).
    # Note: on X11 a yview() read-back right after yview_moveto is stale,
    # so the glide integrates positions internally instead of re-reading
    # them (see _animate_scroll in main.pyw).
    cv = app._sidebar._parent_canvas
    root.update()
    h = max(1, cv.winfo_height())

    def glide():
        """Pump the loop until the scroll animation has landed."""
        end = time.time() + 3.0
        while app._scroll.anim is not None and time.time() < end:
            root.update()
            time.sleep(0.005)
        root.update()

    def wheel(delta):
        return app._wheel_scroll(type("WheelEvent", (), {"delta": delta})())

    top0 = cv.yview()[0]
    assert wheel(-120) == "break"
    glide()
    moved_px = (cv.yview()[0] - top0) * h
    # Momentum: one notch's impulse coasts to impulse/(1-r) px in total
    # (~9 px at the shipped constants, comfortably under one item, so
    # spins feel controlled rather than super sensitive).  The velocity cap
    # clips a notch on a very short canvas; allow slack for X11's
    # fractional scroll values.
    keep = m.SCROLL_FRICTION
    capped = m.SCROLL_V_MAX * h
    expect = min(120 / m.SCROLL_IMPULSE, capped) / (1 - keep)
    assert abs(moved_px - expect) <= 2.5, (moved_px, expect)
    # Fine trackpad ticks: a lone sub-pixel tick may rest immediately
    # (below the rest threshold); it must never overshoot.
    top_fine = cv.yview()[0]
    wheel(-1)
    glide()
    fine_px = (cv.yview()[0] - top_fine) * h
    assert abs(fine_px) <= 0.5, fine_px
    # A fast spin stacks impulses; momentum carries the total distance.
    top1 = cv.yview()[0]
    for _ in range(3):
        wheel(-120)
    glide()
    moved_px = (cv.yview()[0] - top1) * h
    expect3 = min(360 / m.SCROLL_IMPULSE, capped) / (1 - keep)
    assert abs(moved_px - expect3) <= 3.5, (moved_px, expect3)
    # X11 Button-4/5 carry no delta: it is passed explicitly (scroll up).
    top2 = cv.yview()[0]
    app._wheel_scroll(type("WheelEvent", (), {})(), 120)
    glide()
    back_px = (top2 - cv.yview()[0]) * h
    assert abs(back_px - expect) <= 2.5, back_px
    print("PASS  sidebar wheel scroll (momentum coast)")

    import i18n                  # table/locale checks live in test_i18n.py

    # Language dropdown (GUI side): the picker shows the active language
    # and choosing a language re-renders the whole UI in it, with app
    # state (selection, key) surviving the rebuild.
    assert app._lang_menu is not None and app._lang_menu.winfo_exists()
    assert app._lang_var.get() == i18n.LANGUAGE_NAMES[i18n.LANGUAGE]
    # Switch to a language other than the system one so there is work to do.
    target = "de" if i18n.LANGUAGE != "de" else "fr"
    sel_before, key_before = app._sel, app._key_idx

    def post_menu(menu):
        """Open the dropdown the way a click does.  On X11 the post is
        non-modal (tk_popup returns at once), so the test drives it for
        real.  On Windows and macOS the post is modal (TrackPopupMenu
        blocks until the user picks an entry or clicks away), which would
        hang a headless test; arm CustomTkinter's close-latch directly,
        the only part of the click the assertions depend on."""
        if sys.platform.startswith("linux"):
            menu._open_dropdown_menu()
        else:
            menu._close_on_next_click = True

    # Persist to a throwaway file instead of the real app-data directory.
    real_config = i18n._config_path
    with tempfile.TemporaryDirectory() as tmp:
        i18n._config_path = lambda: os.path.join(tmp, "settings.json")
        assert i18n.load_saved_language() is None   # no file yet
        old_menu = app._lang_menu
        post_menu(old_menu)                 # as a click would: post + arm
        assert old_menu._close_on_next_click is True
        app._on_language_pick(i18n.LANGUAGE_NAMES[target])
        # Picking an entry dismisses the popup and clears CustomTkinter's
        # latch in the same step, so the next click reopens the menu rather
        # than closing a stale one (the "stuck submenu" bug).
        assert old_menu._close_on_next_click is False
        assert not old_menu._dropdown_menu.is_open()
        end = time.time() + 2.0              # after_idle fires once idle
        while target != i18n.LANGUAGE and time.time() < end:
            root.update()
            time.sleep(0.005)
        assert target == i18n.LANGUAGE, i18n.LANGUAGE
        assert m.S is i18n.LANGUAGES[target]
        # The picker and translated widgets follow the new language.
        assert app._lang_var.get() == i18n.LANGUAGE_NAMES[target]
        # The quiz toggle is the "?" icon in every language: a drawn
        # glyph image (identical across languages, never text), so the
        # rebuild must restore its icon like any other header toggle.
        assert getattr(app._quiz_btn, "_icon_name", None) == "quiz"
        assert app._quiz_btn.cget("image") != ""
        # App state survived the rebuild (same row selected, same key).
        assert app._sel == sel_before and app._key_idx == key_before
        assert app._track_canvas is not None and \
            app._track_canvas.winfo_exists()
        # Re-picking the already-active language also dismisses the popup;
        # the early return leaves the UI and the language untouched.
        m2 = app._lang_menu
        post_menu(m2)
        app._on_language_pick(i18n.LANGUAGE_NAMES[target])
        assert m2._close_on_next_click is False
        assert target == i18n.LANGUAGE
        # The choice is saved, so a fresh launch starts in it rather than
        # in the system locale.
        assert i18n.load_saved_language() == target
        assert i18n.initial_language() == target
        # Switch back to English so the scenarios after this one can assert
        # English literals; the re-render lands before they run.
        post_menu(app._lang_menu)
        app._on_language_pick(i18n.LANGUAGE_NAMES["en-gb"])
        end = time.time() + 2.0
        while i18n.LANGUAGE != "en-gb" and time.time() < end:
            root.update()
            time.sleep(0.005)
        assert i18n.LANGUAGE == "en-gb"
        assert m.S is i18n.EN_GB
        i18n._config_path = real_config
    print("PASS  language dropdown (runtime switch, state preserved)")

    # Comparison panel (⇄ button): two structures side by side.  Shared
    # notes glow in the accent colour on both tracks, each side's own
    # notes carry its colour, and the text summary names the shared,
    # exclusive, semitone and spelling differences, all computed by
    # music.compare_rows, the model's own comparison.
    def item_idx(row) -> int:
        return next(i for i, (r, _) in enumerate(app._items) if r is row)

    app._toggle_compare()
    root.update()
    assert app._compare
    assert set(app._compare_tracks) == {"a", "b"}
    assert not app._sidebar_frame.winfo_ismapped(), "compare folds the sidebar"
    # The key rule stays on screen while comparing, so a key can be
    # changed without leaving the comparison panel.
    assert app._key_canvas is not None and app._key_canvas.winfo_ismapped()
    assert app._compare_summary is not None

    def find_option_menus(w):
        out = []
        for c in w.winfo_children():
            if isinstance(c, ctk.CTkOptionMenu):
                out.append(c)
            out.extend(find_option_menus(c))
        return out

    # Every picker button must be wide enough for its text: an option
    # menu clips its button text silently at any narrower width, and the
    # catalogue's longest title runs to 49 characters.
    for menu in find_option_menus(app._main):
        assert menu._text_label.winfo_reqwidth() <= \
            menu._canvas.winfo_reqwidth(), menu.cget("text")

    # The compare pickers use the scrollable dropdown, because a native
    # menu would clip the whole-catalogue list at the screen edge with
    # no way to reach the rest.  Both buttons exist; opening one shows
    # every structure as a row; clicking a row picks it and closes the
    # list; Escape closes it too.
    def find_scroll_buttons(w):
        out = []
        for c in w.winfo_children():
            if getattr(c, "_scroll_button", False):
                out.append(c)
            out.extend(find_scroll_buttons(c))
        return out

    def viewable_menus(box):
        return [c for c in box.winfo_children()
                if isinstance(c, ctk.CTkToplevel)]

    scroll_btns = find_scroll_buttons(app._main)
    assert len(scroll_btns) == 2, scroll_btns
    btn = scroll_btns[0]
    box = btn.master
    btn.invoke()
    root.update()
    open_menus = viewable_menus(box)
    assert len(open_menus) == 1, open_menus

    # Every structure is a row in the scrollable list.  Empty labels
    # are skipped: CTkScrollableFrame keeps an empty header label of
    # its own inside the list.
    def count_labels(w):
        n = 0
        for c in w.winfo_children():
            if isinstance(c, ctk.CTkLabel) and c.cget("text"):
                n += 1
            n += count_labels(c)
        return n

    assert count_labels(open_menus[0]) == len(app._items)

    def find_label(w, text):
        for c in w.winfo_children():
            if isinstance(c, ctk.CTkLabel) and c.cget("text") == text:
                return c
            hit = find_label(c, text)
            if hit is not None:
                return hit
        return None

    # Clicking a row picks that structure and closes the list.  The
    # fifth row is app._items[4]'s title, so side "a" moves to index 4.
    row = find_label(open_menus[0],
                     m.pretty_title(app._items[4][0]))
    assert row is not None
    # The click lands on the row's inner canvas: CTkLabel.bind puts
    # the handler there, so the frame itself never sees the event.
    row._canvas.event_generate("<Button-1>")
    root.update()
    assert app._compare_a == 4
    assert not viewable_menus(box), "list stays open after picking"

    # Escape closes the list too.
    btn.invoke()
    root.update()
    assert len(viewable_menus(box)) == 1
    # WSLg (and other WMs that withhold focus from unmapped-at-launch
    # windows) can drop synthetic keys until the window holds focus, so
    # force it first, exactly as a real user click would.
    root.focus_force()
    root.event_generate("<Escape>")
    root.update()
    assert not viewable_menus(box), \
        f"Escape left the list open: {viewable_menus(box)}"

    # Wheel scrolling inside the list runs at exactly the sidebar's
    # speed: one notch's impulse coasts to the same ~9 px, because both
    # lists share the same impulse/friction machinery and constants.
    btn.invoke()
    root.update()
    menu = viewable_menus(box)[0]

    def find_scrollable(w):
        for c in w.winfo_children():
            if isinstance(c, ctk.CTkScrollableFrame):
                return c
            hit = find_scrollable(c)
            if hit is not None:
                return hit
        return None

    # CT 6.0 wraps a Toplevel's content in a CTkFrame of its own, so
    # the list frame is a grandchild, not a direct child.
    lst = find_scrollable(menu)
    assert lst is not None
    dcv = lst._parent_canvas
    root.update()
    top_before = dcv.yview()[0]
    menu.event_generate("<MouseWheel>", delta=-120)
    end = time.time() + 1.0              # let the coast land
    while time.time() < end:
        root.update()
        time.sleep(0.005)
    moved_px = (dcv.yview()[0] - top_before) * max(1, dcv.winfo_height())
    expect_px = 120 / m.SCROLL_IMPULSE / (1 - m.SCROLL_FRICTION)
    assert abs(moved_px - expect_px) <= 1.5, (moved_px, expect_px)

    # A press inside the open list (the first step of a scrollbar drag)
    # must not close it; Escape still does.
    lst._scrollbar.event_generate("<Button-1>", x=5, y=2)
    root.update()
    assert len(viewable_menus(box)) == 1, "scrollbar press closed the list"
    root.focus_force()                 # WSLg drops keys without focus
    root.event_generate("<Escape>")
    root.update()
    assert not viewable_menus(box), "Escape should close the list"

    # Major vs harmonic minor: the third and seventh degrees differ, and
    # the shared notes appear in the accent colour on *both* tracks.
    app._compare_a = item_idx(m.music.MODE_ROWS[0])
    app._compare_b = item_idx(m.music.HARMONIC_ROWS[0])
    app._draw_compare()
    root.update()
    summary = app._compare_summary.cget("text")
    assert m.S["compare_common"][:7] in summary, summary   # "Shared: "
    assert m.S["compare_semitone_diffs"][:10] in summary, summary
    for side in ("a", "b"):
        cv = app._compare_tracks[side]
        fills = {cv.itemcget(it, "fill") for it in cv.find_all()
                 if cv.type(it) == "polygon"}
        assert m.PALETTE["accent"].lower() in {
            f.lower() for f in fills if f}, f"{side} track lacks accent chips"
    # The picker callback maps a title back to its item index.
    app._on_compare_pick("b", m.pretty_title(m.music.HARMONIC_ROWS[0]))
    assert app._compare_b == item_idx(m.music.HARMONIC_ROWS[0])
    app._play_compare("a")                   # arpeggio branch
    app._play_compare("b")
    # Moving the key slider updates the comparison panel live: the tracks
    # and the summary are redrawn at the new key while the panel stays
    # open.
    before = app._compare_summary.cget("text")
    orig_key = app._key_idx
    app._commit_key((orig_key + 1) % len(m.music.KEYS))
    root.update()
    assert app._compare_summary.cget("text") != before, \
        "key change should redraw the comparison summary"
    app._commit_key(orig_key)                # leave the key where it was
    root.update()
    app._toggle_compare()                    # leaving restores browsing
    root.update()
    assert not app._compare and app._track_canvas is not None
    assert app._sidebar_frame.winfo_ismapped()
    print("PASS  comparison panel (tracks, summary, pickers, exit)")

    # One view at a time: the three view toggles (?, ⇄, ∑) are mutually
    # exclusive. Entering one folds the other two away, and only one
    # flag is ever on.
    app._toggle_quiz()
    app._toggle_compare()
    root.update()
    assert app._compare and not app._quiz
    assert sum((app._quiz, app._compare, app._stats)) == 1
    app._toggle_stats()
    root.update()
    assert app._stats and not app._compare and not app._quiz
    assert sum((app._quiz, app._compare, app._stats)) == 1
    app._toggle_quiz()
    root.update()
    assert app._quiz and not app._compare and not app._stats
    assert sum((app._quiz, app._compare, app._stats)) == 1
    app._toggle_quiz()                       # back to the slide-rule view
    root.update()
    assert not app._quiz and app._track_canvas is not None
    print("PASS  view toggles are mutually exclusive (?, ⇄, ∑)")

    # New quiz modes: interval, note and build questions carry *name*
    # options (wrapped in _NamedOption), the dyad/single-note playback
    # branches run, and the reveal carries the row's musical explanation.
    app._toggle_quiz()
    root.update()
    app._set_quiz_mode("intervals")
    app._new_question()
    assert app._quiz_asked_mode == "intervals"
    assert isinstance(app._quiz_correct, m._NamedOption)
    assert app._quiz_interval is not None and 1 <= app._quiz_interval <= 12
    assert app._quiz_title_label.cget("text") == m.S["which_interval"]
    names = {o.name for o in app._quiz_options}
    assert len(names) == 4 and len(app._quiz_options) == 4
    assert m.music.interval_name(app._quiz_interval) in names
    app._play_quiz_row()                     # the dyad playback branch
    app._answer(app._quiz_correct)
    assert app._quiz_score >= 1

    app._set_quiz_mode("notes")
    app._new_question()
    assert app._quiz_asked_mode == "notes"
    assert app._quiz_note is not None and app._quiz_interval is None
    assert isinstance(app._quiz_correct, m._NamedOption)
    assert app._quiz_correct.name == app._quiz_note.name
    assert app._quiz_title_label.cget("text") == m.S["which_note"]
    app._play_quiz_row()                     # the single-note branch
    app._answer(app._quiz_correct)

    app._set_quiz_mode("build")
    app._new_question()
    assert app._quiz_asked_mode == "build"
    assert app._quiz_row is not None and app._quiz_root is not None
    # The option names go through the display fold, so the expectation
    # must use the same fold, not the raw row spelling.
    expected_set = ", ".join(m._display_note_name(n) for n in
                             m.music.spell(app._quiz_root,
                                           list(app._quiz_row.pattern)))
    assert app._quiz_correct.name == expected_set
    assert app._quiz_title_label.cget("text") == m.S["which_note_set"]
    app._play_quiz_row()                     # the row plays as drawn
    app._answer(app._quiz_correct)
    # The reveal also carries the row's musical explanation.
    fb = app._quiz_feedback.cget("text")
    if app._quiz_row.description:
        assert app._quiz_row.description in fb, fb

    # Adaptive: the pool grows with the streak: basic scales at rest,
    # every scale plus chords after three in a row, everything after six.
    app._set_quiz_mode("adaptive")
    app._streak = 0
    app._new_question()
    assert app._quiz_asked_mode == "simple"
    app._streak = 4
    app._new_question()
    assert app._quiz_asked_mode in ("advanced", "chords")
    app._streak = 7
    app._new_question()
    assert app._quiz_asked_mode in ("advanced", "chords", "intervals", "key")
    app._toggle_quiz()                       # back to browsing
    root.update()
    print("PASS  new quiz modes (intervals, notes, build, adaptive tiers)")

    # Regression: the stale-row fix.  A scale or chord question must not
    # leak its row into the interval and note questions: after switching
    # to intervals the row is cleared, so the ▶ button plays the dyad
    # instead of the earlier question's scale.
    app._toggle_quiz()
    root.update()
    app._set_quiz_mode("simple")
    app._new_question()
    assert app._quiz_row is not None
    app._set_quiz_mode("intervals")
    app._new_question()
    assert app._quiz_row is None and app._quiz_root is None
    # Regression: build-quiz note names stay readable.  Every comma-
    # separated token carries at most two accidentals, never the
    # "d#####" or "e♭♭♭♭..." piles the raw row spelling produced.
    app._set_quiz_mode("build")
    for _ in range(25):
        app._new_question()
        for opt in app._quiz_options:
            for token in opt.name.split(", "):
                acc = sum(1 for ch in token if ch in "#♭♯")
                assert acc <= 2, (token, opt.name)
    app._toggle_quiz()                       # back to browsing
    root.update()
    print("PASS  quiz regressions (stale row cleared, readable build names)")

    # Learning statistics (∑ button): the quiz answers recorded per-mode
    # counts; the dashboard shows them and the reset button empties them.
    app._toggle_stats()
    root.update()
    assert app._stats
    assert app._stats_data, "the quiz answers should have recorded stats"

    def label_texts(w):
        out = []
        for c in w.winfo_children():
            if isinstance(c, ctk.CTkLabel):
                out.append(c.cget("text"))
            out.extend(label_texts(c))
        return out

    texts = label_texts(app._main)
    assert m.S["stats_title"] in texts
    assert any("/" in t and "%" in t for t in texts), texts
    app._reset_stats()
    root.update()
    assert app._stats_data == {}
    assert m.S["stats_empty"] in label_texts(app._main)
    app._toggle_stats()                      # leaving restores browsing
    root.update()
    assert not app._stats and app._track_canvas is not None
    # Stats persist through the settings file like the language does.
    real_config = i18n._config_path
    with tempfile.TemporaryDirectory() as tmp:
        i18n._config_path = lambda: os.path.join(tmp, "settings.json")
        assert i18n.load_stats() == {}
        i18n.save_stats({"simple": {"asked": 3, "right": 2}})
        assert i18n.load_stats() == {"simple": {"asked": 3, "right": 2}}
        i18n._config_path = real_config
    print("PASS  learning statistics (dashboard, reset, persistence)")

    # MIDI export: one click writes every catalogue row as its own
    # Standard MIDI File into a chosen folder (scale rows become practice
    # exercises, chord rows strums).  The folder dialog is stubbed to a
    # temp dir.  The file count must equal the row count (a dedup guard
    # stops two rows with the same title overwriting each other), each
    # scale file must sound every note twice (up and back down) while
    # each chord file strums every note once, and the hint line flashes
    # the confirmation.
    with tempfile.TemporaryDirectory() as tmp:
        m.filedialog.askdirectory = lambda **kw: tmp
        app._export_all_midi()
        root.update()
        written = sorted(f for f in os.listdir(tmp) if f.endswith(".mid"))
        assert len(written) == len(app._items), (len(written), len(app._items))
        # Parse every file and count its note_on events, keyed by the
        # track name the writer stored.  Compare against the expected
        # counts: an exercise sounds every note of the pattern twice
        # (ascending, then descending), a strum sounds each note once.
        actual: list[tuple[str, int]] = []
        for name in written:
            with open(os.path.join(tmp, name), "rb") as fh:
                _fmt, _div, events = m.midi.parse_midi(fh.read())
            track = next(e[2][0] for e in events if e[1] == "name")
            actual.append((track, sum(1 for e in events
                                      if e[1] == "note_on")))
        expected = sorted(
            (m.pretty_title(row),
             len(row.pattern) * (1 if app._is_chord_row(row) else 2))
            for row, _root in app._items)
        assert sorted(actual) == expected, (sorted(actual), expected)
        assert app._hint_label.cget("text").startswith(
            f"{len(app._items)} MIDI files saved to"), \
            app._hint_label.cget("text")
    print("PASS  export all MIDI (one file per catalogue row)")

    # First-launch language picker: with no saved language the app opens a
    # dialog listing every language.  Both picking a language and closing
    # the dialog save a choice, so the dialog never nags again.
    def _open_dialog():
        """Open the first-launch dialog and return the new Toplevel it
        creates, however many Toplevels already exist."""
        before = {id(c) for c in root.winfo_children()
                  if isinstance(c, m.tk.Toplevel)}
        app._first_launch_dialog()
        root.update()
        new = [c for c in root.winfo_children()
               if isinstance(c, m.tk.Toplevel) and id(c) not in before]
        assert len(new) == 1, new
        return new[0]

    def _find(widget, cls, text=None):
        for child in widget.winfo_children():
            if isinstance(child, cls) and (text is None
                                           or child.cget("text") == text):
                return child
            hit = _find(child, cls, text)
            if hit is not None:
                return hit
        return None

    real_config = i18n._config_path
    with tempfile.TemporaryDirectory() as tmp:
        i18n._config_path = lambda: os.path.join(tmp, "settings.json")
        assert i18n.load_saved_language() is None       # first launch
        # The dialog appears with the "choose your language" prompt, a
        # picker offering every language by its own name, and a confirm
        # button.  (The dialog is a Toplevel; focus stays on the main
        # window in a headless run, so the pick and close are triggered by
        # calling the wired handlers directly rather than via events.)
        dlg = _open_dialog()
        assert _find(dlg, ctk.CTkLabel,
                     i18n.STRINGS["choose_language"]) is not None
        # The dialog opens centred on the screen.  The centre is
        # measured the same way the app measures it: DWM's visible frame
        # bounds in physical pixels on Windows (geometry positions are
        # physical there, so comparing against Tk's logical screen size
        # would be off by the DPI scale).  Off Windows the window
        # manager places the window's *frame* at the requested position
        # and decorates around it, so the client area, and its centre,
        # sits away from the screen centre by the decoration's size
        # (a client-side-decorated title bar can push it tens of
        # pixels); the wider tolerance covers a typical decoration.
        # Pump the event loop until the position settles, then assert.
        on_windows = sys.platform == "win32"
        tol_x = 2 if on_windows else 40
        tol_y = 2 if on_windows else 80
        end = time.time() + 5.0
        while time.time() < end:
            root.update()
            c = m.visible_centre(dlg)
            if c is not None:
                sx, sy = m.screen_centre(dlg)
                if (abs(c[0] - sx) <= tol_x
                        and abs(c[1] - sy) <= tol_y):
                    break
            time.sleep(0.005)
        # The window manager can place the Toplevel late (after the pump
        # above); one more update lets the placement settle, then the
        # position is re-measured fresh before asserting.
        root.update()
        c = m.visible_centre(dlg)
        if c is not None:
            sx, sy = m.screen_centre(dlg)
            assert abs(c[0] - sx) <= tol_x, \
                f"{dlg.geometry()} centre={c} screen=({sx},{sy})"
            assert abs(c[1] - sy) <= tol_y, \
                f"{dlg.geometry()} centre={c} screen=({sx},{sy})"
        else:
            # DWM composed nothing (headless or legacy session): fall
            # back to the geometry string, consistent with the screen
            # size on those platforms.
            parts = dlg.geometry().split("+")
            w_, h_ = (int(v) for v in parts[0].split("x"))
            cx, cy = (int(parts[1]) + w_ / 2.0,
                      int(parts[2]) + h_ / 2.0)
            assert abs(cx - dlg.winfo_screenwidth() / 2.0) <= 2, \
                f"{dlg.geometry()} screen={dlg.winfo_screenwidth()}"
            assert abs(cy - dlg.winfo_screenheight() / 2.0) <= 2, \
                f"{dlg.geometry()} screen={dlg.winfo_screenheight()}"
        picker = _find(dlg, ctk.CTkOptionMenu)
        assert picker is not None
        assert len(picker.cget("values")) == len(i18n.LANGUAGE_NAMES)
        assert _find(dlg, ctk.CTkButton,
                     i18n.STRINGS["use_language"]) is not None
        # Picking a language only selects it in the list: the dialog
        # stays open and nothing is saved until the Use button confirms.
        picker._command("Deutsch")
        root.update()
        assert dlg.winfo_exists(), "picking should only select, not confirm"
        assert i18n.load_saved_language() is None, "nothing saved until Use"
        use_btn = _find(dlg, ctk.CTkButton, i18n.STRINGS["use_language"])
        assert use_btn is not None
        use_btn.event_generate("<ButtonRelease-1>")   # as a click would
        root.update()
        assert not dlg.winfo_exists(), "Use should confirm and dismiss"
        assert i18n.load_saved_language() == "de"
        end = time.time() + 2.0            # after_idle rebuild lands when idle
        while i18n.LANGUAGE != "de" and time.time() < end:
            root.update()
            time.sleep(0.005)
        assert i18n.LANGUAGE == "de" and m.S is i18n.LANGUAGES["de"]
        # Closing without picking (the X button) also remembers the
        # auto-detected language, so the dialog never nags again.
        dlg3 = _open_dialog()
        root.tk.call(dlg3.protocol("WM_DELETE_WINDOW"))
        root.update()
        assert not dlg3.winfo_exists(), "X should dismiss the dialog"
        assert i18n.load_saved_language() == i18n.LANGUAGE
        # Back to English for the scenarios that follow.
        app._set_language("en-gb")
        root.update()
        assert i18n.LANGUAGE == "en-gb" and m.S is i18n.EN_GB
    i18n._config_path = real_config
    print("PASS  first-launch language picker (prompt, pick, close)")

    # Explicit shutdown: cancels every pending after() callback and stops
    # audio.  Safe mid-playback (the ▶ timer is cancelled, audio stops) and
    # idempotent (a second call is a no-op, never a crash).  The window is
    # then pumped once to prove no cancelled timer fires afterwards.
    app._toggle_play()
    assert app._playing and app._after_ids, "playback should schedule timers"
    app._tween_color(app._updown_btn, "fg_color", "#123456")
    assert app._tweens, "a tween should be running"
    app.shutdown()
    assert not app._playing, "shutdown stops playback"
    assert app._after_ids == [] and app._hl_after is None
    assert app._tweens == {} and app._knob_anim is None
    assert app._scroll.anim is None
    app.shutdown()                       # idempotent: second call is safe
    root.update()                        # no cancelled callback fires late
    print("PASS  shutdown (mid-playback, idempotent)")

    # Regression: closing the window destroys the Tk interpreter before
    # mainloop returns, so main()'s finally then calls shutdown() with
    # playback still running.  Every widget touch in that path must
    # tolerate a dead interpreter (the TclError users saw on close).
    app._toggle_play()                   # start playback again
    assert app._playing, "playback should be running before destroy"
    root.destroy()                       # interpreter dies under shutdown
    app.shutdown()                       # must not raise TclError
    print("PASS  shutdown after window destroy (the close-time crash fix)")

    faulthandler.cancel_dump_traceback_later()
    # Tidy up: the test wrote into the app's temp wav pool too.
    app._player.cleanup()
    print("\nALL TESTS PASSED")


def check_gui_smoke() -> None:
    """pytest entry point: the full GUI smoke test as one check.

    The GUI is exercised as one long scenario (each step depends on the
    previous one's window state), so it is a single pytest check rather
    than many small ones.
    """
    run_tests()


if __name__ == "__main__":
    run_tests()
    sys.exit(0)
