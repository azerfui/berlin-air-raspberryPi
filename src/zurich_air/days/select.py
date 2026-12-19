"""Choose today's greeting, if any."""

from __future__ import annotations

from datetime import date, datetime
from zoneinfo import ZoneInfo

from zurich_air.config import Config, parse_day
from zurich_air.days import Greeting, dates
from zurich_air.days.calendars import calendar_days

ALTERNATE_EVERY_MIN = 15


def greetings_on(day: date, config: Config) -> list[Greeting]:
    """Every greeting for *day*: personal days, then countdowns, then each calendar."""
    name = config.personal.name
    found = []
    for entry in config.days.personal:
        year, month, dom = parse_day(entry.date)
        if year is None:
            if entry.from_year is not None and day.year < entry.from_year:
                continue
            if entry.until_year is not None and day.year > entry.until_year:
                continue
            if dates.yearly(day.year, month, dom) != day:
                continue
        elif date(year, month, dom) != day:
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
