"""The header: title on the left, live dot and clock on the right, a rule beneath."""

from __future__ import annotations

from PIL import Image, ImageDraw

from zurich_air.config import Config
from zurich_air.rendering import fit, formatting
from zurich_air.rendering.fonts import cap_height, draw_text, font
from zurich_air.rendering.layout import TITLE, TRACKING, Layout
from zurich_air.rendering.scene import Scene
from zurich_air.rendering.symbols import BLACK, draw_dot


def draw_header(image: Image.Image, layout: Layout, config: Config, scene: Scene) -> None:
    draw = ImageDraw.Draw(image)
    fnt = font(TITLE, bold=True)
    draw_text(draw, layout.margin, layout.header_baseline, fit.title_text(config), fnt,
              tracking=TRACKING)  # fmt: skip

    right = layout.width - layout.margin
    when = scene.now or scene.updated_at
    if when is not None:
        clock = formatting.clock(when, config.location.timezone)
        width = draw_text(
            draw, right, layout.header_baseline, clock, fnt, tracking=TRACKING, align="right"
        )
        radius = 3
        cx = right - width - 6 - radius
        cy = layout.header_baseline - cap_height(fnt) // 2
        draw_dot(draw, cx, cy, radius, filled=scene.status == "live")
    draw.line((layout.margin, layout.header_rule_y, right - 1, layout.header_rule_y), fill=BLACK)
