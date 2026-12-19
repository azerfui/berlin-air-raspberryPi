"""Choose today's greeting, if any."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

from zurich_air.config import Config, Countdown, PersonalDay, parse_day
from zurich_air.days import Greeting, dates
from zurich_air.days.calendars import calendar_days

ALTERNATE_EVERY_MIN = 15


def personal_date(entry: PersonalDay, year: int) -> date | None:
    """The day *entry* falls on in *year*, or None when it does not (a yearly day outside its
    from_year/until_year, or before the first anniversary of its ``since``). A one-off date is
    the same whatever the year."""
    fixed, month, dom = parse_day(entry.date)
    if fixed is not None:
        return date(fixed, month, dom)
    if entry.from_year is not None and year < entry.from_year:
        return None
    if entry.until_year is not None and year > entry.until_year:
        return None
    if entry.since is not None and year - entry.since < 1:
        return None
    return dates.yearly(year, month, dom)


def countdown_span(countdown: Countdown, year: int) -> tuple[date, date]:
    """The first day shown and the target of *countdown*; a yearly one is the one whose target
    falls in *year* (it may start in the year before). A full-date countdown is the same
    whatever the year."""
    fixed, month, dom = parse_day(countdown.target)
    if fixed is not None:
        return _full_date(countdown.start), date(fixed, month, dom)
    target = dates.yearly(year, month, dom)
    return target - timedelta(days=countdown.days_before or 0), target


def greetings_on(day: date, config: Config) -> list[Greeting]:
    """Every greeting for *day*: personal days, then countdowns, then each calendar."""
    name = config.personal.name
    found = []
    for entry in config.days.personal:
        if personal_date(entry, day.year) != day:
            continue
        text = entry.text.format(name=name, years=day.year - (entry.since or 0))
        found.append(Greeting(text.upper(), entry.icon))
    for countdown in config.days.countdowns:
        for year in (day.year, day.year + 1):  # a yearly one may run into the new year
            start, target = countdown_span(countdown, year)
            if start <= day < target:
                break
        else:
            continue
        left = (target - day).days
        text = countdown.text_one if left == 1 and countdown.text_one else countdown.text
        found.append(Greeting(text.format(days=left, name=name).upper(), countdown.icon))
    for calendar in config.days.calendars:
        found.extend(g for d, g in calendar_days(calendar, day.year, config) if d == day)
    return found


def _full_date(text: str) -> date:
    year, month, day = parse_day(text)
    return date(year or 0, month, day)


def greeting(config: Config, now: datetime) -> Greeting | None:
    """The greeting that replaces the title at *now*, or None on an ordinary day.

    Several greetings on one day take turns every ALTERNATE_EVERY_MIN minutes.
    """
    local = now.astimezone(ZoneInfo(config.location.timezone))
    entries = greetings_on(local.date(), config)
    if not entries:
        return None
    slot = (local.hour * 60 + local.minute) // ALTERNATE_EVERY_MIN
    return entries[slot % len(entries)]
