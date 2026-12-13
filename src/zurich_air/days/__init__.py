"""Special days: the greetings the header shows on a calendar day (see select.py)."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Greeting:
    """A header text for today, and the icon drawn before it."""

    text: str  # upper case
    icon: str  # one of config.ICON_NAMES
