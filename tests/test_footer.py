import dataclasses
from datetime import date

from zurich_air.cli import preview_scene
from zurich_air.config import Config, DisplayConfig
from zurich_air.rendering.renderer import Renderer

GERMAN = Config(display=DisplayConfig(language="de"))


def test_stale_footer_in_german(footer):
    Renderer(GERMAN).render(preview_scene("stale", GERMAN))
    right = footer()[-1]
    assert right.text == "KEINE DATEN SEIT 15:31"


def test_no_data_footer_in_german(footer):
    scene = preview_scene("stale", GERMAN)
    waiting = dataclasses.replace(scene, status="waiting", updated_at=None)
    Renderer(GERMAN).render(waiting)
    assert footer()[-1].text == "KEINE DATEN"


def test_metric_footer_shows_kmh(footer):
    metric = Config(display=DisplayConfig(altitude_units="metric"))
    Renderer(metric).render(preview_scene("typical", metric))
    line = footer()[0].text
    assert "270° 15 KM/H G33" in line and " KT" not in line


def test_overhead_line_replaces_the_airport_line(footer):
    config = Config()
    scene = preview_scene("typical", config)
    swr = next(a for a in scene.aircraft if a.label == "SWR93D")
    Renderer(config).render(dataclasses.replace(scene, overhead=swr))
    left, right = footer()
    assert left.text == "OVERHEAD: SWISS A220 LHR →" and right.text == "SYNTHETIC DATA"


def test_footer_falls_back_to_the_airport_line_when_the_overhead_does_not_fit(footer):
    config = Config()
    scene = preview_scene("typical", config)
    swr = next(a for a in scene.aircraft if a.label == "SWR93D")
    long_status = dataclasses.replace(scene, overhead=swr, source_label="LONG SOURCE " * 4)
    Renderer(config).render(long_status)
    left, _ = footer()
    assert not left.text.startswith("OVERHEAD") and left.text.startswith("LDG")


def test_a_preview_date_does_not_change_how_fresh_the_data_is():
    """Summer and winter dates give the same scene: no daylight-saving gap makes it stale."""
    summer = preview_scene("typical", GERMAN, date(2027, 6, 24))
    winter = preview_scene("typical", GERMAN, date(2027, 1, 6))
    assert summer.status == winter.status == "live"
    assert summer.updated_at is not None and winter.updated_at is not None
    assert summer.now - summer.updated_at == winter.now - winter.updated_at
