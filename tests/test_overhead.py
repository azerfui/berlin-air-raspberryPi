import dataclasses
from datetime import timedelta

import pytest

from zurich_air.config import Config
from zurich_air.data import synthetic
from zurich_air.data.aircraft import Aircraft
from zurich_air.pipeline import build_scene
from zurich_air.processing.geo import destination
from zurich_air.processing.overhead import overhead_aircraft
from zurich_air.processing.route_check import VerifiedRoute
from zurich_air.rendering import formatting

CONFIG = Config()


def near_centre(dist_km, altitude_ft=2000, icao="4b0f01", **kwargs):
    lat, lon = destination(CONFIG.location.latitude, CONFIG.location.longitude, 90, dist_km)
    return Aircraft(
        icao=icao,
        lat=lat,
        lon=lon,
        altitude_ft=altitude_ft,
        **{"callsign": "SWR318", "type_code": "BCS3", **kwargs},
    )


def test_closest_low_aircraft_is_overhead():
    pair = [near_centre(2.0, icao="a"), near_centre(1.0, icao="b")]
    assert overhead_aircraft(pair, CONFIG).icao == "b"


def test_ties_go_to_the_lower_icao():
    pair = [near_centre(1.0, icao="b"), near_centre(1.0, icao="a")]
    assert overhead_aircraft(pair, CONFIG).icao == "a"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"dist_km": 3.0},
        {"dist_km": 1.0, "altitude_ft": 10_000},
        {"dist_km": 1.0, "altitude_ft": None},
        {"dist_km": 1.0, "on_ground": True},
        {"dist_km": 1.0, "privacy": True},
        {"dist_km": 1.0, "callsign": None, "type_code": None},
    ],
    ids=["far", "high", "unknown-altitude", "ground", "privacy", "unidentified"],
)
def test_not_overhead(kwargs):
    assert overhead_aircraft([near_centre(**kwargs)], CONFIG) is None


def test_ceiling_is_in_metres():
    assert overhead_aircraft([near_centre(1.0, altitude_ft=9_800)], CONFIG) is not None  # 2987 m
    assert overhead_aircraft([near_centre(1.0, altitude_ft=9_900)], CONFIG) is None  # 3018 m


def test_zero_distance_turns_it_off():
    off = dataclasses.replace(CONFIG, radar=dataclasses.replace(CONFIG.radar, overhead_km=0.0))
    assert overhead_aircraft([near_centre(0.1)], off) is None


def test_overhead_lines():
    route = VerifiedRoute("LSZH", "EGLL", "departure")
    assert formatting.overhead_lines(near_centre(1.0), route, "en") == [
        "OVERHEAD: SWISS A220 → LHR",
        "OVERHEAD: SWISS A220",
        "OVERHEAD: SWISS",
    ]
    german = formatting.overhead_lines(near_centre(1.0), route, "de")
    assert german[0] == "ÜBER DEINEM HAUS: SWISS A220 → LHR"
    light = Aircraft(icao="4b0f02", lat=0, lon=0, callsign="HBCXB", type_code="C172")
    assert formatting.overhead_lines(light, None, "en")[0] == "OVERHEAD: HBCXB CESSNA"


def test_overhead_only_while_live():
    data = synthetic.scene("typical")
    extra = near_centre(1.0)
    live = dataclasses.replace(data.snapshot, aircraft=(*data.snapshot.aircraft, extra))
    assert build_scene(live, None, CONFIG, data.now).overhead.icao == extra.icao
    old = dataclasses.replace(live, timestamp=data.now - timedelta(minutes=11))
    assert build_scene(old, None, CONFIG, data.now).overhead is None
