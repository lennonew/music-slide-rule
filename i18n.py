"""User-interface language support.

The app starts in the language of the user's system locale.  English is
the fallback for every locale we do not have a table for; the other
tables are translations layered on top of it.  A language chosen in the
dropdown is saved to a settings file and restored on the next launch.

Locale detection:

* Windows: ``GetUserDefaultLocaleName`` (e.g. ``en-NZ``, ``de-DE``).
* macOS/Linux (including WSL): the first non-empty of ``LC_ALL``,
  ``LC_MESSAGES`` and ``LANG`` (e.g. ``mi_NZ.UTF-8``).

A full tag such as ``en-NZ`` is matched first, so a regional variant can
carry its own table; otherwise only the two-letter part is used.  A
locale with no table falls back to English.

To add a language, copy the ``EN`` table, translate every value (keep the
keys), and register it in ``LANGUAGES`` below.
"""

import json
import os
import re
import sys

EN: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "Quiz",
    "quiz_simple": "Simple",
    "quiz_advanced": "Advanced",
    "quiz_chords": "Chords",
    "quiz_key": "Key",
    "quiz_mode_hint": ("Simple: basic scales · Advanced: every scale · "
                       "Chords: strummed triads & sevenths · Key: name the "
                       "key · Intervals: name the distance · Notes: name the "
                       "note · Build: pick the note set · Adaptive: grows "
                       "with your streak."),
    "which_chord": "Which chord is this?",
    "which_key": "Which key is this?",
    "strum_speed": "Strum speed: {} ms",
    "search": "Search scales & chords…",
    "sidebar_hint": ("↑ ↓  browse   ·   ← →  key\n"
                     "space  play/pause   ·   1–0  play notes"),
    "no_matches": "No matches. Try another word.",
    "key_signature": "Key signature: ",
    "sig_none": "none",
    "octave": "Octave",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "Major diatonic modes",
    "sec_harmonic": "Harmonic minor modes",
    "sec_melodic": "Melodic minor & jazz",
    "sec_other": "Other scales",
    "sec_world": "World & exotic",
    "sec_cultural": "Cultural scales",
    "sec_messiaen": "Messiaen's modes",
    "sec_chords": "Chords & arpeggios",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("click a square (or press 1–0) to play its note · "
                  "space plays the whole row"),
    "circle_fifths": "Circle of 5ths",
    "circle_fourths": "Circle of 4ths",
    "circle_minors": "Circle of minors",
    "circle_fifths_hint": "click a key to retune the rule to it · clockwise by fifths, C at twelve o'clock",
    "circle_fourths_hint": "click a key to retune the rule to it · clockwise by fourths, F at twelve o'clock",
    "circle_minors_hint": "click a key to retune the rule to it · each node is a key's relative minor",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "Which scale is this?",
    "play": "▶  Listen",
    "listen_hint": "   listen, then choose below  (or press 1–4)",
    "feedback_default": "Listen, then pick the name below.",
    "next_question": "Next question  →",
    "exit_quiz": "Exit quiz",
    "score": "Score  {} / {}",
    "streak_best": "Streak {}  ·  Best {}",
    "correct": "Correct.  That was {}.",
    "not_quite": "Not quite.  It was {}.  On to the next one.",
    # -- new quiz modes ----------------------------------------------------------
    "quiz_intervals": "Intervals",
    "quiz_notes": "Notes",
    "quiz_build": "Build",
    "quiz_adaptive": "Adaptive",
    "which_interval": "Which interval is this?",
    "which_note": "Which note is this?",
    "which_note_set": "Which set of notes builds this?",
    # -- comparison panel ---------------------------------------------------------
    "compare_title": "Compare two structures",
    "compare_hint": ("pick two structures: shared notes glow in the accent "
                     "colour; each structure's own notes carry its colour"),
    "compare_common": "Shared: {}",
    "compare_a_only": "Only in A: {}",
    "compare_b_only": "Only in B: {}",
    "compare_semitone_diffs": "Semitone differences: {}",
    "compare_spelling_diffs": "Spelling differences: {}",
    # -- learning statistics -------------------------------------------------------
    "stats_title": "Learning statistics",
    "stats_reset": "Reset statistics",
    "stats_empty": "No questions answered yet \u2014 try a quiz!",
    "stats_row": "{}   {} / {}   {}%",
    # -- MIDI ------------------------------------------------------------------------
    "export_midi": "Export MIDI",
    "midi_error": "Could not save MIDI: {}",
    "choose_language": "Choose your language",
    "use_language": "Use this language",
    "export_all_midi": "Export all",
    "midi_all_saved": "{} MIDI files saved to {}",
}

# American English: the same strings with US spelling.  Derived from the
# home table so the two can never drift apart on wording, and only the
# spelling differences are written out again.
EN_US: dict[str, str] = {
    **EN,
    "compare_hint": EN["compare_hint"].replace("colour", "color"),
}

# British English: every current string already uses British/NZ spelling,
# so this table is the home table verbatim.  Kept separate so a future
# UK-only wording can diverge without touching the home table.
EN_GB: dict[str, str] = dict(EN)

MI: dict[str, str] = {
    # te reo Māori (best effort; corrections welcome)
    "quiz": "Pātai",
    "quiz_simple": "Māmā",
    "quiz_advanced": "Hōhonu",
    "quiz_chords": "Akona",
    "quiz_key": "Pūnaha",
    "quiz_mode_hint": ("Māmā: ngā wae oro māmā · Hōhonu: ngā wae oro katoa · "
                       "Akona: ngā akona māmā e toro ana · Pūnaha: ingoa te "
                       "pūnaha · Āwehe: ingoa te tawhiti · Note: ingoa te "
                       "note · Hanga: kōwhiria te huinga note · Urutau: ka "
                       "tupu i tō whakautu."),
    "which_chord": "Ko tēhea akona tēnei?",
    "which_key": "Ko tēhea pūnaha tēnei?",
    "strum_speed": "Tere toro: {} ms",
    "search": "Kimi wae oro & akona…",
    "sidebar_hint": ("↑ ↓  tirotiro   ·   ← →  matū\n"
                     "mokowā  tākaro/tāima   ·   1–0  tākaro oro"),
    "no_matches": "Kāore he ōrite. Tētari atu tētahi kupu.",
    "key_signature": "Tohu matū: ",
    "sig_none": "kāore",
    "octave": "Orowa",
    "sec_major": "Ngā aratohu matū-nui",
    "sec_harmonic": "Ngā aratohu matū-itioaite",
    "sec_melodic": "Matū-itioaite irarere & haza",
    "sec_other": "Ētahi wae oro",
    "sec_world": "Ao & whakamīharo",
    "sec_cultural": "Ngā wae oro ahurei",
    "sec_messiaen": "Ngā aratohu a Messiaen",
    "sec_chords": "Akona & riporipo",
    "main_hint": ("pāwhiri i tētahi tapawhā (pēhēia 1–0) hei tākaro i tōna oro · "
                  "mokowā hei tākaro i te rārangi katoa"),
    "circle_fifths": "Porowhaka rima",
    "circle_fourths": "Porowhaka whā",
    "circle_minors": "Porowhaka iti",
    "circle_fifths_hint": "pāwhiri i tētahi matū hei whakatika i te ture ki a ia · ai tika ana i ngā rima, a C i te tihi",
    "circle_fourths_hint": "pāwhiri i tētahi matū hei whakatika i te ture ki a ia · ai tika ana i ngā whā, a F i te tihi",
    "circle_minors_hint": "pāwhiri i tētahi matū hei whakatika i te ture ki a ia · ia pona he matū-itioaite",
    "which_scale": "Ko tēhea wae oro tēnei?",
    "play": "▶  Whakarongo",
    "listen_hint": "   whakarongo, ka mutu, kōwhiri i raro  (pēhēia 1–4)",
    "feedback_default": "Whakarongo, ka mutu, kōwhiria te ingoa i raro.",
    "next_question": "Pātai e whai ake  →",
    "exit_quiz": "Mutu te pātai",
    "score": "Piro  {} / {}",
    "streak_best": "Whai {}  ·  Toitoi {}",
    "correct": "Tika!  Ko {} tērā.",
    "not_quite": "Kāo tonu.  Ko {} tērā.  Ki te pātai e whai ake.",
    "quiz_intervals": "Ngā āwehe",
    "quiz_notes": "Ngā note",
    "quiz_build": "Hanga",
    "quiz_adaptive": "Urutau",
    "which_interval": "Ko tēhea āwehe tēnei?",
    "which_note": "Ko tēhea note tēnei?",
    "which_note_set": "Ko tēhea huinga note hei hanga i tēnei?",
    "compare_title": "Whakataurite i ngā hanga e rua",
    "compare_hint": ("kōwhiria e rua ngā hanga: ka whiti ngā oro ōrite ki te "
                     "tae whakamīharo; ka mau ngā oro o ia hanga i tōna tae "
                     "ake"),
    "compare_common": "Ōrite: {}",
    "compare_a_only": "Mā A anake: {}",
    "compare_b_only": "Mā B anake: {}",
    "compare_semitone_diffs": "Rerekētanga bemi: {}",
    "compare_spelling_diffs": "Rerekētanga tuhi: {}",
    "stats_title": "Tatauranga ako",
    "stats_reset": "Tautuhi anō ngā tatauranga",
    "stats_empty": "Kāore anō he pātai i whakautua \u2014 whakamātau pātai!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "Tukuna ki MIDI",
    "midi_error": "Kāore i taea te tiaki MIDI: {}",
    "choose_language": "Kōwhiria tō reo",
    "use_language": "Whakamahia tēnei reo",
    "export_all_midi": "Tukuna katoa",
    "midi_all_saved": "{} ngā MIDI kua tiakina ki {}",
}

