import os
import subprocess
import sys

import pytest
from PIL import Image

from fake_panel import FakeBus, Time
from zurich_air.config import DisplayConfig
from zurich_air.display import waveshare as ws
from zurich_air.display.panel_lock import PanelInUseError, PanelLock
from zurich_air.display.waveshare import PanelError, WaveshareDisplay

WHITE = Image.new("1", (400, 300), 255)


def panel(bus=None, **config):
    bus = bus or FakeBus()
    time = Time()
    display = WaveshareDisplay(
        DisplayConfig(backend="waveshare", **config), bus, clock=time, sleeper=time.sleep
    )
    return display, bus, time


def pixel_image(x, y):
    image = Image.new("1", (400, 300), 255)
    image.putpixel((x, y), 0)
    return image


def test_buffer_is_15000_bytes_with_white_as_one():
    display, _, _ = panel()
    buffer = display.pack(WHITE)
    assert len(buffer) == 15000 and set(buffer) == {0xFF}


@pytest.mark.parametrize(
    ("rotation", "pixel", "index", "value"),
    [
        (0, (0, 0), 0, 0x7F),  # top left: first byte, most significant bit
        (0, (399, 0), 49, 0xFE),  # top right: last byte of the first row, least significant
        (0, (0, 299), 299 * 50, 0x7F),  # bottom left
        (0, (399, 299), 14999, 0xFE),  # bottom right
        (0, (9, 1), 50 + 1, 0xBF),  # second byte, second bit
        (180, (0, 0), 14999, 0xFE),  # turned: the top left lands at the bottom right
        (180, (399, 299), 0, 0x7F),
        (180, (399, 0), 299 * 50, 0x7F),
    ],
)
def test_single_black_pixel_packs_to_a_known_bit(rotation, pixel, index, value):
    display, _, _ = panel(rotation=rotation)
    buffer = display.pack(pixel_image(*pixel))
    expected = bytearray([0xFF] * 15000)
    expected[index] = value
    assert buffer == bytes(expected)


def test_wrong_size_or_quarter_turn_is_refused():
    display, _, _ = panel()
    with pytest.raises(ValueError):
        display.pack(Image.new("1", (300, 400), 255))
    sideways, _, _ = panel(rotation=90)
    with pytest.raises(ValueError):
        sideways.pack(WHITE)


INIT = [
    ("reset",),
    ("cmd", 0x12),
    ("cmd", 0x21), ("data", b"\x40\x00"),
    ("cmd", 0x3C), ("data", b"\x05"),
    ("cmd", 0x11), ("data", b"\x03"),
    ("cmd", 0x44), ("data", b"\x00\x31"),
    ("cmd", 0x45), ("data", b"\x00\x00\x2b\x01"),
    ("cmd", 0x4E), ("data", b"\x00"),
    ("cmd", 0x4F), ("data", b"\x00\x00"),
]  # fmt: skip
WINDOW = [
    ("cmd", 0x44), ("data", b"\x00\x31"),
    ("cmd", 0x45), ("data", b"\x00\x00\x2b\x01"),
    ("cmd", 0x4E), ("data", b"\x00"),
    ("cmd", 0x4F), ("data", b"\x00\x00"),
]  # fmt: skip
SLEEP = [("cmd", 0x10), ("data", b"\x01")]


def test_first_frame_is_a_full_refresh_in_the_reference_order():
    display, bus, _ = panel()
    image = pixel_image(0, 0)
    display.show(image)
    buffer = display.pack(image)
    assert bus.log == [
        *INIT,
        ("cmd", 0x24), ("data", buffer),
        ("cmd", 0x26), ("data", buffer),
        ("cmd", 0x22), ("data", b"\xf7"),
        ("cmd", 0x20),
        *SLEEP,
    ]  # fmt: skip


def test_second_frame_is_a_partial_refresh_with_the_old_frame_restored():
    display, bus, _ = panel()
    first, second = pixel_image(0, 0), pixel_image(5, 5)
    display.show(first)
    bus.take()
    display.show(second)
    old, new = display.pack(first), display.pack(second)
    assert bus.log == [
        *INIT,
        ("cmd", 0x3C), ("data", b"\x80"),
        ("cmd", 0x21), ("data", b"\x00\x00"),
        *WINDOW,
        ("cmd", 0x26), ("data", old),
        *WINDOW,
        ("cmd", 0x24), ("data", new),
        ("cmd", 0x22), ("data", b"\xff"),
        ("cmd", 0x20),
        *SLEEP,
    ]  # fmt: skip


