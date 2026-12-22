from datetime import UTC, datetime
from pathlib import Path

import pytest

from zurich_air import cities
from zurich_air.app import App
from zurich_air.cli import main
from zurich_air.config import ConfigError, load_config
from zurich_air.data.aircraft import Aircraft, TrafficSnapshot
from zurich_air.extras import Extras

ROOT = Path(__file__).resolve().parents[1]
T0 = datetime(2026, 12, 24, 14, 42, 1, tzinfo=UTC)


@pytest.fixture
def setup(tmp_path, monkeypatch):
    """A config naming the three bundled cities, run from a scratch working directory."""
    monkeypatch.chdir(tmp_path)
    (tmp_path / "cities").symlink_to(ROOT / "cities")
    path = tmp_path / "config.toml"
    path.write_text('[cities]\nnames = ["berlin", "london", "tokyo"]\n')
    return path


@pytest.mark.parametrize(
    ("name", "code", "zone", "transition"),
    [
        ("berlin", "BER", "Europe/Berlin", 5000),
        ("london", "LHR", "Europe/London", 6000),
        ("tokyo", "HND", "Asia/Tokyo", 14000),
    ],
)
def test_bundled_cities_load(setup, name, code, zone, transition):
    cfg = load_config(setup, city=name)
    assert cfg.cities.active == name
    assert cfg.location.name.lower() == name
    assert cfg.airport.code == code
    assert cfg.location.timezone == zone
    assert cfg.airport.transition_altitude_ft == transition
    assert cfg.radar.places  # each marks a few places, all within range


def test_first_city_by_default_then_the_saved_one(setup):
    assert load_config(setup).cities.active == "berlin"
    cities.save(load_config(setup).cities, "tokyo")
    assert load_config(setup).location.name == "Tokyo"
    assert Path("state/city").read_text() == "tokyo\n"


def test_active_sets_the_default(setup):
    setup.write_text('[cities]\nnames = ["berlin", "london", "tokyo"]\nactive = "london"\n')
    assert load_config(setup).airport.icao == "EGLL"


def test_a_stale_state_file_is_ignored(setup):
    Path("state").mkdir()
    Path("state/city").write_text("paris\n")
    assert load_config(setup).cities.active == "berlin"


def test_shared_settings_stay_and_city_tables_win(setup):
    setup.write_text(
        '[cities]\nnames = ["berlin", "tokyo"]\n'
        "[radar]\nrange_km = 80\n"
        '[display]\naltitude_units = "metric"\n'
    )
    cfg = load_config(setup, city="tokyo")
    assert cfg.radar.range_km == 80  # not set by the city file
    assert cfg.display.altitude_units == "metric"
    assert cfg.airport.icao == "RJTT"


def test_city_files_may_only_set_city_tables(setup, tmp_path):
    (tmp_path / "cities").unlink()
    (tmp_path / "cities").mkdir()
    (tmp_path / "cities" / "berlin.toml").write_text('[display]\nbackend = "waveshare"\n')
    with pytest.raises(ConfigError, match="only location"):
        load_config(setup, city="berlin")


@pytest.mark.parametrize(
    "toml",
    [
        '[cities]\nnames = ["Berlin"]\n',
        '[cities]\nnames = ["berlin", "berlin"]\n',
        '[cities]\nnames = ["berlin"]\nactive = "paris"\n',
        "[cities]\nbutton_gpio = 17\n",
        '[cities]\nnames = ["berlin"]\nbutton_gpio = 40\n',
        '[cities]\nnames = ["berlin"]\nbutton_gpio = 17\n',  # the panel's reset line
    ],
)
def test_invalid_cities_rejected(tmp_path, toml):
    path = tmp_path / "config.toml"
    path.write_text(toml)
    with pytest.raises(ConfigError):
        load_config(path)


def test_unknown_or_missing_city(setup, tmp_path):
    with pytest.raises(ConfigError, match="unknown city"):
        load_config(setup, city="paris")
    plain = tmp_path / "plain.toml"
    plain.write_text("")
    with pytest.raises(ConfigError, match="no \\[cities\\]"):
        load_config(plain, city="berlin")


def test_advance_wraps_round(setup):
    cfg = load_config(setup).cities
    assert [cities.advance(cfg) for _ in range(4)] == ["london", "tokyo", "berlin", "london"]