DE: dict[str, str] = {
    "quiz": "Quiz",
    "quiz_simple": "Einfach",
    "quiz_advanced": "Fortgeschritten",
    "quiz_chords": "Akkorde",
    "quiz_key": "Tonart",
    "quiz_mode_hint": ("Einfach: Grundtonleitern · Fortgeschritten: jede "
                       "Tonleiter · Akkorde: gegriffene Dreiklänge & "
                       "Septimen · Tonart: nenne die Tonart · Intervalle: "
                       "nenne die Tonhöhe · Noten: nenne die Note · Bauen: "
                       "wähle den Notensatz · Adaptiv: wächst mit deiner "
                       "Serie."),
    "which_chord": "Welcher Akkord ist das?",
    "which_key": "Welche Tonart ist das?",
    "strum_speed": "Grifftempo: {} ms",
    "search": "Tonleitern & Akkorde durchsuchen…",
    "sidebar_hint": ("↑ ↓  blättern   ·   ← →  Tonart\n"
                     "Leertaste  abspielen/pause   ·   1–0  Töne abspielen"),
    "no_matches": "Keine Treffer. Versuche ein anderes Wort.",
    "key_signature": "Vorzeichen: ",
    "sig_none": "keine",
    "octave": "Oktave",
    "sec_major": "Modi der großen Tonleiter",
    "sec_harmonic": "Modi der harmonischen Moll",
    "sec_melodic": "Melodische Moll & Jazz",
    "sec_other": "Andere Tonleitern",
    "sec_world": "Welt & exotisch",
    "sec_cultural": "Kulturelle Tonleitern",
    "sec_messiaen": "Messiaens Modi",
    "sec_chords": "Akkorde & Arpeggien",
    "main_hint": ("auf ein Feld klicken (oder 1–0 drücken), um den Ton "
                  "abzuspielen · Leertaste spielt die ganze Reihe"),
    "circle_fifths": "Quintenzirkel",
    "circle_fourths": "Quartenzirkel",
    "circle_minors": "Mollzirkel",
    "circle_fifths_hint": "auf eine Tonart klicken, um das Regel darauf zu stimmen · im Uhrzeigersinn nach Quinten, C oben",
    "circle_fourths_hint": "auf eine Tonart klicken, um das Regel darauf zu stimmen · im Uhrzeigersinn nach Quartsen, F oben",
    "circle_minors_hint": "auf eine Tonart klicken, um das Regel darauf zu stimmen · jeder Knoten ist die relative Moll",
    "which_scale": "Welche Tonleiter ist das?",
    "play": "▶  Abspielen",
    "listen_hint": "   zuhören, dann unten wählen  (oder 1–4 drücken)",
    "feedback_default": "Zuhören, dann unten den Namen wählen.",
    "next_question": "Nächste Frage  →",
    "exit_quiz": "Quiz beenden",
    "score": "Punkte  {} / {}",
    "streak_best": "Serie {}  ·  Rekord {}",
    "correct": "Richtig.  Das war {}.",
    "not_quite": "Leider nein.  Es war {}.  Weiter zur nächsten.",
    "quiz_intervals": "Intervalle",
    "quiz_notes": "Noten",
    "quiz_build": "Bauen",
    "quiz_adaptive": "Adaptiv",
    "which_interval": "Welches Intervall ist das?",
    "which_note": "Welche Note ist das?",
    "which_note_set": "Welcher Notensatz baut das?",
    "compare_title": "Zwei Strukturen vergleichen",
    "compare_hint": ("wähle zwei Strukturen: gemeinsame Töne leuchten in der "
                     "Akzentfarbe; eigene Töne tragen die Farbe der Struktur"),
    "compare_common": "Gemeinsam: {}",
    "compare_a_only": "Nur in A: {}",
    "compare_b_only": "Nur in B: {}",
    "compare_semitone_diffs": "Halbtonunterschiede: {}",
    "compare_spelling_diffs": "Schreibweise-Unterschiede: {}",
    "stats_title": "Lernstatistik",
    "stats_reset": "Statistik zurücksetzen",
    "stats_empty": "Noch keine Fragen beantwortet \u2014 mach ein Quiz!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "MIDI exportieren",
    "midi_error": "MIDI konnte nicht gespeichert werden: {}",
    "choose_language": "Sprache wählen",
    "use_language": "Diese Sprache verwenden",
    "export_all_midi": "Alle exportieren",
    "midi_all_saved": "{} MIDI-Dateien gespeichert unter {}",
}

FR: dict[str, str] = {
    "quiz": "Quiz",
    "quiz_simple": "Simple",
    "quiz_advanced": "Avancé",
    "quiz_chords": "Accords",
    "quiz_key": "Tonalité",
    "quiz_mode_hint": ("Simple : gammes de base · Avancé : toutes les "
                       "gammes · Accords : triades et septièmes · Tonalité : "
                       "nommez la tonalité · Intervalles : nommez la distance "
                       "· Notes : nommez la note · Construire : choisissez le "
                       "jeu de notes · Adaptatif : grandit avec votre série."),
    "which_chord": "Quel accord est-ce ?",
    "which_key": "Quelle tonalité est-ce ?",
    "strum_speed": "Vitesse de strum : {} ms",
    "search": "Rechercher gammes & accords…",
    "sidebar_hint": ("↑ ↓  naviguer   ·   ← →  tonalité\n"
                     "espace  lire/pause   ·   1–0  jouer les notes"),
    "no_matches": "Aucun résultat. Essayez un autre mot.",
    "key_signature": "Armure : ",
    "sig_none": "aucune",
    "octave": "Octave",
    "sec_major": "Modes de la gamme majeure",
    "sec_harmonic": "Modes de la mineure harmonique",
    "sec_melodic": "Mineure mélodique & jazz",
    "sec_other": "Autres gammes",
    "sec_world": "Monde & exotique",
    "sec_cultural": "Gammes culturelles",
    "sec_messiaen": "Modes de Messiaen",
    "sec_chords": "Accords & arpèges",
    "main_hint": ("cliquez sur une case (ou appuyez sur 1–0) pour jouer sa "
                  "note · espace joue toute la gamme"),
    "circle_fifths": "Cercle des quintes",
    "circle_fourths": "Cercle des quartes",
    "circle_minors": "Cercle des mineures",
    "circle_fifths_hint": "cliquez sur une tonalité pour accorder la règle · sens horaire par quintes, ut à midi",
    "circle_fourths_hint": "cliquez sur une tonalité pour accorder la règle · sens horaire par quartes, fa à midi",
    "circle_minors_hint": "cliquez sur une tonalité pour accorder la règle · chaque nœud est sa relative mineure",
    "which_scale": "Quelle gamme est-ce ?",
    "play": "▶  Écouter",
    "listen_hint": "   écoutez, puis choisissez ci-dessous  (ou 1–4)",
    "feedback_default": "Écoutez, puis choisissez le nom ci-dessous.",
    "next_question": "Question suivante  →",
    "exit_quiz": "Quitter le quiz",
    "score": "Score  {} / {}",
    "streak_best": "Série {}  ·  Record {}",
    "correct": "Correct.  C'était {}.",
    "not_quite": "Presque.  C'était {}.  À la suivante.",
    "quiz_intervals": "Intervalles",
    "quiz_notes": "Notes",
    "quiz_build": "Construire",
    "quiz_adaptive": "Adaptatif",
    "which_interval": "Quel intervalle est-ce ?",
    "which_note": "Quelle note est-ce ?",
    "which_note_set": "Quel jeu de notes le construit ?",
    "compare_title": "Comparer deux structures",
    "compare_hint": ("choisissez deux structures : les notes communes "
                     "brillent en couleur d'accent ; les notes propres "
                     "portent sa couleur"),
    "compare_common": "Communes : {}",
    "compare_a_only": "Seulement en A : {}",
    "compare_b_only": "Seulement en B : {}",
    "compare_semitone_diffs": "Différences de demi-tons : {}",
    "compare_spelling_diffs": "Différences d'orthographe : {}",
    "stats_title": "Statistiques d'apprentissage",
    "stats_reset": "Réinitialiser les statistiques",
    "stats_empty": "Aucune question pour l'instant \u2014 lancez un quiz !",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "Exporter en MIDI",
    "midi_error": "Export MIDI impossible : {}",
    "choose_language": "Choisissez votre langue",
    "use_language": "Utiliser cette langue",
    "export_all_midi": "Tout exporter",
    "midi_all_saved": "{} fichiers MIDI exportés vers {}",
}

ES: dict[str, str] = {
    "quiz": "Test",
    "quiz_simple": "Fácil",
    "quiz_advanced": "Avanzado",
    "quiz_chords": "Acordes",
    "quiz_key": "Tonalidad",
    "quiz_mode_hint": ("Fácil: escalas básicas · Avanzado: todas las "
                       "escalas · Acordes: tríadas y séptimos · Tonalidad: di "
                       "la tonalidad · Intervalos: di la distancia · Notas: "
                       "di la nota · Componer: elige el conjunto de notas · "
                       "Adaptativo: crece con tu racha."),
    "which_chord": "¿Qué acorde es este?",
    "which_key": "¿Qué tonalidad es esta?",
    "strum_speed": "Velocidad del rasgueo: {} ms",
    "search": "Buscar escalas y acordes…",
    "sidebar_hint": ("↑ ↓  navegar   ·   ← →  tono\n"
                     "espacio  reproducir/pausa   ·   1–0  tocar notas"),
    "no_matches": "Sin resultados. Prueba otra palabra.",
    "key_signature": "Armadura: ",
    "sig_none": "ninguna",
    "octave": "Octava",
    "sec_major": "Modos diatónicos mayores",
    "sec_harmonic": "Modos de la menor armónica",
    "sec_melodic": "Menor melódica y jazz",
    "sec_other": "Otras escalas",
    "sec_world": "Mundo y exóticas",
    "sec_cultural": "Escalas culturales",
    "sec_messiaen": "Modos de Messiaen",
    "sec_chords": "Acordes y arpegios",
    "main_hint": ("haz clic en un cuadro (o pulsa 1–0) para tocar su nota · "
                  "espacio toca toda la fila"),
    "circle_fifths": "Ciclo de quintas",
    "circle_fourths": "Ciclo de quartas",
    "circle_minors": "Ciclo de menores",
    "circle_fifths_hint": "haz clic en una tonalidad para afinar la regla · en el sentido de las quintas, ut a las doce",
    "circle_fourths_hint": "haz clic en una tonalidad para afinar la regla · en el sentido de las quartas, fa a las doce",
    "circle_minors_hint": "haz clic en una tonalidad para afinar la regla · cada nodo es su relativa menor",
    "which_scale": "¿Qué escala es esta?",
    "play": "▶  Escuchar",
    "listen_hint": "   escucha y luego elige abajo  (o pulsa 1–4)",
    "feedback_default": "Escucha y luego elige el nombre abajo.",
    "next_question": "Siguiente pregunta  →",
    "exit_quiz": "Salir del test",
    "score": "Puntos  {} / {}",
    "streak_best": "Racha {}  ·  Récord {}",
    "correct": "Correcto.  Era {}.",
    "not_quite": "Casi.  Era {}.  A la siguiente.",
    "quiz_intervals": "Intervalos",
    "quiz_notes": "Notas",
    "quiz_build": "Componer",
    "quiz_adaptive": "Adaptativo",
    "which_interval": "¿Qué intervalo es este?",
    "which_note": "¿Qué nota es esta?",
    "which_note_set": "¿Qué conjunto de notas lo construye?",
    "compare_title": "Comparar dos estructuras",
    "compare_hint": ("elige dos estructuras: las notas compartidas brillan "
                     "con el color de acento; las notas propias llevan el "
                     "color de su estructura"),
    "compare_common": "Compartidas: {}",
    "compare_a_only": "Solo en A: {}",
    "compare_b_only": "Solo en B: {}",
    "compare_semitone_diffs": "Diferencias de semitonos: {}",
    "compare_spelling_diffs": "Diferencias de escritura: {}",
    "stats_title": "Estadísticas de aprendizaje",
    "stats_reset": "Restablecer estadísticas",
    "stats_empty": "Aún no hay preguntas respondidas \u2014 ¡prueba un quiz!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "Exportar a MIDI",
    "midi_error": "No se pudo guardar el MIDI: {}",
    "choose_language": "Elige tu idioma",
    "use_language": "Usar este idioma",
    "export_all_midi": "Exportar todo",
    "midi_all_saved": "{} archivos MIDI guardados en {}",
}