def test_the_panel_sleeps_after_every_refresh_and_full_comes_every_nth_frame():
    display, bus, _ = panel(full_refresh_every=3)
    kinds = []
    for n in range(7):
        bus.take()
        display.show(pixel_image(n, n))
        update = next(e[1] for i, e in enumerate(bus.log) if i and bus.log[i - 1] == ("cmd", 0x22))
        kinds.append("full" if update == b"\xf7" else "partial")
        assert bus.log[-2:] == SLEEP
    assert kinds == ["full", "partial", "partial", "full", "partial", "partial", "full"]


def test_full_refresh_every_one_is_always_full():
    display, bus, _ = panel(full_refresh_every=1)
    for _ in range(3):
        bus.take()
        display.show(WHITE)
        assert ("data", b"\xf7") in bus.log and ("data", b"\xff") not in bus.log


def test_show_final_is_full_and_the_next_frame_partial():
    display, bus, _ = panel()
    display.show(WHITE)
    bus.take()
    display.show_final(WHITE)
    assert ("data", b"\xf7") in bus.log
    bus.take()
    display.show(pixel_image(1, 1))
    assert ("data", b"\xff") in bus.log


def test_busy_is_polled_gently_and_timed():
    bus = FakeBus(busy_polls=10)
    display, _, time = panel(bus)
    display.show(WHITE)
    assert time.sleeps.count(ws.BUSY_POLL_S) >= 10  # sleeps between polls: no busy spin
    assert display.last_busy_s > 0 and display.last_refresh_s >= display.last_busy_s


def test_busy_timeout_raises_a_clear_error_and_the_next_frame_is_full():
    bus = FakeBus()
    display, _, _ = panel(bus)
    display.show(WHITE)
    bus.always_busy = True
    with pytest.raises(PanelError, match=r"stayed busy for 30 s.*BUSY"):
        display.show(pixel_image(1, 1))
    bus.always_busy = False
    bus.take()
    display.show(pixel_image(2, 2))
    assert ("data", b"\xf7") in bus.log


def test_refresh_is_logged_with_kind_and_duration(caplog):
    display, _, _ = panel()
    with caplog.at_level("INFO", logger="zurich_air.display.waveshare"):
        display.show(WHITE)
        display.show(pixel_image(1, 1))
    assert "full refresh: first frame in" in caplog.text and "partial refresh in" in caplog.text


def test_close_releases_the_bus_and_the_lock(tmp_path):
    lock = PanelLock(tmp_path / "panel.lock")
    display = WaveshareDisplay(DisplayConfig(), FakeBus(), lock=lock)
    with pytest.raises(PanelInUseError):
        _second_holder(tmp_path / "panel.lock")
    display.close()
    assert display.bus.closed
    _second_holder(tmp_path / "panel.lock").release()


def _second_holder(path):
    other = PanelLock(path)
    other.acquire()
    return other


def test_lock_refuses_a_second_holder_with_a_clear_message(tmp_path):
    path = tmp_path / "panel.lock"
    first = PanelLock(path)
    first.acquire()
    with pytest.raises(PanelInUseError, match=f"in use by another process \\(pid {os.getpid()}\\)"):
        PanelLock(path).acquire()
    first.release()
    with PanelLock(path):
        pass


