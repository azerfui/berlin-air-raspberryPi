"""The neutral screen a hardware display shows when the app stops.

An e-paper panel keeps its last picture without power, so a stopped device would show a
frozen "live" radar for weeks. This frame says plainly that it is switched off: the usual
header title (no clock, no live dot), an aeroplane, SWITCHED OFF and how to start again.
"""

from __future__ import annotations

from PIL import Image, ImageDraw

from zurich_air import i18n
from zurich_air.config import Config
from zurich_air.rendering.fonts import cap_height, draw_text, font, text_width
from zurich_air.rendering.header import draw_header
from zurich_air.rendering.layout import CALLSIGN, SMALL, TRACKING, Layout
from zurich_air.rendering.scene import Scene
from zurich_air.rendering.symbols import AIRLINER, WHITE, sprite

PLANE_LENGTH = 56  # px, nose to tail
PLANE_ANGLE = 90  # pointing right, away from the ground
TITLE_GAP = 22  # between the plane and the headline, and the headline and the small line
LINE_GAP = 18  # headline baseline to the small line's baseline


def render_off(config: Config) -> Image.Image:
    """The off screen as a 1-bit image of the display's size, in ``display.language``."""
    layout = Layout.for_size(config.display.width, config.display.height)
    image = Image.new("1", (layout.width, layout.height), WHITE)
    empty = Scene(aircraft=(), featured=(), updated_at=None, status="waiting")
    draw_header(image, layout, config, empty)  # no time: no clock and no dot
    draw = ImageDraw.Draw(image)

    language = config.display.language
    headline, small = font(CALLSIGN, bold=True), font(SMALL)
    big = cap_height(headline)
    plane = sprite(AIRLINER, PLANE_LENGTH, PLANE_ANGLE)
    block = plane.size + TITLE_GAP + big + LINE_GAP + cap_height(small)
    body_top, body_bottom = layout.header_rule_y + 1, layout.footer_rule_y
    top = body_top + (body_bottom - body_top - block) // 2
    centre = layout.width // 2

    plane.stamp(image, centre, top + plane.size // 2, halo=False)
    baseline = top + plane.size + TITLE_GAP + big
    for text, face, tracking, base in (
        (i18n.text("switched_off", language), headline, TRACKING + 1, baseline),
        (i18n.text("plug_in", language), small, TRACKING, baseline + LINE_GAP),
    ):
        width = text_width(text, face, tracking)
        draw_text(draw, centre - width // 2, base, text, face, tracking=tracking)
    return image