IT: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "Quiz",
    "quiz_simple": "Semplice",
    "quiz_advanced": "Avanzato",
    "quiz_chords": "Accordi",
    "quiz_key": "Tonalità",
    "quiz_mode_hint": ("Semplice: scale di base · Avanzato: tutte le scale · "
                       "Accordi: triadi e accordi di settima rasgueati · "
                       "Tonalità: nomina la tonalità · Intervalli: nomina la "
                       "distanza · Note: nomina la nota · Costruisci: scegli "
                       "l'insieme di note · Adattivo: cresce con la tua "
                       "serie."),
    "which_chord": "Quale accordo è questo?",
    "which_key": "Quale tonalità è questa?",
    "strum_speed": "Velocità del rasgueo: {} ms",
    "search": "Cerca scale e accordi…",
    "sidebar_hint": ("↑ ↓  sfoglia   ·   ← →  tonalità\n"
                     "spazio  suona/pausa   ·   1–0  suona note"),
    "no_matches": "Nessun risultato. Prova un'altra parola.",
    "key_signature": "Armatura: ",
    "sig_none": "nessuna",
    "octave": "Ottava",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "Modalità maggiori diatoniche",
    "sec_harmonic": "Modalità minore armonica",
    "sec_melodic": "Minore melodica & jazz",
    "sec_other": "Altre scale",
    "sec_world": "Mondiali & esotiche",
    "sec_cultural": "Scale culturali",
    "sec_messiaen": "Modalità di Messiaen",
    "sec_chords": "Accordi & arpeggi",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("clicca un quadrato (o premi 1–0) per suonarne la nota · "
                  "spazio suona tutta la riga"),
    "circle_fifths": "Circolo delle quinte",
    "circle_fourths": "Circolo delle quarte",
    "circle_minors": "Circolo delle minori",
    "circle_fifths_hint": "clicca una tonalità per accordare la regola · in senso orario per quinte, do alle dodici",
    "circle_fourths_hint": "clicca una tonalità per accordare la regola · in senso orario per quarte, fa alle dodici",
    "circle_minors_hint": "clicca una tonalità per accordare la regola · ogni nodo è la sua relativa minore",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "Quale scala è questa?",
    "play": "▶  Ascolta",
    "listen_hint": "   ascolta, poi scegli qui sotto  (o premi 1–4)",
    "feedback_default": "Ascolta, poi scegli il nome qui sotto.",
    "next_question": "Domanda successiva  →",
    "exit_quiz": "Esci dal quiz",
    "score": "Punteggio  {} / {}",
    "streak_best": "Serie {}  ·  Record {}",
    "correct": "Corretto.  Era {}.",
    "not_quite": "Non proprio.  Era {}.  Alla prossima.",
    "quiz_intervals": "Intervalli",
    "quiz_notes": "Note",
    "quiz_build": "Costruisci",
    "quiz_adaptive": "Adattivo",
    "which_interval": "Quale intervallo è questo?",
    "which_note": "Quale nota è questa?",
    "which_note_set": "Quale insieme di note lo costruisce?",
    "compare_title": "Confronta due strutture",
    "compare_hint": ("scegli due strutture: le note condivise brillano nel "
                     "colore d'accento; le note proprie portano il colore "
                     "della struttura"),
    "compare_common": "Condivise: {}",
    "compare_a_only": "Solo in A: {}",
    "compare_b_only": "Solo in B: {}",
    "compare_semitone_diffs": "Differenze di semitoni: {}",
    "compare_spelling_diffs": "Differenze di grafia: {}",
    "stats_title": "Statistiche di apprendimento",
    "stats_reset": "Azzera le statistiche",
    "stats_empty": "Nessuna domanda ancora \u2014 prova un quiz!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "Esporta in MIDI",
    "midi_error": "Impossibile salvare il MIDI: {}",
    "choose_language": "Scegli la tua lingua",
    "use_language": "Usa questa lingua",
    "export_all_midi": "Esporta tutto",
    "midi_all_saved": "{} file MIDI salvati in {}",
}

PT: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "Quiz",
    "quiz_simple": "Fácil",
    "quiz_advanced": "Avançado",
    "quiz_chords": "Acordes",
    "quiz_key": "Tonalidade",
    "quiz_mode_hint": ("Fácil: escalas básicas · Avançado: todas as "
                       "escalas · Acordes: tríades e acordes de sétima "
                       "rasgueados · Tonalidade: diga a tonalidade · "
                       "Intervalos: diga a distância · Notas: diga a nota · "
                       "Construir: escolha o conjunto de notas · Adaptativo: "
                       "cresce com a sua sequência."),
    "which_chord": "Qual acorde é este?",
    "which_key": "Qual tonalidade é esta?",
    "strum_speed": "Velocidade do rasgueo: {} ms",
    "search": "Pesquisar escalas e acordes…",
    "sidebar_hint": ("↑ ↓  navegar   ·   ← →  tonalidade\n"
                     "espaço  tocar/pausar   ·   1–0  tocar notas"),
    "no_matches": "Nenhum resultado. Tente outra palavra.",
    "key_signature": "Armatura: ",
    "sig_none": "nenhuma",
    "octave": "Oitava",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "Modos maiores diatônicos",
    "sec_harmonic": "Modos menores harmônicos",
    "sec_melodic": "Menor melódica & jazz",
    "sec_other": "Outras escalas",
    "sec_world": "Mundiais & exóticas",
    "sec_cultural": "Escalas culturais",
    "sec_messiaen": "Modos de Messiaen",
    "sec_chords": "Acordes & arpejos",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("clique num quadrado (ou pressione 1–0) para tocar sua nota · "
                  "espaço toca a linha inteira"),
    "circle_fifths": "Ciclo das quintas",
    "circle_fourths": "Ciclo das quartas",
    "circle_minors": "Ciclo das menores",
    "circle_fifths_hint": "clique numa tonalidade para afinar a régua · no sentido horário em quintas, dó ao meio-dia",
    "circle_fourths_hint": "clique numa tonalidade para afinar a régua · no sentido horário em quartas, fá ao meio-dia",
    "circle_minors_hint": "clique numa tonalidade para afinar a régua · cada nó é sua relativa menor",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "Qual escala é esta?",
    "play": "▶  Ouvir",
    "listen_hint": "   escute, depois escolha abaixo  (ou pressione 1–4)",
    "feedback_default": "Escute, depois escolha o nome abaixo.",
    "next_question": "Próxima pergunta  →",
    "exit_quiz": "Sair do quiz",
    "score": "Pontuação  {} / {}",
    "streak_best": "Sequência {}  ·  Recorde {}",
    "correct": "Correto.  Era {}.",
    "not_quite": "Não é isso.  Era {}.  Próxima.",
    "quiz_intervals": "Intervalos",
    "quiz_notes": "Notas",
    "quiz_build": "Construir",
    "quiz_adaptive": "Adaptativo",
    "which_interval": "Qual intervalo é este?",
    "which_note": "Qual nota é esta?",
    "which_note_set": "Qual conjunto de notas o constrói?",
    "compare_title": "Comparar duas estruturas",
    "compare_hint": ("escolha duas estruturas: as notas comuns brilham na "
                     "cor de acento; as notas próprias levam a cor da "
                     "estrutura"),
    "compare_common": "Comuns: {}",
    "compare_a_only": "Só em A: {}",
    "compare_b_only": "Só em B: {}",
    "compare_semitone_diffs": "Diferenças de semitons: {}",
    "compare_spelling_diffs": "Diferenças de grafia: {}",
    "stats_title": "Estatísticas de aprendizagem",
    "stats_reset": "Repor estatísticas",
    "stats_empty": "Ainda sem perguntas respondidas \u2014 tenta um quiz!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "Exportar MIDI",
    "midi_error": "Não foi possível guardar o MIDI: {}",
    "choose_language": "Escolha o seu idioma",
    "use_language": "Usar este idioma",
    "export_all_midi": "Exportar tudo",
    "midi_all_saved": "{} arquivos MIDI salvos em {}",
}

NL: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "Quiz",
    "quiz_simple": "Makkelijk",
    "quiz_advanced": "Gevorderd",
    "quiz_chords": "Akkorden",
    "quiz_key": "Toonsoort",
    "quiz_mode_hint": ("Makkelijk: basisgammen · Gevorderd: elke gamme · "
                       "Akkorden: geslagen driaklanken & septimen · "
                       "Toonsoort: noem de toonsoort · Intervalen: noem de "
                       "afstand · Noten: noem de noot · Bouwen: kies de "
                       "nootverzameling · Adaptief: groeit met je reeks."),
    "which_chord": "Welk akkoord is dit?",
    "which_key": "Welke toonsoort is dit?",
    "strum_speed": "Rasgueosnelheid: {} ms",
    "search": "Zoek gammen & akkoorden…",
    "sidebar_hint": ("↑ ↓  bladeren   ·   ← →  toonsoort\n"
                     "spatie  afspelen/pauze   ·   1–0  speel noten"),
    "no_matches": "Geen resultaten. Probeer een ander woord.",
    "key_signature": "Toonsoorttekening: ",
    "sig_none": "geen",
    "octave": "Octaaf",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "Grote diatonische modi",
    "sec_harmonic": "Kleine harmonische modi",
    "sec_melodic": "Melodische klein & jazz",
    "sec_other": "Overige gammen",
    "sec_world": "Wereld- & exotische gammen",
    "sec_cultural": "Culturele gammen",
    "sec_messiaen": "Messiaen's modi",
    "sec_chords": "Akkorden & arpeggio's",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("klik op een vakje (of druk op 1–0) om de noot te spelen · "
                  "spatie speelt de hele rij"),
    "circle_fifths": "Cirkel van kwinten",
    "circle_fourths": "Cirkel van kwarten",
    "circle_minors": "Cirkel van mineuren",
    "circle_fifths_hint": "klik op een toonsoort om de lijn erop te stemmen · met de klok mee per kwinten, C bovenaan",
    "circle_fourths_hint": "klik op een toonsoort om de lijn erop te stemmen · met de klok mee per kwarten, F bovenaan",
    "circle_minors_hint": "klik op een toonsoort om de lijn erop te stemmen · elke knoop is de relatieve mineur",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "Welke gamme is dit?",
    "play": "▶  Luister",
    "listen_hint": "   luister, kies dan hieronder  (of druk op 1–4)",
    "feedback_default": "Luister, kies dan hieronder de naam.",
    "next_question": "Volgende vraag  →",
    "exit_quiz": "Quiz afsluiten",
    "score": "Score  {} / {}",
    "streak_best": "Reeks {}  ·  Record {}",
    "correct": "Goed.  Dat was {}.",
    "not_quite": "Niet helemaal.  Het was {}.  De volgende.",
    "quiz_intervals": "Intervalen",
    "quiz_notes": "Noten",
    "quiz_build": "Bouwen",
    "quiz_adaptive": "Adaptief",
    "which_interval": "Welk interval is dit?",
    "which_note": "Welke noot is dit?",
    "which_note_set": "Welke nootverzameling bouwt dit?",
    "compare_title": "Vergelijk twee structuren",
    "compare_hint": ("kies twee structuren: gedeelde noten gloeien in de "
                     "accentkleur; eigen noten dragen de kleur van de "
                     "structuur"),
    "compare_common": "Gedeeld: {}",
    "compare_a_only": "Alleen in A: {}",
    "compare_b_only": "Alleen in B: {}",
    "compare_semitone_diffs": "Haltoonverschillen: {}",
    "compare_spelling_diffs": "Schrijfwijzeverschillen: {}",
    "stats_title": "Leerstatistieken",
    "stats_reset": "Statistieken resetten",
    "stats_empty": "Nog geen vragen beantwoord \u2014 doe een quiz!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "MIDI exporteren",
    "midi_error": "MIDI opslaan mislukt: {}",
    "choose_language": "Kies je taal",
    "use_language": "Deze taal gebruiken",
    "export_all_midi": "Alles exporteren",
    "midi_all_saved": "{} MIDI-bestanden opgeslagen als {}",
}

