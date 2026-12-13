import pytest

from zurich_air.config import ICON_NAMES
from zurich_air.rendering import icons
from zurich_air.rendering.layout import ICON_SIZE


def test_one_icon_per_name():
    assert set(icons.ICONS) == set(ICON_NAMES)


@pytest.mark.parametrize("name", ICON_NAMES)
def test_icon_is_a_13_px_bitmap(name):
    rows = icons.ICONS[name]
    assert len(rows) == ICON_SIZE
    assert all(len(r) == ICON_SIZE and set(r) <= {"#", "."} for r in rows)
    assert sum(r.count("#") for r in rows) >= 20


@pytest.mark.parametrize("name", ICON_NAMES)
def test_icon_starts_just_above_the_capitals_and_is_centred(name):
    rows = icons.ICONS[name]
    cols = [x for row in rows for x, ch in enumerate(row) if ch == "#"]
    assert "#" in rows[0]  # one pixel above the capitals
    assert name == "sun" or "#" not in rows[-1]  # only the sun's rays reach the last row
    assert abs(min(cols) - (ICON_SIZE - 1 - max(cols))) <= 1


def test_icons_are_distinct():
    assert len({icons.ICONS[n] for n in ICON_NAMES}) == len(ICON_NAMES)


@pytest.mark.parametrize("name", ICON_NAMES)
def test_mask_is_white_where_the_bitmap_has_ink(name):
    mask = icons.icon_mask(name)
    assert (mask.mode, mask.size) == ("1", (ICON_SIZE, ICON_SIZE))
    drawn = tuple(
        "".join("#" if mask.getpixel((x, y)) else "." for x in range(ICON_SIZE))
        for y in range(ICON_SIZE)
    )
    assert drawn == icons.ICONS[name]