def test_city_command_lists_and_switches(setup, capsys):
    assert main(["city", "--config", str(setup)]) == 0
    assert capsys.readouterr().out == "* berlin\n  london\n  tokyo\n"
    assert main(["city", "next", "--config", str(setup)]) == 0
    assert main(["city", "tokyo", "--config", str(setup)]) == 0
    assert load_config(setup).cities.active == "tokyo"
    with pytest.raises(SystemExit):
        main(["city", "paris", "--config", str(setup)])


class Provider:
    def __init__(self) -> None:
        self.calls = []

    def fetch(self, lat, lon, radius_km):
        self.calls.append((round(lat, 2), round(lon, 2)))
        plane = Aircraft(icao="3c0001", lat=lat + 0.1, lon=lon, callsign="DLH1")
        return TrafficSnapshot(aircraft=(plane,), timestamp=T0, source="adsb.fi")


class Display:
    def __init__(self) -> None:
        self.frames = []

    def show(self, image):
        self.frames.append(image)

    def close(self):
        pass


def test_the_app_follows_a_switch(setup):
    config = load_config(setup)
    provider = Provider()

    def reload(name):
        return load_config(setup, city=name)

    app = App(config, provider, Display(), extras=Extras(config), clock=lambda: T0, reload=reload)
    app.tick()
    assert not app._check_city()  # nothing chosen yet
    cities.save(config.cities, "london")
    assert app._check_city()
    assert app.config.location.name == "London"
    assert app.snapshot is None and len(app.history) == 0  # Berlin's traffic is gone
    assert not app._check_city()  # once only
    app.tick()
    assert provider.calls == [(52.52, 13.4), (51.51, -0.13)]


def test_a_broken_city_file_is_reported_once(setup, tmp_path, caplog):
    (tmp_path / "cities").unlink()
    (tmp_path / "cities").mkdir()
    (tmp_path / "cities" / "berlin.toml").write_bytes((ROOT / "cities/berlin.toml").read_bytes())
    (tmp_path / "cities" / "london.toml").write_text("[location\n")
    config = load_config(setup)
    app = App(
        config,
        Provider(),
        Display(),
        extras=Extras(config),
        clock=lambda: T0,
        reload=lambda name: load_config(setup, city=name),
    )
    cities.save(config.cities, "london")
    assert not app._check_city()
    assert not app._check_city()
    assert app.config.location.name == "Berlin"
    assert caplog.text.count("cannot switch to london") == 1


def test_the_button_is_optional_without_gpio(setup, caplog):
    button = cities.CityButton(load_config(setup).cities)  # no gpiozero here: just a warning
    button._pressed()  # what a press does
    assert load_config(setup).cities.active == "london"
    button.close()


def test_the_running_loop_switches_within_a_second(setup):
    from test_app import FakeNotifier, FakeTime, InstantStop

    config = load_config(setup)
    clock = FakeTime(T0)
    stop = InstantStop(clock)
    calls = []

    class Switching(Provider):
        def fetch(self, lat, lon, radius_km):
            calls.append(round(lat))
            if len(calls) == 1:
                cities.save(config.cities, "tokyo")
            if len(calls) == 2:
                stop.set()
            return super().fetch(lat, lon, radius_km)

    app = App(
        config,
        Switching(),
        Display(),
        extras=Extras(config),
        notifier=FakeNotifier(),
        clock=clock,
        uptime=lambda: None,
        reload=lambda name: load_config(setup, city=name),
    )
    assert app.run(stop, handle_signals=False) == 0
    assert calls == [53, 36]  # Berlin, then Tokyo
    assert stop.waits == [1.0]  # one poll, not the full minute


@pytest.fixture
def broken_london(setup, tmp_path):
    """Berlin and Tokyo as shipped, London's file broken."""
    (tmp_path / "cities").unlink()
    (tmp_path / "cities").mkdir()
    for name in ("berlin", "tokyo"):
        (tmp_path / "cities" / f"{name}.toml").write_bytes(
            (ROOT / "cities" / f"{name}.toml").read_bytes()
        )
    (tmp_path / "cities" / "london.toml").write_text('airport = "LHR"\n')  # valid TOML
    return setup


def test_a_city_table_that_is_not_a_table_is_a_config_error(broken_london):
    with pytest.raises(ConfigError, match="airport must be a table"):
        load_config(broken_london, city="london")


