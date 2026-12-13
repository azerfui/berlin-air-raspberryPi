from zurich_air.cli import preview_scene
from zurich_air.config import Config, DisplayConfig
from zurich_air.rendering.renderer import Renderer

GERMAN = Config(display=DisplayConfig(language="de"))


def test_stale_footer_in_german(footer):
    Renderer(GERMAN).render(preview_scene("stale", GERMAN))
    right = footer()[-1]
    assert right.text == "KEINE DATEN SEIT 15:31"
