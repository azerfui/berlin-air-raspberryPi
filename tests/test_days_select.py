import dataclasses
from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

import pytest

from zurich_air.config import Config, Countdown, DaysConfig, DayText, PersonalConfig, PersonalDay
from zurich_air.data import synthetic
from zurich_air.days import Greeting
from zurich_air.days.select import greeting, greetings_on
from zurich_air.pipeline import build_scene

CFG = Config(
    personal=PersonalConfig("Alex"),
    days=DaysConfig(
        calendars=("swiss",),
        personal=(
            PersonalDay("05-17", "Happy birthday, {name}", "cake"),
            PersonalDay("2026-12-24", "Welcome home", "gift"),
        ),
        countdowns=(
            Countdown(
                "2026-12-01", "2026-12-31", "{days} days to the party", "One day to the party"
            ),
        ),
    ),
)
ZRH = ZoneInfo("Europe/Zurich")


def test_yearly_entry_every_year():
    assert greetings_on(date(2027, 5, 17), CFG) == [
        Greeting("HAPPY BIRTHDAY, ALEX", "cake"),
        Greeting("HAPPY WHIT MONDAY", "sun"),  # the swiss calendar follows the personal day
    ]


def test_one_off_entry_only_on_its_date():
    assert Greeting("WELCOME HOME", "gift") in greetings_on(date(2026, 12, 24), CFG)
    assert Greeting("WELCOME HOME", "gift") not in greetings_on(date(2027, 12, 24), CFG)


def test_february_29_in_common_years():
    leap = Config(days=DaysConfig(personal=(PersonalDay("02-29", "Leap day", "star"),)))
    assert greetings_on(date(2027, 2, 28), leap) == [Greeting("LEAP DAY", "star")]
    assert greetings_on(date(2028, 2, 29), leap) == [Greeting("LEAP DAY", "star")]
    assert greetings_on(date(2028, 2, 28), leap) == []


def test_countdown_counts_down_and_stops_the_day_before():
    assert greetings_on(date(2026, 11, 30), CFG) == []
    assert greetings_on(date(2026, 12, 1), CFG) == [Greeting("30 DAYS TO THE PARTY", "star")]
    assert greetings_on(date(2026, 12, 30), CFG) == [Greeting("ONE DAY TO THE PARTY", "star")]
    assert greetings_on(date(2026, 12, 31), CFG) == [Greeting("HAPPY NEW YEAR'S EVE", "bell")]


def test_personal_first_then_countdowns_then_calendars():
    assert greetings_on(date(2026, 12, 24), CFG) == [
        Greeting("WELCOME HOME", "gift"),
        Greeting("7 DAYS TO THE PARTY", "star"),
        Greeting("HAPPY CHRISTMAS EVE", "tree"),
    ]


@pytest.mark.parametrize(
    ("hh_mm", "text"),
    [
        ("00:00", "WELCOME HOME"),
        ("00:15", "7 DAYS TO THE PARTY"),
        ("00:30", "HAPPY CHRISTMAS EVE"),
        ("00:45", "WELCOME HOME"),
        ("15:42", "HAPPY CHRISTMAS EVE"),
    ],
)
def test_alternates_every_15_minutes(hh_mm, text):
    h, m = map(int, hh_mm.split(":"))
    assert greeting(CFG, datetime(2026, 12, 24, h, m, tzinfo=ZRH)).text == text


def test_local_date_decides():
    now = datetime(2026, 12, 23, 23, 30, tzinfo=UTC)  # 00:30 in Zürich
    assert greeting(CFG, now).text == "HAPPY CHRISTMAS EVE"


def test_ordinary_days_have_no_greeting():
    assert greeting(Config(), datetime(2026, 12, 24, 12, 0, tzinfo=ZRH)) is None
    assert greeting(CFG, datetime(2026, 3, 3, 12, 0, tzinfo=ZRH)) is None


def test_every_scene_gets_the_greeting():
    scene = build_scene(None, None, CFG, synthetic.TIMESTAMP)
    assert scene.greeting == Greeting("HAPPY CHRISTMAS EVE", "tree")


def yearly(**years):
    return Config(
        days=DaysConfig(personal=(PersonalDay("09-12", "Anniversary", "rings", **years),))
    )


@pytest.mark.parametrize(
    ("year", "shown"),
    [(2029, False), (2030, True), (2035, True), (2040, True), (2041, False)],
)
def test_year_range_is_inclusive(year, shown):
    found = greetings_on(date(year, 9, 12), yearly(from_year=2030, until_year=2040))
    assert (found == [Greeting("ANNIVERSARY", "rings")]) is shown


