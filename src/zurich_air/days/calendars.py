"""The built-in calendars: which day gets which greeting."""

from __future__ import annotations

import functools
import logging
import tomllib
from dataclasses import dataclass
from datetime import date, timedelta
from importlib import resources
from importlib.resources.abc import Traversable
from pathlib import Path

from zurich_air.config import ICON_NAMES, Config, parse_day, placeholders
from zurich_air.days import Greeting, dates

log = logging.getLogger(__name__)

ANNIVERSARY_FILE: Traversable = resources.files("zurich_air") / "assets" / "days" / "aviation.toml"

# (en, de): fixed upper-case texts, German with Swiss spelling (no "ß").
_Text = tuple[str, str]
_FIXED: dict[str, list[tuple[tuple[int, int], str, _Text]]] = {
    "swiss": [
        ((12, 24), "tree", ("HAPPY CHRISTMAS EVE", "SCHÖNEN HEILIGABEND")),
        ((12, 25), "tree", ("MERRY CHRISTMAS", "FROHE WEIHNACHTEN")),
        ((12, 26), "tree", ("HAPPY ST STEPHEN'S DAY", "SCHÖNEN STEPHANSTAG")),
        ((12, 31), "bell", ("HAPPY NEW YEAR'S EVE", "GUTEN RUTSCH INS NEUE JAHR")),
        ((1, 1), "star", ("HAPPY NEW YEAR", "GUTES NEUES JAHR")),
        ((8, 1), "swiss", ("HAPPY SWISS NATIONAL DAY", "ALLES GUTE ZUM NATIONALFEIERTAG")),
    ],
    "zurich": [((12, 6), "star", ("HAPPY ST NICHOLAS DAY", "SCHÖNEN SAMICHLAUSTAG"))],
}
_EASTER: list[tuple[int, str, _Text]] = [
    (0, "egg", ("HAPPY EASTER", "FROHE OSTERN")),
    (1, "egg", ("HAPPY EASTER MONDAY", "SCHÖNEN OSTERMONTAG")),
]
_FATHERS_DAY: _Text = ("HAPPY FATHER'S DAY", "ALLES GUTE ZUM VATERTAG")
_SECHSELAEUTEN: _Text = ("HAPPY SECHSELÄUTEN", "SCHÖNES SECHSELÄUTEN")
_ADVENT: list[_Text] = [
    ("FIRST SUNDAY OF ADVENT", "ERSTER ADVENT"),
    ("SECOND SUNDAY OF ADVENT", "ZWEITER ADVENT"),
    ("THIRD SUNDAY OF ADVENT", "DRITTER ADVENT"),
    ("FOURTH SUNDAY OF ADVENT", "VIERTER ADVENT"),
]
_CLOCK_FORWARD: _Text = ("SUMMER TIME BEGINS", "BEGINN DER SOMMERZEIT")
_CLOCK_BACK: _Text = ("SUMMER TIME ENDS", "ENDE DER SOMMERZEIT")
_LONGEST: _Text = ("LONGEST DAY OF THE YEAR", "LÄNGSTER TAG DES JAHRES")
_SHORTEST: _Text = ("SHORTEST DAY OF THE YEAR", "KÜRZESTER TAG DES JAHRES")


@dataclass(frozen=True)
class Anniversary:
    month: int
    day: int
    year: int
    text: str  # upper case, may hold "{years}"
    icon: str
    source: str


def load_anniversaries(path: Traversable | Path = ANNIVERSARY_FILE) -> tuple[Anniversary, ...]:
    """The ``[[anniversary]]`` tables of *path*; a missing or invalid file logs one warning."""
    return _load(path)


@functools.lru_cache(maxsize=8)  # keyed on the path, so a bad file warns once, not per scene
def _load(path: Traversable | Path) -> tuple[Anniversary, ...]:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        if "anniversary" not in data:
            raise ValueError("no [[anniversary]] tables")
        found = []
        for table in data["anniversary"]:
            _, month, day = parse_day(table["date"])
            entry = Anniversary(
                month, day, table["year"], table["text"], table["icon"], table["source"]
            )
            if not (
                isinstance(entry.year, int)
                and isinstance(entry.text, str)
                and isinstance(entry.source, str)
                and entry.icon in ICON_NAMES
                and placeholders(entry.text) <= {"years"}
            ):
                raise ValueError(f"bad entry {table['date']}")
            found.append(entry)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        log.warning("no aviation anniversaries: cannot use %s: %s", path, exc)
        return ()
    return tuple(found)


def calendar_days(name: str, year: int, config: Config) -> list[tuple[date, Greeting]]:
    """The days of calendar *name* in *year* with their greetings, in date order."""
    lang = 0 if config.display.language == "en" else 1
    days: list[tuple[date, Greeting]] = []

    def add(day: date, icon: str, texts: _Text) -> None:
        days.append((day, Greeting(texts[lang], icon)))

    if name in _FIXED:
        for (month, day), icon, texts in _FIXED[name]:
            add(date(year, month, day), icon, texts)
    if name == "swiss":
        easter = dates.easter(year)
        for offset, icon, texts in _EASTER:
            add(easter + timedelta(days=offset), icon, texts)
        add(dates.nth_weekday(year, 6, dates.SUNDAY, 1), "heart", _FATHERS_DAY)
    elif name == "zurich":
        add(dates.sechselaeuten(year, config.days.sechselaeuten), "bell", _SECHSELAEUTEN)
        for sunday, texts in zip(dates.advent_sundays(year), _ADVENT, strict=True):
            add(sunday, "candle", texts)
    elif name == "seasons":
        for day, forward in dates.clock_changes(year, config.location.timezone):
            add(day, "clock", _CLOCK_FORWARD if forward else _CLOCK_BACK)
        june, december = dates.solstices(year, config.location.timezone)
        if config.location.latitude < 0:  # the longest day is in December
            add(june, "moon", _SHORTEST)
            add(december, "sun", _LONGEST)
        else:
            add(june, "sun", _LONGEST)
            add(december, "moon", _SHORTEST)
    elif name == "aviation":
        for a in load_anniversaries(ANNIVERSARY_FILE):
            if year >= a.year:
                text = a.text.format(years=year - a.year)
                days.append((dates.yearly(year, a.month, a.day), Greeting(text, a.icon)))
    return sorted(days, key=lambda entry: entry[0])
