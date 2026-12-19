from fake_panel import FakeBus, Time
from zurich_air import cli
from zurich_air.config import DisplayConfig
from zurich_air.display.panel_lock import PanelInUseError, PanelLock
from zurich_air.display.waveshare import WaveshareDisplay
from zurich_air.paneltest import calibration_frame, run_panel_test


def test_the_frames_differ_only_where_the_counter_is():
    a, b = calibration_frame(1), calibration_frame(2)
    assert a.size == (400, 300) and a.mode == "1"
    left, top, right, bottom = 150, 190, 250, 230
    diff = a.copy()
    for x in range(400):
        for y in range(300):
            if not (left <= x <= right and top <= y <= bottom) and a.getpixel((x, y)) != b.getpixel(
                (x, y)
            ):
                raise AssertionError((x, y))
    assert a.tobytes() != b.tobytes() and diff


def test_panel_test_runs_the_four_steps_and_prints_the_timings():
    time = Time()
    display = WaveshareDisplay(
        DisplayConfig(full_refresh_every=10**6), FakeBus(), clock=time, sleeper=time.sleep
    )
    lines = []
    typical, off = calibration_frame(0), calibration_frame(9)
    run_panel_test(display, typical, off, out=lines.append, sleeper=time.sleep)
    text = "\n".join(lines)
    assert "rests asleep between updates" in text
    assert text.index("a) full") < text.index("b) partial") < text.index("c) the typical")
    assert text.index("c) the typical") < text.index("d) the off screen")
    assert text.count("waiting for BUSY") == 1 + 3 + 1 + 1
    updates = [
        e[1] for i, e in enumerate(display.bus.log) if i and display.bus.log[i - 1] == ("cmd", 0x22)
    ]
    assert updates == [b"\xf7", b"\xff", b"\xff", b"\xff", b"\xff", b"\xf7"]


def test_panel_test_refuses_while_another_process_holds_the_panel(tmp_path, monkeypatch, capsys):
    import zurich_air.display as display

    path = tmp_path / "panel.lock"
    monkeypatch.setattr(display.panel_lock, "default_lock_path", lambda: path)
    holder = PanelLock(path)
    holder.acquire()
    assert cli.main(["panel-test"]) == 2
    err = capsys.readouterr().err
    assert "in use by another process" in err and "systemctl stop zurich-air" in err
    holder.release()
    assert isinstance(PanelInUseError("x"), RuntimeError)
