import dataclasses
from datetime import timedelta

from zurich_air.config import Config, RankingConfig
from zurich_air.data import synthetic
from zurich_air.data.aircraft import Aircraft, TrafficSnapshot
from zurich_air.pipeline import build_scene
from zurich_air.processing.filtering import visible_aircraft
from zurich_air.processing.ranking import rank, select_featured
from zurich_air.processing.rotation import FORGET_AFTER_S, RotationState, select_rows

ROTATE = Config(ranking=RankingConfig(rotate=True))
T = synthetic.TIMESTAMP  # 14:42:00 UTC: starts a 120 s window
DATA = synthetic.scene("typical")


def frame(seconds, before=None):
    now = T + timedelta(seconds=seconds)
    snapshot = dataclasses.replace(DATA.snapshot, timestamp=now)
    previous = [a.icao for a in before.featured] if before else ()
    return build_scene(
        snapshot, None, ROTATE, now, None, previous, rotation=before.rotation if before else None
    )


def labels(scene):
    return [a.label for a in scene.featured]


def test_rotate_off_is_todays_list():
    for name in synthetic.SCENE_NAMES:
        data = synthetic.scene(name)
        scene = build_scene(data.snapshot, None, Config(), data.now)
        today = select_featured(visible_aircraft(data.snapshot.aircraft, Config()), Config())
        assert [a.icao for a in scene.featured] == [a.icao for a in today]


def test_special_aircraft_are_pinned_first():
    scene = frame(0)
    icao = {a.label: a.icao for a in scene.aircraft}
    assert labels(scene) == ["UAE87", "SAZ3", "SWR8", "EDW24", "SWR93D"]
    assert dict(scene.pinned) == {icao["UAE87"]: "notable", icao["SAZ3"]: "helicopter"}


def test_rows_stay_for_the_whole_window():
    first = frame(0)
    assert labels(frame(60, first)) == labels(first)


def test_every_identified_aircraft_gets_its_turn():
    scenes = [frame(0)]
    for k in range(1, 6):
        scenes.append(frame(120 * k, scenes[-1]))
    assert [labels(s)[2:] for s in scenes] == [
        ["SWR8", "EDW24", "SWR93D"],
        ["OAW726", "DLH5LU", "HBCXB"],
        ["BAW8KN", "AUA57T", "ETD19"],
        ["QTR4CY", "EZS14QA", "AFR56GW"],
        ["WZZ1UA", "THY7HJ", "RYR4TR"],
        ["SWR8", "EDW24", "SWR93D"],
    ]


def test_a_row_that_leaves_is_refilled_at_once():
    first = frame(0)
    gone = next(a for a in DATA.snapshot.aircraft if a.label == "EDW24")
    snapshot = dataclasses.replace(
        DATA.snapshot,
        timestamp=T + timedelta(seconds=60),
        aircraft=tuple(a for a in DATA.snapshot.aircraft if a is not gone),
    )
    scene = build_scene(
        snapshot,
        None,
        ROTATE,
        T + timedelta(seconds=60),
        None,
        [a.icao for a in first.featured],
        rotation=first.rotation,
    )
    assert labels(scene) == ["UAE87", "SAZ3", "SWR8", "SWR93D", "OAW726"]


def test_a_new_special_aircraft_takes_a_rotating_row():
    first = frame(0)
    beluga = Aircraft(icao="4b0e00", lat=47.4, lon=8.5, callsign="BGA114C", type_code="A337")
    now = T + timedelta(seconds=60)
    snapshot = dataclasses.replace(
        DATA.snapshot, timestamp=now, aircraft=(*DATA.snapshot.aircraft, beluga)
    )
    scene = build_scene(
        snapshot,
        None,
        ROTATE,
        now,
        None,
        [a.icao for a in first.featured],
        rotation=first.rotation,
    )
    assert sorted(labels(scene)[:3]) == ["BGA114C", "SAZ3", "UAE87"]
    assert labels(scene)[3:] == ["SWR8", "EDW24"] and scene.pinned["4b0e00"] == "notable"


def test_unidentified_aircraft_never_rotate_in():
    data = synthetic.scene("degraded")
    scene, seen = None, set()
    for k in range(10):
        now = data.now + timedelta(seconds=120 * k)
        snapshot = dataclasses.replace(data.snapshot, timestamp=now)
        scene = build_scene(
            snapshot,
            None,
            ROTATE,
            now,
            None,
            [a.icao for a in scene.featured] if scene else (),
            rotation=scene.rotation if scene else None,
        )
        seen |= {a.icao for a in scene.featured if not a.callsign and not a.type_code}
        assert len(scene.featured) == len({a.icao for a in scene.featured}) <= 5
    assert seen == set()


def test_emergency_is_pinned_above_everything():
    data = synthetic.scene("degraded")
    scene = build_scene(data.snapshot, None, ROTATE, data.now)
    assert scene.featured[0].label == "SWR2RJ"
    assert scene.pinned[scene.featured[0].icao] == "emergency"


def test_more_pinned_than_rows():
    heavies = [
        Aircraft(
            icao=f"4b0e{i:02x}",
            lat=47.3 + i / 50,
            lon=8.5,
            callsign=f"UAE{i + 1}",
            type_code="A388",
            altitude_ft=20_000,
        )
        for i in range(7)
    ]
    snapshot = TrafficSnapshot(aircraft=tuple(heavies), timestamp=T, source="x")
    scene = build_scene(snapshot, None, ROTATE, T)
    assert len(scene.featured) == 5 and set(scene.pinned.values()) == {"notable"}
    assert len(scene.pinned) == 5


def test_fewer_identified_aircraft_than_rows():
    aircraft = (
        Aircraft(icao="4b0e01", lat=47.4, lon=8.5, callsign="SAZ5", type_code="EC35"),
        Aircraft(icao="4b0e02", lat=47.4, lon=8.6, callsign="SWR12", altitude_ft=9000),
        Aircraft(icao="4b0e03", lat=47.4, lon=8.4, type_code="C172", altitude_ft=4000),
        Aircraft(icao="4b0e04", lat=47.3, lon=8.5, altitude_ft=3000),
        Aircraft(icao="4b0e05", lat=47.5, lon=8.5, registration="HB-ABC", altitude_ft=3000),
    )
    snapshot = TrafficSnapshot(aircraft=aircraft, timestamp=T, source="x")
    scene = build_scene(snapshot, None, ROTATE, T)
    assert [a.icao for a in scene.featured][:1] == ["4b0e01"]
    assert dict(scene.pinned) == {"4b0e01": "helicopter"}
    assert sorted(scene.rotation.rows) == ["4b0e02", "4b0e03"] and len(scene.featured) == 3


def test_shown_rows_are_remembered_for_an_hour():
    candidates = rank(visible_aircraft(DATA.snapshot.aircraft, ROTATE), ROTATE)
    t = T.timestamp()
    old = RotationState(
        last_shown={"gone-long-ago": t - FORGET_AFTER_S, "gone-lately": t - FORGET_AFTER_S + 1}
    )
    rows, pinned, state = select_rows(candidates, ROTATE, (), old, T)
    assert state.window == int(t // ROTATE.ranking.rotate_every_s)
    assert state.rows == tuple(c.aircraft.icao for c in rows if c.aircraft.icao not in pinned)
    shown = {c.aircraft.icao: t for c in rows}  # pinned rows too
    assert dict(state.last_shown) == {"gone-lately": t - FORGET_AFTER_S + 1, **shown}
