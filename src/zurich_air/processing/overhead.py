"""The aircraft passing right over the airport, named in the footer."""

from __future__ import annotations

from collections.abc import Sequence

from zurich_air.config import Config
from zurich_air.data.aircraft import Aircraft


def overhead_aircraft(aircraft: Sequence[Aircraft], config: Config) -> Aircraft | None:
    """The aircraft overhead, or None when there is none."""
    return None
