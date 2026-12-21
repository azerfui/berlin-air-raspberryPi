"""Switching between cities: Berlin, London, Tokyo, or any you add.

Each city is a small TOML file in ``cities.dir`` (``cities/berlin.toml``) holding only the
tables that differ between cities: ``[location]``, ``[airport]``, ``[radar]`` and
``[weather]``. ``config.toml`` holds everything else and lists the cities in
``[cities] names``; :func:`zurich_air.config.load_config` lays the active city over it.

The city last switched to is one line in ``cities.state_file`` (``state/city``), so a
restart keeps it. Every way of switching only writes that file:

- ``zurich-air city tokyo`` or ``zurich-air city next`` on the command line;
- a push button on a GPIO pin (``cities.button_gpio``), see :class:`CityButton`.

The running app looks at the file about once a second (:class:`CityWatch`) and, when it
names another city, reloads the configuration and draws the new city at once.
"""

from __future__ import annotations

import logging
import os
import tempfile
from collections.abc import Callable
from pathlib import Path

from zurich_air.config import CitiesConfig, Config

log = logging.getLogger(__name__)


def saved(cities: CitiesConfig) -> str | None:
    """The city in the state file, if it names one of ``cities.names``; else None."""
    try:
        name = Path(cities.state_file).read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return name if name in cities.names else None


def save(cities: CitiesConfig, name: str) -> None:
    """Make *name* the active city, replacing the state file in one step."""
    if name not in cities.names:
        raise ValueError(f"unknown city {name!r}; choose from {', '.join(cities.names)}")
    path = Path(cities.state_file)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=".city-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(name + "\n")
        Path(tmp).replace(path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def following(cities: CitiesConfig, current: str) -> str:
    """The city after *current* in ``cities.names``, wrapping round."""
    names = cities.names
    if current not in names:
        return names[0]
    return names[(names.index(current) + 1) % len(names)]


def advance(cities: CitiesConfig) -> str:
    """Switch to the next city and return its name."""
    current = saved(cities) or cities.active or cities.names[0]
    name = following(cities, current)
    save(cities, name)
    return name


class CityWatch:
    """Notices a switch: whether the state file names a city other than the one shown."""

    def __init__(self, config: Config) -> None:
        self.cities = config.cities
        self.current = config.cities.active

    def changed(self) -> str | None:
        """The newly chosen city, or None while the shown one is still chosen."""
        name = saved(self.cities)
        if name is None or name == self.current:
            return None
        return name

    def accept(self, config: Config) -> None:
        self.current = config.cities.active


class CityButton:
    """A push button between a GPIO pin and ground; each press moves on to the next city.

    Uses gpiozero, which is on Raspberry Pi OS. Anywhere it is missing, or the pin
    cannot be had, the button is logged as unavailable and the display runs without it.
    """

    def __init__(self, cities: CitiesConfig, on_press: Callable[[], None] | None = None) -> None:
        self.cities = cities
        self.on_press = on_press
        self._button = None
        try:
            from gpiozero import Button  # type: ignore[import-not-found]

            self._button = Button(cities.button_gpio, pull_up=True, bounce_time=0.05)
            self._button.when_pressed = self._pressed
            log.info("city button on GPIO %d", cities.button_gpio)
        except Exception as exc:  # no gpiozero, no GPIO, pin busy: run without it
            log.warning("city button on GPIO %d unavailable: %s", cities.button_gpio, exc)

    def _pressed(self) -> None:
        try:
            name = advance(self.cities)
        except OSError as exc:
            log.warning("city button: could not save the city: %s", exc)
            return
        log.info("city button: switching to %s", name)
        if self.on_press is not None:
            self.on_press()

    def close(self) -> None:
        if self._button is not None:
            self._button.close()
            self._button = None
