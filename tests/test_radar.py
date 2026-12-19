"""Badge placement: every number must point at exactly one aircraft, whatever the traffic."""

import dataclasses
import itertools
import math

import pytest
from PIL import Image, ImageDraw

from zurich_air.cli import preview_scene
from zurich_air.config import Config, Place
from zurich_air.data import synthetic
from zurich_air.data.aircraft import Aircraft
from zurich_air.processing.geo import destination
from zurich_air.rendering.layout import Layout
from zurich_air.rendering.radar import RadarPlot, draw_radar
from zurich_air.rendering.renderer import Scene

CONFIG = Config()
LAYOUT = Layout.for_size(CONFIG.display.width, CONFIG.display.height)
AIRPORT = (CONFIG.airport.latitude, CONFIG.airport.longitude)


def plot(scene: Scene) -> RadarPlot:
    image = Image.new("1", (LAYOUT.width, LAYOUT.height), 255)
    return draw_radar(
        image, LAYOUT, CONFIG, scene.aircraft, scene.featured, scene.trails,
        count=len(scene.aircraft),
    )  # fmt: skip


def near_airport(icao, bearing, dist_km, track, **kwargs):
    lat, lon = destination(*AIRPORT, bearing, dist_km)
    return Aircraft(icao, lat, lon, track_deg=track, callsign=f"T{icao}", **kwargs)


def scene_of(featured, others=()):
    return Scene(aircraft=[*featured, *others], featured=featured, updated_at=synthetic.TIMESTAMP)


def cluster_scene() -> Scene:
    """Night traffic as it really looks, only denser: all of it within 20 km of ZRH."""
    featured = [
        near_airport("a1", 160, 1, 335),  # landing
        near_airport("a2", 170, 8, 335),  # on final behind it
        near_airport("a3", 320, 6, 320),  # departing
        near_airport("a4", 135, 14, 300),
        near_airport("a5", 70, 7, 250),
        near_airport("a6", 235, 7, 20),
    ]
    others = [
        near_airport("b1", 190, 16, 335),
        near_airport("b2", 15, 10, 200),
        near_airport("b3", 275, 13, 70),
        near_airport("b4", 105, 18, 270),
        near_airport("b5", 350, 19, None),  # position only
    ]
    return scene_of(featured, others)


def rim_scene() -> Scene:
    """Traffic along the edge of the scope, right beside the range and the count."""
    centre = (CONFIG.location.latitude, CONFIG.location.longitude)

    def at(icao, bearing, dist_km, track):
        lat, lon = destination(*centre, bearing, dist_km)
        return Aircraft(icao, lat, lon, track_deg=track, callsign=f"R{icao}")

    featured = [
        at("r1", 180, 56, 90),  # just above the range label
        at("r2", 172, 57, 270),
        at("r3", 188, 54, 0),
        at("r4", 315, 57, 45),  # near the count in the top-left corner
        at("r5", 300, 56, 120),
        at("r6", 330, 55, 200),
    ]
    others = [at("s1", 176, 58, 180), at("s2", 184, 58, 180), at("s3", 320, 58, 140)]
    return scene_of(featured, others)


SCENES = {name: lambda name=name: preview_scene(name, CONFIG) for name in synthetic.SCENE_NAMES}
SCENES["cluster"] = cluster_scene
SCENES["rim"] = rim_scene


def pixels(rect):
    return {(x, y) for x in range(rect[0], rect[2] + 1) for y in range(rect[1], rect[3] + 1)}


def marker_pixels(marker, mask="shape"):
    image = getattr(marker.sprite, mask)
    ox, oy = marker.origin
    size = range(image.width)
    return {(ox + x, oy + y) for x in size for y in size if image.getpixel((x, y))}


def runway_pixels(airport):
    canvas = Image.new("1", (LAYOUT.width, LAYOUT.height), 0)
    for runway in airport.runways:
        ImageDraw.Draw(canvas).line(runway, fill=255)
    return {
        (x, y) for x in range(canvas.width) for y in range(canvas.height) if canvas.getpixel((x, y))
    }


@pytest.fixture(params=sorted(SCENES))
def placed(request):
    return plot(SCENES[request.param]())


def test_every_featured_aircraft_in_range_has_one_badge(placed):
    numbers = [b.number for b in placed.badges]
    assert numbers == sorted(set(numbers))
    assert {b.target for b in placed.badges} <= {m.centre for m in placed.markers.values()}


