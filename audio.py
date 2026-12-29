"""Synthesised audio engine: voices, mixing and asynchronous playback.

Everything here is pure calculation or device plumbing, with no Tkinter
in sight, so the test suite can exercise the synthesis voices without a
display or a sound device, and the GUI module only has to ask for a
sound.

Three synthesised voices
------------------------
* :func:`pluck` is a Karplus-Strong plucked string: a softened-noise delay
  line seeded with a touch of the fundamental (an exact eigenmode of the
  recirculating average filter, so it sustains at full pitch while the
  noise supplies the pick transient), peak-normalised and de-clicked.
* :func:`bell` is a struck-chime timbre: fundamental plus inharmonic
  partials with an exponential ring-out.
* :func:`bonk` is a comic "wrong answer" glissando with an optional vibrato
  wobble tail.

Two mixing helpers
------------------
* :func:`arp_buffer` arpeggiates notes into one buffer, each plucking
  for *dur* with *gap* of silence between.
* :func:`strum_buffer` mixes notes into one buffer with each note starting
  a strum step after the previous (a strummed chord).

:class:`Player` owns output
---------------------------
``winsound`` on Windows (which can only play asynchronously from a file,
hence the rotating temp-file pool) and ``sounddevice``/PortAudio elsewhere
(plays straight from memory).  When neither backend nor device is
available (a headless server, say), playback degrades to silent instead of
raising, so the app never crashes over audio.
"""
from __future__ import annotations

import contextlib
import math
import os
import random
import struct
import tempfile
from array import array
from typing import Any

try:
    import winsound  # preferred playback backend on Windows
except ModuleNotFoundError:
    winsound = None          # type: ignore[assignment]

try:
    import sounddevice as sd  # macOS/Linux playback backend (PortAudio)
except Exception:             # no audio device or missing shared library
    sd = None                 # type: ignore[assignment]

SAMPLE_RATE = 44_100   # Hz for the synthesised playback buffer

#: Cache of generated voices, keyed by (kind, freq, dur, scale).  Playing
#: the same note twice in a session is constant (browsing rows, quiz
#: replays, plucking one chip repeatedly) and generation is pure maths,
#: so an identical request returns the cached buffer instead of recomputing
#: ~18,000 samples of Karplus-Strong.  Buffers are shared read-only: every
#: caller copies (``array("h", data)``) or reads (``extend``), never writes.
_VOICE_CACHE: dict[tuple[str, float, float, float], array] = {}
_VOICE_CACHE_MAX = 1024


def _cached_voice(kind: str, freq: float, dur: float, scale: float,
                  build) -> array:
    """Return the cached voice for these parameters, generating it once.

    The cache is bounded: once full it is cleared wholesale (voices are
    cheap to regenerate and a session rarely needs more than a few
    hundred distinct ones).  :func:`clear_voice_cache` empties it, for
    tests and for callers that must defeat sharing.
    """
    key = (kind, round(freq, 4), round(dur, 4), round(scale, 4))
    hit = _VOICE_CACHE.get(key)
    if hit is not None:
        return hit
    out = build()
    if len(_VOICE_CACHE) >= _VOICE_CACHE_MAX:
        _VOICE_CACHE.clear()
    _VOICE_CACHE[key] = out
    return out


def clear_voice_cache() -> None:
    """Empty the voice cache (tests; repeated-launch hygiene)."""
    _VOICE_CACHE.clear()


def _has_output_device() -> bool:
    """True when sounddevice can see at least one output device.

    An imported PortAudio library says nothing about hardware: a headless
    runner (or a machine with the sound card unplugged) imports
    ``sounddevice`` fine and then fails every ``sd.play`` call.  Checking
    the device list up front lets ``Player.available`` report the truth.
    """
    if sd is None:
        return False
    try:
        devices = sd.query_devices()
    except Exception:
        return False
    if isinstance(devices, dict):          # query_devices(default) form
        return int(devices.get("max_output_channels", 0)) > 0
    try:
        return any(int(d["max_output_channels"]) > 0 for d in devices)
    except Exception:
        return False


def pluck(freq: float, dur: float, scale: float = 1.0) -> array:
    """Cached wrapper around :func:`_pluck_build` (see ``_VOICE_CACHE``)."""
    return _cached_voice("pluck", freq, dur, scale,
                         lambda: _pluck_build(freq, dur, scale))


