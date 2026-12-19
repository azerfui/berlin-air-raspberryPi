"""The header-fit rule: what fits in the header beside the clock.

A header text (the title, a greeting, a countdown) fits when
``header_width(text, icon=...) <= header_room(width)``. The same rule decides at load time
(an over-long text in the configuration is an error that names its key) and when a
built-in greeting is chosen, so a text is never clipped or crowded against the clock.
"""

from __future__ import annotations

from datetime import date
from functools import cache
from typing import TYPE_CHECKING

from zurich_air.rendering import fonts
from zurich_air.rendering.formatting import SEPARATOR
from zurich_air.rendering.layout import (
    HEADER_GAP,
    ICON_GAP,
    ICON_SIZE,
    LIVE_DOT_GAP,
    LIVE_DOT_RADIUS,
    MARGIN,
    TITLE,
    TRACKING,
)

if TYPE_CHECKING:
    from zurich_air.config import Config


def _face() -> fonts.Face:
    return fonts.font(TITLE, bold=True)


def title_text(config: Config) -> str:
    """The header title: ``display.title``, else the location and ``LIVE AIR TRAFFIC``."""
    title = config.display.title or f"{config.location.name}{SEPARATOR}LIVE AIR TRAFFIC"
    return title.upper()


@cache
def clock_width() -> int:
    """The widest ``HH:MM`` of the day, so the room does not change with the time."""
    face = _face()
    return max(
        fonts.text_width(f"{hour:02d}:{minute:02d}", face, TRACKING)
        for hour in range(24)
        for minute in range(60)
    )


def header_room(width: int) -> int:
    """Pixels for the title, left of the live dot and the clock."""
    return width - 2 * MARGIN - clock_width() - LIVE_DOT_GAP - 2 * LIVE_DOT_RADIUS - HEADER_GAP


def header_width(text: str, *, icon: bool = False) -> int:
    """Width of *text* as the header draws it (upper case), plus its icon."""
    width = fonts.text_width(text.upper(), _face(), TRACKING)
    return width + ICON_SIZE + ICON_GAP if icon else width


def header_problem(text: str, width: int, *, icon: bool = False) -> str | None:
    """Why *text* does not fit a header of *width* px, or ``None`` if it does."""
    needed, room = header_width(text, icon=icon), header_room(width)
    if needed <= room:
        return None
    return (
        f"{text.upper()!r} is {needed} px wide; the header has room for {room} px beside the clock"
    )


def header_texts(config: Config) -> list[tuple[str, str, bool]]:
    """Every configured header text as ``(key, text, has_icon)``, in its widest form.

    Text is upper case. A countdown is measured at its longest, the first day it shows.
    """
    name = config.personal.name
    texts = [
        ("display.title" if config.display.title else "location.name", title_text(config), False)
    ]
    for i, day in enumerate(config.days.personal, 1):
        text = max(  # the widest two-digit {years}
            (day.text.format(name=name, years=years).upper() for years in range(10, 100)),
            key=header_width,
        )
        texts.append((f"days.personal[{i}].text", text, True))
    for special_id, override in config.days.texts.items():
        text = override.text.format(name=name).upper()
        texts.append((f"days.texts.{special_id}", text, True))
    for i, countdown in enumerate(config.days.countdowns, 1):
        longest = (
            countdown.days_before
            if countdown.days_before is not None
            else (date.fromisoformat(countdown.target) - date.fromisoformat(countdown.start)).days
        )
        key = f"days.countdowns[{i}]"
        texts.append((f"{key}.text", countdown.text.format(days=longest, name=name).upper(), True))
        if countdown.text_one:
            texts.append((f"{key}.text_one", countdown.text_one.format(name=name).upper(), True))
    return texts


def welcome_problems(config: Config) -> list[tuple[str, str]]:
    """``(key, problem)`` for each welcome-card text that does not fit; none without a card."""
    if config.welcome is None:
        return []
    from zurich_air.rendering import welcome  # here: welcome imports the config module

    return welcome.welcome_problems(config, config.welcome)


def problems(config: Config) -> list[tuple[str, str]]:
    """Every text that does not fit, as ``(key, problem)``."""
    found = []
    for key, text, icon in header_texts(config):
        problem = header_problem(text, config.display.width, icon=icon)
        if problem is not None:
            found.append((key, problem))
    return found + welcome_problems(config)