RU: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "Викторина",
    "quiz_simple": "Простой",
    "quiz_advanced": "Сложный",
    "quiz_chords": "Аккорды",
    "quiz_key": "Тональность",
    "quiz_mode_hint": ("Простой: основные гаммы · Сложный: все гаммы · "
                       "Аккорды: триаккорды и септаккорды перебором · "
                       "Тональность: назови тональность · Интервалы: назови "
                       "расстояние · Ноты: назови ноту · Построй: выбери "
                       "набор нот · Адаптивный: растёт вместе с серией."),
    "which_chord": "Какой это аккорд?",
    "which_key": "Какая это тональность?",
    "strum_speed": "Скорость боя: {} мс",
    "search": "Поиск гамм и аккордов…",
    "sidebar_hint": ("↑ ↓  прокрутка   ·   ← →  тональность\n"
                     "пробел  играть/пауза   ·   1–0  играть ноты"),
    "no_matches": "Ничего не найдено. Попробуйте другое слово.",
    "key_signature": "Знаки альтерации: ",
    "sig_none": "нет",
    "octave": "Октава",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "Мажорные диатонические лады",
    "sec_harmonic": "Гармонические минорные лады",
    "sec_melodic": "Мелодический минор и джаз",
    "sec_other": "Другие гаммы",
    "sec_world": "Мировые и экзотические",
    "sec_cultural": "Культурные гаммы",
    "sec_messiaen": "Лады Мессиаена",
    "sec_chords": "Аккорды и арпеджио",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("нажмите на ячейку (или 1–0), чтобы сыграть ноту · "
                  "пробел играет весь ряд"),
    "circle_fifths": "Круг квинт",
    "circle_fourths": "Круг кварт",
    "circle_minors": "Круг миноров",
    "circle_fifths_hint": "кликните тональность, чтобы настроить правило под неё · по часовой стрелке квинтами, до наверху",
    "circle_fourths_hint": "кликните тональность, чтобы настроить правило под неё · по часовой стрелке квартам, фа наверху",
    "circle_minors_hint": "кликните тональность, чтобы настроить правило под неё · каждый узел это её относительный минор",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "Какая это гамма?",
    "play": "▶  Слушать",
    "listen_hint": "   слушайте, затем выберите ниже  (или нажмите 1–4)",
    "feedback_default": "Послушайте, затем выберите название ниже.",
    "next_question": "Следующий вопрос  →",
    "exit_quiz": "Выйти из викторины",
    "score": "Счёт  {} / {}",
    "streak_best": "Серия {}  ·  Рекорд {}",
    "correct": "Верно.  Это был {}.",
    "not_quite": "Не совсем.  Это был {}.  Далее.",
    "quiz_intervals": "Интервалы",
    "quiz_notes": "Ноты",
    "quiz_build": "Построй",
    "quiz_adaptive": "Адаптивный",
    "which_interval": "Какой интервал?",
    "which_note": "Какая нота?",
    "which_note_set": "Какой набор нот его строит?",
    "compare_title": "Сравнить две структуры",
    "compare_hint": ("выберите две структуры: общие ноты светятся акцентным "
                     "цветом, а собственные ноты несут цвет своей структуры"),
    "compare_common": "Общие: {}",
    "compare_a_only": "Только в A: {}",
    "compare_b_only": "Только в B: {}",
    "compare_semitone_diffs": "Полутонные различия: {}",
    "compare_spelling_diffs": "Различия написания: {}",
    "stats_title": "Статистика обучения",
    "stats_reset": "Сбросить статистику",
    "stats_empty": "Пока нет ответов \u2014 попробуй квиз!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "Экспорт в MIDI",
    "midi_error": "Не удалось сохранить MIDI: {}",
    "choose_language": "Выберите язык",
    "use_language": "Использовать этот язык",
    "export_all_midi": "Экспортировать всё",
    "midi_all_saved": "{} MIDI-файлов сохранено: {}",
}

ZH: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "测验",
    "quiz_simple": "简单",
    "quiz_advanced": "高级",
    "quiz_chords": "和弦",
    "quiz_key": "调性",
    "quiz_mode_hint": ("简单：基础音阶 · 高级：所有音阶 · 和弦：扫弦的三和弦"
                       "与七和弦 · 调性：说出调性 · 音程：说出距离 · 音符："
                       "说出音符 · 构造：选择音符组合 · 自适应：随连击成长。"),
    "which_chord": "这是什么和弦？",
    "which_key": "这是什么调性？",
    "strum_speed": "扫弦速度：{} 毫秒",
    "search": "搜索音阶与和弦…",
    "sidebar_hint": ("↑ ↓  浏览   ·   ← →  调性\n"
                     "空格  播放/暂停   ·   1–0  播放音符"),
    "no_matches": "没有匹配项。换个词试试。",
    "key_signature": "调号：",
    "sig_none": "无",
    "octave": "八度",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "大调全音阶模式",
    "sec_harmonic": "和声小调模式",
    "sec_melodic": "旋律小调与爵士",
    "sec_other": "其他音阶",
    "sec_world": "世界与异国情调音阶",
    "sec_cultural": "文化音阶",
    "sec_messiaen": "梅湘的模式",
    "sec_chords": "和弦与琶音",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("点击方块（或按 1–0）播放该音 · 空格播放整行"),
    "circle_fifths": "五度圈",
    "circle_fourths": "四度圈",
    "circle_minors": "小调圈",
    "circle_fifths_hint": "点击一个调，让滑尺调到该调 · 顺时针按五度排列，C 在正上方",
    "circle_fourths_hint": "点击一个调，让滑尺调到该调 · 顺时针按四度排列，F 在正上方",
    "circle_minors_hint": "点击一个调，让滑尺调到该调 · 每个节点是该调的关系小调",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "这是什么音阶？",
    "play": "▶  聆听",
    "listen_hint": "   聆听，然后在下方选择  （或按 1–4）",
    "feedback_default": "聆听，然后在下方选择名称。",
    "next_question": "下一题  →",
    "exit_quiz": "退出测验",
    "score": "得分  {} / {}",
    "streak_best": "连击 {}  ·  最佳 {}",
    "correct": "正确。  这是 {}。",
    "not_quite": "不太对。  这是 {}。  下一题。",
    "quiz_intervals": "音程",
    "quiz_notes": "音符",
    "quiz_build": "构造",
    "quiz_adaptive": "自适应",
    "which_interval": "这是什么音程？",
    "which_note": "这是什么音符？",
    "which_note_set": "哪组音符构成它？",
    "compare_title": "比较两个结构",
    "compare_hint": "选择两个结构：共有的音以强调色发光，各自的音以各自的颜色显示",
    "compare_common": "共有：{}",
    "compare_a_only": "仅在 A：{}",
    "compare_b_only": "仅在 B：{}",
    "compare_semitone_diffs": "半音差异：{}",
    "compare_spelling_diffs": "拼写差异：{}",
    "stats_title": "学习统计",
    "stats_reset": "重置统计",
    "stats_empty": "还没有答题\u2014\u2014来试试测验！",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "导出 MIDI",
    "midi_error": "无法保存 MIDI：{}",
    "choose_language": "选择您的语言",
    "use_language": "使用此语言",
    "export_all_midi": "全部导出",
    "midi_all_saved": "{} 个 MIDI 文件已保存到 {}",
}

JA: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "クイズ",
    "quiz_simple": "シンプル",
    "quiz_advanced": "応用",
    "quiz_chords": "和音",
    "quiz_key": "キー",
    "quiz_mode_hint": ("シンプル：基本的な音階 · 応用：すべての音階 · 和音："
                       "かき鳴らす三和音と七の和音 · キー：キーを当てよう · "
                       "音程：距離を当てよう · 音符：音符を当てよう · 構築："
                       "音符の集合を選ぼう · 適応：連続正解で成長。"),
    "which_chord": "どの和音？",
    "which_key": "どのキー？",
    "strum_speed": "かき鳴らす速さ：{} ms",
    "search": "音階と和音を検索…",
    "sidebar_hint": ("↑ ↓  閲覧   ·   ← →  キー\n"
                     "スペース  再生/一時停止   ·   1–0  音を鳴らす"),
    "no_matches": "一致なし。別の言葉で試してください。",
    "key_signature": "調号：",
    "sig_none": "なし",
    "octave": "オクターブ",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "長調の旋法",
    "sec_harmonic": "ハーモニック・短調の旋法",
    "sec_melodic": "旋律短調とジャズ",
    "sec_other": "その他の音階",
    "sec_world": "世界の音階とエキゾチック",
    "sec_cultural": "文化音階",
    "sec_messiaen": "メシアンの旋法",
    "sec_chords": "和音とアルペジオ",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("マスをクリック（または 1–0 を押す）と音を鳴らす · "
                  "スペースで行全体を再生"),
    "circle_fifths": "五度圏",
    "circle_fourths": "四度圏",
    "circle_minors": "短調圏",
    "circle_fifths_hint": "キーをクリックするとスライドルールがそのキーに調律される · 時計回りに五度ずつ、C が真上",
    "circle_fourths_hint": "キーをクリックするとスライドルールがそのキーに調律される · 時計回りに四度ずつ、F が真上",
    "circle_minors_hint": "キーをクリックするとスライドルールがそのキーに調律される · 各ノードはそのキーの関係短調",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "どの音階？",
    "play": "▶  聴く",
    "listen_hint": "   聴いて、下から選ぶ  （または 1–4 を押す）",
    "feedback_default": "聴いて、下から名前を選んでください。",
    "next_question": "次の問題  →",
    "exit_quiz": "クイズを終了",
    "score": "スコア  {} / {}",
    "streak_best": "連続正解 {}  ·  最高 {}",
    "correct": "正解。  {} でした。",
    "not_quite": "惜しい。  {} でした。  次へ。",
    "quiz_intervals": "音程",
    "quiz_notes": "音符",
    "quiz_build": "構築",
    "quiz_adaptive": "適応",
    "which_interval": "どの音程？",
    "which_note": "どの音符？",
    "which_note_set": "どの音符の集合が作る？",
    "compare_title": "二つの構造を比較",
    "compare_hint": "二つの構造を選ぶ：共有音はアクセント色で光り、各自の音はそれぞれの色で示す",
    "compare_common": "共通：{}",
    "compare_a_only": "A のみ：{}",
    "compare_b_only": "B のみ：{}",
    "compare_semitone_diffs": "半音の相違：{}",
    "compare_spelling_diffs": "譜名の相違：{}",
    "stats_title": "学習統計",
    "stats_reset": "統計をリセット",
    "stats_empty": "まだ問題に答えていません\u2014\u2014クイズをどうぞ！",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "MIDI へ書き出す",
    "midi_error": "MIDI を保存できませんでした：{}",
    "choose_language": "言語を選んでください",
    "use_language": "この言語を使う",
    "export_all_midi": "すべて書き出す",
    "midi_all_saved": "{} 個の MIDI を {} に書き出しました",
}

