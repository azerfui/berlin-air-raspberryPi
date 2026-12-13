"""The footer: the airport line on the left, the data source (or since when no data) on the right.

The airport line (``LDG 14 · DEP 28 · 270° 8 KT G18 · 4 °C · QNH 1018``) is shortened from its
end when it does not fit.
"""

from __future__ import annotations

from PIL import ImageDraw

from zurich_air import i18n
from zurich_air.config import Config
from zurich_air.rendering import formatting
from zurich_air.rendering.fonts import Face, draw_text, fit_parts, font, text_width
from zurich_air.rendering.layout import FOOTER_GAP, SMALL, TRACKING, Layout
from zurich_air.rendering.scene import Scene
from zurich_air.rendering.symbols import BLACK


def draw_footer(draw: ImageDraw.ImageDraw, layout: Layout, config: Config, scene: Scene) -> None:
    right = layout.width - layout.margin
    draw.line((layout.margin, layout.footer_rule_y, right - 1, layout.footer_rule_y), fill=BLACK)
    status = footer_status(config, scene)
    if status is not None:
        text, fnt = status
        width = draw_text(
            draw, right, layout.footer_baseline, text, fnt, tracking=TRACKING, align="right"
        )
        right -= width + FOOTER_GAP
    regular = font(SMALL)
    room = right - layout.margin
    if scene.overhead is not None:
        route = scene.routes.get(scene.overhead.icao)
        lines = formatting.overhead_lines(scene.overhead, route, config.display.language)
        fitting = next((t for t in lines if text_width(t, regular, TRACKING) <= room), None)
        if fitting is not None:
            draw_text(
                draw, layout.margin, layout.footer_baseline, fitting, regular, tracking=TRACKING
            )
            return
    parts = formatting.airport_parts(scene.weather, scene.runways, config.display.altitude_units)
    line = fit_parts(parts, regular, room, TRACKING, formatting.SEPARATOR)
    if line:
        draw_text(draw, layout.margin, layout.footer_baseline, line, regular, tracking=TRACKING)


def footer_status(config: Config, scene: Scene) -> tuple[str, Face] | None:
    """The data source, or since when no data has arrived, and its face."""
    if scene.status != "live":
        language = config.display.language
        if scene.updated_at is None:
            text = i18n.text("no_data", language)
        else:
            clock = formatting.clock(scene.updated_at, config.location.timezone)
            text = i18n.text("no_data_since", language, time=clock)
        return text, font(SMALL, bold=True)
    if scene.source_label:
        return scene.source_label.upper(), font(SMALL)
    return None
