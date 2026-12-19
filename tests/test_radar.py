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


def empty_draw(config):
    image = Image.new("1", (LAYOUT.width, LAYOUT.height), 255)
    return image, draw_radar(image, LAYOUT, config, [], [], {}, count=0)


def overlaps(a, b):
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


def grown(rect, by):
    return rect[0] - by, rect[1] - by, rect[2] + by, rect[3] + by


def place_at(bearing, dist_km):
    lat, lon = destination(CONFIG.location.latitude, CONFIG.location.longitude, bearing, dist_km)
    return ("SPOT", lat, lon)


def aircraft_at_pixel(icao, x, y, track=90, **kwargs):
    k = LAYOUT.radar_radius / CONFIG.radar.range_km
    east, north = (x - LAYOUT.radar_cx) / k, (LAYOUT.radar_cy - y) / k
    bearing = math.degrees(math.atan2(east, north)) % 360
    lat, lon = destination(
        CONFIG.location.latitude, CONFIG.location.longitude, bearing, math.hypot(east, north)
    )
    return Aircraft(icao, lat, lon, track_deg=track, callsign=f"T{icao}", **kwargs)


def centre_of(rect):
    return (rect[0] + rect[2]) // 2, (rect[1] + rect[3]) // 2


WINTERTHUR = ("Winterthur", 47.4997, 8.7241)
RAPPERSWIL = ("Rapperswil", 47.2267, 8.8184)
BADEN = ("Baden", 47.4731, 8.3063)
EAST = place_at(100, 20)  # clear of the airport and the rim, in open scope


def test_no_places_means_none_drawn():
    _, result = empty_draw(CONFIG)
    assert result.places == []


def test_place_mark_is_a_hollow_square_at_its_point():
    image, result = empty_draw(with_places(EAST))
    (place,) = result.places
    x, y = centre_of(place.mark)
    assert place.mark == (x - 1, y - 1, x + 1, y + 1)
    ring = [(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx, dy) != (0, 0)]
    assert all(image.getpixel(p) == 0 for p in ring)


def test_name_takes_the_upper_right_on_an_empty_scope():
    _, result = empty_draw(with_places(EAST))
    (place,) = result.places
    label = place.label
    assert label is not None
    assert label[0] - place.mark[2] - 1 == 2  # a gap of two pixels
    assert place.mark[1] - label[3] - 1 == 2
    assert label[1] < place.mark[1]


def test_places_render_deterministically():
    config = with_places(WINTERTHUR, RAPPERSWIL, BADEN, EAST)
    first, _ = draw_with(config, cluster_scene())
    second, _ = draw_with(config, cluster_scene())
    assert first.tobytes() == second.tobytes()


def test_label_near_the_right_edge_goes_to_the_left():
    lat, lon = destination(CONFIG.location.latitude, CONFIG.location.longitude, 90, 52)
    _, result = empty_draw(with_places(("EAST", lat, lon)))
    (place,) = result.places
    assert place.label is not None
    assert place.label[2] < place.mark[0]


def test_close_places_do_not_overlap_labels_or_marks():
    lat, lon = destination(CONFIG.location.latitude, CONFIG.location.longitude, 60, 25)
    lat2, lon2 = destination(lat, lon, 0, 2)
    _, result = empty_draw(with_places(("ONE", lat, lon), ("TWO", lat2, lon2)))
    rects = [r for p in result.places for r in (p.mark, p.label) if r]
    for a, b in itertools.combinations(rects, 2):
        assert not overlaps(a, b)
    assert all(p.label is not None for p in result.places)


def test_label_is_dropped_when_nothing_fits_but_the_mark_stays():
    _, result = empty_draw(with_places(("ZRH", *AIRPORT)))
    (place,) = result.places
    assert place.label is None or not overlaps(place.label, result.airport.box)


def test_labels_avoid_landmarks_and_the_airport():
    _, result = empty_draw(with_places(WINTERTHUR, RAPPERSWIL, BADEN))
    for place in result.places:
        if place.label:
            assert not overlaps(place.label, result.airport.box)
            assert not any(overlaps(place.label, lm) for lm in result.landmarks)


