import itertools
from datetime import date

import pytest

from zurich_air.days import dates


@pytest.mark.parametrize(
    ("year", "expected"),
    [
        (2024, (3, 31)), (2025, (4, 20)), (2026, (4, 5)), (2027, (3, 28)), (2028, (4, 16)),
        (2029, (4, 1)), (2030, (4, 21)), (2031, (4, 13)), (2032, (3, 28)), (2033, (4, 17)),
        (2034, (4, 9)), (2035, (3, 25)), (2038, (4, 25)), (2285, (3, 22)),
    ],
)  # fmt: skip
def test_easter(year, expected):
    assert dates.easter(year) == date(year, *expected)


@pytest.mark.parametrize(
    ("year", "first", "fourth"),
    [
        (2023, (12, 3), (12, 24)), (2026, (11, 29), (12, 20)), (2027, (11, 28), (12, 19)),
        (2028, (12, 3), (12, 24)), (2029, (12, 2), (12, 23)), (2030, (12, 1), (12, 22)),
        (2031, (11, 30), (12, 21)), (2032, (11, 28), (12, 19)), (2033, (11, 27), (12, 18)),
        (2034, (12, 3), (12, 24)), (2035, (12, 2), (12, 23)),
    ],
)  # fmt: skip
def test_advent(year, first, fourth):
    sundays = dates.advent_sundays(year)
    assert (sundays[0], sundays[3]) == (date(year, *first), date(year, *fourth))
    assert all((b - a).days == 7 for a, b in itertools.pairwise(sundays))
    assert sundays[3].weekday() == dates.SUNDAY and sundays[3] < date(year, 12, 25)


def test_fathers_day_is_the_first_sunday_of_june():
    days = [dates.nth_weekday(y, 6, dates.SUNDAY, 1) for y in range(2025, 2036)]
    assert [d.day for d in days] == [1, 7, 6, 4, 3, 2, 1, 6, 5, 4, 3]


@pytest.mark.parametrize(
    ("year", "expected"),
    [
        (2026, (4, 20)), (2027, (4, 19)), (2028, (4, 24)), (2029, (4, 16)), (2030, (4, 8)),
        (2031, (4, 21)), (2032, (4, 19)), (2033, (4, 25)), (2034, (4, 17)), (2035, (4, 16)),
    ],
)  # fmt: skip
def test_sechselaeuten(year, expected):
    # 2028 and 2033: the third Monday is Easter Monday, so a week later; 2030: it is the
    # Monday of Holy Week, so a week earlier
    assert dates.sechselaeuten(year) == date(year, *expected)


@pytest.mark.parametrize(
    ("year", "expected"),
    [(2014, (4, 28)), (2019, (4, 8)), (2022, (4, 25)), (2025, (4, 28))],
)
def test_sechselaeuten_past_dates(year, expected):
    assert dates.sechselaeuten(year) == date(year, *expected)


def test_sechselaeuten_override():
    assert dates.sechselaeuten(2027, ["2027-04-26"]) == date(2027, 4, 26)
    assert dates.sechselaeuten(2026, ["2027-04-26"]) == date(2026, 4, 20)


def test_yearly_moves_february_29_in_common_years():
    assert dates.yearly(2028, 2, 29) == date(2028, 2, 29)
    assert dates.yearly(2027, 2, 29) == date(2027, 2, 28)
    assert dates.yearly(2100, 2, 29) == date(2100, 2, 28)  # 2100 is not a leap year
    assert dates.yearly(2027, 5, 17) == date(2027, 5, 17)


# Local dates in Zurich (June: UTC+2, December: UTC+1), from the published solstice instants.
SOLSTICES = [
    (2024, 20, 21), (2025, 21, 21), (2026, 21, 21), (2027, 21, 22), (2028, 20, 21),
    (2029, 21, 21), (2030, 21, 21), (2031, 21, 22), (2032, 20, 21), (2033, 21, 21),
    (2034, 21, 21), (2035, 21, 22),
]  # fmt: skip


@pytest.mark.parametrize(("year", "june", "december"), SOLSTICES)
def test_solstices_in_zurich(year, june, december):
    assert dates.solstices(year, "Europe/Zurich") == (date(year, 6, june), date(year, 12, december))


def test_solstice_date_follows_the_time_zone():  # 2027-12-22 02:42 UTC
    assert dates.solstices(2027, "America/New_York")[1] == date(2027, 12, 21)


@pytest.mark.parametrize(
    ("zone", "year", "expected"),
    [
        ("Europe/Zurich", 2026, [(date(2026, 3, 29), True), (date(2026, 10, 25), False)]),
        ("Europe/Zurich", 2027, [(date(2027, 3, 28), True), (date(2027, 10, 31), False)]),
        ("Europe/Zurich", 2028, [(date(2028, 3, 26), True), (date(2028, 10, 29), False)]),
        ("Europe/Zurich", 2029, [(date(2029, 3, 25), True), (date(2029, 10, 28), False)]),
        ("Europe/Zurich", 2030, [(date(2030, 3, 31), True), (date(2030, 10, 27), False)]),
        ("Europe/Zurich", 2031, [(date(2031, 3, 30), True), (date(2031, 10, 26), False)]),
        ("Europe/Zurich", 2032, [(date(2032, 3, 28), True), (date(2032, 10, 31), False)]),
        ("Europe/Zurich", 2033, [(date(2033, 3, 27), True), (date(2033, 10, 30), False)]),
        ("Europe/Zurich", 2034, [(date(2034, 3, 26), True), (date(2034, 10, 29), False)]),
        ("Europe/Zurich", 2035, [(date(2035, 3, 25), True), (date(2035, 10, 28), False)]),
        ("America/New_York", 2026, [(date(2026, 3, 8), True), (date(2026, 11, 1), False)]),
        ("Asia/Tokyo", 2026, []),
    ],
)  # fmt: skip
def test_clock_changes(zone, year, expected):
    assert dates.clock_changes(year, zone) == expected


def test_clock_changes_in_the_southern_hemisphere():  # Sydney: forward in October
    assert dates.clock_changes(2026, "Australia/Sydney") == [
        (date(2026, 4, 5), False),
        (date(2026, 10, 4), True),
    ]