def test_lock_is_exclusive_across_processes(tmp_path):
    path = tmp_path / "panel.lock"
    code = (
        "import sys; from pathlib import Path; "
        "from zurich_air.display.panel_lock import PanelLock; "
        "PanelLock(Path(sys.argv[1])).acquire(); print('held', flush=True); sys.stdin.read()"
    )
    holder = subprocess.Popen(
        [sys.executable, "-c", code, str(path)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert holder.stdout.readline().strip() == "held"
        with pytest.raises(PanelInUseError):
            PanelLock(path).acquire()
    finally:
        holder.stdin.close()
        holder.wait(10)
    PanelLock(path).acquire()  # released when the holder ended


def test_default_lock_is_not_in_the_private_tmp_when_run_lock_exists(tmp_path, monkeypatch):
    from zurich_air.display import panel_lock

    monkeypatch.setattr(panel_lock, "RUN_LOCK", tmp_path)
    assert panel_lock.default_lock_path() == tmp_path / panel_lock.LOCK_NAME


def test_staying_awake_inits_once_and_does_not_rewrite_the_old_frame():
    display, bus, _ = panel(sleep_between_updates=False)
    display.show(pixel_image(0, 0))
    assert bus.log[-2:] != SLEEP and bus.log[0] == ("reset",)  # no sleep after a refresh
    bus.take()
    new = pixel_image(5, 5)
    display.show(new)
    assert bus.log == [
        ("cmd", 0x3C), ("data", b"\x80"),
        ("cmd", 0x21), ("data", b"\x00\x00"),
        *WINDOW,
        ("cmd", 0x24), ("data", display.pack(new)),
        ("cmd", 0x22), ("data", b"\xff"),
        ("cmd", 0x20),
    ]  # fmt: skip
    assert ("cmd", 0x26) not in bus.log and ("reset",) not in bus.log


def test_staying_awake_re_inits_for_a_full_refresh_and_sleeps_on_close():
    display, bus, _ = panel(sleep_between_updates=False, full_refresh_every=2)
    for n in range(3):
        bus.take()
        display.show(pixel_image(n, n))
    assert bus.log[0] == ("reset",) and ("data", b"\xf7") in bus.log  # the 3rd frame: full
    bus.take()
    display.close()
    assert bus.log == SLEEP and bus.closed


def test_sleeping_between_updates_does_not_sleep_again_on_close():
    display, bus, _ = panel()
    display.show(WHITE)
    bus.take()
    display.close()
    assert bus.log == []


def test_a_failed_refresh_while_awake_starts_over_with_a_full_one():
    bus = FakeBus()
    display, _, _ = panel(bus, sleep_between_updates=False)
    display.show(WHITE)
    bus.always_busy = True
    with pytest.raises(PanelError):
        display.show(pixel_image(1, 1))
    bus.always_busy = False
    bus.take()
    display.show(pixel_image(2, 2))
    assert bus.log[0] == ("reset",) and ("data", b"\xf7") in bus.log


def test_a_lock_file_that_cannot_be_opened_is_a_clear_error(tmp_path):
    locked = tmp_path / "panel.lock"
    locked.touch()
    locked.chmod(0)
    try:
        if os.access(locked, os.R_OK):
            pytest.skip("permissions are not enforced (running as root)")
        with pytest.raises(
            PanelInUseError, match=r"cannot open the panel lock .*owned by .*sudo rm"
        ):
            PanelLock(locked).acquire()
    finally:
        locked.chmod(0o600)


def block_image(width):
    image = Image.new("1", (400, 300), 255)
    image.paste(0, (0, 0, width, 300))
    return image


def kind_of(bus):
    update = next(e[1] for i, e in enumerate(bus.log) if i and bus.log[i - 1] == ("cmd", 0x22))
    return "full" if update == b"\xf7" else "partial"


def test_a_small_change_is_partial_and_a_big_one_is_full(caplog):
    display, bus, _ = panel()
    display.show(WHITE)
    bus.take()
    display.show(block_image(80))  # 20 % of the pixels
    assert kind_of(bus) == "partial"
    bus.take()
    with caplog.at_level("INFO", logger="zurich_air.display.waveshare"):
        display.show(WHITE)  # 20 % back again: still partial
        assert kind_of(bus) == "partial"
        bus.take()
        display.show(block_image(120))  # 30 %
    assert kind_of(bus) == "full"
    assert "full refresh: big change 30 %" in caplog.text


def test_a_big_change_restarts_the_count_to_the_periodic_full_refresh(caplog):
    display, bus, _ = panel(full_refresh_every=3)
    kinds = []
    images = [WHITE, pixel_image(1, 1), block_image(200), block_image(201)]
    with caplog.at_level("INFO", logger="zurich_air.display.waveshare"):
        for image in [*images, block_image(202), block_image(203), block_image(204)]:
            bus.take()
            display.show(image)
            kinds.append(kind_of(bus))
    # first, partial, big change, partial, partial, periodic, partial
    assert kinds == ["full", "partial", "full", "partial", "partial", "full", "partial"]
    assert "first frame" in caplog.text and "periodic" in caplog.text
