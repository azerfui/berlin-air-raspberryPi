"""``zurich-air panel-test``: the first run on the device, step by step.

It shows (a) a full-refresh test frame, (b) a partial update that changes a counter
three times, (c) the typical scene and (d) the off screen, and prints the time of every
refresh and of the wait for BUSY.
"""

from __future__ import annotations

import time
from collections.abc import Callable

from PIL import Image, ImageDraw

from zurich_air.display.waveshare import WaveshareDisplay
from zurich_air.rendering.fonts import cap_height, draw_text, font, text_width
from zurich_air.rendering.layout import CALLSIGN, MARGIN, SMALL, TITLE, TRACKING
from zurich_air.rendering.symbols import BLACK, WHITE

MODEL = "WAVESHARE 4.2 INCH E-PAPER V2 · 400X300"
COUNTER_STEPS = 3
COUNTER_PAUSE_S = 2.0
BORDER = 3
CHECKER_CELL = 8
CHECKER_BAND = (60, 96)  # top and bottom of the band
COUNTER_BOX = (150, 190, 250, 230)  # left, top, right, bottom


def calibration_frame(counter: int = 0, size: tuple[int, int] = (400, 300)) -> Image.Image:
    """The panel-test frame: border, title, model, checkerboard band, a counter and the
    letters TL, TR, BL, BR in the corners, which show at a glance whether the picture is
    rotated or mirrored."""
    width, height = size
    image = Image.new("1", size, WHITE)
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, width - 1, height - 1), outline=BLACK, width=BORDER)
    big, small = font(CALLSIGN, bold=True), font(SMALL)
    centre = width // 2

    def centred(text: str, baseline: int, face, tracking: int = 0) -> None:
        left = centre - text_width(text, face, tracking) // 2
        draw_text(draw, left, baseline, text, face, tracking=tracking)

    centred("PANEL TEST", 44, big, TRACKING + 1)
    top, bottom = CHECKER_BAND
    for y in range(top, bottom, CHECKER_CELL):
        for x in range(MARGIN * 2, width - MARGIN * 2, CHECKER_CELL):
            if ((x - MARGIN * 2) // CHECKER_CELL + (y - top) // CHECKER_CELL) % 2 == 0:
                draw.rectangle((x, y, x + CHECKER_CELL - 1, y + CHECKER_CELL - 1), fill=BLACK)
    centred(MODEL, 128, font(TITLE))
    centred("CHECK THE CORNERS: TL IS TOP LEFT", 148, small, TRACKING)
    left, box_top, right, box_bottom = COUNTER_BOX
    draw.rectangle((left, box_top, right, box_bottom), outline=BLACK)
    centred(f"COUNT {counter}", (box_top + box_bottom + cap_height(big)) // 2, big, TRACKING)
    pad = BORDER + 6
    cap = cap_height(small)
    for label, x, base in (
        ("TL", pad, pad + cap),
        ("TR", width - pad - text_width("TR", small), pad + cap),
        ("BL", pad, height - pad),
        ("BR", width - pad - text_width("BR", small), height - pad),
    ):
        draw_text(draw, x, base, label, small)
    return image


def run_panel_test(
    display: WaveshareDisplay,
    typical: Image.Image,
    off: Image.Image,
    *,
    out: Callable[[str], None] = print,
    sleeper: Callable[[float], None] = time.sleep,
) -> None:
    """Drive *display* through the four steps, printing the timings with *out*."""

    def report(step: str) -> None:
        out(
            f"  {step}: {display.last_refresh_s:.2f} s in all, "
            f"{display.last_busy_s:.2f} s of it waiting for BUSY"
        )

    mode = "asleep" if display.sleep_between else "initialised (awake)"
    out(f"panel rests {mode} between updates (display.sleep_between_updates)")
    out("a) full refresh: test frame (the panel flashes)")
    display.show_final(calibration_frame(0))
    report("full refresh")
    out(f"b) partial refresh: the counter changes {COUNTER_STEPS} times, no flash")
    for count in range(1, COUNTER_STEPS + 1):
        sleeper(COUNTER_PAUSE_S)
        display.show(calibration_frame(count))
        report(f"partial refresh, COUNT {count}")
    out("c) the typical scene")
    sleeper(COUNTER_PAUSE_S)
    display.show(typical)
    report("partial refresh")
    out("d) the off screen (full refresh), as shown when the service stops")
    sleeper(COUNTER_PAUSE_S)
    display.show_final(off)
    report("full refresh")
    out('done: if all four looked right, set display.backend = "waveshare"')