def _pluck_build(freq: float, dur: float, scale: float) -> array:
    """Karplus-Strong plucked string, voiced for a warm tone.

    The delay line starts with *softened* noise plus a touch of the
    fundamental sine.  The sine is an exact eigenmode of the
    recirculating average filter, so it sustains at full pitch while the
    noise supplies the pick transient: a clear, harp-like pluck instead of
    buzzy hiss.  The output is peak-normalised (every note rings at an
    even level) and gets a few milliseconds of fade-in/out to kill any
    click.  Returns 16-bit mono samples.
    """
    n = int(SAMPLE_RATE * dur)
    period = max(2, round(SAMPLE_RATE / freq))
    # Each delay-line entry is rewritten once per period samples, i.e.
    # about ``freq * dur`` times over the pluck.  Scale that decay so the
    # string falls to ~0.1% amplitude exactly by the end of *dur*.
    # A fixed factor would leave low notes still ringing when the buffer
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


def bell(freq: float, dur: float, scale: float = 1.0) -> array:
    """Cached wrapper around :func:`_bell_build` (see ``_VOICE_CACHE``)."""
    return _cached_voice("bell", freq, dur, scale,
                         lambda: _bell_build(freq, dur, scale))


def _bell_build(freq: float, dur: float, scale: float) -> array:
    """Bell/chime voice: a fundamental plus harmonic and slightly
    inharmonic partials (2×, 3.01×, 4.16×) with an exponential ring-out
    and a 4 ms attack, giving a struck-chime timbre instead of the plucked
    string of :func:`pluck`.  Peak-normalised like a pluck, so every
    chime note rings at an even level.  Returns 16-bit mono samples.
    """
    n = int(SAMPLE_RATE * dur)
    attack = max(1, int(SAMPLE_RATE * 0.004))
    out = array("h")
    for i in range(n):
        t = i / SAMPLE_RATE
        env = math.exp(-5.5 * t / dur)      # rings out by the buffer end
        if i < attack:
            env *= i / attack
        s = (math.sin(2 * math.pi * freq * t)
             + 0.40 * math.sin(2 * math.pi * 2.00 * freq * t)
             + 0.16 * math.sin(2 * math.pi * 3.01 * freq * t)
             + 0.07 * math.sin(2 * math.pi * 4.16 * freq * t))
        out.append(max(-32_768, min(32_767,
                     int(28_000 * scale * env * s / 1.63))))
    return out


def bonk(f0: float, f1: float, dur: float,
         wobble: float = 0.0) -> array:
    """Comic "wrong answer" voice: a sine glissando sliding from *f0*
    down to *f1* (exponential glide, the way ears hear pitch), with a
    soft octave-up harmonic for body and an optional 7 Hz vibrato
    *wobble* near the end for a comic, deflating "bonk" tail.
    Returns 16-bit mono samples.
    """
    n = int(SAMPLE_RATE * dur)
    attack = max(1, int(SAMPLE_RATE * 0.005))
    phase = 0.0
    out = array("h")
    for i in range(n):
        t = i / SAMPLE_RATE
        f = f0 * (f1 / f0) ** (t / dur)
        if wobble:
            f *= 1.0 + wobble * math.sin(2 * math.pi * 7.0 * t)
        phase += 2 * math.pi * f / SAMPLE_RATE
        env = math.exp(-4.0 * t / dur)
        if i < attack:
            env *= i / attack
        s = math.sin(phase) + 0.25 * math.sin(2 * phase)
        out.append(max(-32_768, min(32_767,
                     int(26_000 * env * s / 1.25))))
    return out


def arp_buffer(freqs: list[float], dur: float, gap: float) -> array:
    """Arpeggiate *freqs* into one buffer: each note plucks for *dur*
    seconds, notes separated by *gap* seconds of silence."""
    buf = array("h")
    for f in freqs:
        buf.extend(pluck(f, dur))
        buf.extend(array("h", bytes(2 * int(SAMPLE_RATE * gap))))
    return buf


