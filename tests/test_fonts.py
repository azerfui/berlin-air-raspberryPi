import itertools

import pytest
from PIL import Image, ImageDraw

from zurich_air.rendering.fonts import draw_text, font
from zurich_air.rendering.layout import CALLSIGN, SMALL, TINY, TITLE


def ink(face, text):
    image = Image.new("1", (80, 40), 255)
    face.render(ImageDraw.Draw(image), 10, 30, text, 0)
    return {(x, y) for x in range(80) for y in range(40) if image.getpixel((x, y)) == 0}


def runs(xs):
    xs = sorted(xs)
    return 1 + sum(b - a > 1 for a, b in itertools.pairwise(xs))


@pytest.mark.parametrize("size", [TINY, SMALL, TITLE, CALLSIGN])
@pytest.mark.parametrize(
    ("letter", "base"),
    [("Ä", "A"), ("Ö", "O"), ("Ü", "U"), ("ä", "a"), ("ö", "o"), ("ü", "u")],
)
def test_bold_umlauts_have_two_dots(size, letter, base):
    face = font(size, bold=True)
    umlaut, plain = ink(face, letter), ink(face, base)
    top = min(y for _, y in plain)
    assert {p for p in umlaut if p[1] >= top} == plain
    dots = {p for p in umlaut if p[1] < top}
    assert dots and max(y for _, y in dots) <= top - 2
    assert runs({x for x, _ in dots}) == 2


def test_dots_sit_over_their_letter_in_untracked_text():
    face = font(TITLE, bold=True)
    word, plain = ink(face, "SCHÖNEN"), ink(face, "SCHONEN")
    top = min(y for _, y in plain)
    assert {p for p in word if p[1] >= top} == plain
    o = ink(face, "SCH")
    assert min(x for x, y in word if y < top) > max(x for x, _ in o)


def tracked_ink(face, text):
    image = Image.new("1", (120, 40), 255)
    draw_text(ImageDraw.Draw(image), 10, 30, text, face, tracking=1, fill=0)
    return {(x, y) for x in range(120) for y in range(40) if image.getpixel((x, y)) == 0}


@pytest.mark.parametrize("size", [TINY, SMALL, TITLE, CALLSIGN])
def test_tracked_umlauts_have_two_dots(size):
    face = font(size, bold=True)
    pixels, plain = tracked_ink(face, "SÖN"), tracked_ink(face, "SON")
    top = min(y for _, y in plain)
    assert {p for p in pixels if p[1] >= top} == plain
    dots = {p for p in pixels if p[1] < top}
    assert max(y for _, y in dots) <= top - 2
    assert runs({x for x, _ in dots}) == 2


def test_regular_umlauts_are_unchanged():
    face = font(SMALL)
    image = Image.new("1", (80, 40), 255)
    ImageDraw.Draw(image).text((10, 30), "ÄÖÜ", font=face.font, anchor="ls", fill=0)
    expected = {(x, y) for x in range(80) for y in range(40) if image.getpixel((x, y)) == 0}
    assert ink(face, "ÄÖÜ") == expected
