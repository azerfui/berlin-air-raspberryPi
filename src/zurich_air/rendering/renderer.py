"""Compose the full 1-bit screen: header, radar, flight list and footer.

The pieces live in header.py, radar.py, flight_list.py and footer.py; the Scene they draw is
in scene.py (re-exported here, where it has always been imported from).
"""

from __future__ import annotations

from PIL import Image, ImageDraw

from zurich_air.config import Config
from zurich_air.rendering.flight_list import draw_flight_list
from zurich_air.rendering.footer import draw_footer
from zurich_air.rendering.header import draw_header
from zurich_air.rendering.layout import Layout
from zurich_air.rendering.radar import draw_radar
from zurich_air.rendering.scene import Scene
from zurich_air.rendering.symbols import WHITE

__all__ = ["Renderer", "Scene"]


class Renderer:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.layout = Layout.for_size(config.display.width, config.display.height)

    def render(self, scene: Scene) -> Image.Image:
        """Draw *scene* onto a new black-and-white image of the display's size."""
        image = Image.new("1", (self.layout.width, self.layout.height), WHITE)
        waiting = scene.status == "waiting"
        draw_header(image, self.layout, self.config, scene)
        draw_radar(
            image, self.layout, self.config, scene.aircraft, scene.featured, scene.trails,
            count=None if waiting else len(scene.aircraft),  # without data it would be a guess
        )  # fmt: skip
        draw_flight_list(
            image,
            self.layout.flight_list,
            scene.featured,
            self.config,
            scene.phases,
            routes=scene.routes,
            waiting=waiting,
        )
        draw_footer(ImageDraw.Draw(image), self.layout, self.config, scene)
        return image
