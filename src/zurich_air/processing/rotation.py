"""Rotate the flight-list rows that are not pinned, so every aircraft gets its turn.

With ``ranking.rotate`` the list no longer just shows the highest-scoring aircraft:

* special aircraft are **pinned** and always keep a row: emergencies first, then notable
  types, helicopters, air rescue, military and vintage types (:data:`PIN_ORDER`); if
  there are more than rows, the first in that order win, ties by score;
* the **remaining rows rotate** through the other identified aircraft (with a callsign or
  a type code): in each window of ``ranking.rotate_every_s`` seconds of the clock the rows
  stay put, and at the next window the least recently shown aircraft take over, ties by
  score. A row whose aircraft leaves mid-window is refilled at once, the same way;
* aircraft with neither callsign nor type never rotate in: such a row says nothing.

The state carried from frame to frame (:class:`RotationState`) is the current window,
its rotating rows and when each aircraft was last shown; aircraft not shown for
:data:`FORGET_AFTER_S` are forgotten, so the state stays small.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

from zurich_air.config import Config
from zurich_air.data.aircraft import Aircraft
from zurich_air.data.reference import is_helicopter, is_notable_type, is_rescue, is_vintage_type
from zurich_air.processing.ranking import Candidate, keep_rows

PinReason = Literal["emergency", "notable", "helicopter", "rescue", "military", "vintage"]
PIN_ORDER: tuple[PinReason, ...] = (
    "emergency",
    "notable",
    "helicopter",
    "rescue",
    "military",
    "vintage",
)
FORGET_AFTER_S = 3600.0  # last-shown times older than this are dropped from the state


@dataclass(frozen=True)
class RotationState:
    window: int | None = None  # rotation window of the current rotating rows
    rows: tuple[str, ...] = ()  # their ICAO addresses, in display order
    last_shown: Mapping[str, float] = field(default_factory=dict)  # ICAO -> epoch s


def pin_reason(aircraft: Aircraft) -> PinReason | None:
    """Why *aircraft* keeps its row whatever the rotation: the first reason in
    :data:`PIN_ORDER` that applies, or None for an ordinary aircraft."""
    applies: dict[PinReason, bool] = {
        "emergency": aircraft.emergency,
        "notable": is_notable_type(aircraft.type_code),
        "helicopter": is_helicopter(aircraft),
        "rescue": is_rescue(aircraft),
        "military": aircraft.military,
        "vintage": is_vintage_type(aircraft.type_code),
    }
    return next((reason for reason in PIN_ORDER if applies[reason]), None)


def select_rows(
    candidates: Sequence[Candidate],
    config: Config,
    previous: Sequence[str],
    state: RotationState,
    now: datetime,
) -> tuple[list[Candidate], dict[str, PinReason], RotationState]:
    """The flight-list rows, why each pinned one is pinned, and the state after this frame.

    *candidates* are the ranked aircraft (see ``ranking.rank``), *previous* the ICAO
    addresses of the last frame's rows in display order, and *state* the rotation state
    after the last frame. The pinned rows come first, in the calm order of
    ``ranking.keep_rows``, then the rotating rows.
    """
    n = config.aircraft.featured
    t = now.timestamp()
    window = int(t // config.ranking.rotate_every_s)

    reasons = {c.aircraft.icao: r for c in candidates if (r := pin_reason(c.aircraft))}
    pinned = sorted(
        (c for c in candidates if c.aircraft.icao in reasons),
        key=lambda c: (PIN_ORDER.index(reasons[c.aircraft.icao]), c.sort_key),
    )[:n]
    pinned = keep_rows(pinned, previous)
    free = n - len(pinned)

    pool = {
        c.aircraft.icao: c
        for c in candidates
        if c.aircraft.icao not in reasons and (c.aircraft.callsign or c.aircraft.type_code)
    }
    kept = [pool[icao] for icao in state.rows if icao in pool] if window == state.window else []
    kept = kept[:free]
    staying = {c.aircraft.icao for c in kept}
    fill = sorted(
        (c for icao, c in pool.items() if icao not in staying),
        key=lambda c: (state.last_shown.get(c.aircraft.icao, -math.inf), c.sort_key),
    )
    rotating = kept + fill[: free - len(kept)]

    rows = pinned + rotating
    last_shown = {icao: s for icao, s in state.last_shown.items() if t - s < FORGET_AFTER_S}
    last_shown.update((c.aircraft.icao, t) for c in rows)
    new_state = RotationState(
        window=window,
        rows=tuple(c.aircraft.icao for c in rotating),
        last_shown=last_shown,
    )
    return rows, {c.aircraft.icao: reasons[c.aircraft.icao] for c in pinned}, new_state
