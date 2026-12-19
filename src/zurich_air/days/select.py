"""Choose today's greeting, if any."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from zurich_air.config import Config, PersonalDay, parse_day
from zurich_air.days import Greeting, dates
from zurich_air.days.calendars import calendar_days

ALTERNATE_EVERY_MIN = 15


def personal_date(entry: PersonalDay, year: int) -> date | None:
    """The day *entry* falls on in *year*, or None when it does not (a yearly day outside its
    from_year/until_year). A one-off date is the same whatever the year."""
    fixed, month, dom = parse_day(entry.date)
    if fixed is not None:
        return date(fixed, month, dom)
    if entry.from_year is not None and year < entry.from_year:
        return None
    if entry.until_year is not None and year > entry.until_year:
        return None
    return dates.yearly(year, month, dom)


def greetings_on(day: date, config: Config) -> list[Greeting]:
    """Every greeting for *day*: personal days, then countdowns, then each calendar."""
    name = config.personal.name
    found = []
    for entry in config.days.personal:
        if personal_date(entry, day.year) != day:
            continue
        found.append(Greeting(entry.text.format(name=name).upper(), entry.icon))
    for countdown in config.days.countdowns:
        start, target = (_full_date(d) for d in (countdown.start, countdown.target))
        if start <= day < target:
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
