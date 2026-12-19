"""Display backends: PNG files for development, the e-paper panel on the Pi."""

from __future__ import annotations

from pathlib import Path

from zurich_air.config import DisplayConfig
from zurich_air.display.base import Display
from zurich_air.display.mock import MockDisplay
from zurich_air.display.panel_lock import PanelInUseError, PanelLock
from zurich_air.display.waveshare import SpiGpioBus, WaveshareDisplay

AVAILABLE_BACKENDS: tuple[str, ...] = ("mock", "waveshare")


class DisplayUnavailableError(RuntimeError):
    """The configured display backend cannot be used."""


def create_display(
    config: DisplayConfig, output_dir: str | Path | None = None, *, keep_frames: bool = False
) -> Display:
    """The backend selected by ``display.backend``; *keep_frames* applies to the mock."""
    if config.backend == "waveshare":
        return create_waveshare(config)
    if config.backend not in AVAILABLE_BACKENDS:
        raise DisplayUnavailableError(f'display.backend = "{config.backend}" is not available')
    return MockDisplay(output_dir or config.output_dir, keep_frames=keep_frames)


def create_waveshare(config: DisplayConfig) -> WaveshareDisplay:
    """The e-paper panel, holding its lock; raises DisplayUnavailableError if it cannot be
    driven (another process has it, or spidev and gpiozero are missing)."""
    lock = PanelLock()
    try:
        lock.acquire()
    except PanelInUseError as exc:
        raise DisplayUnavailableError(str(exc)) from exc
    try:
        bus = SpiGpioBus()
    except Exception as exc:  # ImportError, or no SPI device, or no permission
        lock.release()
        raise DisplayUnavailableError(
            f"cannot open the panel ({type(exc).__name__}: {exc}); "
            "run zurich-air doctor to see what is missing"
        ) from exc
    return WaveshareDisplay(config, bus, lock=lock)
