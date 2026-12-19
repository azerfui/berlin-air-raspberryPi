"""Driver for the Waveshare 4.2 inch e-Paper Module (V2, SSD1683, 400 x 300, black and white).

The command sequences (reset, init, full and partial refresh, deep sleep) are ported from
Waveshare's ``epd4in2_V2.py``:

    Author: Waveshare team. MIT licence; see THIRD_PARTY_NOTICES.md for the notice.

Everything else (the SPI and GPIO layer, the refresh policy, busy handling, the buffer) is
this project's own. The hardware sits behind :class:`PanelBus`, so that tests can fake it.

**Refresh policy.** The first frame after start is a full refresh (about 2 s on the
panel V2 in use, measured; it flashes); later frames are partial refreshes (about 0.9 s,
no flash). Every ``display.full_refresh_every`` frames a full refresh clears ghosting. So
does a big change: when more than ``FULL_REFRESH_CHANGE`` of the pixels differ from the
frame on the panel (the welcome card to the radar, the radar to a NO DATA screen), a
partial refresh could leave a faint ghost of the old picture, so the refresh is a full one
and the count to the next periodic one starts again.

**Rest between updates** (``display.sleep_between_updates``, the default).
After every refresh the panel goes into deep sleep mode 1, which keeps its RAM, and is
woken (reset and init) for the next one. A partial refresh compares the new frame in RAM
0x24 with the previous one in RAM 0x26, so after waking the driver writes the previous frame
into 0x26 again rather than rely on the RAM surviving the reset.
With ``sleep_between_updates = false`` the panel stays initialised, as in Waveshare's demo,
and sleeps only on close.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from typing import Protocol

from PIL import Image

from zurich_air.config import DisplayConfig
from zurich_air.display.panel_lock import PanelLock

log = logging.getLogger(__name__)

WIDTH, HEIGHT = 400, 300
BYTES_PER_ROW = WIDTH // 8
BUFFER_SIZE = BYTES_PER_ROW * HEIGHT
BUSY_TIMEOUT_S = 30.0
BUSY_POLL_S = 0.005  # a few ms: BUSY is a plain GPIO read, and the CPU stays free
FULL_REFRESH_CHANGE = 0.25  # share of changed pixels above which a refresh is a full one
SLEEP_SETTLE_S = 0.1  # the reference waits 2 s after deep sleep; the command needs far less

# Commands (SSD1683).
SW_RESET = 0x12
DISPLAY_UPDATE_CONTROL_1 = 0x21
DISPLAY_UPDATE_CONTROL_2 = 0x22
MASTER_ACTIVATION = 0x20
BORDER_WAVEFORM = 0x3C
DATA_ENTRY_MODE = 0x11
RAM_X_RANGE = 0x44
RAM_Y_RANGE = 0x45
RAM_X_COUNTER = 0x4E
RAM_Y_COUNTER = 0x4F
WRITE_RAM_NEW = 0x24  # "black" RAM: the frame to show
WRITE_RAM_OLD = 0x26  # "red" RAM: the previous frame, which a partial update compares with
DEEP_SLEEP = 0x10

UPDATE_FULL = 0xF7
UPDATE_PARTIAL = 0xFF


class PanelError(RuntimeError):
    """The panel did not do what was asked of it."""


class PanelBus(Protocol):
    """What the driver needs from the hardware: SPI bytes with DC, RST and BUSY."""

    def reset(self) -> None:
        """The hardware reset pulse: high 100 ms, low 2 ms, high 100 ms."""

    def command(self, byte: int) -> None:
        """Send a command byte (DC low)."""

    def data(self, payload: bytes) -> None:
        """Send data bytes (DC high)."""

    def busy(self) -> bool:
        """Whether BUSY is high, which on this controller means busy."""

    def close(self) -> None:
        """Release SPI and the GPIO lines."""


def changed_share(old: bytes, new: bytes) -> float:
    """The share of pixels (bits) that differ between two frames of equal size."""
    return (int.from_bytes(old, "big") ^ int.from_bytes(new, "big")).bit_count() / (len(old) * 8)


class WaveshareDisplay:
    """The e-paper panel as a :class:`~zurich_air.display.base.Display`."""

    def __init__(
        self,
        config: DisplayConfig,
        bus: PanelBus,
        *,
        lock: PanelLock | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleeper: Callable[[float], None] = time.sleep,
        busy_timeout_s: float = BUSY_TIMEOUT_S,
    ) -> None:
        self.rotation = config.rotation
        self.full_every = config.full_refresh_every
        self.sleep_between = config.sleep_between_updates
        self.bus = bus
        self._lock = lock
        self._clock = clock
        self._sleep = sleeper
        self.busy_timeout_s = busy_timeout_s
        self.frames = 0  # refreshed so far
        self._partials = 0  # partial refreshes since the last full one
        self.last_busy_s = 0.0  # the last BUSY wait
        self.last_refresh_s = 0.0  # the last whole refresh, wake to sleep
        self._previous: bytes | None = None  # the frame on the panel
        self._awake = False  # initialised and not asleep (only when not sleeping between)
        if lock is not None:
            lock.acquire()  # raises PanelInUseError

    # Display protocol

    def show(self, image: Image.Image) -> None:
        """Put *image* on the panel: a full refresh first, then partial ones, with a full
        one after ``display.full_refresh_every - 1`` partial ones, or when the picture
        changes a lot."""
        buffer = self.pack(image)
        if self._previous is None:
            reason = "first frame"
        elif self._partials >= self.full_every - 1:
            reason = "periodic"
        else:
            changed = changed_share(self._previous, buffer)
            reason = f"big change {changed * 100:.0f} %" if changed > FULL_REFRESH_CHANGE else ""
        self._refresh(buffer, reason=reason)

    def show_final(self, image: Image.Image) -> None:
        """The last frame before stopping: always a full refresh, for a clean picture."""
        self._refresh(self.pack(image), reason="final frame")

    def close(self) -> None:
        try:
            if self._awake:
                self._awake = False
                self._deep_sleep()
            self.bus.close()
        finally:
            if self._lock is not None:
                self._lock.release()

    # Frame

    def pack(self, image: Image.Image) -> bytes:
        """The 15 000 bytes of the panel's RAM: row by row, 8 pixels to a byte, most
        significant bit first, 1 = white. Applies ``display.rotation``."""
        if image.size != (WIDTH, HEIGHT):
            raise ValueError(f"the frame is {image.size}, the panel is {(WIDTH, HEIGHT)}")
        if self.rotation == 180:
            image = image.transpose(Image.Transpose.ROTATE_180)
        elif self.rotation != 0:
            raise ValueError(f"rotation {self.rotation} does not fit this landscape panel")
        return image.convert("1").tobytes()

    # Refresh

    def _refresh(self, buffer: bytes, *, reason: str) -> None:
        """A full refresh when *reason* is given (or nothing is on the panel), else partial."""
        full = bool(reason) or self._previous is None
        start = self._clock()
        self.last_busy_s = 0.0
        try:
            # A full refresh always starts from init, as in the reference. A partial one
            # does too after sleep; when staying awake it carries on from the last update.
            if full or self.sleep_between or not self._awake:
                self._wake()
            if full:
                self._write_full(buffer)
            else:
                self._write_partial(self._previous, buffer, restore_old=self.sleep_between)
            self._previous = buffer
            self.frames += 1
            self._partials = 0 if full else self._partials + 1
            self._awake = not self.sleep_between
        except BaseException:
            self._previous = None  # the panel's state is unknown: the next frame is a full one
            self._awake = False
            raise
        finally:
            if self.sleep_between or not self._awake:
                self._deep_sleep()
        self.last_refresh_s = self._clock() - start
        log.info(
            "panel: %s refresh%s in %.2f s (%.2f s waiting for BUSY), frame %d",
            "full" if full else "partial",
            f": {reason or 'no frame on the panel'}" if full else "",
            self.last_refresh_s,
            self.last_busy_s,
            self.frames,
        )

    def _wake(self) -> None:
        """Hardware reset, then the reference's ``init()``."""
        self.bus.reset()
        self._wait_busy()
        self.bus.command(SW_RESET)
        self._wait_busy()
        self._send(DISPLAY_UPDATE_CONTROL_1, 0x40, 0x00)
        self._send(BORDER_WAVEFORM, 0x05)
        self._send(DATA_ENTRY_MODE, 0x03)  # X increments, Y increments
        self._set_window()
        self._wait_busy()

    def _set_window(self) -> None:
        """The RAM window (the whole panel) and the counters at its first byte."""
        self._send(RAM_X_RANGE, 0x00, 0x31)  # 0 .. 49 bytes
        self._send(RAM_Y_RANGE, 0x00, 0x00, 0x2B, 0x01)  # 0 .. 299
        self._send(RAM_X_COUNTER, 0x00)
        self._send(RAM_Y_COUNTER, 0x00, 0x00)

    def _write_full(self, buffer: bytes) -> None:
        """The reference's ``display()``: the frame into both RAMs, then the full update."""
        self.bus.command(WRITE_RAM_NEW)
        self.bus.data(buffer)
        self.bus.command(WRITE_RAM_OLD)
        self.bus.data(buffer)
        self._update(UPDATE_FULL)

    def _write_partial(self, previous: bytes, buffer: bytes, *, restore_old: bool) -> None:
        """The reference's ``display_Partial()``. After sleep (*restore_old*) the previous
        frame is put back into RAM 0x26 first; awake, the reference writes only 0x24."""
        self._send(BORDER_WAVEFORM, 0x80)
        self._send(DISPLAY_UPDATE_CONTROL_1, 0x00, 0x00)
        self._set_window()
        if restore_old:
            self.bus.command(WRITE_RAM_OLD)
            self.bus.data(previous)
            self._set_window()  # the counters moved while writing
        self.bus.command(WRITE_RAM_NEW)
        self.bus.data(buffer)
        self._update(UPDATE_PARTIAL)

    def _update(self, mode: int) -> None:
        self._send(DISPLAY_UPDATE_CONTROL_2, mode)
        self.bus.command(MASTER_ACTIVATION)
        self._wait_busy()

    def _deep_sleep(self) -> None:
        """Deep sleep mode 1 (RAM kept). Never raises: a refresh error comes first."""
        try:
            self._send(DEEP_SLEEP, 0x01)
            self._sleep(SLEEP_SETTLE_S)
        except Exception:
            log.warning("panel: could not put it to sleep", exc_info=True)

    def _send(self, command: int, *data: int) -> None:
        self.bus.command(command)
        if data:
            self.bus.data(bytes(data))

    def _wait_busy(self) -> None:
        start = self._clock()
        while self.bus.busy():
            waited = self._clock() - start
            if waited > self.busy_timeout_s:
                self.last_busy_s += waited
                raise PanelError(
                    f"the panel stayed busy for {self.busy_timeout_s:.0f} s: check the wiring "
                    "(BUSY, RST, power) and the BS jumper (0 = 4-line SPI)"
                )
            self._sleep(BUSY_POLL_S)
        self.last_busy_s += self._clock() - start


