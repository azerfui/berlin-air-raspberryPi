from zurich_air.cli import preview_scene
from zurich_air.config import Config, DisplayConfig
from zurich_air.data import synthetic
from zurich_air.pipeline import build_scene
from zurich_air.rendering.layout import Layout
from zurich_air.rendering.renderer import Renderer

GERMAN = Config(display=DisplayConfig(language="de"))
LAYOUT = Layout.for_size(400, 300)
NOW = synthetic.TIMESTAMP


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
