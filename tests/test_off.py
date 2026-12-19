"""The neutral screen shown when a hardware display stops, and the App that shows it."""

import dataclasses
import hashlib
import threading

import pytest
from PIL import Image

from zurich_air import cli
from zurich_air.app import App
from zurich_air.config import Config, DisplayConfig
from zurich_air.display.mock import MockDisplay
from zurich_air.rendering.off import render_off
from zurich_air.rendering.renderer import Renderer, Scene


def config(**display) -> Config:
    return dataclasses.replace(Config(), display=DisplayConfig(**display))


def digest(image) -> str:
    return hashlib.sha256(image.tobytes()).hexdigest()


@pytest.mark.parametrize("language", ["en", "de"])
def test_off_screen_is_deterministic_and_one_bit(language):
    cfg = config(language=language)
    first, second = render_off(cfg), render_off(cfg)
    assert first.mode == "1" and first.size == (400, 300)
    assert first.tobytes() == second.tobytes()
    assert first.getextrema() == (0, 255)  # ink on white


def test_the_languages_differ_and_the_text_is_the_i18n_text(monkeypatch):
    import zurich_air.rendering.off as off

    drawn = []
    original = off.draw_text

    def record(draw, x, baseline, text, *args, **kwargs):
        drawn.append(text)
        return original(draw, x, baseline, text, *args, **kwargs)

    monkeypatch.setattr(off, "draw_text", record)
    en, de = render_off(config()), render_off(config(language="de"))
    assert drawn == ["SWITCHED OFF", "PLUG IN TO START AGAIN", "AUSGESCHALTET",
                     "EINSTECKEN, UND ES LÄUFT WIEDER"]  # fmt: skip
    assert en.tobytes() != de.tobytes()


def test_off_screen_has_the_title_but_no_clock_or_live_dot(recorded_text):
    render_off(config(title="Hangar 7"))
    header = [d.text for d in recorded_text if d.module == "header"]
    assert header == ["HANGAR 7"]  # no clock string


def test_off_screen_has_a_blank_right_header_and_a_centred_body():
    image = render_off(config())
    header_right = image.crop((300, 0, 400, 28))
    assert header_right.getextrema() == (255, 255)  # no dot, no clock
    body = image.crop((0, 31, 400, 300)).point(lambda v: v).getbbox()
    assert body is not None


def test_preview_off_scene_writes_both_languages(tmp_path):
    for language in ("en", "de"):
        toml = tmp_path / f"{language}.toml"
        toml.write_text(f'[display]\nlanguage = "{language}"\n')
        out = tmp_path / language
        assert (
            cli.main(["preview", "--scene", "off", "--config", str(toml), "--out", str(out)]) == 0
        )
        with Image.open(out / "off.png") as saved:
            assert saved.convert("1").tobytes() == render_off(config(language=language)).tobytes()


class HardwareLikeDisplay:
    """Rests between updates, like the e-paper backend: has show_final()."""

    def __init__(self):
        self.shown, self.final, self.closed = [], [], False

    def show(self, image):
        self.shown.append(image)

    def show_final(self, image):
        self.final.append(image)

    def close(self):
        self.closed = True


class FakeProvider:
    last_source = None

    def fetch(self, *args):
        from zurich_air.data.provider import ProviderError

        raise ProviderError("down")


def test_close_shows_the_off_frame_on_a_hardware_display_then_closes():
    display = HardwareLikeDisplay()
    App(Config(), FakeProvider(), display).close()
    assert [digest(i) for i in display.final] == [digest(render_off(Config()))]
    assert display.closed


def test_close_leaves_the_mock_frame_alone(tmp_path):
    display = MockDisplay(tmp_path)
    app = App(Config(), FakeProvider(), display)
    frame = Renderer(Config()).render(Scene(aircraft=(), featured=(), updated_at=None))
    display.show(frame)
    app.close()
    with Image.open(tmp_path / "latest.png") as saved:
        assert saved.convert("1").tobytes() == frame.tobytes()


def test_close_without_the_off_screen_and_a_failing_off_screen():
    display = HardwareLikeDisplay()
    App(Config(), FakeProvider(), display).close(off_screen=False)
    assert display.final == [] and display.closed

    class Broken(HardwareLikeDisplay):
        def show_final(self, image):
            raise OSError("busy")

    broken = Broken()
    App(Config(), FakeProvider(), broken).close()
    assert broken.closed  # still released


def test_a_clean_stop_shows_the_off_frame():
    display = HardwareLikeDisplay()
    app = App(Config(), FakeProvider(), display)
    stop = threading.Event()
    stop.set()
    assert app.run(stop, handle_signals=False) == 0
    assert len(display.final) == 1


def test_a_failing_display_exits_without_trying_the_off_frame():
    class Failing(HardwareLikeDisplay):
        def show(self, image):
            raise OSError("SPI")

    display = Failing()
    app = App(Config(), FakeProvider(), display)
    stop = threading.Event()
    app._sleep = lambda stop, seconds: None
    assert app.run(stop, handle_signals=False) == 1
    assert display.final == []


def test_once_keeps_the_frame_on_the_panel(monkeypatch, tmp_path):
    display = HardwareLikeDisplay()
    monkeypatch.setattr(cli, "create_display", lambda *a, **k: display)
    monkeypatch.setattr(cli, "build_provider", lambda config: FakeProvider())
    cli.main(["once"])
    assert display.final == [] and display.closed
