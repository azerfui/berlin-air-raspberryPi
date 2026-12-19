"""The header-fit rule: what fits beside the clock, measured with the real font."""

from zurich_air.config import Config, Countdown, DaysConfig, DisplayConfig
from zurich_air.rendering import fit
from zurich_air.rendering.layout import ICON_GAP, ICON_SIZE


def test_header_room_at_400_px():
    assert fit.clock_width() == 39
    assert fit.header_room(400) == 313


def test_default_title_is_todays():
    assert fit.title_text(Config()) == "ZURICH · LIVE AIR TRAFFIC"
    assert fit.header_width("ZURICH · LIVE AIR TRAFFIC") == 188


def test_custom_title_is_upper_cased():
    config = Config(display=DisplayConfig(title="Winterthur · live air traffic"))
    assert fit.title_text(config) == "WINTERTHUR · LIVE AIR TRAFFIC"
    assert fit.header_width("Frohe Weihnachten") == fit.header_width("FROHE WEIHNACHTEN") == 156


def test_icon_adds_its_size_and_gap():
    assert fit.header_width("X", icon=True) == fit.header_width("X") + ICON_SIZE + ICON_GAP


def test_problem_names_width_and_room():
    assert fit.header_problem("ZURICH · LIVE AIR TRAFFIC", 400) is None
    problem = fit.header_problem("W" * 40, 400)
    assert problem is not None and "313 px" in problem


def test_countdown_is_measured_at_its_longest():
    config = Config(
        days=DaysConfig(
            countdowns=(
                Countdown(
                    "2026-12-24",
                    "2027-06-12",
                    "Noch {days} Tage bis zum Fest",
                    "Morgen ist das Fest",
                ),
            )
        )
    )
    assert ("days.countdowns[1].text", "NOCH 170 TAGE BIS ZUM FEST", True) in fit.header_texts(
        config
    )
    assert ("days.countdowns[1].text_one", "MORGEN IST DAS FEST", True) in fit.header_texts(config)


def test_yearly_countdown_is_measured_at_days_before():
    config = Config(
        days=DaysConfig(
            countdowns=(
                Countdown("", "07-14", "Noch {days} Tage bis zu den Ferien", days_before=60),
            )
        )
    )
    assert ("days.countdowns[1].text", "NOCH 60 TAGE BIS ZU DEN FERIEN", True) in fit.header_texts(
        config
    )