KO: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "퀴즈",
    "quiz_simple": "간단",
    "quiz_advanced": "고급",
    "quiz_chords": "코드",
    "quiz_key": "조성",
    "quiz_mode_hint": ("간단: 기본 음계 · 고급: 모든 음계 · 코드: 스트럼한 "
                       "삼화음과 7화음 · 조성: 조성을 맞히세요 · 음정: 거리를 "
                       "맞히세요 · 음표: 음표를 맞히세요 · 만들기: 음표 집합을 "
                       "고르세요 · 적응형: 연속 기록과 함께 성장."),
    "which_chord": "이 코드는 무엇일까요?",
    "which_key": "이 조성은 무엇일까요?",
    "strum_speed": "스트럼 속도: {} ms",
    "search": "음계와 코드 검색…",
    "sidebar_hint": ("↑ ↓  찾아보기   ·   ← →  조성\n"
                     "스페이스  재생/일시정지   ·   1–0  음 재생"),
    "no_matches": "일치하는 항목이 없습니다. 다른 단어로 시도하세요.",
    "key_signature": "조표: ",
    "sig_none": "없음",
    "octave": "옥타브",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "장조 디아토닉 스키마",
    "sec_harmonic": "하모닉 단조 스키마",
    "sec_melodic": "선법 단조와 재즈",
    "sec_other": "기타 음계",
    "sec_world": "세계와 이국 음계",
    "sec_cultural": "문화 음계",
    "sec_messiaen": "메시앙의 스키마",
    "sec_chords": "코드와 아르페지오",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("사각형을 클릭 (또는 1–0을 눌러) 음을 재생 · "
                  "스페이스로 행 전체를 재생"),
    "circle_fifths": "5도 서클",
    "circle_fourths": "4도 서클",
    "circle_minors": "단조 서클",
    "circle_fifths_hint": "키를 클릭하면 슬라이드 룰이 그 키에 맞춰집니다 · 시계 방향으로 5도씩, C는 위쪽",
    "circle_fourths_hint": "키를 클릭하면 슬라이드 룰이 그 키에 맞춰집니다 · 시계 방향으로 4도씩, F는 위쪽",
    "circle_minors_hint": "키를 클릭하면 슬라이드 룰이 그 키에 맞춰집니다 · 각 노드는 그 키의 관계 단조",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "이 음계는 무엇일까요?",
    "play": "▶  듣기",
    "listen_hint": "   듣고 아래에서 선택  (또는 1–4를 눌러)",
    "feedback_default": "듣고 아래에서 이름을 선택하세요.",
    "next_question": "다음 문제  →",
    "exit_quiz": "퀴즈 종료",
    "score": "점수  {} / {}",
    "streak_best": "연속 {}  ·  최고 {}",
    "correct": "정답.  {}이었습니다.",
    "not_quite": "아니요.  {}이었습니다.  다음 문제로.",
    "quiz_intervals": "음정",
    "quiz_notes": "음표",
    "quiz_build": "만들기",
    "quiz_adaptive": "적응형",
    "which_interval": "어떤 음정인가요?",
    "which_note": "어떤 음표인가요?",
    "which_note_set": "어떤 음표 집합이 만드나요?",
    "compare_title": "두 구조 비교하기",
    "compare_hint": "두 구조를 고르세요: 공통 음은 강조색으로 빛나고, 각자의 음은 각 색으로 표시됩니다",
    "compare_common": "공통: {}",
    "compare_a_only": "A 에만: {}",
    "compare_b_only": "B 에만: {}",
    "compare_semitone_diffs": "반음 차이: {}",
    "compare_spelling_diffs": "표기 차이: {}",
    "stats_title": "학습 통계",
    "stats_reset": "통계 초기화",
    "stats_empty": "아직 답한 문제가 없어요 \u2014 퀴즈를 풀어보세요!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "MIDI로 내보내기",
    "midi_error": "MIDI를 저장하지 못했습니다: {}",
    "choose_language": "언어를 선택하세요",
    "use_language": "이 언어를 사용",
    "export_all_midi": "모두 내보내기",
    "midi_all_saved": "MIDI {}개를 {}에 저장했습니다",
}

AR: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "اختبار",
    "quiz_simple": "سهل",
    "quiz_advanced": "متقدم",
    "quiz_chords": "وتريات",
    "quiz_key": "نغمة",
    "quiz_mode_hint": ("سهل: سلالم أساسية · تقدم: كل السلالم · وتريات: "
                       "ثلاثيات وسابعة معزوفة · نغمة: سمِّ النغمة · الفواصل: "
                       "سمِّ المسافة · النوتات: سمِّ النوتة · البناء: اختر "
                       "مجموعة النوتات · التكيفي: ينمو مع سلسلتك."),
    "which_chord": "ما الوترة؟",
    "which_key": "ما النغمة؟",
    "strum_speed": "سرعة العزف: {} م.ث",
    "search": "ابحث عن السلالم والوتريات…",
    "sidebar_hint": ("↑ ↓  تنقّل   ·   ← →  نغمة\n"
                     "مسافة  تشغيل/إيقاف   ·   1–0  عزف النغمات"),
    "no_matches": "لا نتائج. جرّب كلمة أخرى.",
    "key_signature": "التوقيع الموسيقي: ",
    "sig_none": "لا شيء",
    "octave": "أوكتاف",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "مقامات السلالم الكبرى",
    "sec_harmonic": "مقامات السلم الصغير الهارموني",
    "sec_melodic": "الميلوديك الصغير والجاز",
    "sec_other": "سلالم أخرى",
    "sec_world": "سلالم العالم والغريب",
    "sec_cultural": "سلالم ثقافية",
    "sec_messiaen": "مقامات ميسيان",
    "sec_chords": "وتريات وأربدجيات",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("انقر على مربع (أو اضغط 1–0) لعزف نغمته · "
                  "المسافة تعزف الصف كله"),
    "circle_fifths": "دائرة الخماسات",
    "circle_fourths": "دائرة الرباعيات",
    "circle_minors": "دائرة الصغرى",
    "circle_fifths_hint": "انقر على نغمة لضبط المسلة عليها · مع عقارب الساعة حسب الخماسات، دو في الأعلى",
    "circle_fourths_hint": "انقر على نغمة لضبط المسلة عليها · مع عقارب الساعة حسب الرباعيات، فا في الأعلى",
    "circle_minors_hint": "انقر على نغمة لضبط المسلة عليها · كل عقدة هي الصغرى النسبية لها",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "ما السلم؟",
    "play": "▶  استمع",
    "listen_hint": "   استمع ثم اختر أسفل  (أو اضغط 1–4)",
    "feedback_default": "استمع ثم اختر الاسم أسفل.",
    "next_question": "السؤال التالي  →",
    "exit_quiz": "إنهاء الاختبار",
    "score": "النتيجة  {} / {}",
    "streak_best": "متتالية {}  ·  الأفضل {}",
    "correct": "صحيح.  كانت {}.",
    "not_quite": "ليس تمامًا.  كانت {}.  إلى التالي.",
    "quiz_intervals": "الفواصل",
    "quiz_notes": "النوتات",
    "quiz_build": "البناء",
    "quiz_adaptive": "تكيفي",
    "which_interval": "أي فاصل هذا؟",
    "which_note": "أي نوتة هذه؟",
    "which_note_set": "أي مجموعة نوتات تبنيه؟",
    "compare_title": "قِيان بنيتين",
    "compare_hint": "اختر بنيتين: تشع النوتات المشتركة بلون التمييز، وتحمل نوتات كل بنية لونها",
    "compare_common": "مشتركة: {}",
    "compare_a_only": "في A فقط: {}",
    "compare_b_only": "في B فقط: {}",
    "compare_semitone_diffs": "فروق أنصاف النغمات: {}",
    "compare_spelling_diffs": "فروق في الكتابة: {}",
    "stats_title": "إحصاءات التعلم",
    "stats_reset": "إعادة تعيين الإحصاءات",
    "stats_empty": "لا أسئلة بعد \u2014 جرّب اختبارًا!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "تصدير MIDI",
    "midi_error": "تعذّر حفظ MIDI: {}",
    "choose_language": "اختر لغتك",
    "use_language": "استخدم هذه اللغة",
    "export_all_midi": "تصدير الكل",
    "midi_all_saved": "حُفظ {} من MIDI في {}",
}

HI: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "प्रश्नोत्तरी",
    "quiz_simple": "सरल",
    "quiz_advanced": "उन्नत",
    "quiz_chords": "अकॉर्ड",
    "quiz_key": "सुर",
    "quiz_mode_hint": ("सरल: मूल स्वर · उन्नत: सभी स्वर · अकॉर्ड: बजाए गए "
                       "त्रिस्वर और सप्तक · सुर: सुर बताओ · अंतराल: दूरी "
                       "बताओ · स्वर: स्वर बताओ · बनाओ: स्वर-समूह चुनो · "
                       "अनुकूली: तुम्हारी लय बढ़ाए."),
    "which_chord": "यह कौन-सा अकॉर्ड है?",
    "which_key": "यह कौन-सा सुर है?",
    "strum_speed": "बजाने की गति: {} ms",
    "search": "अकॉर्ड और स्वर खोजें…",
    "sidebar_hint": ("↑ ↓  ब्राउज़   ·   ← →  सुर\n"
                     "स्पेस  चलाएँ/रोकें   ·   1–0  स्वर बजाएँ"),
    "no_matches": "कोई मेल नहीं. दूसरा शब्द आज़माएँ.",
    "key_signature": "सुर लक्षण: ",
    "sig_none": "कोई नहीं",
    "octave": "ऑक्टैव",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "मेजर डायटोनिक मोड",
    "sec_harmonic": "हार्मोनिक माइनर मोड",
    "sec_melodic": "मेलोडिक माइनर और जैज़",
    "sec_other": "अन्य स्वर",
    "sec_world": "विश्व और विदेशी स्वर",
    "sec_cultural": "सांस्कृतिक स्वर",
    "sec_messiaen": "मेसिएन के मोड",
    "sec_chords": "अकॉर्ड और आर्पेजियो",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("एक वर्ग पर क्लिक करें (या 1–0 दबाएँ) उसका स्वर बजाने के लिए · "
                  "स्पेस पूरी पंक्ति बजाता है"),
    "circle_fifths": "पंचम चक्र",
    "circle_fourths": "चतुष्क चक्र",
    "circle_minors": "लघु चक्र",
    "circle_fifths_hint": "किसी स्वर पर क्लिक करें ताकि स्लाइड रूल उसी स्वर पर सुरित हो · घड़ी की दिशा में पंचम से, C ऊपर",
    "circle_fourths_hint": "किसी स्वर पर क्लिक करें ताकि स्लाइड रूल उसी स्वर पर सुरित हो · घड़ी की दिशा में चतुष्क से, F ऊपर",
    "circle_minors_hint": "किसी स्वर पर क्लिक करें ताकि स्लाइड रूल उसी स्वर पर सुरित हो · हर नोड उसका लघु है",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "यह कौन-सा स्वर है?",
    "play": "▶  सुनें",
    "listen_hint": "   सुनें, फिर नीचे चुनें  (या 1–4 दबाएँ)",
    "feedback_default": "सुनें, फिर नीचे नाम चुनें.",
    "next_question": "अगला प्रश्न  →",
    "exit_quiz": "क्विज़ से बाहर निकलें",
    "score": "स्कोर  {} / {}",
    "streak_best": "लगातार {}  ·  सर्वश्रेष्ठ {}",
    "correct": "सही.  वह {} था.",
    "not_quite": "पूरा नहीं.  वह {} था.  अगला।",
    "quiz_intervals": "अंतराल",
    "quiz_notes": "स्वर",
    "quiz_build": "बनाओ",
    "quiz_adaptive": "अनुकूली",
    "which_interval": "यह कौन-सा अंतराल है?",
    "which_note": "यह कौन-सा स्वर है?",
    "which_note_set": "कौन-सा स्वर-समूह इसे बनाता है?",
    "compare_title": "दो संरचनाओं की तुलना करें",
    "compare_hint": "दो संरचनाएँ चुनें: साझा स्वर प्रत्यंश रंग में चमकते हैं; अपनी स्वर अपनी संरचना का रंग रखते हैं",
    "compare_common": "साझा: {}",
    "compare_a_only": "केवल A में: {}",
    "compare_b_only": "केवल B में: {}",
    "compare_semitone_diffs": "अर्धस्वर अंतर: {}",
    "compare_spelling_diffs": "वर्तनी अंतर: {}",
    "stats_title": "सीख के आँकड़े",
    "stats_reset": "आँकड़े रीसेट करें",
    "stats_empty": "अभी कोई उत्तर नहीं \u2014 क्विज़ आज़माएँ!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "MIDI निर्यात करें",
    "midi_error": "MIDI सहेजा नहीं जा सका: {}",
    "choose_language": "अपनी भाषा चुनें",
    "use_language": "यह भाषा उपयोग करें",
    "export_all_midi": "सब निर्यात करें",
    "midi_all_saved": "{} MIDI {} में सहेजे गए",
}

