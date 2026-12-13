import re
import tomllib
from datetime import date
from pathlib import Path

import pytest

from zurich_air.config import ICON_NAMES, Config, placeholders
from zurich_air.days.calendars import calendar_days
from zurich_air.rendering import fit

ROOT = Path(__file__).resolve().parent.parent
DATA = tomllib.loads((ROOT / "src/zurich_air/assets/days/aviation.toml").read_text("utf-8"))[
    "anniversary"
]


def test_there_are_anniversaries():
    assert len(DATA) >= 1


@pytest.mark.parametrize("entry", DATA, ids=lambda e: e["text"])
def test_entry_is_complete_and_sourced(entry):
    assert {"date", "year", "text", "icon", "source"} <= set(entry) <= {
        "date", "year", "text", "icon", "source", "source2", "note",
    }  # fmt: skip
    assert entry["source"].startswith("https://")
    month, day = map(int, re.fullmatch(r"(\d{2})-(\d{2})", entry["date"]).groups())
    date(entry["year"], month, day)  # a real date in that year
    assert entry["year"] <= 2026 and entry["icon"] in ICON_NAMES
    plain = entry["text"].replace("{years}", "")
    assert plain == plain.upper() and placeholders(entry["text"]) <= {"years"}


@pytest.mark.parametrize("entry", DATA, ids=lambda e: e["text"])
def test_entry_fits_the_header_for_years_to_come(entry):
    for year in range(2026, 2100):
        text = entry["text"].format(years=year - entry["year"])
        assert fit.header_width(text, icon=True) <= fit.header_room(400), text


def test_no_fact_twice():
    keys = [(e["date"], e["year"]) for e in DATA]
    assert len(keys) == len(set(keys))


def test_the_calendar_reads_it():
    assert calendar_days("aviation", 2026, Config())  # Task 9's loader, real file
