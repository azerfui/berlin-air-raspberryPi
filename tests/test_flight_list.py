from zurich_air.cli import preview_scene
from zurich_air.config import Config, DisplayConfig
from zurich_air.data import synthetic
from zurich_air.data.aircraft import Aircraft
from zurich_air.pipeline import build_scene
from zurich_air.rendering import flight_list
from zurich_air.rendering.layout import BADGE_W, LINE_GAP, Layout
from zurich_air.rendering.renderer import Renderer
from zurich_air.rendering.scene import Scene
from zurich_air.rendering.symbols import STAR_SIZE

GERMAN = Config(display=DisplayConfig(language="de"))
LAYOUT = Layout.for_size(400, 300)
NOW = synthetic.TIMESTAMP
CONFIG = Config()


def test_notes_in_german_fit_the_list(recorded_text):
    Renderer(GERMAN).render(build_scene(None, None, GERMAN, NOW))
    Renderer(GERMAN).render(preview_scene("empty", GERMAN))
    notes = [d for d in recorded_text if d.module == "flight_list"]
    assert [d.text for d in notes] == [
        "WARTEN AUF DATEN",
        "KEINE FLUGZEUGE",
        "im Umkreis von 60 km",
    ]
    assert all(d.width <= LAYOUT.flight_list.width for d in notes)


def test_aviation_words_stay_english(recorded_text):
    Renderer(GERMAN).render(preview_scene("degraded", GERMAN))
    texts = {d.text for d in recorded_text}
    assert "EMERGENCY" in texts and any(t.endswith(" AIRCRAFT") for t in texts)


def star_ink(image, box, baseline):
    second = baseline + LINE_GAP
    area = image.crop((box.left, second - STAR_SIZE, box.left + BADGE_W, second))
    return area.histogram()[0]  # black pixels


def test_notable_and_vintage_rows_get_a_star():
    scene = preview_scene("typical", CONFIG)  # UAE87 (A388), SWR8, EDW24, SAZ3 (EC45), SWR93D
    image = Renderer(CONFIG).render(scene)
    box = LAYOUT.flight_list
    inks = [star_ink(image, box, b) for b in flight_list.row_baselines(box, len(scene.featured))]
    assert inks[0] > 0 and inks[1:] == [0, 0, 0, 0]


def test_vintage_type_gets_a_star():
    ju = Aircraft(
        icao="4b0f03",
        lat=CONFIG.location.latitude + 0.05,
        lon=CONFIG.location.longitude,
        callsign="HBXJU",
        type_code="JU52",
        altitude_ft=3000,
    )
    scene = Scene(aircraft=[ju], featured=[ju], updated_at=NOW, now=NOW)
    image = Renderer(CONFIG).render(scene)
    box = LAYOUT.flight_list
    assert star_ink(image, box, flight_list.row_baselines(box, 1)[0]) > 0
