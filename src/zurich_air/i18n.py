"""The words the screen says in the display language (``display.language``).

Only human-facing text is here. Aviation vocabulary (``ARR``, ``DEP``, ``EMERGENCY``,
``17 AIRCRAFT``, units) stays English in both languages. German uses Swiss spelling:
``ss``, never ``ß``.
"""

from __future__ import annotations

STRINGS: dict[str, dict[str, str]] = {
    "no_data": {"en": "NO DATA", "de": "KEINE DATEN"},
    "no_data_since": {"en": "NO DATA SINCE {time}", "de": "KEINE DATEN SEIT {time}"},
    "waiting_for_data": {"en": "WAITING FOR DATA", "de": "WARTEN AUF DATEN"},
    "no_aircraft": {"en": "NO AIRCRAFT", "de": "KEINE FLUGZEUGE"},
    "within": {"en": "within {distance}", "de": "im Umkreis von {distance}"},
    "switched_off": {"en": "SWITCHED OFF", "de": "AUSGESCHALTET"},
    "plug_in": {"en": "PLUG IN TO START AGAIN", "de": "EINSTECKEN, UND ES LÄUFT WIEDER"},
    "overhead": {"en": "OVERHEAD", "de": "ÜBER DEINEM HAUS"},
}


def text(key: str, language: str, **values: str) -> str:
    """The string *key* in *language*, with *values* filled in; an unknown key is a KeyError."""
    return STRINGS[key][language].format(**values)