def test_traffic_is_placed_as_without_places():
    scene = cluster_scene()
    _, plain = draw_with(CONFIG, scene)
    _, with_names = draw_with(with_places(WINTERTHUR, RAPPERSWIL, BADEN, EAST), scene)
    assert [b.box for b in with_names.badges] == [b.box for b in plain.badges]
    assert [b.leader for b in with_names.badges] == [b.leader for b in plain.badges]
    assert with_names.markers == plain.markers
    assert with_names.landmarks[:4] == plain.landmarks[:4]  # the airport code is a label


def test_labels_keep_off_all_traffic_and_each_other():
    scene = cluster_scene()
    _, result = draw_with(with_places(WINTERTHUR, RAPPERSWIL, BADEN, EAST), scene)
    labels = [p.label for p in result.places if p.label]
    code = result.landmarks[4:]  # the airport code, when it was placed
    for rect in (*(b.box for b in result.badges), *code):
        assert not any(overlaps(rect, label) for label in labels)
    for badge in result.badges:
        assert not any(overlaps((x, y, x, y), label) for x, y in badge.leader for label in labels)
    for marker in result.markers.values():
        assert not any(overlaps((*marker.centre, *marker.centre), label) for label in labels)
    for a, b in itertools.combinations(labels, 2):
        assert not overlaps(a, b)


def test_quiet_scene_keeps_names_where_they_are():
    config = with_places(EAST, RAPPERSWIL)
    _, quiet = empty_draw(config)
    _, elsewhere = draw_with(config, scene_of([near_airport("q1", 340, 30, 90)]))
    assert [p.label for p in quiet.places] == [p.label for p in elsewhere.places]


def test_aircraft_in_the_upper_right_sends_the_name_to_the_lower_right():
    config = with_places(EAST)
    mark = empty_draw(config)[1].places[0].mark
    upper_right = empty_draw(config)[1].places[0].label
    plane = aircraft_at_pixel("x1", *centre_of(upper_right))
    _, result = draw_with(config, scene_of([plane]))
    label = result.places[0].label
    assert label is not None
    assert label[0] > mark[2] and label[1] > mark[3]  # right of and below the mark


def test_trail_dots_alone_do_not_drop_a_name():
    config = with_places(EAST)
    mark = empty_draw(config)[1].places[0].mark
    label = empty_draw(config)[1].places[0].label
    y = centre_of(label)[1]
    plane = aircraft_at_pixel("x1", label[0] - 20, y, track=270)
    behind = aircraft_at_pixel("h", label[0] + 12, y)  # the trail runs back, into the label
    scene = Scene(
        aircraft=[plane],
        featured=[],
        trails={"x1": [(behind.lat, behind.lon)]},
        updated_at=synthetic.TIMESTAMP,
    )
    bare, _ = draw_with(CONFIG, scene)
    dots = bare.crop((label[0], label[1], label[2] + 1, label[3] + 1)).histogram()[0]
    assert dots > 0  # without places the trail does cross where the name will be
    _, result = draw_with(config, scene)
    placed = result.places[0].label
    assert placed == label  # the white box interrupts the dots; the name stays put
    assert placed[1] < mark[1]


def test_surrounded_name_is_left_out_but_the_mark_stays():
    from zurich_air.rendering.fonts import cap_height, font, text_width
    from zurich_air.rendering.layout import TINY
    from zurich_air.rendering.radar import _label_boxes

    config = with_places(EAST)
    mark = empty_draw(config)[1].places[0].mark
    fnt = font(TINY)
    boxes = _label_boxes(mark, text_width("SPOT", fnt, 1) + 1, cap_height(fnt) + 3)
    ring = [aircraft_at_pixel(f"s{i}", *centre_of(b)) for i, b in enumerate(boxes)]
    image, result = draw_with(config, scene_of([], ring))
    (place,) = result.places
    assert place.label is None
    x, y = centre_of(mark)
    assert image.getpixel((x - 1, y - 1)) == 0  # the square is there under the aircraft


def test_airport_code_never_touches_a_place_mark():
    config = with_places(WINTERTHUR, RAPPERSWIL, BADEN, EAST)
    for scene in (cluster_scene(), scene_of([])):
        _, result = draw_with(config, scene)
        code = result.landmarks[4:]
        for place in result.places:
            assert not any(overlaps(c, grown(place.mark, 3)) for c in code)
