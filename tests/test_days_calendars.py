from datetime import date

import pytest

from zurich_air.config import LANGUAGES, Config, DaysConfig, DisplayConfig, LocationConfig
from zurich_air.days import Greeting, calendars
from zurich_air.days.calendars import calendar_days
from zurich_air.rendering import fit


def german(**days):
    return Config(display=DisplayConfig(language="de"), days=DaysConfig(**days))


def test_swiss_calendar_2026():
    entries = dict(calendar_days("swiss", 2026, Config()))
    assert entries[date(2026, 12, 24)] == Greeting("HAPPY CHRISTMAS EVE", "tree")
    assert entries[date(2026, 4, 6)] == Greeting("HAPPY EASTER MONDAY", "egg")
    assert entries[date(2026, 6, 7)] == Greeting("HAPPY FATHER'S DAY", "heart")
    swiss = dict(calendar_days("swiss", 2026, german()))
    assert swiss[date(2026, 8, 1)] == Greeting("ALLES GUTE ZUM NATIONALFEIERTAG", "swiss")


def test_zurich_calendar_uses_the_override():
    entries = dict(calendar_days("zurich", 2027, german(sechselaeuten=("2027-04-26",))))
    assert entries[date(2027, 4, 26)] == Greeting("SCHÖNES SECHSELÄUTEN", "bell")
    assert entries[date(2027, 12, 19)] == Greeting("VIERTER ADVENT", "candle")


def test_seasons_swap_south_of_the_equator():
    sydney = Config(
        location=LocationConfig(
            name="Sydney", latitude=-33.87, longitude=151.21, timezone="Australia/Sydney"
        )
    )
    june = next(g for d, g in calendar_days("seasons", 2026, sydney) if d.month == 6)
    assert june == Greeting("SHORTEST DAY OF THE YEAR", "moon")


def test_seasons_in_zurich_2026():
    assert calendar_days("seasons", 2026, Config()) == [
        (date(2026, 3, 29), Greeting("SUMMER TIME BEGINS", "clock")),
        (date(2026, 6, 21), Greeting("LONGEST DAY OF THE YEAR", "sun")),
        (date(2026, 10, 25), Greeting("SUMMER TIME ENDS", "clock")),
        (date(2026, 12, 21), Greeting("SHORTEST DAY OF THE YEAR", "moon")),
    ]


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("south", [False, True])
def test_every_builtin_text_fits_the_header(language, south):
    location = (
        LocationConfig(latitude=-33.87, timezone="Australia/Sydney") if south else LocationConfig()
    )
    config = Config(location=location, display=DisplayConfig(language=language))
    for name in ("swiss", "zurich", "seasons"):
        for year in (2026, 2027):
            for _, greeting in calendar_days(name, year, config):
                assert greeting.text == greeting.text.upper() and "ß" not in greeting.text
                assert fit.header_width(greeting.text, icon=True) <= fit.header_room(400), (
                    greeting.text
                )


ANNIVERSARY = (
    '[[anniversary]]\ndate = "12-17"\nyear = 1903\n'
    'text = "FIRST POWERED FLIGHT, {years} YEARS AGO"\nicon = "plane"\n'
    'source = "https://example.org/a"\n'
)


def aviation_file(tmp_path, monkeypatch, content):
    path = tmp_path / "aviation.toml"
    path.write_text(content)
    monkeypatch.setattr(calendars, "ANNIVERSARY_FILE", path)


def test_aviation_calendar_reads_the_data_file(tmp_path, monkeypatch):
    aviation_file(tmp_path, monkeypatch, ANNIVERSARY)
    assert calendar_days("aviation", 2026, german()) == [
        (date(2026, 12, 17), Greeting("FIRST POWERED FLIGHT, 123 YEARS AGO", "plane"))
    ]


def test_anniversary_on_february_29(tmp_path, monkeypatch):
    aviation_file(tmp_path, monkeypatch, ANNIVERSARY.replace("12-17", "02-29"))
    assert [d for d, _ in calendar_days("aviation", 2028, Config())] == [date(2028, 2, 29)]
    assert [d for d, _ in calendar_days("aviation", 2027, Config())] == [date(2027, 2, 28)]


def test_anniversary_is_not_shown_before_its_year(tmp_path, monkeypatch):
    aviation_file(tmp_path, monkeypatch, ANNIVERSARY)
    assert calendar_days("aviation", 1902, Config()) == []


def test_missing_data_file_means_no_anniversaries(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(calendars, "ANNIVERSARY_FILE", tmp_path / "missing.toml")
    assert calendar_days("aviation", 2026, Config()) == []
    assert calendar_days("aviation", 2027, Config()) == []
    assert "missing.toml" in caplog.text
    assert len(caplog.records) == 1


@pytest.mark.parametrize(
    "content",
    [
        ANNIVERSARY.replace("plane", "nonsense"),
        ANNIVERSARY.replace("12-17", "13-40"),
        "[[anniversary]\n",
        ANNIVERSARY.replace("{years} YEARS", "{year} YEARS"),
        ANNIVERSARY.replace("{years}", "{}"),
        ANNIVERSARY.replace("[[anniversary]]", "[[day]]"),
        "",
        ANNIVERSARY.replace("year = 1903", 'year = "1903"'),
        ANNIVERSARY.replace('icon = "plane"\n', ""),
    ],
)
def test_invalid_data_file_means_no_anniversaries(tmp_path, monkeypatch, caplog, content):
    aviation_file(tmp_path, monkeypatch, content)
    assert calendar_days("aviation", 2026, Config()) == []
    assert len(caplog.records) == 1


def test_source2_and_note_are_accepted(tmp_path, monkeypatch, caplog):
    aviation_file(
        tmp_path, monkeypatch, ANNIVERSARY + 'source2 = "https://example.org/b"\nnote = "x"\n'
    )
    assert len(calendar_days("aviation", 2026, Config())) == 1
    assert not caplog.records
