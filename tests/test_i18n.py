"""Internationalisation checks: every language table is complete and
placeholder-safe, locale tags resolve to the right table (with an English
fallback for unknown locales), and the language picker's helpers agree
with the tables.

Run directly::

    python tests/test_i18n.py
"""
from __future__ import annotations

import os
import tempfile

import support  # first: puts the repo root on sys.path
import i18n


# The app's formatted strings and the arguments they need at run time:
# strum speed (ms), score, streak/best, the correct-answer reveal and the
# not-quite reveal.  Every table must *execute* these formats, not merely
# carry the right placeholder count.
_FORMATTED = {
    "strum_speed": (60,),
    "score": (2, 5),
    "streak_best": (1, 3),
    "correct": ("Ionian",),
    "not_quite": ("Ionian",),
    "compare_common": ("C, D, E",),
    "compare_a_only": ("F#",),
    "compare_b_only": ("Gb",),
    "compare_semitone_diffs": ("+1 semitone",),
    "compare_spelling_diffs": ("F# vs Gb",),
    "stats_row": ("Ionian", 3, 5, 60),
    "midi_error": ("disk full",),
    "midi_all_saved": (9, "/tmp"),
}


def check_tables() -> None:
    # The detected language always resolves to a complete table, and every
    # table formats its placeholders correctly.
    assert i18n.LANGUAGE in i18n.LANGUAGES
    for code, table in i18n.LANGUAGES.items():
        assert set(table) == set(i18n.EN), f"{code} table is missing keys"
        assert set(table) - set(i18n.EN) == set(), \
            f"{code} table carries keys English does not"
        # No accidentally blank translations, and every string carries the
        # same number of placeholders as its English counterpart (a lost
        # or extra {} would only surface as a runtime format error).
        for key, value in table.items():
            assert value.strip(), f"{code}.{key} is empty"
            assert value.count("{}") == i18n.EN[key].count("{}"), \
                f"{code}.{key} placeholder count differs from English"
        # And each formatted string actually formats: a misplaced or
        # duplicated {} with the right count would still raise KeyError.
        for key, args in _FORMATTED.items():
            assert table[key].format(*args).strip(), \
                f"{code}.{key} formats to nothing"
    assert len(i18n.LANGUAGES) == 21, len(i18n.LANGUAGES)
    # Every language is offered by its own name in the picker.
    assert set(i18n.language_options()) == set(i18n.LANGUAGE_NAMES.values())
    assert set(i18n.LANGUAGE_NAMES) == set(i18n.LANGUAGES), \
        "picker names and tables must list the same languages"
    support.ok(f"{len(i18n.LANGUAGES)} language tables complete, "
               "placeholder-safe and offered by name")


def check_locale_resolution() -> None:
    assert i18n._pick("de-DE") == "de"
    assert i18n._pick("mi_NZ.UTF-8") == "mi"
    assert i18n._pick("es") == "es"
    # en-NZ has no table of its own, so it falls back to English (UK).
    assert i18n._pick("en-NZ") == "en-gb"
    assert i18n._pick("en-GB") == "en-gb"       # UK has its own table
    assert i18n._pick("en-US") == "en-us"       # US has its own table
    assert i18n._pick("en") == "en-gb"          # plain English -> UK
    assert i18n._pick("xx_YY") == "en-gb"       # unknown language
    assert i18n._pick("") == "en-gb"            # no locale at all
    # A full tag can carry its own table (regional variants).
    saved = dict(i18n.LANGUAGES)
    i18n.LANGUAGES["en-NZ"] = i18n.EN
    assert i18n._pick("en-NZ") == "en-NZ"
    i18n.LANGUAGES.clear()
    i18n.LANGUAGES.update(saved)
    support.ok("locale tags resolve to tables, English fallback intact")


def check_picker_helpers() -> None:
    assert i18n.code_for_name("Deutsch") == "de"
    assert i18n.code_for_name("\u4e2d\u6587") == "zh"
    assert i18n.code_for_name("not a language") == "en-gb"
    assert i18n.EN["score"].format(3, 5) == "Score  3 / 5"
    support.ok("picker helpers (code_for_name) + placeholder formatting")


def check_settings_persistence() -> None:
    # The settings file holds every persisted preference.  Saving one key
    # must never erase another (language + best streak share the file),
    # and a missing/corrupt file must degrade to defaults, not crash.
    real = i18n._config_path
    with tempfile.TemporaryDirectory() as tmp:
        i18n._config_path = lambda: os.path.join(tmp, "settings.json")
        try:
            assert i18n.load_best_streak() == 0      # no file yet
            assert i18n.load_saved_language() is None
            i18n.save_best_streak(7)
            assert i18n.load_best_streak() == 7
            i18n.save_language("de")
            assert i18n.load_saved_language() == "de"
            # Saving the language kept the best streak...
            assert i18n.load_best_streak() == 7
            # ...and saving a new best streak kept the language.
            i18n.save_best_streak(3)
            assert i18n.load_best_streak() == 3
            assert i18n.load_saved_language() == "de"
            # A corrupt file reads as defaults rather than raising.
            with open(i18n._config_path(), "w", encoding="utf-8") as fh:
                fh.write("{not json")
            assert i18n.load_best_streak() == 0
            assert i18n.load_saved_language() is None
            # A non-int best streak is rejected, not trusted.
            i18n._update_config(best_streak="twelve")
            assert i18n.load_best_streak() == 0
        finally:
            i18n._config_path = real
    support.ok("settings persistence (language + best streak, merge-safe)")


def main() -> None:
    support.reconfigure_streams()
    check_tables()
    check_locale_resolution()
    check_picker_helpers()
    check_settings_persistence()
    support.finish("I18N CHECKS")


if __name__ == "__main__":
    main()
