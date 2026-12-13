"""The Scene: everything one frame shows."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from zurich_air.data.aircraft import Aircraft
from zurich_air.data.metar import Weather
from zurich_air.days import Greeting
from zurich_air.processing.phase import Phase
from zurich_air.processing.rotation import PinReason, RotationState
from zurich_air.processing.route_check import VerifiedRoute
from zurich_air.processing.runways import RunwayUse


@dataclass(frozen=True)
class Scene:
    """Everything one frame shows. The renderer draws exactly this and invents nothing."""

    aircraft: Sequence[Aircraft]  # plotted on the radar
    featured: Sequence[Aircraft]  # flight list, best first; numbered 1..n on the radar
    updated_at: datetime | None  # timezone-aware time the traffic data refers to, if any
    trails: Mapping[str, Sequence[tuple[float, float]]] = field(default_factory=dict)
    # "stale": old data, still drawn; "waiting": no usable data, an empty radar
    status: Literal["live", "stale", "waiting"] = "live"
    now: datetime | None = None  # clock in the header; defaults to updated_at
    source_label: str | None = None  # small data attribution in the footer, e.g. "ADSB.FI"
    phases: Mapping[str, Phase] = field(default_factory=dict)  # featured ICAO -> phase, if known
    # The airport line in the footer; each part may be missing.
    weather: Weather | None = None  # the airport's latest METAR, if recent enough
    runways: RunwayUse | None = None  # runways seen in use recently, if inferred
    routes: Mapping[str, VerifiedRoute] = field(default_factory=dict)  # featured ICAO -> route
    greeting: Greeting | None = None  # replaces the title for this frame
    overhead: Aircraft | None = None  # replaces the airport line for this frame
    pinned: Mapping[str, PinReason] = field(default_factory=dict)  # featured ICAO -> why pinned
    rotation: RotationState | None = None  # state after this frame; None when not rotating