def strum_buffer(freqs: list[float], dur: float, step_s: float) -> array:
    """Mix *freqs* into one buffer with each note starting ``step_s`` after
    the previous: a strummed chord.  Per-note gain is scaled down so the
    summed plucks stay inside int16 range.

    The buffer is sized from each note's actual placement: truncating the
    summed duration can leave the last pluck one sample short of room
    (``int(a)+int(b) > int(a+b)``), which used to raise IndexError and
    silence playback for dense chords like the 13th.
    """
    if not freqs:
        return array("h")          # empty mix: nothing to strum
    n = len(freqs)
    total = int((n - 1) * SAMPLE_RATE * step_s) + int(SAMPLE_RATE * dur)
    acc = [0.0] * total
    scale = min(1.0, 3.0 / n)
    for i, f in enumerate(freqs):
        p = pluck(f, dur, scale=scale)
        start = int(i * SAMPLE_RATE * step_s)
        for j, v in enumerate(p):
            acc[start + j] += v
    out = array("h")
    for v in acc:
        out.append(max(-32_768, min(32_767, int(v))))
    return out


class Player:
    """Asynchronous audio output with graceful degradation.

    One instance per app.  ``play`` never raises: a missing backend, a
    missing device or a failed write simply leaves the app silent (a
    headless server has no audio device by design).  ``stop`` cuts whatever is
    sounding; ``cleanup`` removes the temp files the Windows backend
    leaves behind so repeated launches do not fill the temp folder.
    """

    #: Pool size for the Windows file-based backend: enough rotating clips
    #: that rapid playback never overwrites a note still sounding.
    WAV_POOL_SIZE = 6

    def __init__(self) -> None:
        self._wav_pool: list[str] = []
        self._wav_i = 0
        #: Diagnostic from the most recent backend failure (``None`` while
        #: every call succeeded).  Kept for logging/diagnostics; playback
        #: degrades to silence rather than raising, so nothing else needs
        #: to act on it.
        self.last_error: str | None = None

    @property
    def available(self) -> bool:
        """True when some backend can actually produce sound.

        Not merely "an import succeeded": on Windows ``winsound`` is built
        in, while elsewhere ``sounddevice`` must additionally see an output
        device.  A runner with PortAudio installed but no sound card is
        silent, and saying otherwise would misreport availability.
        """
        if winsound is not None:
            return True
        return _has_output_device()

    @property
    def wav_pool(self) -> list[str]:
        """Temp files written so far (for cleanup)."""
        return list(self._wav_pool)

    # -- internals -------------------------------------------------------------

    def _write_wav(self, data: bytes) -> str:
        """Write samples into the next slot of the rotating temp-file pool.

        ``winsound`` cannot play *asynchronously* from memory, and reusing
        one file could overwrite audio that is still sounding, so each
        write goes to the next free slot in a round-robin pool.
        """
        if not self._wav_pool:
            for _ in range(self.WAV_POOL_SIZE):
                fd, path = tempfile.mkstemp(suffix=".wav",
                                            prefix="slide_rule_")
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

    # -- public API ------------------------------------------------------------

    def play(self, data: bytes) -> None:
        """Play 16-bit mono samples asynchronously on any platform.

        Windows uses ``winsound`` (which needs a file, hence the temp-file
        pool); macOS/Linux use ``sounddevice``, which plays straight from
        memory.  If neither backend is available (or no audio device
        exists), playback degrades to silent.
        """
        if winsound is not None:
            # typeshed gates winsound's stubs to Windows, so on Linux/macOS
            # mypy sees an attribute-less module; bind it as Any once here
            # instead of scattering type: ignore comments over the calls.
            ws: Any = winsound
            try:
                ws.PlaySound(self._write_wav(data),
                             ws.SND_FILENAME | ws.SND_ASYNC)
            except Exception as exc:        # e.g. no sound device at all
                self.last_error = f"winsound: {exc}"
        elif sd is not None:
            try:
                # sounddevice wants an array/numpy buffer, not raw bytes.
                sd.play(array("h", data), SAMPLE_RATE)  # from memory
            except Exception as exc:        # e.g. headless, device unplugged
                self.last_error = f"sounddevice: {exc}"

    def stop(self) -> None:
        """Cut off whatever is currently sounding (safe when nothing is)."""
        if winsound is not None:
            ws: Any = winsound              # see play() for why
            try:
                ws.PlaySound(None, ws.SND_PURGE)
            except Exception as exc:
                self.last_error = f"winsound: {exc}"
        elif sd is not None:
            # Safe even after the sound ended naturally.
            try:
                sd.stop()
            except Exception as exc:
                self.last_error = f"sounddevice: {exc}"

    def cleanup(self) -> None:
        """Remove the temp files from the wav pool (called on window close,
        so repeated launches do not leave clips in the system temp folder).
        """
        for path in self._wav_pool:
            with contextlib.suppress(OSError):
                os.remove(path)
        self._wav_pool.clear()
