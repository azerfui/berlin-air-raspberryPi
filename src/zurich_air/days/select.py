"""Choose today's greeting, if any."""

from __future__ import annotations

from datetime import datetime

from zurich_air.config import Config
from zurich_air.days import Greeting


def greeting(config: Config, now: datetime) -> Greeting | None:
    """The greeting that replaces the title at *now*, or None on an ordinary day."""
    return None
