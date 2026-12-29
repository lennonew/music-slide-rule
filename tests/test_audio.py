"""Audio engine checks: no window and no sound device needed.

Exercises the synthesis voices in audio.py (Karplus-Strong pluck,
bell/chime, bonk glide), the mixing helpers, the Player lifecycle, and
the playback-offset rule, so a broken sample generator or a drift between
chips and sounded notes fails here rather than silently at speaker time.

Run directly::

    python tests/test_audio.py
"""
from __future__ import annotations

import os
import random

import support  # first: puts the repo root on sys.path
import audio
import music

m = support.load_main()
app = m.SlideRuleApp


def check_pluck() -> None:
    buf = audio.pluck(440.0, 0.42)
    assert len(buf) == int(audio.SAMPLE_RATE * 0.42), len(buf)
    assert all(-32_768 <= v <= 32_767 for v in buf)
    peak = max(abs(v) for v in buf)
    assert 0 < peak <= 28_000, peak          # peak-normalised to 28k
    # The scale parameter halves the loudness exactly (same envelope).
    # Seeded identically so both buffers share the same excitation noise.
    # The cache is cleared first: the first call above cached this pitch
    # under unseeded noise, and the comparison needs both voices generated
    # from the same seed.
    audio.clear_voice_cache()
    random.seed(7)
    loud = audio.pluck(440.0, 0.42)
    random.seed(7)
    quiet = audio.pluck(440.0, 0.42, 0.5)
    assert abs(max(abs(v) for v in quiet) * 2 -
               max(abs(v) for v in loud)) <= 2
    # De-click ramps: the buffer starts and ends at (near) silence.
    assert abs(buf[0]) <= 1 and abs(buf[-1]) < 2_000, (buf[0], buf[-1])
    support.ok("pluck synthesis: buffer size, range, normalisation, fade ramps")


def check_bell() -> None:
    buf = audio.bell(880.0, 0.5)
    assert len(buf) == int(audio.SAMPLE_RATE * 0.5), len(buf)
    assert all(-32_768 <= v <= 32_767 for v in buf)
    assert abs(buf[0]) <= 1, buf[0]          # 4 ms attack starts at silence
    # Exponential ring-out: the tail is quieter than the opening strike.
    head = max(abs(v) for v in buf[:2_000])
    tail = max(abs(v) for v in buf[-2_000:])
    assert tail < head, (head, tail)
    support.ok("bell synthesis: buffer size, range, attack, ring-out")


def check_bonk() -> None:
    buf = audio.bonk(300.0, 150.0, 0.3)
    assert len(buf) == int(audio.SAMPLE_RATE * 0.3), len(buf)
    assert all(-32_768 <= v <= 32_767 for v in buf)
    assert abs(buf[0]) <= 1, buf[0]          # 5 ms attack
    # The wobble path (vibrato tail) must run without error too.
    wob = audio.bonk(300.0, 150.0, 0.3, wobble=0.05)
    assert len(wob) == len(buf)
    support.ok("bonk synthesis: buffer size, range, attack, wobble path")


def check_mixing() -> None:
    # Arpeggio: every note gets dur + gap of room, in order.
    buf = audio.arp_buffer([440.0, 550.0], 0.2, 0.1)
    per = int(audio.SAMPLE_RATE * 0.3)
    assert abs(len(buf) - 2 * per) <= 2, len(buf)
    # Strum: buffer sized from each note's actual placement (the dense-chord
    # off-by-one regression must not return).
    buf = audio.strum_buffer([261.6, 329.6, 392.0, 493.9, 587.3, 698.5],
                             0.42, 0.03)
    expected = int(5 * audio.SAMPLE_RATE * 0.03) + int(audio.SAMPLE_RATE * 0.42)
    assert abs(len(buf) - expected) <= 1, (len(buf), expected)
    assert all(-32_768 <= v <= 32_767 for v in buf)
    support.ok("arp/strum mixing: buffer sizing and int16 range")


def check_player_lifecycle() -> None:
    # play() never raises, even with no device (headless runners); stop() is
    # safe when nothing is sounding; cleanup() removes the temp wav files.
    player = audio.Player()
    assert isinstance(player.available, bool)
    buf = audio.pluck(440.0, 0.1)
    player.play(buf.tobytes())
    player.stop()
    player.stop()                            # double stop: still safe
    if audio.winsound is not None:
        # The Windows backend writes through the rotating temp pool; the
        # files exist until cleanup() removes them.
        assert player.wav_pool, "winsound backend should have written a wav"
        paths = list(player.wav_pool)
        assert all(os.path.exists(p) for p in paths)
        player.cleanup()
        assert player.wav_pool == []
        assert not any(os.path.exists(p) for p in paths)
    support.ok("player lifecycle: play/stop/cleanup degrade gracefully")


def check_rapid_playback_and_empty_inputs() -> None:
    # Eight play() calls in quick succession: the Windows wav pool must
    # rotate, never grow past its cap, and every pooled file must exist
    # until cleanup().  An empty note list must mix to an empty buffer
    # instead of raising (the quiz and search paths can hand one over).
    player = audio.Player()
    buf = audio.pluck(440.0, 0.05).tobytes()
    for _ in range(8):
        player.play(buf)
    player.stop()
    if audio.winsound is not None:
        assert len(player.wav_pool) <= 6, len(player.wav_pool)
        assert all(os.path.exists(p) for p in player.wav_pool)
    player.cleanup()
    assert player.wav_pool == []
    assert len(audio.arp_buffer([], 0.2, 0.1)) == 0
    assert len(audio.strum_buffer([], 0.42, 0.03)) == 0
    support.ok("rapid playback rotates the wav pool; empty mixes are safe")


