# Hardware

Zurich Air is a small computer behind a picture frame, driving an e-paper screen. This page
lists the parts and explains why they were chosen. How to set up the software is in
[raspberry-pi.md](raspberry-pi.md).

> [!NOTE]
> **Status.** The panel is the Waveshare 4.2inch e-Paper Module V2 (Rev2.2, SSD1683); the
> wiring is in [Connect the panel](raspberry-pi.md#connect-the-panel). The e-paper backend
> runs on the device (December 2026): a full refresh takes 2.0 s, a partial one 0.9 s.
> `zurich-air panel-test` checks a new panel. Until `display.backend = "waveshare"` is set,
> the Pi runs in **mock mode**: it draws each frame to `~/zurich-air/previews/latest.png`.

![Photo of the bare e-paper module lying on bubble wrap, wired to the Pi with a bundle of coloured jumper wires and showing the radar before it was framed](images/photo-build.jpg)

<sub>A real photo of the build before framing: the module on the table, wired to the Pi.</sub>

## Bill of materials

| Part | Notes |
| --- | --- |
| Raspberry Pi Zero 2 W with headers ("Zero 2 WH") | The 40-pin GPIO header comes pre-soldered, so the panel can be connected without soldering. Raspberry Pi calls this version "with headers"; shops often sell it as "WH". |
| Waveshare 4.2-inch e-Paper, 400 × 300 pixels, black and white | Talks SPI. Waveshare sells this size in several variants and revisions; the one used here is the V2 (see [Connect the panel](raspberry-pi.md#connect-the-panel)). |
| microSD card, 16–32 GB, A1 class | From a reputable brand. The Raspberry Pi OS Lite image is about 3 GB; the rest is headroom. An "endurance" card is a good choice for a device that runs around the clock. |
| Power supply, 5 V, 2.5 A, micro-USB | For example the official Raspberry Pi 12.5 W Micro USB Power Supply. It goes into the port labelled **PWR IN**. |
| Picture frame | A solid light oak picture frame for 13 × 18 cm photos (15 × 20 cm outside, 1.5 cm deep, with glass and a stand). See [Frame and assembly](#frame-and-assembly). |
| White photo card, 300 g/m², A4 | For the mat; cut it yourself. |
| Masking tape | To fix the module to the mat and the Pi to the back board. |

Useful to have for rescue, not needed in normal use: a mini-HDMI cable or adapter, and a
micro-USB OTG adapter with a USB keyboard, to work on the Pi directly if it cannot reach
the network (see [troubleshooting.md](troubleshooting.md#the-pi-does-not-join-the-wi-fi)).

## Why these parts

**Raspberry Pi Zero 2 W.** Small enough to hide behind a frame (65 × 30 mm), with Wi-Fi
built in and no fan, so it is silent. Its quad-core 64-bit processor and 512 MB of memory
leave room to spare for one update a minute, at least in mock mode: on the device,
`zurich-air doctor` drew its test frame in 49 ms, and with the service running the whole
system used about 160 MB of memory. It runs the standard 64-bit Raspberry Pi OS, so the
Python packages Zurich Air uses install ready-made instead of being compiled on the device.
Raspberry Pi states it will stay in production until at least January 2030. Its Wi-Fi is
2.4 GHz only, which matters when choosing a network (see
[raspberry-pi.md](raspberry-pi.md#choose-the-wi-fi-to-set-up-on)).

**E-paper.** An e-paper screen reflects light like printed paper instead of glowing: there
is no backlight, it is easy to read in daylight, and it does not light up a room at night.
It keeps showing its image without power and draws power only while it changes the
picture. It is silent. A black-and-white panel matches what Zurich Air draws: every frame
is a 1-bit image, with no grey levels to convert. A full refresh takes seconds rather than
milliseconds, which does not matter for a display that changes once a minute; Zurich Air
only sends a frame when it differs from the one already shown.

**400 × 300 pixels at 4.2 inches.** Enough room for the radar and a list of five flights in
legible type, at a size that suits a small picture frame.

## Power draw

The power draw of the finished device has not been measured. The published figures are:

- **Raspberry Pi Zero 2 W:** Raspberry Pi specifies the input as 5 V DC, 2.5 A
  ([product brief](https://datasheets.raspberrypi.com/rpizero2/raspberry-pi-zero-2-w-product-brief.pdf)).
  That is what the power supply must be able to deliver, not what the Pi draws.
- **Waveshare 4.2-inch e-Paper:** Waveshare gives a typical refresh power of 26.4 mW, a
  standby current below 0.01 µA and a full refresh time of 5 s for its 4.2-inch module
  ([Waveshare manual](https://www.waveshare.com/wiki/4.2inch_e-Paper_Module_Manual)). The
  revision used here may differ.

## Display wiring

The panel is the Waveshare 4.2inch e-Paper Module V2 (Rev2.2, SSD1683) with its 8-pin
cable, which has no PWR wire, and the **BS** jumper at 0 (4-wire SPI). The pinout is in
[Connect the panel](raspberry-pi.md#connect-the-panel). Do not rely on a pinout found
elsewhere for this project, and check the panel's version: the older V1 does not work.

## Refreshing the panel

Measured on the device: a full refresh takes 2.0 s (1.6 s of it waiting for BUSY), a
partial refresh 0.9 s. The backend works like this:

- a full refresh every 20 updates (`display.full_refresh_every`), and whenever more than
  25 % of the pixels change;
- partial refreshes in between, and deep sleep between updates;
- a calm "off" screen when the service stops cleanly.

After a power cut the last picture simply stays, because e-paper keeps it without power.
No ghosting has been a problem with this policy so far; if you see any, lower
`display.full_refresh_every`. `zurich-air panel-test` shows a test frame, a counter and the
"off" screen, and prints the refresh times.

## Frame and assembly

![Photo of the finished frame: a light oak picture frame on a table with the e-paper panel showing a radar of aircraft behind a white mat](images/photo-frame-radar.jpg)

<sub>A real photo of the finished frame.</sub>

**The frame.** A solid light oak picture frame for 13 × 18 cm photos: 15 × 20 cm outside,
1.5 cm deep, with glass and a stand. The mat is made at home from white photo card,
300 g/m² (A4).

**The mat.** Cut a card of 179 × 129 mm with a window of 83 × 62 mm. The panel's active
area is 84.8 × 63.6 mm, so the window is a little smaller and hides the edge of the
picture. The window sits 48 mm from the left and the right edge, 31.5 mm from the top and
35.5 mm from the bottom: 2 mm above the centre on purpose, because a picture looks better
slightly high in a mat.

Tips: draw the lines in pencil on the back of the card; use a fresh blade, a steel ruler
and several light passes rather than one hard cut; cut exactly into the corners; clean the
inside of the glass before closing the frame; and test the cut with ordinary paper first.

**The stack**, from front to back:

1. the glass;
2. the mat;
3. the module, picture forward, fixed to the back of the mat with masking tape on the edge
   of the circuit board, never on the picture;
4. an optional filler card, if anything wobbles;
5. the back board, pressed in by the metal tabs.

The module's plug sits on its right edge (seen from the front), halfway up, with the wires
leaving sideways. The back board therefore needs a notch of about 25 × 50 mm at that edge
so that the plug and the wires can pass to the back. Seen from behind, the notch is on the
**left**. Mark it on the real part before you cut.

The Pi, in its case, is taped to the outside of the back board, and the power cable runs
down from it.

## Other displays

Rendering does not depend on the hardware. One renderer draws every frame as a
black-and-white (1-bit) Pillow image of `display.width` × `display.height` pixels, 400 × 300
by default. A **display backend** then puts that image somewhere: today the mock backend
writes PNG files, and the e-paper backend drives the panel.

A backend is a small class with the two methods of the `Display` interface in
[`src/zurich_air/display/base.py`](../src/zurich_air/display/base.py):

- `show(image)` puts a full frame on the screen. The image is in Pillow mode `"1"` and has
  the display's size. The app calls it only when the frame differs from the one already
  shown.
- `close()` releases the hardware when the program stops. The display keeps showing the
  last frame.

`create_display()` in
[`src/zurich_air/display/__init__.py`](../src/zurich_air/display/__init__.py) picks the
backend named by `display.backend` in the config; the accepted names are checked in
`src/zurich_air/config.py`. Turning the picture (`display.rotation`) is left to hardware
backends.

So another 400 × 300 black-and-white panel could be supported by writing a backend for it.
The layout is computed from the configured width and height, but it was designed and
tested at 400 × 300, so other sizes may need layout work as well. See
[CONTRIBUTING.md](../CONTRIBUTING.md) and [development.md](development.md) before you start.