def test_a_malformed_city_does_not_crash_the_running_app(broken_london, caplog):
    config = load_config(broken_london)
    app = App(
        config,
        Provider(),
        Display(),
        extras=Extras(config),
        clock=lambda: T0,
        reload=lambda name: load_config(broken_london, city=name),
    )
    Path("state").mkdir()
    Path("state/city").write_text("london\n")
    assert not app._check_city()
    assert app.config.location.name == "Berlin"
    assert "cannot switch to london" in caplog.text


def test_a_saved_broken_city_falls_back_at_start(broken_london, caplog):
    Path("state").mkdir()
    Path("state/city").write_text("london\n")  # e.g. saved before the file broke
    cfg = load_config(broken_london)
    assert cfg.location.name == "Berlin"
    assert "cannot load city london" in caplog.text
    assert "using city berlin instead" in caplog.text


def test_the_city_command_recovers_from_a_saved_broken_city(broken_london, capsys):
    Path("state").mkdir()
    Path("state/city").write_text("london\n")
    assert main(["city", "--config", str(broken_london)]) == 0
    assert "* london" in capsys.readouterr().out
    assert main(["city", "berlin", "--config", str(broken_london)]) == 0
    assert Path("state/city").read_text() == "berlin\n"


def test_the_city_command_refuses_a_broken_city(broken_london, capsys):
    assert main(["city", "london", "--config", str(broken_london)]) == 1
    assert "cannot switch to london" in capsys.readouterr().err
    assert not Path("state/city").exists()


def test_the_button_skips_a_broken_city(broken_london):
    choice = load_config(broken_london).cities

    def check(name):
        return load_config(broken_london, city=name)

    assert cities.advance(choice, check) == "tokyo"  # london skipped, never saved
    assert cities.advance(choice, check) == "berlin"
    button = cities.CityButton(choice, check=check)
    button._pressed()
    assert Path("state/city").read_text() == "tokyo\n"
    button.close()


def test_no_city_to_go_to_leaves_the_choice(broken_london, tmp_path):
    (tmp_path / "cities" / "tokyo.toml").write_text("[location\n")
    choice = load_config(broken_london).cities

    def check(name):
        return load_config(broken_london, city=name)

    assert cities.advance(choice, check) is None
    assert not Path("state/city").exists()


def test_start_falls_back_to_the_first_city_that_loads(broken_london, tmp_path, caplog):
    (tmp_path / "cities" / "berlin.toml").write_text("[location\n")  # the default
    Path("state").mkdir()
    Path("state/city").write_text("london\n")  # the saved choice
    assert load_config(broken_london).location.name == "Tokyo"
    assert "using city tokyo instead" in caplog.text


def test_start_fails_cleanly_when_no_city_loads(broken_london, tmp_path):
    (tmp_path / "cities" / "berlin.toml").write_bytes(b'[location]\nname = "\xff"\n')
    (tmp_path / "cities" / "tokyo.toml").unlink()
    (tmp_path / "cities" / "tokyo.toml").mkdir()  # reading it fails with an OSError
    with pytest.raises(ConfigError, match="no city loads") as raised:
        load_config(broken_london)
    for name in ("berlin", "london", "tokyo"):
        assert f"{name}:" in str(raised.value)


def test_a_city_file_that_is_not_utf8_is_a_config_error(setup, tmp_path):
    (tmp_path / "cities").unlink()
    (tmp_path / "cities").mkdir()
    (tmp_path / "cities" / "berlin.toml").write_bytes(b'[location]\nname = "Berl\xefn"\n')
    with pytest.raises(ConfigError, match="not UTF-8"):
        load_config(setup, city="berlin")


def test_an_unreadable_city_file_is_a_config_error(setup, tmp_path):
    (tmp_path / "cities").unlink()
    (tmp_path / "cities").mkdir()
    (tmp_path / "cities" / "berlin.toml").mkdir()
    with pytest.raises(ConfigError, match="cannot read"):
        load_config(setup, city="berlin")


def test_a_config_file_that_is_not_utf8_is_a_config_error(tmp_path):
    path = tmp_path / "config.toml"
    path.write_bytes(b'[location]\nname = "Z\xfcrich"\n')
    with pytest.raises(ConfigError, match="not UTF-8"):
        load_config(path)