class _FakeSd:
    """Minimal sounddevice stand-in: records play/stop calls, optionally
    raises (simulating a disconnected or missing device), and reports
    whatever device list a test configures."""

    def __init__(self, devices=None, fail: bool = False) -> None:
        self._devices = devices if devices is not None else []
        self._fail = fail
        self.plays: list = []
        self.stops = 0

    def query_devices(self):
        if self._fail:
            raise RuntimeError("no PortAudio host API")
        return self._devices

    def play(self, data, rate):
        if self._fail:
            raise RuntimeError("unexpected EOF")
        self.plays.append((data, rate))

    def stop(self):
        if self._fail:
            raise RuntimeError("stop failed")
        self.stops += 1


def check_availability_and_errors() -> None:
    """Availability reflects real devices, and every backend failure is
    captured as a diagnostic instead of crashing the caller (the Tkinter
    interface must never die over audio)."""
    real_ws, real_sd = audio.winsound, audio.sd
    buf = audio.pluck(440.0, 0.05).tobytes()
    try:
        # No backends at all: unavailable, playback degrades to silence.
        audio.winsound, audio.sd = None, None  # type: ignore[assignment]
        p = audio.Player()
        assert p.available is False
        p.play(buf)
        p.stop()
        assert p.last_error is None, "a silent no-backend run reports no error"
        # sounddevice imported but no output device: still unavailable.
        audio.sd = _FakeSd(devices=[{"max_output_channels": 0}])
        p = audio.Player()
        assert p.available is False
        # An output device present: available, and play/stop go through.
        sd = _FakeSd(devices=[{"max_output_channels": 2}])
        audio.sd = sd
        p = audio.Player()
        assert p.available is True
        p.play(buf)
        assert len(sd.plays) == 1 and sd.plays[0][1] == audio.SAMPLE_RATE
        p.stop()
        assert sd.stops == 1 and p.last_error is None
        # Device disappears mid-session: play/stop raise internally, the
        # failure is recorded as a diagnostic, and nothing propagates.
        sd._fail = True
        p.play(buf)
        assert "sounddevice" in (p.last_error or ""), p.last_error
        p.stop()
        assert "sounddevice" in (p.last_error or "")
        # A broken query_devices reports unavailable rather than raising.
        audio.sd = _FakeSd(fail=True)
        assert audio.Player().available is False
    finally:
        audio.winsound, audio.sd = real_ws, real_sd
    support.ok("availability checks devices; backend failures stay diagnostic")


def check_voice_cache() -> None:
    # Repeated identical requests return the *same* buffer object (the
    # cache hit), different parameters still generate distinct voices, and
    # the cache stays bounded instead of growing for the whole session.
    audio.clear_voice_cache()
    first = audio.pluck(440.0, 0.3)
    second = audio.pluck(440.0, 0.3)
    assert first is second, "an identical request must hit the cache"
    assert audio.pluck(441.0, 0.3) is not first
    assert len(audio._VOICE_CACHE) >= 2
    # Bounded: filling past the cap clears rather than growing without end.
    real_max = audio._VOICE_CACHE_MAX
    audio._VOICE_CACHE_MAX = 2
    audio.clear_voice_cache()
    for f in (220.0, 330.0, 440.0, 550.0):
        audio.pluck(f, 0.2)
    assert len(audio._VOICE_CACHE) <= 2, len(audio._VOICE_CACHE)
    audio._VOICE_CACHE_MAX = real_max
    # Bell voices cache the same way; clear_voice_cache empties everything.
    b1 = audio.bell(880.0, 0.4)
    assert b1 is audio.bell(880.0, 0.4)
    audio.clear_voice_cache()
    assert audio._VOICE_CACHE == {}
    support.ok("voice cache: identical requests reuse buffers, bounded size")


def check_playback_offsets() -> None:
    # The GUI's playback offsets mirror the model exactly: the pattern's
    # own offsets plus the closing octave repeat (12) when the row gets one.
    assert app._row_offsets(music.MODE_ROWS[0]) == \
        [0, 2, 4, 5, 7, 9, 11, 12]            # ionian + octave repeat
    assert app._row_offsets(music.CHORDS[0]) == [0, 4, 7]   # no repeat
    assert app._offset_at(music.MODE_ROWS[0], 7) == 12
    # The GUI's mix helpers delegate to the audio module unchanged (same
    # seed: the pluck's excitation noise is random).  Clear the voice cache
    # first so both calls genuinely generate, rather than one hitting a
    # buffer generated under a different seed.
    audio.clear_voice_cache()
    random.seed(3)
    via_gui = app._arp_buffer(None, [440.0], 0.2, 0.1)
    random.seed(3)
    via_module = audio.arp_buffer([440.0], 0.2, 0.1)
    assert via_gui == via_module
    for row in support.all_rows():
        offs = app._row_offsets(row)
        assert offs == list(row.pattern) + \
            ([12] if music.has_octave_repeat(row) else []), row.title
    support.ok(f"playback offsets agree with the model "
               f"for all {len(support.all_rows())} rows")


def main() -> None:
    support.reconfigure_streams()
    check_pluck()
    check_bell()
    check_bonk()
    check_mixing()
    check_player_lifecycle()
    check_rapid_playback_and_empty_inputs()
    check_availability_and_errors()
    check_playback_offsets()
    check_voice_cache()
    support.finish("AUDIO CHECKS")


if __name__ == "__main__":
    main()
