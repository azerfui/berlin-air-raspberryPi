"""The aircraft passing right over the airport, named in the footer."""

from __future__ import annotations

from collections.abc import Sequence

from zurich_air.config import Config
from zurich_air.data.aircraft import Aircraft
from zurich_air.processing.geo import M_PER_FT, distance_km


def overhead_aircraft(aircraft: Sequence[Aircraft], config: Config) -> Aircraft | None:
    """The aircraft overhead, or None when there is none.

    The closest one within ``radar.overhead_km`` of the location (0 turns it off) that is
    known to be below ``radar.overhead_ceiling_m`` and in the air. An aircraft with a
    privacy address is never named, as it is never featured, and neither is one with
    neither callsign nor type (a bare address would read as noise). Ties go to the lower ICAO.
    """
    radar = config.radar
    if radar.overhead_km <= 0:
        return None
    here = config.location
    candidates = []
    for a in aircraft:
        if a.privacy or a.on_ground or a.altitude_ft is None:
            continue
        if not (a.callsign or a.type_code):
            continue
        if a.altitude_ft * M_PER_FT >= radar.overhead_ceiling_m:
            continue
        km = distance_km(here.latitude, here.longitude, a.lat, a.lon)
        if km <= radar.overhead_km:
            candidates.append((km, a.icao, a))
    return min(candidates, key=lambda c: c[:2])[2] if candidates else None
