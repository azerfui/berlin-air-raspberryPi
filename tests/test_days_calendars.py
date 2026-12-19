from datetime import date

import pytest

from zurich_air.config import (
    LANGUAGES,
    SPECIAL_DAY_IDS,
    Config,
    DaysConfig,
    DayText,
    DisplayConfig,
    LocationConfig,
    PersonalConfig,
)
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


def test_ids_are_unique_and_cover_every_builtin_day():
    seen = []
    for south in (False, True):
        location = LocationConfig(latitude=-33.87, timezone="Australia/Sydney") if south else None
        config = Config(location=location) if location else Config()
        for name in ("swiss", "zurich", "seasons"):
            for year in (2026, 2027):
                ids = [i for _, i, _ in calendars.calendar_entries(name, year, config)]
                assert len(ids) == len(set(ids))
                seen += ids
    assert set(seen) == set(SPECIAL_DAY_IDS)
    assert len(SPECIAL_DAY_IDS) == len(set(SPECIAL_DAY_IDS))
    assert all(i is None for _, i, _ in calendars.calendar_entries("aviation", 2026, Config()))


def overridden(**texts):
    return Config(
        personal=PersonalConfig("Alex"),
        days=DaysConfig(
            texts={k: DayText(*v) if isinstance(v, tuple) else DayText(v) for k, v in texts.items()}
        ),
    )


def test_override_replaces_text_and_keeps_icon_for_a_fixed_day():
    config = overridden(christmas_day="Merry Christmas, {name}")
    for language in LANGUAGES:
        config = Config(
            personal=config.personal,
            days=config.days,
            display=DisplayConfig(language=language),
        )
        entries = dict(calendar_days("swiss", 2026, config))
        assert entries[date(2026, 12, 25)] == Greeting("MERRY CHRISTMAS, ALEX", "tree")
        assert entries[date(2026, 12, 24)].text != "MERRY CHRISTMAS, ALEX"  # others untouched


def test_override_follows_a_movable_feast_and_can_change_the_icon():
    config = overridden(easter_sunday=("Happy Easter, {name}", "gift"))
    entries = dict(calendar_days("swiss", 2027, config))
    assert entries[date(2027, 3, 28)] == Greeting("HAPPY EASTER, ALEX", "gift")
    assert entries[date(2027, 3, 29)] == Greeting("HAPPY EASTER MONDAY", "egg")


def test_override_for_a_solstice_applies_in_either_hemisphere():
    config = Config(
        location=LocationConfig(latitude=-33.87, timezone="Australia/Sydney"),
        days=DaysConfig(texts={"june_solstice": DayText("Midwinter")}),
    )
    texts = [g.text for _, g in calendar_days("seasons", 2026, config)]
    assert "MIDWINTER" in texts