def test_badges_cover_no_marker_badge_or_landmark(placed):
    taken = set().union(*(marker_pixels(m) for m in placed.markers.values()))
    taken |= set().union(set(), *(pixels(r) for r in placed.landmarks))
    taken |= runway_pixels(placed.airport)
    for badge in placed.badges:
        box = pixels(badge.box)
        assert not box & taken, badge
        taken |= box


def test_badges_stay_inside_the_scope(placed):
    cx, cy, r = LAYOUT.radar_cx, LAYOUT.radar_cy, LAYOUT.radar_radius
    for badge in placed.badges:
        for x in (badge.box[0], badge.box[2]):
            for y in (badge.box[1], badge.box[3]):
                assert math.hypot(x - cx, y - cy) < r - 1, badge


def test_leaders_join_badge_and_marker_and_touch_nothing_else(placed):
    by_centre = {m.centre: m for m in placed.markers.values()}
    for badge in placed.badges:
        leader = badge.leader
        steps = [(b[0] - a[0], b[1] - a[1]) for a, b in itertools.pairwise(leader)]
        assert all(max(abs(dx), abs(dy)) == 1 for dx, dy in steps), "unbroken"
        assert len(set(steps)) <= 2, "straight, 45° or a regular 2:1 staircase"
        # It starts right outside its own marker's halo and ends next to its badge.
        (x0, y0), (x1, y1) = leader[0], leader[-1]
        own = by_centre[badge.target]
        assert min(max(abs(x0 - x), abs(y0 - y)) for x, y in marker_pixels(own, "halo")) == 1
        box = badge.box
        assert max(box[0] - x1, x1 - box[2], box[1] - y1, y1 - box[3]) == 1
        for marker in placed.markers.values():
            assert not set(leader) & marker_pixels(marker, "halo"), badge


def test_cluster_markers_do_not_overlap():
    """Guards the scene above: overlapping markers leave no clear spot for a leader."""
    centres = [m.centre for m in plot(cluster_scene()).markers.values()]
    for i, a in enumerate(centres):
        for b in centres[i + 1 :]:
            assert math.dist(a, b) >= 12


def test_pile_up_still_gets_every_badge_inside_the_scope():
    featured = [near_airport(f"p{i}", 0, 0.2 * i, 45 * i) for i in range(6)]
    placed = plot(scene_of(featured))
    assert [b.number for b in placed.badges] == [1, 2, 3, 4, 5, 6]
    for badge in placed.badges:
        others = [pixels(b.box) for b in placed.badges if b is not badge]
        assert not pixels(badge.box) & set().union(*others)


def test_range_and_count_are_landmarks():
    scene = rim_scene()
    placed = plot(scene)
    north, distance, _, count = placed.landmarks[:4]
    cx, cy, r = LAYOUT.radar_cx, LAYOUT.radar_cy, LAYOUT.radar_radius
    assert distance[1] < cy + r < distance[3]  # set into the bottom of the ring, like the N
    assert north[1] < cy - r < north[3]
    assert (count[0], count[1]) == (cx - r, cy - r - 1)  # the scope's top-left corner
    for x in (count[0], count[2]):
        for y in (count[1], count[3]):
            assert math.hypot(x - cx, y - cy) > r + 2, "the count stays off the ring"
    without = draw_radar(
        Image.new("1", (LAYOUT.width, LAYOUT.height), 255), LAYOUT, CONFIG,
        scene.aircraft, scene.featured, scene.trails,
    )  # fmt: skip
    assert count not in without.landmarks  # no count, no landmark (and no label)


def test_badges_keep_clear_of_the_range_and_the_count():
    placed = plot(rim_scene())
    assert len(placed.badges) == 6
    _, distance, _, count = placed.landmarks[:4]
    for badge in placed.badges:
        for label in (distance, count):
            assert not pixels(badge.box) & pixels(label), badge
            assert not set(badge.leader) & pixels(label), badge


def empty_radar():
    image = Image.new("1", (LAYOUT.width, LAYOUT.height), 255)
    return image, draw_radar(image, LAYOUT, CONFIG, [], [], {}, count=None)