def test_open_ended_year_ranges():
    assert greetings_on(date(2100, 9, 12), yearly(from_year=2030))
    assert not greetings_on(date(2029, 9, 12), yearly(from_year=2030))
    assert greetings_on(date(2020, 9, 12), yearly(until_year=2030))
    assert not greetings_on(date(2031, 9, 12), yearly(until_year=2030))
    assert greetings_on(date(1999, 9, 12), yearly())


def test_overridden_calendar_day_is_selected_with_the_name():
    config = Config(
        personal=PersonalConfig("Alex"),
        days=DaysConfig(calendars=("swiss",), texts={"christmas_day": DayText("Merry {name}")}),
    )
    assert greetings_on(date(2026, 12, 25), config) == [Greeting("MERRY ALEX", "tree")]


def yearly_countdown(target, days_before, **kw):
    countdown = Countdown("", target, "{days} days to the holidays", "One day to the holidays")
    return Config(
        days=DaysConfig(countdowns=(dataclasses.replace(countdown, days_before=days_before, **kw),))
    )


def test_yearly_countdown_shows_every_year_and_stops_the_day_before():
    cfg = yearly_countdown("07-14", 5)
    for year in (2026, 2027):
        assert greetings_on(date(year, 7, 8), cfg) == []
        assert greetings_on(date(year, 7, 9), cfg) == [Greeting("5 DAYS TO THE HOLIDAYS", "star")]
        assert greetings_on(date(year, 7, 12), cfg) == [Greeting("2 DAYS TO THE HOLIDAYS", "star")]
        assert greetings_on(date(year, 7, 13), cfg) == [Greeting("ONE DAY TO THE HOLIDAYS", "star")]
        assert greetings_on(date(year, 7, 14), cfg) == []


def test_yearly_countdown_crosses_new_year():
    cfg = yearly_countdown("01-02", 5)
    assert greetings_on(date(2026, 12, 27), cfg) == []
    assert greetings_on(date(2026, 12, 28), cfg) == [Greeting("5 DAYS TO THE HOLIDAYS", "star")]
    assert greetings_on(date(2027, 1, 1), cfg) == [Greeting("ONE DAY TO THE HOLIDAYS", "star")]
    assert greetings_on(date(2027, 1, 2), cfg) == []
    assert greetings_on(date(2027, 12, 28), cfg) == [Greeting("5 DAYS TO THE HOLIDAYS", "star")]


def test_yearly_countdown_to_february_29_follows_the_yearly_rule():
    cfg = yearly_countdown("02-29", 3)
    assert greetings_on(date(2028, 2, 26), cfg) == [Greeting("3 DAYS TO THE HOLIDAYS", "star")]
    assert greetings_on(date(2028, 2, 28), cfg) == [Greeting("ONE DAY TO THE HOLIDAYS", "star")]
    assert greetings_on(date(2028, 2, 29), cfg) == []
    assert greetings_on(date(2027, 2, 25), cfg) == [Greeting("3 DAYS TO THE HOLIDAYS", "star")]
    assert greetings_on(date(2027, 2, 27), cfg) == [Greeting("ONE DAY TO THE HOLIDAYS", "star")]
    assert greetings_on(date(2027, 2, 28), cfg) == []  # the target day itself, as in 2028


def jubilee(**kw):
    day = PersonalDay("05-17", "{years}. company jubilee", "star", **kw)
    return Config(days=DaysConfig(personal=(day,)))


def test_years_count_uses_the_shown_year():
    cfg = jubilee(since=2010)
    assert greetings_on(date(2027, 5, 17), cfg) == [Greeting("17. COMPANY JUBILEE", "star")]
    assert greetings_on(date(2011, 5, 17), cfg) == [Greeting("1. COMPANY JUBILEE", "star")]


def test_day_is_not_shown_before_the_first_year():
    cfg = jubilee(since=2027)
    assert greetings_on(date(2026, 5, 17), cfg) == []
    assert greetings_on(date(2027, 5, 17), cfg) == []  # zero years
    assert greetings_on(date(2028, 5, 17), cfg) == [Greeting("1. COMPANY JUBILEE", "star")]


def test_years_combine_with_the_year_range():
    cfg = jubilee(since=2010, from_year=2020, until_year=2022)
    assert greetings_on(date(2019, 5, 17), cfg) == []
    assert greetings_on(date(2020, 5, 17), cfg) == [Greeting("10. COMPANY JUBILEE", "star")]
    assert greetings_on(date(2023, 5, 17), cfg) == []