TR: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "Quiz",
    "quiz_simple": "Kolay",
    "quiz_advanced": "İleri",
    "quiz_chords": "Akorlar",
    "quiz_key": "Ton",
    "quiz_mode_hint": ("Kolay: temel diziler · İleri: tüm diziler · Akorlar: "
                       "çalınan üçlü ve yedili akorlar · Ton: tonu "
                       "adlandırın · Aralıklar: mesafeyi adlandırın · Notalar: "
                       "notayı adlandırın · Oluştur: nota kümesini seçin · "
                       "Uyarlanabilir: serinizle büyür."),
    "which_chord": "Bu hangi akor?",
    "which_key": "Bu hangi ton?",
    "strum_speed": "Tarama hızı: {} ms",
    "search": "Dizi ve akor ara…",
    "sidebar_hint": ("↑ ↓  gezin   ·   ← →  ton\n"
                     "boşluk  oynat/duraklat   ·   1–0  nota çal"),
    "no_matches": "Eşleşme yok. Başka bir kelime deneyin.",
    "key_signature": "Ton imzası: ",
    "sig_none": "yok",
    "octave": "Oktav",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "Major diatonik modlar",
    "sec_harmonic": "Harmonik minör modlar",
    "sec_melodic": "Melodik minör ve caz",
    "sec_other": "Diğer diziler",
    "sec_world": "Dünya ve egzotik diziler",
    "sec_cultural": "Kültürel diziler",
    "sec_messiaen": "Messiaen'in modları",
    "sec_chords": "Akorlar ve arpejiler",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("bir kareye tıklayın (veya 1–0'e basın) notasını çalmak için · "
                  "boşluk tüm satırı çalar"),
    "circle_fifths": "Beşliler çemberi",
    "circle_fourths": "Dörtlüler çemberi",
    "circle_minors": "Minör çemberi",
    "circle_fifths_hint": "bir tonaliteye tıklayarak cetveli ona göre ayarlayın · saat yönünde beşlilere göre, C üstte",
    "circle_fourths_hint": "bir tonaliteye tıklayarak cetveli ona göre ayarlayın · saat yönünde dörtlülere göre, F üstte",
    "circle_minors_hint": "bir tonaliteye tıklayarak cetveli ona göre ayarlayın · her düğüm onun ilişkisel minörüdür",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "Bu hangi dizi?",
    "play": "▶  Dinle",
    "listen_hint": "   dinleyin, sonra aşağıdan seçin  (veya 1–4'e basın)",
    "feedback_default": "Dinleyin, sonra aşağıdan adı seçin.",
    "next_question": "Sonraki soru  →",
    "exit_quiz": "Quiz'ten çık",
    "score": "Puan  {} / {}",
    "streak_best": "Seri {}  ·  Rekor {}",
    "correct": "Doğru.  Bu {} idi.",
    "not_quite": "Tam değil.  Bu {} idi.  Sonraki.",
    "quiz_intervals": "Aralıklar",
    "quiz_notes": "Notalar",
    "quiz_build": "Oluştur",
    "quiz_adaptive": "Uyarlanabilir",
    "which_interval": "Bu hangi aralık?",
    "which_note": "Bu hangi nota?",
    "which_note_set": "Bunu hangi nota kümesi oluşturur?",
    "compare_title": "İki yapıyı karşılaştır",
    "compare_hint": "iki yapı seçin: ortak notlar vurgu rengiyle parlar; her yapının kendi notları kendi rengini taşır",
    "compare_common": "Ortak: {}",
    "compare_a_only": "Yalnız A'da: {}",
    "compare_b_only": "Yalnız B'de: {}",
    "compare_semitone_diffs": "Yarım ton farkları: {}",
    "compare_spelling_diffs": "Yazım farkları: {}",
    "stats_title": "Öğrenme istatistikleri",
    "stats_reset": "İstatistikleri sıfırla",
    "stats_empty": "Henüz soru yanıtlanmadı \u2014 bir quiz deneyin!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "MIDI olarak dışa aktar",
    "midi_error": "MIDI kaydedilemedi: {}",
    "choose_language": "Dilinizi seçin",
    "use_language": "Bu dili kullan",
    "export_all_midi": "Tümünü dışa aktar",
    "midi_all_saved": "{} MIDI dosyası kaydedildi: {}",
}

PL: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "Quiz",
    "quiz_simple": "Łatwy",
    "quiz_advanced": "Zaawansowany",
    "quiz_chords": "Akordy",
    "quiz_key": "Tonacja",
    "quiz_mode_hint": ("Łatwy: podstawowe skale · Zaawansowany: wszystkie "
                       "skale · Akordy: drasowane tercje i septymy · Tonacja: "
                       "nazwij tonację · Interwały: nazwij odległość · "
                       "Dźwięki: nazwij dźwięk · Zbuduj: wybierz zestaw "
                       "dźwięków · Adaptacyjne: rośnie z Twoją serią."),
    "which_chord": "Który to akord?",
    "which_key": "Jaka to tonacja?",
    "strum_speed": "Prędkość dragania: {} ms",
    "search": "Szukaj skal i akordów…",
    "sidebar_hint": ("↑ ↓  przeglądaj   ·   ← →  tonacja\n"
                     "spacja  odtwórz/pauza   ·   1–0  zagraj nuty"),
    "no_matches": "Brak wyników. Spróbuj innego słowa.",
    "key_signature": "Znaki przykluczowe: ",
    "sig_none": "brak",
    "octave": "Oktawa",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "Diatoniczne tryby durowe",
    "sec_harmonic": "Harmoniczne tryby mollowe",
    "sec_melodic": "Moll melodyczny i jazz",
    "sec_other": "Inne skale",
    "sec_world": "Światowe i egzotyczne skale",
    "sec_cultural": "Skale kulturowe",
    "sec_messiaen": "Mody Messiaena",
    "sec_chords": "Akordy i arpeggia",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("kliknij kwadrat (lub wciśnij 1–0), by zagrać jego nutę · "
                  "spacja gra cały wiersz"),
    "circle_fifths": "Krąg kwint",
    "circle_fourths": "Krąg kwart",
    "circle_minors": "Krąg moll",
    "circle_fifths_hint": "kliknij tonację, aby zestroić regułę na nią · zgodnie z ruchem wskazówek wg kwint, C na górze",
    "circle_fourths_hint": "kliknij tonację, aby zestroić regułę na nią · zgodnie z ruchem wskazówek wg kwart, F na górze",
    "circle_minors_hint": "kliknij tonację, aby zestroić regułę na nią · każdy węzeł to jej względne moll",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "Która to skala?",
    "play": "▶  Słuchaj",
    "listen_hint": "   słuchaj, potem wybierz poniżej  (lub wciśnij 1–4)",
    "feedback_default": "Słuchaj, potem wybierz nazwę poniżej.",
    "next_question": "Następne pytanie  →",
    "exit_quiz": "Wyjdź z quizu",
    "score": "Wynik  {} / {}",
    "streak_best": "Seria {}  ·  Rekord {}",
    "correct": "Dobrze.  To był {}.",
    "not_quite": "Niezupełnie.  To był {}.  Dalej.",
    "quiz_intervals": "Interwały",
    "quiz_notes": "Dźwięki",
    "quiz_build": "Zbuduj",
    "quiz_adaptive": "Adaptacyjne",
    "which_interval": "Który to interwał?",
    "which_note": "Który to dźwięk?",
    "which_note_set": "Który zestaw dźwięków go buduje?",
    "compare_title": "Porównaj dwie struktury",
    "compare_hint": "wybierz dwie struktury: wspólne dźwięki świecą kolorem akcentu; własne niosą kolor struktury",
    "compare_common": "Wspólne: {}",
    "compare_a_only": "Tylko w A: {}",
    "compare_b_only": "Tylko w B: {}",
    "compare_semitone_diffs": "Różnice półtonów: {}",
    "compare_spelling_diffs": "Różnice zapisu: {}",
    "stats_title": "Statystyki nauki",
    "stats_reset": "Zresetuj statystyki",
    "stats_empty": "Brak odpowiedzi \u2014 spróbuj quizu!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "Eksportuj MIDI",
    "midi_error": "Nie udało się zapisać MIDI: {}",
    "choose_language": "Wybierz język",
    "use_language": "Użyj tego języku",
    "export_all_midi": "Eksportuj wszystko",
    "midi_all_saved": "{} plików MIDI zapisano: {}",
}

ID: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "Kuis",
    "quiz_simple": "Mudah",
    "quiz_advanced": "Lanjutan",
    "quiz_chords": "Akor",
    "quiz_key": "Nada dasar",
    "quiz_mode_hint": ("Mudah: tangga nada dasar · Lanjutan: semua tangga "
                       "nada · Akor: triad dan akor tujuh yang dipetik · "
                       "Nada dasar: sebut nada dasarnya · Interval: sebut "
                       "jarakannya · Nada: sebut nadanya · Bangun: pilih "
                       "kumpulan nada · Adaptif: tumbuh bersama rentetanmu."),
    "which_chord": "Akor apa ini?",
    "which_key": "Nada dasar apa ini?",
    "strum_speed": "Kecepatan petikan: {} ms",
    "search": "Cari tangga nada dan akor…",
    "sidebar_hint": ("↑ ↓  jelajah   ·   ← →  nada dasar\n"
                     "spasi  mainkan/jeda   ·   1–0  mainkan nada"),
    "no_matches": "Tidak ada hasil. Coba kata lain.",
    "key_signature": "Tanda nada dasar: ",
    "sig_none": "tidak ada",
    "octave": "Oktaf",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "Mode diatonik mayor",
    "sec_harmonic": "Mode minor harmonik",
    "sec_melodic": "Minor melodis & jazz",
    "sec_other": "Tangga nada lain",
    "sec_world": "Tangga nada dunia dan eksotis",
    "sec_cultural": "Tangga nada budaya",
    "sec_messiaen": "Mode Messiaen",
    "sec_chords": "Akor dan arpeggio",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("klik kotak (atau tekan 1–0) untuk memainkan nadanya · "
                  "spasi memainkan seluruh baris"),
    "circle_fifths": "Lingkar kuint",
    "circle_fourths": "Lingkar kuart",
    "circle_minors": "Lingkar minor",
    "circle_fifths_hint": "klik sebuah nada untuk menyetel aturan kepadanya · searah jarum jam menurut kuint, C di atas",
    "circle_fourths_hint": "klik sebuah nada untuk menyetel aturan kepadanya · searah jarum jam menurut kuart, F di atas",
    "circle_minors_hint": "klik sebuah nada untuk menyetel aturan kepadanya · setiap simpul adalah minor relatifnya",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "Tangga nada apa ini?",
    "play": "▶  Dengar",
    "listen_hint": "   dengarkan, lalu pilih di bawah  (atau tekan 1–4)",
    "feedback_default": "Dengarkan, lalu pilih nama di bawah.",
    "next_question": "Pertanyaan berikutnya  →",
    "exit_quiz": "Keluar dari kuis",
    "score": "Skor  {} / {}",
    "streak_best": "Berturut-turut {}  ·  Terbaik {}",
    "correct": "Benar.  Itu {}.",
    "not_quite": "Kurang tepat.  Itu {}.  Lanjut.",
    "quiz_intervals": "Interval",
    "quiz_notes": "Nada",
    "quiz_build": "Bangun",
    "quiz_adaptive": "Adaptif",
    "which_interval": "Interval apa ini?",
    "which_note": "Nada apa ini?",
    "which_note_set": "Kumpulan nada apa yang membangunnya?",
    "compare_title": "Bandingkan dua struktur",
    "compare_hint": "pilih dua struktur: nada yang sama bersinar dengan warna aksen; nada masing-masing membawa warnanya",
    "compare_common": "Sama: {}",
    "compare_a_only": "Hanya di A: {}",
    "compare_b_only": "Hanya di B: {}",
    "compare_semitone_diffs": "Perbedaan semiton: {}",
    "compare_spelling_diffs": "Perbedaan penulisan: {}",
    "stats_title": "Statistik pembelajaran",
    "stats_reset": "Atur ulang statistik",
    "stats_empty": "Belum ada jawaban \u2014 coba kuis!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "Ekspor MIDI",
    "midi_error": "Gagal menyimpan MIDI: {}",
    "choose_language": "Pilih bahasa Anda",
    "use_language": "Gunakan bahasa ini",
    "export_all_midi": "Ekspor semua",
    "midi_all_saved": "{} file MIDI disimpan ke {}",
}

