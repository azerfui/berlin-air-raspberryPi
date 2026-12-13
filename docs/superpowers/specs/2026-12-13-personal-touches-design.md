# Personal touches: title, special days, welcome card and local language

Status: approved 13 December 2026 (with the additions in goals 6, 9 and 10).

## Intent

Zurich Air is often a gift. A few touches make one device feel made for one person: its own
title, the radar centred on their home, a greeting on the days that matter to them, a welcome
card the first time it is plugged in, and human-facing text in their language. Every one of
these is a normal, documented setting: the public defaults stay exactly as today ("ZURICH ·
LIVE AIR TRAFFIC", English, aviation units), and **everything personal (names, places,
birthdays, messages) lives only in the user's git-ignored `config.toml`**, never in code,
tests, docs or the repository.

## Goals

1. **Title.** `display.title`: free text replacing "{LOCATION} · LIVE AIR TRAFFIC". Validated
   at load: a title that does not fit beside the clock is a `ConfigError` (and a `doctor`
   FAIL), never cut off. Bold capitals with diaeresis (Ä Ö Ü) currently render as a bar,
   because synthetic bold doubles the two dots; fix so umlauts show two distinct dots in every
   bold size used.
2. **Centre marker.** The radar centre becomes a small ring with a dot ("you are here",
   option C of the mock-up) instead of "+", for everyone. No label next to it.
3. **Metric throughout.** With metric units, wind is shown in km/h as well (altitudes already
   switch to metres; distances, °C and hPa are already metric).
4. **Language.** `display.language` = "en" (default) or "de". Human-facing text (status lines
   such as NO DATA SINCE / WAITING FOR DATA, greetings, the overhead line, the welcome card
   message) is localised; aviation vocabulary stays English everywhere (callsigns, ARR/DEP,
   LDG/DEP, FT/M, AIRCRAFT, BOARDING PASS, route arrows). German uses Swiss spelling (ss, no ß).
5. **Special days.** On a matching local date the header title is replaced by a greeting
   with a small 1-bit icon (about 13 px: tree, cake, heart/rings, star, egg, Swiss cross,
   candle, sun, moon, clock, plane, …).
   - Built-in calendars, each opt-in by name: Swiss holidays (24–26 Dec, 31 Dec, 1 Jan,
     Easter Sunday and Monday, 1 Aug, Swiss Father's Day = first Sunday of June), Zürich
     (Sechseläuten = third Monday of April unless overridden for a year, Samichlaus 6 Dec, the
     four Advent Sundays), seasons (the two days the clocks change, computed from the time
     zone; June and December solstices, computed), and aviation anniversaries (English, each
     with a cited source in the data file; no unsourced date ships).
   - Personal entries in the config: yearly (`MM-DD`) or one-off (`YYYY-MM-DD`) dates with a
     text and an icon; texts may use `{name}` from a `personal.name` setting.
   - Countdowns: from a start date, the header counts the days to a target date
     ("NOCH 12 TAGE BIS ZU DEN FERIEN"), ending on the day before the target.
   - Several entries on one day: the header alternates between them (one per refresh window
     of about 15 minutes), personal entries first.
   - Every greeting must fit the header; validated at load like the title.
6. **Welcome card.** A boarding-pass screen (BOARDING PASS, PASSENGER, FROM, TO, DATE
   (today), GATE, a short message, "signed", a decorative barcode), configured in a
   `[welcome]` section. Shown **every time the device is plugged in**: at app start when the
   system has been up for less than a few minutes (so a watchdog restart does not show it),
   for a configurable time (default 2 minutes), then the radar. Disabled when `[welcome]` is
   absent. Also `zurich-air preview --scene welcome`. A short partial-refresh sequence is a
   later option, decided with the panel (Milestone 6).
7. **Overhead line.** When an aircraft is within `radar.overhead_km` (default 2.5 km) of the
   centre and below a ceiling (default 3000 m), the footer's airport line is replaced for that
   update by e.g. "ÜBER DEINEM HAUS: SWISS A220 → LHR" ("OVERHEAD: …" in English). Routes only
   when verified, as everywhere.
8. **Rare visitors.** Aircraft of notable types (A380, 747, An-124, Beluga, …, the existing
   `notable_type` list) get a small ★ in their row.

9. **Rotating highlights.** Today the list shows the five highest-scoring aircraft and
   keeps them (stickiness), so most of the ~20 aircraft on the radar are never described.
   New: special aircraft are **pinned** and always keep their row (emergencies first, then
   notable types, helicopters, rescue, military, vintage types), each marked (★ for notable
   and vintage types; helicopters keep their own symbol); the **remaining rows rotate**
   through the other identified aircraft, least recently shown first, ties broken by score,
   each staying for `ranking.rotate_every_s` (default 120 s, a multiple of the update
   interval). Rotation is opt-in (`ranking.rotate = true`); the default stays as today. A new
   small "vintage" type list (e.g. DC-3, Ju 52) joins the notable types. `explain` shows
   pinned and rotating rows.
10. **User manual.** `scripts/render-manual.py` renders a multi-page A4 PDF (see the plan's amendment 2) that includes a printable legend: that explains the
   screen to the recipient: an annotated example frame with numbered callouts and plain
   explanations (title or greeting, clock and live dot, aircraft count, range rings, centre
   ring, ZRH glyph and runways, badges, trails, climb/descend triangles, altitudes,
   `DXB →` / `→ JFK` / `LHR → IST`, ARR/DEP, ★, helicopter symbol, footer: LDG/DEP runways,
   wind direction and speed, temperature, QNH, the overhead line, source, NO DATA states),
   plus a table of the airport codes most often seen, generated from the bundled
   OurAirports data. Language follows `display.language`; title and units follow the config,
   so the personal version comes from the personal `config.toml` without any personal data in
   the repository.

## Non-goals

- Animation in normal operation: every e-paper refresh flashes; motion would make the object
  restless.
- Refreshing the panel faster than once a minute before the panel has been measured
  (Milestone 6 decides partial refresh and the interval; the mock display may update faster
  for testing).
- Detecting the location automatically (IP geolocation is kilometres off and sends data to a
  third party).
- A logbook or statistics (parked in the roadmap).

## Anti-goals

- Clutter: nothing new on screen on an ordinary day except the centre ring.
- Anything personal in the repository, tests, fixtures, docs or commit messages.
- A wrong fact on the wall: aviation dates need a source; computed dates (Easter, Advent,
  clock changes, solstices) need tests across years.
- Text that is cut off: validate fits at load.

## Constraints

400×300 1-bit, B612 only, Pillow plus the standard library, deterministic rendering
(previews and docs images pixel-identical across platforms), all features testable in mock
mode, no new network requests. Deadline: in use by 24 December 2026.

## Approaches

- **A. Generic settings, personal values in `config.toml` (chosen).** Anyone can use every
  feature; the gift is one config file; updates from `main` keep working.
- **B. A private branch with the person hard-coded.** Rejected: personal data near a public
  repository, and the device drifts away from `main`.
- **C. A plug-in or script hook for custom screens.** Rejected: more machinery than eight
  small features need.

## Left to the builder

Pixel art of the icons; the exact layout of the boarding pass; algorithms (Easter: anonymous
Gregorian; solstice: Meeus low precision; clock changes from `zoneinfo` transitions); config
key names beyond those above, documented in `config.example.toml` and
`docs/configuration.md`; examples rendered for the docs with neutral sample names only.
