"""The header: title (or today's greeting and its icon) on the left, live dot and clock on
the right, a rule beneath."""

from __future__ import annotations

from PIL import Image, ImageDraw

from zurich_air.config import Config
from zurich_air.rendering import fit, formatting
from zurich_air.rendering.fonts import cap_height, draw_text, font
from zurich_air.rendering.icons import draw_icon
from zurich_air.rendering.layout import (
    ICON_GAP,
    ICON_SIZE,
    LIVE_DOT_GAP,
    LIVE_DOT_RADIUS,
    TITLE,
    TRACKING,
    Layout,
)
from zurich_air.rendering.scene import Scene
from zurich_air.rendering.symbols import BLACK, draw_dot


def draw_header(image: Image.Image, layout: Layout, config: Config, scene: Scene) -> None:
    draw = ImageDraw.Draw(image)
    fnt = font(TITLE, bold=True)
    if scene.greeting is None:
        draw_text(draw, layout.margin, layout.header_baseline, fit.title_text(config), fnt,
                  tracking=TRACKING)  # fmt: skip
    else:
        cap = cap_height(fnt)  # the icon is centred on the capitals
        draw_icon(image, layout.margin, layout.header_baseline - cap - (ICON_SIZE - cap) // 2,
                  scene.greeting.icon)  # fmt: skip
        draw_text(draw, layout.margin + ICON_SIZE + ICON_GAP, layout.header_baseline,
                  scene.greeting.text.upper(), fnt, tracking=TRACKING)  # fmt: skip

    right = layout.width - layout.margin
    when = scene.now or scene.updated_at
    if when is not None:
        clock = formatting.clock(when, config.location.timezone)
        width = draw_text(
            draw, right, layout.header_baseline, clock, fnt, tracking=TRACKING, align="right"
        )
        radius = LIVE_DOT_RADIUS
        cx = right - width - LIVE_DOT_GAP - radius
        cy = layout.header_baseline - cap_height(fnt) // 2
        draw_dot(draw, cx, cy, radius, filled=scene.status == "live")
    draw.line((layout.margin, layout.header_rule_y, right - 1, layout.header_rule_y), fill=BLACK)