SV: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "Quiz",
    "quiz_simple": "Lätt",
    "quiz_advanced": "Avancerad",
    "quiz_chords": "Ackord",
    "quiz_key": "Tonart",
    "quiz_mode_hint": ("Lätt: grund skalor · Avancerad: alla skalor · "
                       "Ackord: slagna triader & septimer · Tonart: namnge "
                       "tonarten · Intervall: namnge avståndet · Noter: "
                       "namnge noted · Bygga: välj notsamlingen · Adaptiv: "
                       "växer med din rad."),
    "which_chord": "Vilket ackord är detta?",
    "which_key": "Vilken tonart är detta?",
    "strum_speed": "Slagningshastighet: {} ms",
    "search": "Sök skalor och ackord…",
    "sidebar_hint": ("↑ ↓  bläddra   ·   ← →  tonart\n"
                     "mellanslag  spela/paus   ·   1–0  spela toner"),
    "no_matches": "Inga träffar. Prova ett annat ord.",
    "key_signature": "Tonartsbeteckning: ",
    "sig_none": "ingen",
    "octave": "Oktav",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "Diatoniska dur-modi",
    "sec_harmonic": "Harmoniska moll-modi",
    "sec_melodic": "Melodisk moll & jazz",
    "sec_other": "Övriga skalor",
    "sec_world": "Världs- och exotiska skalor",
    "sec_cultural": "Kulturella skalor",
    "sec_messiaen": "Messiaens modi",
    "sec_chords": "Ackord & arpeggios",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("klicka på en ruta (eller tryck 1–0) för att spela sin ton · "
                  "mellanslag spelar hela raden"),
    "circle_fifths": "Kvintcirkeln",
    "circle_fourths": "Kvartcirkeln",
    "circle_minors": "Mollcirkeln",
    "circle_fifths_hint": "klicka på en tonart för att stämma regeln till den · medurs i kvinter, C upptill",
    "circle_fourths_hint": "klicka på en tonart för att stämma regeln till den · medurs i kvarter, F upptill",
    "circle_minors_hint": "klicka på en tonart för att stämma regeln till den · varje nod är dess relativa moll",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "Vilken skala är detta?",
    "play": "▶  Lyssna",
    "listen_hint": "   lyssna, välj sedan nedan  (eller tryck 1–4)",
    "feedback_default": "Lyssna, välj sedan namnet nedan.",
    "next_question": "Nästa fråga  →",
    "exit_quiz": "Avsluta quiz",
    "score": "Poäng  {} / {}",
    "streak_best": "Rad {}  ·  Rekord {}",
    "correct": "Rätt.  Det var {}.",
    "not_quite": "Inte riktigt.  Det var {}.  Nästa.",
    "quiz_intervals": "Intervall",
    "quiz_notes": "Noter",
    "quiz_build": "Bygga",
    "quiz_adaptive": "Adaptiv",
    "which_interval": "Vilket intervall är detta?",
    "which_note": "Vilken nod är detta?",
    "which_note_set": "Vilken notsamling bygger det?",
    "compare_title": "Jämför två strukturer",
    "compare_hint": "välj två strukturer: delade notingar lyser i accentfärgen; egna notingar bär strukturens färg",
    "compare_common": "Delade: {}",
    "compare_a_only": "Endast i A: {}",
    "compare_b_only": "Endast i B: {}",
    "compare_semitone_diffs": "Halvtonsskillnader: {}",
    "compare_spelling_diffs": "Stavningsskillnader: {}",
    "stats_title": "Inlärningsstatistik",
    "stats_reset": "Nollställ statistik",
    "stats_empty": "Inga besvarade frågor än \u2014 prova ett quiz!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "Exportera MIDI",
    "midi_error": "Kunde inte spara MIDI: {}",
    "choose_language": "Välj ditt språk",
    "use_language": "Använd det här språket",
    "export_all_midi": "Exportera alla",
    "midi_all_saved": "{} MIDI-filer sparade: {}",
}

EL: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "Κουίζ",
    "quiz_simple": "Εύκολο",
    "quiz_advanced": "Σύνθετο",
    "quiz_chords": "Ακορδίες",
    "quiz_key": "Τονικότητα",
    "quiz_mode_hint": ("Εύκολο: βασικές κλίμακες · Σύνθετο: όλες οι "
                       "κλίμακες · Ακορδίες: χτυπημένες τριάδες & ἕβδομα · "
                       "Τονικότητα: πείτε την τονικότητα · Διαστήματα: πείτε "
                       "την απόσταση · Σημεία: πείτε τη σημεία · Δόμησε: "
                       "διάλεξε το σετ σημείων · Προσαρμοστικό: μεγαλώνει με "
                       "τη σειρά σου."),
    "which_chord": "Ποια ακορδία είναι αυτή?",
    "which_key": "Ποια τονικότητα είναι αυτή?",
    "strum_speed": "Ταχύτητα χτυπήματος: {} ms",
    "search": "Αναζήτηση κλιμάκων & ακορδίων…",
    "sidebar_hint": ("↑ ↓  πλοήγηση   ·   ← →  τονικότητα\n"
                     "διάστημα  αναπαραγωγή/παύση   ·   1–0  παίξτε νότες"),
    "no_matches": "Κανένα αποτέλεσμα. Δοκιμάστε άλλη λέξη.",
    "key_signature": "Τονικά σύμβολα: ",
    "sig_none": "κανένα",
    "octave": "Οκτάβα",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "Διατονικές μαιόρ μοδές",
    "sec_harmonic": "Μοδές αρμονική ελάσσονα",
    "sec_melodic": "Μελωδική ελάσσονα & τζαζ",
    "sec_other": "Άλλες κλίμακες",
    "sec_world": "Παγκόσμιες εξωτικές κλίμακες",
    "sec_cultural": "Πολιτιστικές κλίμακες",
    "sec_messiaen": "Μοδές του Messiaen",
    "sec_chords": "Ακορδίες & αρπέζια",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("κάντε κλικ σε ένα τετράγωνο (ή πατήστε 1–0) για να παίξετε τον τόνο · "
                  "το διάστημα παίζει όλη τη γραμμή"),
    "circle_fifths": "Κύκλος πέμπτων",
    "circle_fourths": "Κύκλος τετάρτων",
    "circle_minors": "Κύκλος ελασσόνων",
    "circle_fifths_hint": "κάντε κλικ σε μια τονικότητα για να τη ρυθμίσετε τη κανόνα · με τους δείκτες του ρολογιού κατά πέμπτα, το C στην κορυφή",
    "circle_fourths_hint": "κάντε κλικ σε μια τονικότητα για να τη ρυθμίσετε τη κανόνα · με τους δείκτες του ρολογιού κατά τέταρτα, το F στην κορυφή",
    "circle_minors_hint": "κάντε κλικ σε μια τονικότητα για να τη ρυθμίσετε τη κανόνα · κάθε κόμβος είναι η σχετική ελάσσονα",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "Ποια κλίμακα είναι αυτή?",
    "play": "▶  Ακρόαση",
    "listen_hint": "   ακούστε, μετά επιλέξτε κάτω  (ή πατήστε 1–4)",
    "feedback_default": "Ακούστε, μετά επιλέξτε το όνομα κάτω.",
    "next_question": "Επόμενη ερώτηση  →",
    "exit_quiz": "Έξοδος από το κουίζ",
    "score": "Σκορ  {} / {}",
    "streak_best": "Σερί {}  ·  Ρεκόρ {}",
    "correct": "Σωστά.  Ήταν {}.",
    "not_quite": "Όχι ακριβώς.  Ήταν {}.  Επόμενη.",
    "quiz_intervals": "Διαστήματα",
    "quiz_notes": "Σημεία",
    "quiz_build": "Δόμησε",
    "quiz_adaptive": "Προσαρμοστικό",
    "which_interval": "Ποιο διάστημα είναι αυτό;",
    "which_note": "Ποια σημεία είναι αυτά;",
    "which_note_set": "Ποιο σετ σημείων το δομεί;",
    "compare_title": "Σύγκριση δύο δομών",
    "compare_hint": "διάλεξε δύο δομές: οι κοινές σημεία λαμποκοπούν στο χρώμα έμφασης· οι ίδιες σημεία φέρουν το χρώμα της δομής",
    "compare_common": "Κοινές: {}",
    "compare_a_only": "Μόνο στο A: {}",
    "compare_b_only": "Μόνο στο B: {}",
    "compare_semitone_diffs": "Διαφορές ημιτόνων: {}",
    "compare_spelling_diffs": "Διαφορές ορθογραφίας: {}",
    "stats_title": "Στατιστικές μάθησης",
    "stats_reset": "Επαναφορά στατιστικών",
    "stats_empty": "Κανέντε απαντήσεις ακόμη \u2014 δοκίμασε ένα κουizz!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "Εξαγωγή MIDI",
    "midi_error": "Αποτυχία αποθήκευσης MIDI: {}",
    "choose_language": "Επιλέξτε γλώσσα",
    "use_language": "Χρήση αυτής της γλώσσας",
    "export_all_midi": "Εξαγωγή όλων",
    "midi_all_saved": "{} αρχεία MIDI αποθηκεύτηκαν: {}",
}