class SpiGpioBus:
    """The real thing: spidev for SPI (it drives CS) and gpiozero (lgpio) for DC, RST, BUSY.

    Imported lazily and only here, so that the Mac and CI need neither.
    """

    SPI_BUS, SPI_DEVICE, SPI_HZ = 0, 0, 4_000_000
    DC_PIN, RST_PIN, BUSY_PIN = 25, 17, 24  # BCM numbers

    def __init__(self) -> None:
        import spidev
        from gpiozero import DigitalInputDevice, DigitalOutputDevice
        from gpiozero.pins.lgpio import LGPIOFactory

        factory = LGPIOFactory()  # explicit: a missing lgpio must fail, not fall back
        self._dc = DigitalOutputDevice(self.DC_PIN, initial_value=False, pin_factory=factory)
        self._rst = DigitalOutputDevice(self.RST_PIN, initial_value=True, pin_factory=factory)
        self._busy = DigitalInputDevice(self.BUSY_PIN, pull_up=False, pin_factory=factory)
        self._spi = spidev.SpiDev()
        self._spi.open(self.SPI_BUS, self.SPI_DEVICE)
        self._spi.max_speed_hz = self.SPI_HZ
        self._spi.mode = 0

    def reset(self) -> None:
        self._rst.on()
        time.sleep(0.1)
        self._rst.off()
        time.sleep(0.002)
        self._rst.on()
        time.sleep(0.1)

    def command(self, byte: int) -> None:
        self._dc.off()
        self._spi.writebytes2([byte])

    def data(self, payload: bytes) -> None:
        self._dc.on()
        self._spi.writebytes2(payload)  # any length: spidev splits it itself

    def busy(self) -> bool:
        return bool(self._busy.value)

    def close(self) -> None:
        for resource in (self._spi, self._dc, self._rst, self._busy):
            try:
                resource.close()
            except Exception:
                log.debug("closing %r failed", resource, exc_info=True)