def test_centre_is_a_ring_with_a_dot():
    image, _ = empty_radar()
    cx, cy = LAYOUT.radar_cx, LAYOUT.radar_cy
    assert image.getpixel((cx, cy)) == 0
    assert all(
        image.getpixel((cx + dx, cy + dy)) == 255
        for dx in (-1, 0, 1)
        for dy in (-1, 0, 1)
        if (dx, dy) != (0, 0)
    )
    assert all(
        image.getpixel((cx + dx, cy + dy)) == 0 for dx, dy in ((3, 0), (-3, 0), (0, 3), (0, -3))
    )
    assert all(image.getpixel((cx + dx, cy + dy)) == 255 for dx in (-3, 3) for dy in (-3, 3))


def test_centre_ring_is_a_landmark():
    _, plot = empty_radar()
    cx, cy = LAYOUT.radar_cx, LAYOUT.radar_cy
    assert plot.landmarks[2] == (cx - 3, cy - 3, cx + 3, cy + 3)


# --- places ------------------------------------------------------------------------------


def with_places(*places):
    radar = dataclasses.replace(CONFIG.radar, places=tuple(Place(*p) for p in places))
    return dataclasses.replace(CONFIG, radar=radar)


def draw_with(config, scene):
    image = Image.new("1", (LAYOUT.width, LAYOUT.height), 255)
    result = draw_radar(
        image, LAYOUT, config, scene.aircraft, scene.featured, scene.trails,
        count=len(scene.aircraft),
    )  # fmt: skip
    return image, result


WINTERTHUR = ("Winterthur", 47.4997, 8.7241)
RAPPERSWIL = ("Rapperswil", 47.2267, 8.8184)
BADEN = ("Baden", 47.4731, 8.3063)


def empty_draw(config):
    image = Image.new("1", (LAYOUT.width, LAYOUT.height), 255)
    return image, draw_radar(image, LAYOUT, config, [], [], {}, count=0)


def test_no_places_means_none_drawn():
    _, result = empty_draw(CONFIG)
    assert result.places == []


def test_place_mark_is_a_hollow_square_at_its_point():
    image, result = empty_draw(with_places(place_at(100, 20)))
    (place,) = result.places
    x, y = (place.mark[0] + place.mark[2]) // 2, (place.mark[1] + place.mark[3]) // 2
    assert place.mark == (x - 1, y - 1, x + 1, y + 1)
    ring = [(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx, dy) != (0, 0)]
    assert all(image.getpixel(p) == 0 for p in ring)
    assert place.label is not None and place.label[0] > x  # preferred side: right


def test_places_render_deterministically():
    config = with_places(WINTERTHUR, RAPPERSWIL, BADEN)
    first, _ = empty_draw(config)
    second, _ = empty_draw(config)
    assert first.tobytes() == second.tobytes()


def test_label_near_the_right_edge_flips_to_the_left():
    # Due east, near the rim of a 60 km scope: a label to the right would leave the scope.
    lat, lon = destination(CONFIG.location.latitude, CONFIG.location.longitude, 90, 52)
    _, result = empty_draw(with_places(("EAST", lat, lon)))
    (place,) = result.places
    assert place.label is not None
    assert place.label[2] < place.mark[0]


def test_close_places_do_not_overlap_labels():
    lat, lon = destination(CONFIG.location.latitude, CONFIG.location.longitude, 60, 25)
    lat2, lon2 = destination(lat, lon, 0, 2)
    _, result = empty_draw(with_places(("ONE", lat, lon), ("TWO", lat2, lon2)))
    rects = [r for p in result.places for r in (p.mark, p.label) if r]
    for a, b in itertools.combinations(rects, 2):
        assert a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1]


def test_label_is_dropped_when_nothing_fits():
    # On top of the airport glyph: no side is clear of it.
    _, result = empty_draw(with_places(("ZRH", *AIRPORT)))
    label = result.places[0].label
    assert label is None or not overlaps(label, result.airport.box)


def overlaps(a, b):
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


def test_labels_avoid_landmarks_and_the_airport_code():
    _, result = empty_draw(with_places(WINTERTHUR, RAPPERSWIL, BADEN))
    for place in result.places:
        if place.label:
            assert not overlaps(place.label, result.airport.box)
            assert not any(overlaps(place.label, lm) for lm in result.landmarks)


def test_traffic_is_placed_as_without_places():
    scene = cluster_scene()
    _, plain = draw_with(CONFIG, scene)
    _, with_names = draw_with(with_places(WINTERTHUR, RAPPERSWIL, BADEN), scene)
    assert [b.box for b in with_names.badges] == [b.box for b in plain.badges]
    assert [b.leader for b in with_names.badges] == [b.leader for b in plain.badges]
    assert with_names.landmarks[:-1] == plain.landmarks[:-1]  # the code may move aside
    assert with_names.markers == plain.markers