TH: dict[str, str] = {
    # -- header ---------------------------------------------------------------
    "quiz": "แบบทดสอบ",
    "quiz_simple": "ง่าย",
    "quiz_advanced": "ขั้นสูง",
    "quiz_chords": "คอร์ด",
    "quiz_key": "คีย์",
    "quiz_mode_hint": ("ง่าย: บันไดเสียงพื้นฐาน · ขั้นสูง: บันไดเสียงทั้งหมด "
                       "· คอร์ด: คอร์ดสามเสียงและเจ็ดที่ตี · คีย์: บอกชื่อคีย์ "
                       "· ช่วงเสียง: บอกระยะห่าง · โน้ต: บอกชื่อโน้ต · สร้าง: "
                       "เลือกชุดโน้ต · ปรับตัว: โตตามสตรีคของคุณ."),
    "which_chord": "นี่คือคอร์ดอะไร?",
    "which_key": "นี่คือคีย์อะไร?",
    "strum_speed": "ความเร็วการตี: {} ms",
    "search": "ค้นหอบันไดเสียงและคอร์ด…",
    "sidebar_hint": ("↑ ↓  เรียกดู   ·   ← →  คีย์\n"
                     "เว้นวรรค  เล่น/หยุดชั่วคราว   ·   1–0  เล่นโน้ต"),
    "no_matches": "ไม่มีผลลัพธ์ ลองคำอื่น.",
    "key_signature": "เครื่องหมายคีย์: ",
    "sig_none": "ไม่มี",
    "octave": "ออกเทฟ",
    # -- sidebar sections -------------------------------------------------------
    "sec_major": "โหมดเมเจอร์ไดอะโทนิก",
    "sec_harmonic": "โหมดไมเนอร์ฮาร์มอนิก",
    "sec_melodic": "ไมเนอร์เมโลดิกและแจ๊ซ",
    "sec_other": "บันไดเสียงอื่น",
    "sec_world": "บันไดเสียงโลกและแปลก",
    "sec_cultural": "บันไดเสียงวัฒนธรรม",
    "sec_messiaen": "โหมดของเมสเซียน",
    "sec_chords": "คอร์ดและอาร์เพจิโอ",
    # -- main panel -------------------------------------------------------------
    "main_hint": ("คลิกสี่เหลี่ยม (หรือกด 1–0) เพื่อเล่นโน้ตนั้น · "
                  "เว้นวรรคเล่นทั้งแถว"),
    "circle_fifths": "วงห้าตัว",
    "circle_fourths": "วงสี่ตัว",
    "circle_minors": "วงน้อย",
    "circle_fifths_hint": "คลิกคีย์เพื่อจูนกฎให้ตรงกับคีย์นั้น · ตามเข็มนาฬิกาตามห้าตัวจาก C ด้านบน",
    "circle_fourths_hint": "คลิกคีย์เพื่อจูนกฎให้ตรงกับคีย์นั้น · ตามเข็มนาฬิกาตามสี่ตัวจาก F ด้านบน",
    "circle_minors_hint": "คลิกคีย์เพื่อจูนกฎให้ตรงกับคีย์นั้น · แต่ละปมคือไมเนอร์สัมพัทธ์ของคีย์นั้น",
    # -- quiz mode --------------------------------------------------------------
    "which_scale": "นี่คือบันไดเสียงอะไร?",
    "play": "▶  ฟัง",
    "listen_hint": "   ฟังแล้วเลือกด้านล่าง  (หรือกด 1–4)",
    "feedback_default": "ฟังแล้วเลือกชื่อด้านล่าง.",
    "next_question": "คำถามถัดไป  →",
    "exit_quiz": "ออกจากแบบทดสอบ",
    "score": "คะแนน  {} / {}",
    "streak_best": "ติดต่อกัน {}  ·  ดีที่สุด {}",
    "correct": "ถูกต้อง.  นั่นคือ {}.",
    "not_quite": "ไม่ใช่เสียด้วย.  นั่นคือ {}.  ไปข้อต่อไป.",
    "quiz_intervals": "ช่วงเสียง",
    "quiz_notes": "โน้ต",
    "quiz_build": "สร้าง",
    "quiz_adaptive": "ปรับตัว",
    "which_interval": "ช่วงเสียงอะไรนี่?",
    "which_note": "โน้ตอะไรนี่?",
    "which_note_set": "ชุดโน้ตอะไรสร้างมัน?",
    "compare_title": "เปรียบเทียบสองโครงสร้าง",
    "compare_hint": "เลือกสองโครงสร้าง: โน้ตที่ใช้ร่วมกันจะเรืองแสงด้วยสีเน้น และโน้ตของตัวเองแต่ละโครงสร้างมีสีของตนเอง",
    "compare_common": "ใช้ร่วมกัน: {}",
    "compare_a_only": "อยู่ใน A เท่านั้น: {}",
    "compare_b_only": "อยู่ใน B เท่านั้น: {}",
    "compare_semitone_diffs": "ความต่างของครึ่งเสียง: {}",
    "compare_spelling_diffs": "ความต่างของการเขียน: {}",
    "stats_title": "สถิติการเรียนรู้",
    "stats_reset": "รีเซ็ตสถิติ",
    "stats_empty": "ยังไม่มีคำตอบ \u2014 ลองควิซเลย!",
    "stats_row": "{}   {} / {}   {}%",
    "export_midi": "ส่งออก MIDI",
    "midi_error": "บันทึก MIDI ไม่สำเร็จ: {}",
    "choose_language": "เลือกภาษาของคุณ",
    "use_language": "ใช้ภาษานี้",
    "export_all_midi": "ส่งออกทั้งหมด",
    "midi_all_saved": "บันทึก MIDI {} ไฟล์ ไปที่ {} แล้ว",
}

LANGUAGES: dict[str, dict[str, str]] = {
    "en-gb": EN_GB, "en-us": EN_US,
    "mi": MI, "de": DE, "fr": FR, "es": ES,
    "it": IT, "pt": PT, "nl": NL, "ru": RU, "zh": ZH,
    "ja": JA, "ko": KO, "ar": AR, "hi": HI, "tr": TR,
    "pl": PL, "id": ID, "sv": SV, "el": EL, "th": TH,
}

#: Each language's own name in its own script, for the language picker.
#: Keys match ``LANGUAGES``; the app's dropdown lists these values.
LANGUAGE_NAMES: dict[str, str] = {
    "en-gb": "English (UK)",
    "en-us": "English (US)",
    "mi": "Māori",
    "de": "Deutsch",
    "fr": "Français",
    "es": "Español",
    "it": "Italiano",
    "pt": "Português",
    "nl": "Nederlands",
    "ru": "Русский",
    "zh": "中文",
    "ja": "日本語",
    "ko": "한국어",
    "ar": "العربية",
    "hi": "हिन्दी",
    "tr": "Türkçe",
    "pl": "Polski",
    "id": "Bahasa Indonesia",
    "sv": "Svenska",
    "el": "Ελληνικά",
    "th": "ไทย",
}


def language_options() -> list[str]:
    """Native language names for the picker dropdown, sorted for scanning."""
    return sorted(LANGUAGE_NAMES.values())


def code_for_name(name: str) -> str:
    """Reverse of :func:`language_options`: the language code whose native
    name is *name*.  Falls back to ``"en-gb"`` for an unknown name."""
    for code, native in LANGUAGE_NAMES.items():
        if native == name:
            return code
    return "en-gb"


def _config_path() -> str:
    """Where the user's language choice is persisted between runs.

    Lives in the per-user app-data directory (``%APPDATA%`` on Windows,
    ``~/.config`` elsewhere) so the file survives PyInstaller onefile
    builds, where everything next to ``__file__`` is unpacked into a
    temp folder on every launch.
    """
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(base, "MusicalSlideRule", "settings.json")
    base = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base, "musical-slide-rule", "settings.json")


def _read_config() -> dict:
    """The settings file as a dict, or ``{}`` when it is missing, unreadable
    or not a JSON object.  Every persisted preference goes through here so
    one corrupt file degrades to defaults instead of crashing the app."""
    try:
        with open(_config_path(), encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _update_config(**updates: object) -> None:
    """Merge *updates* into the saved settings, keeping every other key
   (saving the language must not erase the best streak, and vice versa).
    Best-effort: a missing or read-only app-data directory must not crash
    the app."""
    try:
        data = _read_config()
        data.update(updates)
        path = _config_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh)
    except OSError:
        pass


def load_saved_language() -> str | None:
    """The language code saved by a previous run, or ``None`` when there is
    no readable file, no ``language`` key, or an unknown code."""
    code = _read_config().get("language")
    return code if isinstance(code, str) and code in LANGUAGES else None


def save_language(code: str) -> None:
    """Remember *code* so the next launch starts in it."""
    _update_config(language=code)


def load_best_streak() -> int:
    """The quiz's best streak saved by a previous run, or ``0`` when there
    is no readable file or the stored value is not a non-negative int."""
    value = _read_config().get("best_streak")
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return 0


def save_best_streak(streak: int) -> None:
    """Remember the quiz high score so it survives the next launch."""
    _update_config(best_streak=int(streak))


def load_stats() -> dict[str, dict[str, int]]:
    """The learning statistics saved by previous runs: ``{category: {"asked",
    "right"}}``.  A missing, unreadable or malformed ``stats`` key degrades
    to an empty dashboard instead of crashing the app."""
    data = _read_config().get("stats")
    clean: dict[str, dict[str, int]] = {}
    if isinstance(data, dict):
        for cat, entry in data.items():
            if not isinstance(entry, dict):
                continue
            asked, right = entry.get("asked"), entry.get("right")
            if (isinstance(asked, int) and not isinstance(asked, bool)
                    and isinstance(right, int) and not isinstance(right, bool)
                    and asked >= 0 and right >= 0):
                clean[str(cat)] = {"asked": asked, "right": right}
    return clean


def save_stats(stats: dict[str, dict[str, int]]) -> None:
    """Persist the learning statistics so the dashboard survives between
    launches.  Only well-formed entries are written back."""
    clean = {
        str(cat): {"asked": int(entry["asked"]), "right": int(entry["right"])}
        for cat, entry in stats.items()
        if isinstance(entry, dict) and "asked" in entry and "right" in entry
    }
    _update_config(stats=clean)


def initial_language() -> str:
    """The language to start in: the saved choice if there is one,
    otherwise the system-locale match, otherwise English (UK)."""
    return load_saved_language() or _pick(_system_tag())


def _windows_locale() -> str:
    """The user's default locale name, e.g. ``en-NZ`` (Windows only)."""
    try:
        import ctypes
        # 16 chars: extended names such as ``zh-Hans-CN`` reach ten, and a
        # too-small buffer would truncate them.
        buf = ctypes.create_unicode_buffer(16)
        # ``windll`` exists only on Windows (and typeshed gates it there);
        # getattr keeps both the runtime and the type checker honest.
        windll = getattr(ctypes, "windll", None)
        if windll is not None \
                and windll.kernel32.GetUserDefaultLocaleName(buf, 16):
            return buf.value
    except Exception:
        pass
    return ""


def _env_locale() -> str:
    """The first non-empty locale environment variable (POSIX-style)."""
    for var in ("LC_ALL", "LC_MESSAGES", "LANG"):
        value = os.environ.get(var, "")
        if value and value != "C":
            return value
    return ""


def _system_tag() -> str:
    tag = _windows_locale() or _env_locale()
    if not tag:
        try:
            import locale
            tag = locale.getlocale()[0] or ""
        except Exception:
            tag = ""
    return tag


def _pick(tag: str) -> str:
    """Map a locale tag to a supported language code, falling back to
    ``en-gb`` (English (UK)).  Plain ``en`` and ``en-NZ`` have no table of
    their own, so they resolve to the UK variant.

    A full tag (``en-GB``) is tried first so a regional variant can have
    its own table; otherwise the two-letter language is used.
    """
    if not tag:
        return "en-gb"
    full = re.sub(r"[-_.]", "-", tag).lower()
    for code in LANGUAGES:                    # full tags match case-insensitively
        if code.lower() == full:
            return code
    lang = full.split("-")[0]
    return lang if lang in LANGUAGES else "en-gb"


#: The active language code (e.g. ``"en-gb"``, ``"de"``): the saved
#: choice from a previous run if present, otherwise the system-locale
#: match.
LANGUAGE: str = initial_language()

#: The string table matching ``LANGUAGE``; always a complete table.
STRINGS: dict[str, str] = LANGUAGES[LANGUAGE]
