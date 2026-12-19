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
# Every entry has a stable id (see config.SPECIAL_DAY_IDS) that ``[days.texts]`` refers to.
_FIXED: dict[str, list[tuple[str, tuple[int, int], str, _Text]]] = {
    "swiss": [
        ("christmas_eve", (12, 24), "tree", ("HAPPY CHRISTMAS EVE", "SCHÖNEN HEILIGABEND")),
        ("christmas_day", (12, 25), "tree", ("MERRY CHRISTMAS", "FROHE WEIHNACHTEN")),
        ("st_stephens_day", (12, 26), "tree", ("HAPPY ST STEPHEN'S DAY", "SCHÖNEN STEPHANSTAG")),
        (
            "new_years_eve",
            (12, 31),
            "bell",
            ("HAPPY NEW YEAR'S EVE", "GUTEN RUTSCH INS NEUE JAHR"),
        ),
        ("new_years_day", (1, 1), "star", ("HAPPY NEW YEAR", "GUTES NEUES JAHR")),
        ("epiphany", (1, 6), "crown", ("HAPPY EPIPHANY", "SCHÖNEN DREIKÖNIGSTAG")),
        (
            "swiss_national_day",
            (8, 1),
            "swiss",
            ("HAPPY SWISS NATIONAL DAY", "ALLES GUTE ZUM NATIONALFEIERTAG"),
        ),
    ],
    "zurich": [
        ("samichlaus", (12, 6), "star", ("HAPPY ST NICHOLAS DAY", "SCHÖNEN SAMICHLAUSTAG")),
        ("berchtolds_day", (1, 2), "star", ("HAPPY BERCHTOLD'S DAY", "SCHÖNEN BERCHTOLDSTAG")),
        ("labour_day", (5, 1), "flower", ("HAPPY LABOUR DAY", "SCHÖNEN 1. MAI")),
    ],
}
_EASTER: list[tuple[str, int, str, _Text]] = [
    ("easter_sunday", 0, "egg", ("HAPPY EASTER", "FROHE OSTERN")),
    ("easter_monday", 1, "egg", ("HAPPY EASTER MONDAY", "SCHÖNEN OSTERMONTAG")),
    ("good_friday", -2, "candle", ("GOOD FRIDAY", "KARFREITAG")),
    ("ascension", 39, "sun", ("HAPPY ASCENSION DAY", "SCHÖNE AUFFAHRT")),
    ("whit_sunday", 49, "sun", ("HAPPY PENTECOST", "FROHE PFINGSTEN")),
    ("whit_monday", 50, "sun", ("HAPPY WHIT MONDAY", "SCHÖNEN PFINGSTMONTAG")),
]
_FATHERS_DAY: _Text = ("HAPPY FATHER'S DAY", "ALLES GUTE ZUM VATERTAG")
_MOTHERS_DAY: _Text = ("HAPPY MOTHER'S DAY", "ALLES GUTE ZUM MUTTERTAG")
_FEDERAL_FAST: _Text = ("HAPPY FEDERAL FAST DAY", "SCHÖNEN BETTAG")
_KNABENSCHIESSEN: _Text = ("KNABENSCHIESSEN TODAY", "HEUTE IST KNABENSCHIESSEN")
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
_SPRING: _Text = ("FIRST DAY OF SPRING", "FRÜHLINGSANFANG")
_AUTUMN: _Text = ("FIRST DAY OF AUTUMN", "HERBSTANFANG")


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


def calendar_entries(
    name: str, year: int, config: Config
) -> list[tuple[date, str | None, Greeting]]:
    """The days of calendar *name* in *year* as ``(date, id, built-in greeting)``, by date.

    The id is None for the aviation anniversaries, which cannot be overridden.
    """
    lang = 0 if config.display.language == "en" else 1
    days: list[tuple[date, str | None, Greeting]] = []

    def add(day: date, special_id: str, icon: str, texts: _Text) -> None:
        days.append((day, special_id, Greeting(texts[lang], icon)))

    if name in _FIXED:
        for special_id, (month, day), icon, texts in _FIXED[name]:
            add(date(year, month, day), special_id, icon, texts)
    if name == "swiss":
        easter = dates.easter(year)
        for special_id, offset, icon, texts in _EASTER:
            add(easter + timedelta(days=offset), special_id, icon, texts)
        add(dates.nth_weekday(year, 6, dates.SUNDAY, 1), "fathers_day", "heart", _FATHERS_DAY)
        add(dates.nth_weekday(year, 5, dates.SUNDAY, 2), "mothers_day", "flower", _MOTHERS_DAY)
        add(dates.nth_weekday(year, 9, dates.SUNDAY, 3), "federal_fast", "candle", _FEDERAL_FAST)
    elif name == "zurich":
        sechselaeuten = dates.sechselaeuten(year, config.days.sechselaeuten)
        add(sechselaeuten, "sechselaeuten", "bell", _SECHSELAEUTEN)
        add(dates.knabenschiessen(year), "knabenschiessen", "star", _KNABENSCHIESSEN)
        for number, (sunday, texts) in enumerate(
            zip(dates.advent_sundays(year), _ADVENT, strict=True), 1
        ):
            add(sunday, f"advent_{number}", "candle", texts)
    elif name == "seasons":
        for day, forward in dates.clock_changes(year, config.location.timezone):
            if forward:
                add(day, "summer_time_begins", "clock", _CLOCK_FORWARD)
            else:
                add(day, "summer_time_ends", "clock", _CLOCK_BACK)
        march, september = dates.equinoxes(year, config.location.timezone)
        if config.location.latitude < 0:  # spring starts in September
            add(march, "march_equinox", "leaf", _AUTUMN)
            add(september, "september_equinox", "flower", _SPRING)
        else:
            add(march, "march_equinox", "flower", _SPRING)
            add(september, "september_equinox", "leaf", _AUTUMN)
        june, december = dates.solstices(year, config.location.timezone)
        if config.location.latitude < 0:  # the longest day is in December
            add(june, "june_solstice", "moon", _SHORTEST)
            add(december, "december_solstice", "sun", _LONGEST)
        else:
            add(june, "june_solstice", "sun", _LONGEST)
            add(december, "december_solstice", "moon", _SHORTEST)
    elif name == "aviation":
        for a in load_anniversaries(ANNIVERSARY_FILE):
            if year >= a.year:
                text = a.text.format(years=year - a.year)
                days.append((dates.yearly(year, a.month, a.day), None, Greeting(text, a.icon)))
    return sorted(days, key=lambda entry: entry[0])


def calendar_days(name: str, year: int, config: Config) -> list[tuple[date, Greeting]]:
    """The days of calendar *name* in *year* with their greetings, in date order.

    A ``[days.texts]`` entry replaces the built-in text (and, if it sets one, the icon).
    """
    found = []
    for day, special_id, greeting in calendar_entries(name, year, config):
        override = config.days.texts.get(special_id) if special_id else None
        if override is not None:
            text = override.text.format(name=config.personal.name).upper()
            greeting = Greeting(text, override.icon or greeting.icon)
        found.append((day, greeting))
    return found