def test_names_keep_off_all_traffic():
    scene = cluster_scene()
    _, result = draw_with(with_places(WINTERTHUR, RAPPERSWIL, BADEN), scene)
    labels = [p.label for p in result.places if p.label]
    for rect in (*(b.box for b in result.badges), result.landmarks[-1]):
        assert not any(overlaps(rect, label) for label in labels)
    for marker in result.markers.values():
        x, y = marker.centre
        assert not any(overlaps((x, y, x, y), label) for label in labels)


def usual_label(config):
    return empty_draw(config)[1].places[0].label


def place_at(bearing, dist_km):
    lat, lon = destination(CONFIG.location.latitude, CONFIG.location.longitude, bearing, dist_km)
    return ("SPOT", lat, lon)


def test_quiet_scene_puts_names_on_usual_sides():
    config = with_places(place_at(100, 20), RAPPERSWIL)
    _, quiet = empty_draw(config)
    _, busy_elsewhere = draw_with(config, scene_of([near_airport("q1", 340, 30, 90)]))
    assert [p.label for p in quiet.places] == [p.label for p in busy_elsewhere.places]
    first = quiet.places[0]
    assert first.label is not None and first.label[0] > first.mark[2]  # right: the usual side
    assert quiet.places[1].label is not None


def test_name_moves_when_its_usual_side_is_crossed():
    config = with_places(place_at(120, 30))
    usual = usual_label(config)
    assert usual is not None
    cx, cy = (usual[0] + usual[2]) // 2, (usual[1] + usual[3]) // 2
    plane = _aircraft_at_pixel("x1", cx, cy)
    _, result = draw_with(config, scene_of([plane]))
    (place,) = result.places
    assert place.label is not None and place.label != usual


def _aircraft_at_pixel(icao, x, y):
    from zurich_air.processing.geo import destination as dest

    k = LAYOUT.radar_radius / CONFIG.radar.range_km
    east, north = (x - LAYOUT.radar_cx) / k, (LAYOUT.radar_cy - y) / k
    dist = math.hypot(east, north)
    bearing = math.degrees(math.atan2(east, north)) % 360
    lat, lon = dest(CONFIG.location.latitude, CONFIG.location.longitude, bearing, dist)
    return Aircraft(icao, lat, lon, track_deg=90, callsign=f"T{icao}")


def test_surrounded_name_is_left_out_but_the_mark_stays():
    config = with_places(place_at(120, 30))
    usual = usual_label(config)
    assert usual is not None
    mark = empty_draw(config)[1].places[0].mark
    x, y = (mark[0] + mark[2]) // 2, (mark[1] + mark[3]) // 2
    ring = [
        _aircraft_at_pixel(f"s{i}", x + dx, y + dy)
        for i, (dx, dy) in enumerate(
            [(35, 0), (-35, 0), (0, -6), (0, 6), (15, -6), (15, 6), (-15, -6), (-15, 6)]
        )
    ]
    image, result = draw_with(config, scene_of([], ring))
    (place,) = result.places
    assert place.label is None
    assert image.getpixel((x - 1, y - 1)) == 0 or any(
        image.getpixel((x + dx, y + dy)) == 0 for dx in (-1, 0, 1) for dy in (-1, 0, 1)
    )


def test_airport_code_never_touches_a_place_mark():
    config = with_places(WINTERTHUR, RAPPERSWIL, BADEN, place_at(100, 20))
    for scene in (cluster_scene(), scene_of([])):
        _, result = draw_with(config, scene)
        code = result.landmarks[-1]
        for place in result.places:
            grown = (
                place.mark[0] - 3,
                place.mark[1] - 3,
                place.mark[2] + 3,
                place.mark[3] + 3,
            )
            assert not overlaps(code, grown)


def test_airport_code_avoids_a_usual_name_when_a_side_is_free():
    _, plain = empty_draw(CONFIG)
    code = plain.landmarks[-1]
    # WINTERTHUR's usual name (right of its mark) lies on the code's preferred spot.
    config = with_places(WINTERTHUR)
    _, result = empty_draw(config)
    moved = result.landmarks[-1]
    assert moved != code
    label = result.places[0].label
    assert label is not None and not overlaps(moved, label)
