"""Shared helpers for the Music Slide Rule test modules.

Not itself a test file: pytest discovers ``tests/test_*.py``, and this
is ``support.py``.  Provides:

* repository-root ``sys.path`` setup, so ``import music`` / ``import i18n``
  work from any working directory;
* ``load_main`` imports ``main.pyw`` as a module (SourceFileLoader
  handles the ``.pyw`` extension);
* the ``ok`` / ``finish`` PASS-reporting convention every suite uses.
"""
from __future__ import annotations

import importlib.machinery
import importlib.util
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:          # so `import music` inside main.pyw works
    sys.path.insert(0, ROOT)

import music  # noqa: E402

PASS = 0


def reconfigure_streams() -> None:
    """UTF-8 on Windows consoles, where ♯/♭ glyphs would otherwise raise."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")


def ok(msg: str) -> None:
    global PASS
    PASS += 1
    print(f"PASS  {msg}")


def finish(label: str) -> None:
    print(f"\nALL {PASS} {label} PASSED")


def load_main():
    """Import main.pyw as a module (SourceFileLoader handles .pyw)."""
    loader = importlib.machinery.SourceFileLoader(
        "mainmod", os.path.join(ROOT, "main.pyw"))
    spec = importlib.util.spec_from_loader("mainmod", loader)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def all_rows() -> list[music.Row]:
    """Every Row the model defines, in one flat list."""
    rows: list[music.Row] = []
    for group in (music.MODE_ROWS, music.HARMONIC_ROWS, music.CHORDS):
        rows.extend(group)
    for name in dir(music):
        value = getattr(music, name)
        if isinstance(value, music.Row) and value not in rows:
            rows.append(value)
    for row, _root in music.frame_rows(music.KEYS[3]):
        if row not in rows:
            rows.append(row)
    return rows
