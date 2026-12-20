# Zurich Air documentation

Zurich Air is a framed e-paper display of live air traffic around Zürich, driven by a
Raspberry Pi Zero 2 W. These pages cover building one, running it, and changing it. The
[project README](../README.md) has the overview.

## Use it

- [Reading the display](reading-the-display.md): every element on the screen, from the
  radar badges to `NO DATA SINCE`.
- User manual, [English](manual/zurich-air-manual-en.pdf) and
  [German](manual/zurich-air-manual-de.pdf): six printable A4 pages to give with the
  display, for someone who has never seen a radar.
- [Hardware](hardware.md): the parts, how the panel behaves, and how to mat and frame it,
  with photos of the real device.
- [Raspberry Pi setup](raspberry-pi.md): from a blank microSD card to a running service,
  and handing the device over to its new home.
- [Configuration](configuration.md): every setting with its default, and recipes for
  another city, metric altitudes, quiet hours and the ranking.
- [Troubleshooting](troubleshooting.md): what the log and the display are telling you,
  and how to fix common problems.

## Understand it

- [How it works](how-it-works.md): the path from transponder to pixel, how the five
  aircraft are chosen, how the radar and the 1-bit rendering work, and how it keeps running
  unattended.
- [Data sources](data-sources.md): adsb.fi and adsb.lol for traffic, aviationweather.gov
  for the weather, the VRS route table and OurAirports: their terms, rate limits, what is
  sent to them, and privacy.

## Build on it

- [Development](development.md): setup with uv, the project layout, previews, saved
  snapshots, `explain`, tests and CI.
- [Contributing](../CONTRIBUTING.md): how to propose a change and the project's
  guidelines.
