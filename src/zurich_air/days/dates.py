"""Computed calendar dates: Easter, Advent, equinoxes, solstices, clock changes (no config)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, date, datetime, timedelta
from zoneinfo import ZoneInfo

MONDAY, SATURDAY, SUNDAY = 0, 5, 6

# Meeus, Astronomical Algorithms, 2nd ed., ch. 27: mean JDE of the equinoxes and solstices
# (table 27.B, valid for years 1000 to 3000) as polynomials in Y = (year - 2000) / 1000,
# by month: March and September equinox, June and December solstice.
_JDE0 = {
    3: (2451623.80984, 365242.37404, 0.05169, -0.00411, -0.00057),
    9: (2451810.21715, 365242.01767, -0.11575, 0.00337, 0.00078),
    6: (2451716.56767, 365241.62603, 0.00325, 0.00888, -0.00030),
    12: (2451900.05952, 365242.74049, -0.06223, -0.00823, 0.00032),
}
# Periodic terms (table 27.C): amplitude A, angle B in degrees, rate C in degrees per century.
_TERMS = (
    (485, 324.96, 1934.136),
    (203, 337.23, 32964.467),
    (199, 342.08, 20.186),
    (182, 27.85, 445267.112),
    (156, 73.14, 45036.886),
    (136, 171.52, 22518.443),
    (77, 222.54, 65928.934),
    (74, 296.72, 3034.906),
    (70, 243.58, 9037.513),
    (58, 119.81, 33718.147),
    (52, 297.17, 150.678),
    (50, 21.02, 2281.226),
    (45, 247.54, 29929.562),
    (44, 325.15, 31555.956),
    (29, 60.93, 4443.417),
    (18, 155.12, 67555.328),
    (17, 288.79, 4562.452),
    (16, 198.04, 62894.029),
    (14, 199.76, 31436.921),
    (12, 95.39, 14577.848),
    (12, 287.11, 31931.756),
    (12, 320.81, 34777.259),
    (9, 227.73, 1222.114),
    (8, 15.45, 16859.074),
)
_DELTA_T_S = 69  # TT - UTC around 2026, seconds (it drifts by about a second a year)
_UNIX_EPOCH_JD = 2440587.5


def easter(year: int) -> date:
    """Easter Sunday (anonymous Gregorian algorithm)."""
    a, b, c = year % 19, year // 100, year % 100
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    el = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * el) // 451
    month, day = divmod(h + el - 7 * m + 114, 31)
    return date(year, month, day + 1)


def nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """The *n*-th (1 = first) *weekday* (0 = Monday) of the month."""
    first = date(year, month, 1)
    return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))


def advent_sundays(year: int) -> tuple[date, date, date, date]:
    """The four Sundays of Advent; the fourth is the last Sunday before 25 December."""
    christmas = date(year, 12, 25)
    fourth = christmas - timedelta(days=(christmas.weekday() - SUNDAY) % 7 or 7)
    first, second, third = (fourth - timedelta(days=7 * k) for k in (3, 2, 1))
    return first, second, third, fourth


def sechselaeuten(year: int, overrides: Sequence[str] = ()) -> date:
    """Sechseläuten: the third Monday of April.

    If that Monday is Easter Monday the festival is a week later; if it is the Monday of Holy
    Week it is a week earlier (2014: 28 Apr, 2019: 8 Apr, 2022: 25 Apr). The organisers can
    deviate from this rule, which is what an entry of *overrides* (``"YYYY-MM-DD"``) in *year*
    is for: it replaces the computed date.
    """
    for entry in overrides:
        if entry.startswith(f"{year:04d}-"):
            return date.fromisoformat(entry)
    day = nth_weekday(year, 4, MONDAY, 3)
    sunday = easter(year)
    if day == sunday + timedelta(days=1):
        return day + timedelta(days=7)
    if day == sunday - timedelta(days=6):
        return day - timedelta(days=7)
    return day


def yearly(year: int, month: int, day: int) -> date:
    """*month*/*day* in *year*; 29 February falls on 28 February in a common year."""
    if (month, day) == (2, 29) and not _is_leap(year):
        return date(year, 2, 28)
    return date(year, month, day)


def _is_leap(year: int) -> bool:
    return year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)


def season_utc(year: int, month: int) -> datetime:
    """The instant (UTC) of the equinox or solstice of *month* (3, 6, 9 or 12) in *year*."""
    y = (year - 2000) / 1000
    jde0 = sum(c * y**i for i, c in enumerate(_JDE0[month]))
    t = (jde0 - 2451545.0) / 36525
    w = math.radians(35999.373 * t - 2.47)
    dlam = 1 + 0.0334 * math.cos(w) + 0.0007 * math.cos(2 * w)
    s = sum(a * math.cos(math.radians(b + c * t)) for a, b, c in _TERMS)
    jde = jde0 + 0.00001 * s / dlam
    return datetime(1970, 1, 1, tzinfo=UTC) + timedelta(
        days=jde - _UNIX_EPOCH_JD, seconds=-_DELTA_T_S
    )


def solstices(year: int, timezone: str) -> tuple[date, date]:
    """Local dates of the June and December solstices in *timezone*."""
    zone = ZoneInfo(timezone)
    june, december = (season_utc(year, m).astimezone(zone).date() for m in (6, 12))
    return june, december


def equinoxes(year: int, timezone: str) -> tuple[date, date]:
    """Local dates of the March and September equinoxes in *timezone*."""
    zone = ZoneInfo(timezone)
    march, september = (season_utc(year, m).astimezone(zone).date() for m in (3, 9))
    return march, september


def knabenschiessen(year: int) -> date:
    """Knabenschiessen: the Monday after the second Saturday of September."""
    return nth_weekday(year, 9, SATURDAY, 2) + timedelta(days=2)


def clock_changes(year: int, timezone: str) -> list[tuple[date, bool]]:
    """Days whose noon UTC offset differs from the previous day's; True = clocks forward."""
    zone = ZoneInfo(timezone)

    def offset(day: date) -> timedelta:
        return datetime(day.year, day.month, day.day, 12, tzinfo=zone).utcoffset() or timedelta()

    changes = []
    day = date(year, 1, 1)
    while day.year == year:
        before, after = offset(day - timedelta(days=1)), offset(day)
        if after != before:
            changes.append((day, after > before))
        day += timedelta(days=1)
    return changes
