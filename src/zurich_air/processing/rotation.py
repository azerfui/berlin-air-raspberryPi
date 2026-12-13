"""Rotate the flight-list rows that are not pinned, so every aircraft gets its turn."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from zurich_air.config import Config
from zurich_air.processing.ranking import Candidate

PinReason = Literal["emergency", "notable", "helicopter", "rescue", "military", "vintage"]
PIN_ORDER: tuple[PinReason, ...] = (
    "emergency",
    "notable",
    "helicopter",
    "rescue",
    "military",
    "vintage",
)


@dataclass(frozen=True)
class RotationState:
    window: int | None = None  # rotation window of the current rotating rows
    rows: tuple[str, ...] = ()  # their ICAO addresses, in display order
    last_shown: Mapping[str, float] = field(default_factory=dict)  # ICAO -> epoch s


def select_rows(
    candidates: Sequence[Candidate],
    config: Config,
    previous: Sequence[str],
    state: RotationState,
    now: datetime,
) -> tuple[list[Candidate], dict[str, PinReason], RotationState]:
    """The flight-list rows, why each pinned one is pinned, and the state after this frame."""
    return list(candidates[: config.aircraft.featured]), {}, state
