import dataclasses

from PIL import ImageChops

from zurich_air.cli import preview_scene
from zurich_air.config import Config, DisplayConfig
from zurich_air.data import synthetic
from zurich_air.days import Greeting
from zurich_air.pipeline import build_scene
from zurich_air.rendering import icons
from zurich_air.rendering.layout import ICON_GAP, ICON_SIZE, Layout
from zurich_air.rendering.renderer import Renderer

CONFIG = Config()
LAYOUT = Layout.for_size(400, 300)
NOW = synthetic.TIMESTAMP


def test_custom_title_in_the_header(recorded_text):
    config = Config(display=DisplayConfig(title="Winterthur · live air traffic"))
    Renderer(config).render(preview_scene("typical", config))
    title = next(d for d in recorded_text if d.module == "header" and d.align == "left")
    assert (title.text, title.x, title.baseline) == (
        "WINTERTHUR · LIVE AIR TRAFFIC",
        LAYOUT.margin,
        LAYOUT.header_baseline,
    )


def test_greeting_replaces_the_title(recorded_text):
    greeting = Greeting("FROHE WEIHNACHTEN", "tree")
    scene = dataclasses.replace(preview_scene("typical", CONFIG), greeting=greeting)
    image = Renderer(CONFIG).render(scene)
    header = [d for d in recorded_text if d.module == "header"]
    assert [d.text for d in header] == ["FROHE WEIHNACHTEN", "15:42"]
    assert header[0].x == LAYOUT.margin + ICON_SIZE + ICON_GAP
    assert header[0].baseline == LAYOUT.header_baseline
    box = (LAYOUT.margin, 11, LAYOUT.margin + ICON_SIZE, 11 + ICON_SIZE)
    drawn = ImageChops.invert(image.crop(box).convert("L")).convert("1")
    assert drawn.tobytes() == icons.icon_mask("tree").tobytes()


def test_greeting_shows_while_waiting(recorded_text):
    waiting = build_scene(None, None, CONFIG, NOW)
    scene = dataclasses.replace(waiting, greeting=Greeting("HAPPY NEW YEAR", "star"))
    Renderer(CONFIG).render(scene)
    assert "HAPPY NEW YEAR" in [d.text for d in recorded_text if d.module == "header"]
