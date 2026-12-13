from zurich_air.cli import preview_scene
from zurich_air.config import Config, DisplayConfig
from zurich_air.rendering.layout import Layout
from zurich_air.rendering.renderer import Renderer

LAYOUT = Layout.for_size(400, 300)


def test_custom_title_in_the_header(recorded_text):
    config = Config(display=DisplayConfig(title="Winterthur · live air traffic"))
    Renderer(config).render(preview_scene("typical", config))
    title = next(d for d in recorded_text if d.module == "header" and d.align == "left")
    assert (title.text, title.x, title.baseline) == (
        "WINTERTHUR · LIVE AIR TRAFFIC",
        LAYOUT.margin,
        LAYOUT.header_baseline,
    )
