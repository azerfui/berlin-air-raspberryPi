"""Shared test setup: the suite never touches the network."""

from __future__ import annotations

import importlib
import socket
from collections.abc import Callable
from dataclasses import dataclass

import pytest


@pytest.fixture(autouse=True)
def refuse_connections(monkeypatch):
    """Fail every outgoing TCP connection (urllib connects through this), so that a test
    that forgets to replace a data source fails soft and fast instead of going online."""

    def refuse(address, *args, **kwargs):
        raise OSError(f"tests must not connect to {address}")

    monkeypatch.setattr(socket, "create_connection", refuse)


@dataclass(frozen=True)
class Drawn:
    module: str
    x: int
    baseline: int
    text: str
    width: int
    align: str

    @property
    def left(self) -> int:
        return self.x - self.width if self.align == "right" else self.x

    @property
    def right(self) -> int:  # exclusive
        return self.left + self.width


RECORDED_MODULES = ("header", "footer", "radar", "flight_list", "welcome")


@pytest.fixture
def recorded_text(monkeypatch) -> list[Drawn]:
    """Every string the header, footer, radar and flight list draw, with where it went."""
    drawn: list[Drawn] = []
    for name in RECORDED_MODULES:
        try:
            module = importlib.import_module(f"zurich_air.rendering.{name}")
        except ModuleNotFoundError:  # the welcome card arrives with a later task
            continue
        original = module.draw_text

        def record(draw, x, baseline, text, *args, _original=original, _name=module, **kwargs):
            width = _original(draw, x, baseline, text, *args, **kwargs)
            name = _name.__name__.rsplit(".", 1)[-1]
            drawn.append(Drawn(name, x, baseline, text, width, kwargs.get("align", "left")))
            return width

        monkeypatch.setattr(module, "draw_text", record)
    return drawn


@pytest.fixture
def footer(recorded_text) -> Callable[[], list[Drawn]]:
    """``footer()``: the footer's texts drawn so far, from left to right."""

    def texts() -> list[Drawn]:
        return sorted((d for d in recorded_text if d.module == "footer"), key=lambda d: d.left)

    return texts
