"""Write the user manual: a six-page A4 PDF for whoever lives with the display.

    uv run python scripts/render-manual.py [--config config.toml] [--language en|de]
        [--paper a4|postcard] [--out previews/manual.pdf] [--from YYYY-MM-DD]
        [--no-route-cache]

It explains the screen to someone who has never seen a radar: a cover, the screen with
numbered callouts, its numbers and symbols, the airport codes seen most often, everyday
use, and the special days of the next twelve months (from ``--from``, default today). The
screens come from the real renderer, fed with the synthetic typical scene: every flight in
them is invented. Title, units, language, special days and the contact line come from the
configuration, so a personal config.toml makes the personal manual and nothing personal is
stored in the repository. The airport codes are those of the cached routes
(``routes.cache_dir``), most frequent first; without a cache, or with --no-route-cache, a
fixed list of frequent destinations from Zürich.

Pages are black and white at 300 dpi, drawn like the panel, and the PDF carries a fixed
title and no dates, so the same inputs (and Pillow build) always give the same file. The
public copies in docs/manual/ come from the default settings without the route cache:

    uv run python scripts/render-manual.py --no-route-cache --language en \\
        --out docs/manual/zurich-air-manual-en.pdf

and the same with ``de``.

With ``--paper postcard`` it writes the postcard edition instead, for a borderless photo
printer: six or seven landscape cards of 148 x 100 mm (default
previews/manual-postcard.pdf), one topic each, with shorter texts in the same type, and
each card as a JPEG beside the PDF (<stem>-1.jpg, ...) for printers that print from a
memory card or a phone. Nothing comes nearer the edge than 7 mm, which such a printer may
crop; a text that does not fit its card is an error, not a quiet loss.
"""

from __future__ import annotations

import argparse
import dataclasses
import functools
import importlib.util
import math
import re
import sys
import unicodedata
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

from PIL import Image, ImageDraw, ImageFont

from zurich_air import i18n
from zurich_air.cli import preview_scene
from zurich_air.config import LANGUAGES, Config, ConfigError, in_radar_range, load_config
from zurich_air.data import airports as airport_data
from zurich_air.data import synthetic
from zurich_air.data.aircraft import Aircraft
from zurich_air.data.airports import Airport
from zurich_air.data.reference import operator_name
from zurich_air.data.routes import cached_routes
from zurich_air.days import Greeting, dates
from zurich_air.days.calendars import calendar_days, load_anniversaries
from zurich_air.days.select import ALTERNATE_EVERY_MIN, countdown_span, personal_date
from zurich_air.processing.geo import M_PER_FT
from zurich_air.processing.route_check import VerifiedRoute
from zurich_air.rendering import fit, formatting
from zurich_air.rendering import layout as screen
from zurich_air.rendering.flight_list import row_baselines
from zurich_air.rendering.fonts import cap_height, draw_text, font, text_width
from zurich_air.rendering.header import draw_header
from zurich_air.rendering.layout import Layout
from zurich_air.rendering.radar import _SQUARE, draw_radar  # the radar's unknown-direction square
from zurich_air.rendering.renderer import Renderer, Scene
from zurich_air.rendering.symbols import (
    ARROW_SIZE,
    DART,
    STAR_SIZE,
    Sprite,
    arrow,
    draw_dot,
    draw_star,
    draw_trend,
    helicopter,
    sprite,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "previews" / "manual.pdf"


def _docs_script() -> ModuleType:
    """scripts/render-docs-images.py as a module, for its callout and caption helpers."""
    name = "render_docs_images"
    if name in sys.modules:  # already loaded, by the docs tests for instance
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(
        name, Path(__file__).with_name("render-docs-images.py")
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module  # dataclasses look their module up here
    spec.loader.exec_module(module)
    return module


docs = _docs_script()
Callout = docs.Callout

# --- the page ---------------------------------------------------------------------------------

PAGE_SIZE = (2480, 3508)  # A4 at 300 dpi
DPI = 300
LEFT = RIGHT = 236  # 20 mm
TOP = 236
BOTTOM = PAGE_SIZE[1] - 250  # content ends above this
WIDTH = PAGE_SIZE[0] - LEFT - RIGHT
FOOTER_BASELINE = PAGE_SIZE[1] - 140
BLACK, WHITE = (0, 0, 0), (255, 255, 255)

# Type sizes in pixels at 300 dpi (1 pt is 4.17 px). Everything is set in B612.
TEXT, TEXT_LEADING = 40, 56  # 9.6 pt
NOTE, NOTE_LEADING = 32, 44
LEAD, LEAD_LEADING = 50, 68
HEADING = 52
TITLE = 104
KICKER = 30
KICKER_TRACKING = 7

FRAME_SCALE = 3  # the screen explained: 10 cm wide, a little larger than the panel
COVER_SCALE = 4
LABEL_SCALE = 4  # screen labels beside the text
SMALL_LABEL_SCALE = 3  # the longer ones, and greetings
FRAME_MARGIN = (126, 112, 126, 112)  # left, top, right, bottom: room for the numbers
STRIP_ROWS = (268, 300)  # screen rows of a footer strip: its rule and the line below
STRIP_GAP = 10  # screen pixels between the two strips
STRIP_MARGIN = (126, 12, 126, 12)
CALLOUTS = docs.CalloutStyle(
    radius=30, text=34, nudge=1.5, dot=5.5, halo=4, line=3, ring=3.5,
    ink=BLACK, paper=WHITE, page=WHITE,
)  # fmt: skip
SOURCE_LABEL = "ADSB.FI"  # what the live display names in the footer
PDF_TITLE = {"en": "Zurich Air: User manual", "de": "Zurich Air: Bedienungsanleitung"}


@dataclass(frozen=True)
class Paper:
    """A sheet at 300 dpi: its size and the box its content keeps inside, in pixels."""

    size: tuple[int, int]
    box: tuple[int, int, int, int]  # left, top, right, bottom (exclusive)
    strict: bool = False  # text or ink outside the box is an Overflow, not a quiet mistake

    @property
    def left(self) -> int:
        return self.box[0]

    @property
    def right(self) -> int:
        return self.box[2]

    @property
    def width(self) -> int:
        return self.box[2] - self.box[0]


class Overflow(ValueError):
    """Content that runs out of the box of a strict sheet, such as a text too long for its card."""


A4 = Paper(PAGE_SIZE, (LEFT, TOP, PAGE_SIZE[0] - RIGHT, BOTTOM))  # the footer sits below BOTTOM

# The postcard edition: landscape cards of 148 x 100 mm for a borderless photo printer, which
# enlarges the picture a little and crops 2-3 mm at each edge.
CARD_SIZE = (1748, 1181)
CARD_SAFE = 83  # 7 mm: nothing may come nearer the edge than this
CARD_MARGIN = 94  # 8 mm: where the content of a card starts
POSTCARD = Paper(
    CARD_SIZE,
    (CARD_MARGIN, CARD_MARGIN, CARD_SIZE[0] - CARD_MARGIN, CARD_SIZE[1] - CARD_MARGIN),
    strict=True,
)

# --- the words --------------------------------------------------------------------------------

# Keyed texts, English and German (Swiss spelling: "ss", never "ß"). **bold**, `a screen
# label` (bold, never broken) and <up>, <down> and <star> (the screen's own symbols) mark
# them up; {fields} are filled from the configuration and the example screen.
MANUAL_TEXT: dict[str, dict[str, str]] = {
    "en": {
        "manual": "User manual",
        "cover.lead": "The aircraft around {place}, live, on a quiet screen for the wall.",
        "cover.1": (
            "This screen shows the aircraft flying around {place} right now, much as an air "
            "traffic controller sees them: a map of the sky on the left and, on the right, "
            "the five aircraft most worth a look."
        ),
        "cover.2": (
            "It looks after itself. There are no buttons and nothing to set: plug it in, and "
            "it updates {every}, a little less often at night."
        ),
        "cover.2.always": (
            "It looks after itself. There are no buttons and nothing to set: plug it in, and "
            "it updates {every}, day and night."
        ),
        "contents": "In this manual",
        "invented": "Every flight in the pictures of this manual is invented.",
        "p2": "The screen at a glance",
        "p3": "Numbers and symbols",
        "p4": "Airport codes",
        "p5": "Everyday use",
        "p6": "Special days",
        # The screen at a glance
        "p2.intro": (
            "Everything on the screen, numbered. The next page explains the numbers and "
            "symbols in more detail."
        ),
        "p2.strips": "Sometimes the bottom line says something else:",
        "1": "**Title.** The place the map is centred on. On special days, a greeting.",
        "1.own": "**Title.** The display's own name. On special days, a greeting.",
        "2": (
            "**Clock.** The time of the last update. The dot beside it is filled while fresh "
            "data arrives."
        ),
        "3": "**Aircraft count.** All the aircraft on the map right now.",
        "4": "**North.** Always at the top. The ticks round the edge mark every 10°.",
        "5": "**Range rings.** One every {ring}. The edge is {range} from the centre.",
        "6": "**The centre.** {place}, the middle of the map.",
        "7": "**The airport.** {airport}: its runways and its code, {code}.",
        "8": "**An aircraft.** It points the way it is flying.",
        "9": "**Trail.** Where the aircraft has just been.",
        "10": "**Number.** Leads to the row of the list with the same number.",
        "11": (
            "**First line.** The call sign and the altitude, with <up> climbing or <down> "
            "descending."
        ),
        "12": ("**Second line.** Airline and aircraft type, then where it comes from or is going."),
        "13": "**Star.** A rare or very large aircraft: worth a look.",
        "14": "**Airport line.** The runways in use and the weather at the airport.",
        "15": "**Data source.** Who supplies the aircraft data.",
        "16": "**Overhead.** An aircraft right above the centre of the map is named here.",
        "17": (
            "**No data.** Since when no new data has arrived. The dot beside the clock is "
            "then hollow."
        ),
        # Numbers and symbols
        "p3.intro": "What the short words and numbers on the screen mean.",
        "p3.list": "In the list",
        "callsign": (
            "The **call sign**, the flight's name on the radio: {airline_code} stands for "
            "the airline, {airline}, and {flight} is the flight number."
        ),
        "altitude.aviation": (
            "The **altitude** above sea level, in feet: `{altitude}` is about {metres}. "
            "<down> means descending, <up> climbing; no triangle, flying level."
        ),
        "altitude.metric": (
            "The **altitude** above sea level, in metres. <down> means descending, <up> "
            "climbing; no triangle, flying level."
        ),
        "level": (
            "From {transition} up, a **flight level**, in hundreds of feet: `{level}` is "
            "{level_feet}, about {level_metres}. Airliners cruise around `FL350`, almost "
            "11\u00a0km up."
        ),
        "type": (
            "**Airline and aircraft type.** <star> in front marks a rare or very large "
            "aircraft, such as this A380, a Boeing 747 or a vintage plane."
        ),
        "arrival": "Coming **from {origin}**, landing here.",
        "departure": "Has just taken off, bound **for {destination}**.",
        "overflight": "Passing over, **from {origin} to {destination}**.",
        "phase": (
            "No route known: `ARR` is coming in to land at {city}, `DEP` has just taken "
            "off from there."
        ),
        "arrow": (
            "Otherwise an arrow shows the direction of flight, north up as on the map: here "
            "towards the {direction}."
        ),
        "routes.note": (
            "A route is shown only once the aircraft is seen flying it. The arrow reads from "
            "where it comes from to where it goes."
        ),
        "p3.airport": "In the airport line",
        "landing": (
            "Aircraft are **landing** on runway {runway}. A runway is named after the way it "
            "points: {runway} points to {degrees}, roughly {direction}."
        ),
        "taking_off": "Aircraft are **taking off** from runway {runway}, towards the {direction}.",
        "wind.aviation": (
            "The **wind** blows from {degrees}, the {direction}, at {speed}\u00a0knots, about "
            "{kmh}\u00a0km/h, with gusts up to {gust}. Aircraft take off and land into the wind "
            "where they can."
        ),
        "wind.metric": (
            "The **wind** blows from {degrees}, the {direction}, at {speed}\u00a0km/h, with gusts "
            "up to {gust}\u00a0km/h. Aircraft take off and land into the wind where they can."
        ),
        "temperature": "The **temperature** at the airport.",
        "qnh": (
            "The **air pressure** in hectopascals, which pilots set their altimeters to. "
            "1030 and more usually means settled weather, below 1000 unsettled."
        ),
        "p3.map": "On the map",
        "helicopter": "A **helicopter**, seen from above, with its rotor.",
        "others": (
            "**Other aircraft**: an arrowhead, or a small dot when the direction is unknown."
        ),
        "centre": "**{place}**, the centre. Distances are true: halfway to the edge is {half}.",
        "dot": "**Filled**: fresh data. **Hollow**: none for a few minutes.",
        "count": "**All the aircraft** on the map, with or without a number.",
        "range": "**Rings** every {ring}, and how far the map reaches: {range}.",
        # Airport codes
        "p4.intro": (
            "The three letters in a route are an airport's code, the same as on a boarding "
            "pass or a luggage tag. These are the ones you will see most often."
        ),
        "p4.source": "Airport data: OurAirports, in the public domain.",
        # Everyday use
        "p5.intro": "It runs by itself. Here is what is good to know.",
        "p5.setup": "Setting up",
        "p5.messages": "Messages on the screen",
        "p5.know": "Good to know",
        "start.head": "Switching on",
        "start": (
            "Plug it in. After a minute or two the map appears; until the first data has "
            "arrived, the list says `{waiting}`."
        ),
        "start.welcome": (
            "Plug it in. First a boarding pass welcomes you, for about {welcome}; "
            "then the map appears. Until the first data has arrived, the list says "
            "`{waiting}`."
        ),
        "place.head": "Where to put it",
        "place": (
            "Wherever you like to look: on a shelf or on the wall, near a socket and within "
            "reach of your Wi-Fi. Like paper, the screen has no light of its own. Keep it "
            "dry and away from heat."
        ),
        "power.head": "Power",
        "power": (
            "Leave it plugged in, day and night. It is silent and uses very little power. "
            "Unplugged, the screen keeps its last picture: the clock tells you whether it is "
            "running."
        ),
        "rhythm.head": "Day and night",
        "rhythm": (
            "It updates {every}. From {quiet_from} to {quiet_to} only every {quiet_every}, "
            "so at night the clock can be a little behind."
        ),
        "rhythm.always": "It updates {every}, day and night.",
        "stale": (
            "No new data for more than {stale}, perhaps because the Wi-Fi or the "
            "internet is down. The last picture stays, and the dot beside the clock turns "
            "hollow. Nothing to do: it keeps trying and recovers by itself."
        ),
        "waiting": (
            "After {hide} without data the map and the list are cleared, so that "
            "aircraft long gone never look as if they were still there."
        ),
        "empty": (
            "Data is arriving, but nothing is flying nearby. Late at night that is quite normal."
        ),
        "stuck.head": "If it looks stuck",
        "stuck": (
            "If the clock has not moved for half an hour during the day: unplug it, wait ten "
            "seconds, and plug it back in. That cures almost everything."
        ),
        "wifi.head": "A new Wi-Fi",
        "wifi": (
            "The display knows only the Wi-Fi it was set up with. After a new router or a "
            "new Wi-Fi password it has to be set up again: ask whoever set it up."
        ),
        "data.head": "Where the data comes from",
        "data": (
            "Aircraft send out their position by radio, several times a second; this is "
            "called ADS-B. Volunteers all over the world receive these signals and share "
            "them for free. The display asks them {every} which aircraft are around "
            "{place}. The weather is the airport's official report."
        ),
        "privacy.head": "Privacy",
        "privacy": (
            "The display only asks for the aircraft around the centre of the map, for the "
            "airport's weather and for the airlines' lists of routes, giving no more than an "
            "airline's code. It has no camera, no microphone and no account. Aircraft whose "
            "owners asked not to be tracked are never named."
        ),
        "privacy.no_routes": (
            "The display only asks for the aircraft around the centre of the map and for "
            "the airport's weather. It has no camera, no microphone and no account. Aircraft "
            "whose owners asked not to be tracked are never named."
        ),
        "contact.head": "Questions?",
        # Special days
        "p6.intro": (
            "On some days the title at the top makes way for a greeting with a small "
            "picture. When a day has several, they take turns every {alternate} minutes."
        ),
        "p6.example": "For example, on {day}:",
        "calendars": "Calendars",
        "on": "On.",
        "off": "Off.",
        "swiss.head": "Swiss holidays",
        "swiss": (
            "Christmas Eve and Christmas, St Stephen's Day, New Year's Eve and New Year, "
            "Epiphany, Good Friday, Easter and Easter Monday, Ascension, Pentecost and Whit "
            "Monday, Mother's and Father's Day, the Federal Fast and the National Day on "
            "1\u00a0August."
        ),
        "zurich.head": "Zürich",
        "zurich": (
            "Berchtold's Day, Labour Day on 1\u00a0May, Sechseläuten, Knabenschiessen, "
            "Samichlaus on 6\u00a0December and the four Sundays of Advent."
        ),
        "seasons.head": "Seasons",
        "seasons": (
            "The start and end of summer time, the first day of spring and of autumn, and "
            "the longest and the shortest day."
        ),
        "aviation.head": "Aviation history",
        "aviation": "{anniversaries} anniversaries of famous flights and firsts, in English.",
        "calendars.none": (
            "None is switched on yet. Whoever set up the display can switch them on."
        ),
        "coming": "Coming up",
        "surprise": "Plus a few days of your own. Which ones is a surprise.",
        "own.head": "Days of your own",
        "coming.from": "The next 12 months, from {day}",
        "countdown": "counting down, one day less each day",
        "more": "… and {more} more",
        "own": (
            "Days of your own can be added too, such as birthdays, anniversaries or a "
            "countdown to a party. They are then listed here, with their dates. A countdown "
            "looks like this:"
        ),
        "sample.countdown": "12 DAYS TO THE PARTY",
        # The postcards: a "card." text stands in for the text of the same key without it
        "card.cover.2": (
            "It looks after itself: no buttons, nothing to set. Plug it in, and it updates "
            "{every}, a little less often at night."
        ),
        "card.cover.2.always": (
            "It looks after itself: no buttons, nothing to set. Plug it in, and it updates "
            "{every}, day and night."
        ),
        "card.title": "**Title**, or a greeting",
        "card.clock": "**Clock**: the last update",
        "card.centre": "**{place}**, the centre",
        "card.rings": "**Rings** every {ring}",
        "card.airport": "**{code}**, the airport",
        "card.aircraft": "**An aircraft**, pointing the way it flies",
        "card.trail": "**Trail**: where it has been",
        "card.number": "**Number**: its row in the list",
        "card.list": "**The list**: the five most worth a look",
        "card.footer": "**Airport line**: runways and weather",
        "card.next": "The next two cards explain the list and the airport line.",
        "card.p3": "Rows and symbols",
        "card.callsign": "**Call sign**: {airline_code} for {airline}, {flight} the flight number.",
        "card.altitude.aviation": "**Altitude**, about {metres}: <down> descending, <up> climbing.",
        "card.altitude.metric": "**Altitude** in metres: <down> descending, <up> climbing.",
        "card.level": (
            "From {transition} up, a **flight level** in hundreds of feet: `{level}` is "
            "{level_feet}."
        ),
        "card.type": "**Airline and type.** <star> marks a rare or very large aircraft.",
        "card.phase": "No route known: `ARR` is landing at {city}, `DEP` has just taken off.",
        "card.arrow": "Otherwise an arrow: the way it flies, here {direction}.",
        "card.p3.airport": "The airport line",
        "card.landing": (
            "Aircraft are **landing** on runway {runway}: it points to {degrees}, roughly "
            "{direction}."
        ),
        "card.wind.aviation": (
            "The **wind** blows from {degrees}, the {direction}, at {speed}\u00a0knots (about "
            "{kmh}\u00a0km/h), gusts up to {gust}."
        ),
        "card.wind.metric": (
            "The **wind** blows from {degrees}, the {direction}, at {speed}\u00a0km/h, gusts up "
            "to {gust}\u00a0km/h."
        ),
        "card.qnh": (
            "The **air pressure** in hectopascals: 1030 and more means settled weather, below "
            "1000 unsettled."
        ),
        "card.p4.intro": (
            "The three letters of a route are an airport's code, as on a luggage tag."
        ),
        "card.power": (
            "Leave it plugged in, day and night. It updates {every}; from {quiet_from} to "
            "{quiet_to} only every {quiet_every}."
        ),
        "card.power.always": "Leave it plugged in, day and night. It updates {every}.",
        "card.stale": "No data for {stale}. It keeps trying by itself.",
        "card.waiting": "After {hide} without data the map is cleared.",
        "card.empty": "Nothing is flying nearby: quite normal at night.",
        "card.stuck": (
            "If the clock stands still for half an hour by day: unplug it, wait ten seconds, "
            "plug it back in."
        ),
        "card.wifi": (
            "It knows only its own Wi-Fi. New router or password? Ask whoever set it up."
        ),
        "card.privacy.head": "Data and privacy",
        "card.privacy": (
            "From volunteers' ADS-B receivers, the airport and the airlines. No camera, "
            "microphone or account."
        ),
        "card.symbols": (
            "On the map: a **helicopter**; **other aircraft** as an arrowhead, or a dot when "
            "the direction is unknown."
        ),
        "card.privacy.no_routes": (
            "From volunteers' ADS-B receivers and the airport. No camera, microphone or account."
        ),
        "card.calendars.on": "Switched on: {calendars}.",
        "card.p6.intro": "On some days the title makes way for a greeting with a small picture.",
        "and": "and",
    },
    "de": {
        "manual": "Bedienungsanleitung",
        "cover.lead": "Die Flugzeuge rund um {place}, live, auf einem stillen Bildschirm.",
        "cover.1": (
            "Dieser Bildschirm zeigt die Flugzeuge, die gerade rund um {place} unterwegs "
            "sind, ähnlich wie ein Fluglotse sie sieht: links eine Karte des Himmels, rechts "
            "die fünf, die gerade am interessantesten sind."
        ),
        "cover.2": (
            "Er läuft von selbst. Es gibt keine Knöpfe und nichts einzustellen: Einstecken "
            "genügt, dann aktualisiert er sich {every}, nachts etwas seltener."
        ),
        "cover.2.always": (
            "Er läuft von selbst. Es gibt keine Knöpfe und nichts einzustellen: Einstecken "
            "genügt, dann aktualisiert er sich {every}, Tag und Nacht."
        ),
        "contents": "In dieser Anleitung",
        "invented": "Alle Flüge auf den Bildern dieser Anleitung sind erfunden.",
        "p2": "Der Bildschirm auf einen Blick",
        "p3": "Zahlen und Zeichen",
        "p4": "Flughafen-Codes",
        "p5": "Im Alltag",
        "p6": "Besondere Tage",
        "p2.intro": (
            "Alles auf dem Bildschirm, nummeriert. Die nächste Seite erklärt die Zahlen und "
            "Zeichen genauer."
        ),
        "p2.strips": "Manchmal steht in der untersten Zeile etwas anderes:",
        "1": "**Titel.** Der Ort in der Mitte der Karte. An besonderen Tagen ein Gruss.",
        "1.own": "**Titel.** Der eigene Name des Geräts. An besonderen Tagen ein Gruss.",
        "2": (
            "**Uhr.** Die Zeit der letzten Aktualisierung. Der Punkt daneben ist gefüllt, "
            "solange frische Daten kommen."
        ),
        "3": "**Anzahl.** Alle Flugzeuge, die gerade auf der Karte sind.",
        "4": "**Norden.** Immer oben. Die Striche am Rand markieren alle 10°.",
        "5": "**Ringe.** Einer alle {ring}. Der Rand ist {range} von der Mitte entfernt.",
        "6": "**Die Mitte.** {place}, der Mittelpunkt der Karte.",
        "7": "**Der Flughafen.** {airport}: seine Pisten und sein Code, {code}.",
        "8": "**Ein Flugzeug.** Es zeigt in seine Flugrichtung.",
        "9": "**Spur.** Wo das Flugzeug gerade war.",
        "10": "**Nummer.** Führt zur Zeile der Liste mit derselben Nummer.",
        "11": "**Erste Zeile.** Rufzeichen und Höhe, mit <up> steigend oder <down> sinkend.",
        "12": (
            "**Zweite Zeile.** Fluggesellschaft und Flugzeugtyp, dann woher es kommt oder "
            "wohin es fliegt."
        ),
        "13": "**Stern.** Ein seltenes oder sehr grosses Flugzeug: Ein Blick lohnt sich.",
        "14": "**Flughafenzeile.** Die Pisten in Betrieb und das Wetter am Flughafen.",
        "15": "**Datenquelle.** Woher die Flugdaten kommen.",
        "16": ("**Über dem Haus.** Ein Flugzeug genau über der Kartenmitte wird hier genannt."),
        "17": (
            "**Keine Daten.** Seit wann keine neuen Daten mehr gekommen sind. Der Punkt "
            "neben der Uhr ist dann leer."
        ),
        "p3.intro": "Was die kurzen Wörter und Zahlen auf dem Bildschirm bedeuten.",
        "p3.list": "In der Liste",
        "callsign": (
            "Das **Rufzeichen**, der Name des Flugs am Funk: {airline_code} steht für die "
            "Fluggesellschaft, {airline}, {flight} ist die Flugnummer."
        ),
        "altitude.aviation": (
            "Die **Höhe** über Meer, in Fuss: `{altitude}` sind etwa {metres}. <down> heisst "
            "sinkend, <up> steigend; ohne Dreieck bleibt die Höhe gleich."
        ),
        "altitude.metric": (
            "Die **Höhe** über Meer, in Metern. <down> heisst sinkend, <up> steigend; ohne "
            "Dreieck bleibt die Höhe gleich."
        ),
        "level": (
            "Ab {transition} eine **Flugfläche**, englisch flight level, in Hunderten von "
            "Fuss: `{level}` sind {level_feet}, etwa {level_metres}. Verkehrsflugzeuge reisen "
            "meist um `FL350`, fast 11\u00a0km hoch."
        ),
        "type": (
            "**Fluggesellschaft und Flugzeugtyp.** <star> davor markiert ein seltenes oder "
            "sehr grosses Flugzeug, etwa diesen A380, eine Boeing 747 oder einen Oldtimer."
        ),
        "arrival": "Kommt **aus {origin}** und landet hier.",
        "departure": "Ist eben gestartet, unterwegs **nach {destination}**.",
        "overflight": "Fliegt vorbei, **von {origin} nach {destination}**.",
        "phase": (
            "Ohne bekannte Route: `ARR` setzt zur Landung in {city} an, `DEP` ist eben dort "
            "gestartet."
        ),
        "arrow": (
            "Sonst zeigt ein Pfeil die Flugrichtung, Norden oben wie auf der Karte: hier "
            "Richtung {direction}."
        ),
        "routes.note": (
            "Eine Route erscheint erst, wenn das Flugzeug sie erkennbar fliegt. Der Pfeil "
            "führt von der Herkunft zum Ziel."
        ),
        "p3.airport": "In der Flughafenzeile",
        "landing": (
            "Flugzeuge **landen** auf Piste {runway}. Eine Piste heisst nach ihrer Richtung: "
            "{runway} zeigt auf {degrees}, etwa nach {direction}."
        ),
        "taking_off": "Flugzeuge **starten** auf Piste {runway}, Richtung {direction}.",
        "wind.aviation": (
            "Der **Wind** kommt aus {degrees}, also von {direction}, mit {speed}\u00a0Knoten, etwa "
            "{kmh}\u00a0km/h, in Böen bis {gust}. Flugzeuge starten und landen wenn möglich "
            "gegen den Wind."
        ),
        "wind.metric": (
            "Der **Wind** kommt aus {degrees}, also von {direction}, mit {speed}\u00a0km/h, in "
            "Böen bis {gust}\u00a0km/h. Flugzeuge starten und landen wenn möglich gegen den Wind."
        ),
        "temperature": "Die **Temperatur** am Flughafen.",
        "qnh": (
            "Der **Luftdruck** in Hektopascal, nach dem die Piloten ihre Höhenmesser "
            "stellen. Ab 1030 meist beständiges Wetter, unter 1000 eher wechselhaftes."
        ),
        "p3.map": "Auf der Karte",
        "helicopter": "Ein **Helikopter**, von oben gesehen, mit seinem Rotor.",
        "others": (
            "**Andere Flugzeuge**: eine Pfeilspitze, ein kleiner Punkt bei unbekannter Richtung."
        ),
        "centre": (
            "**{place}**, die Mitte. Die Abstände stimmen: Auf halbem Weg zum Rand sind es {half}."
        ),
        "dot": "**Gefüllt**: frische Daten. **Leer**: seit ein paar Minuten keine.",
        "count": "**Alle Flugzeuge** auf der Karte, mit und ohne Nummer.",
        "range": "**Ringe** alle {ring}, und so weit reicht die Karte: {range}.",
        "p4.intro": (
            "Die drei Buchstaben einer Route sind der Code eines Flughafens, derselbe wie "
            "auf der Bordkarte oder dem Gepäckanhänger. Diese wirst du am häufigsten sehen."
        ),
        "p4.source": "Flughafendaten: OurAirports, gemeinfrei.",
        "p5.intro": "Das Gerät läuft von selbst. Das hier ist gut zu wissen.",
        "p5.setup": "Aufstellen",
        "p5.messages": "Meldungen auf dem Bildschirm",
        "p5.know": "Gut zu wissen",
        "start.head": "Einschalten",
        "start": (
            "Einstecken. Nach ein, zwei Minuten erscheint die Karte; bis die ersten Daten "
            "da sind, steht in der Liste `{waiting}`."
        ),
        "start.welcome": (
            "Einstecken. Zuerst begrüsst dich eine Bordkarte, etwa {welcome} lang; "
            "dann erscheint die Karte. Bis die ersten Daten da sind, steht in der Liste "
            "`{waiting}`."
        ),
        "place.head": "Der richtige Platz",
        "place": (
            "Wo du gerne hinschaust: auf einem Regal oder an der Wand, nahe einer Steckdose "
            "und in Reichweite des WLANs. Wie Papier leuchtet der Bildschirm nicht selbst. "
            "Vor Nässe und Hitze schützen."
        ),
        "power.head": "Strom",
        "power": (
            "Einfach eingesteckt lassen, Tag und Nacht. Es ist lautlos und braucht sehr "
            "wenig Strom. Ausgesteckt behält der Bildschirm sein letztes Bild: Ob es läuft, "
            "verrät die Uhr."
        ),
        "rhythm.head": "Tag und Nacht",
        "rhythm": (
            "Es aktualisiert sich {every}. Von {quiet_from} bis {quiet_to} nur alle "
            "{quiet_every}; nachts kann die Uhr darum etwas nachgehen."
        ),
        "rhythm.always": "Es aktualisiert sich {every}, Tag und Nacht.",
        "stale": (
            "Seit mehr als {stale} keine neuen Daten, vielleicht weil das WLAN oder "
            "das Internet streikt. Das letzte Bild bleibt, der Punkt neben der Uhr wird "
            "leer. Nichts zu tun: Es probiert weiter und erholt sich von selbst."
        ),
        "waiting": (
            "Nach {hide} ohne Daten werden Karte und Liste geleert, damit längst "
            "weggeflogene Flugzeuge nie aussehen, als wären sie noch da."
        ),
        "empty": (
            "Es kommen Daten, aber in der Nähe fliegt nichts. Spät in der Nacht ist das "
            "ganz normal."
        ),
        "stuck.head": "Falls es hängt",
        "stuck": (
            "Steht die Uhr tagsüber eine halbe Stunde still: Stecker ziehen, zehn Sekunden "
            "warten, wieder einstecken. Das hilft fast immer."
        ),
        "wifi.head": "Neues WLAN",
        "wifi": (
            "Das Gerät kennt nur das WLAN, mit dem es eingerichtet wurde. Nach einem neuen "
            "Router oder einem neuen WLAN-Passwort muss es neu eingerichtet werden: Frag "
            "die Person, die es eingerichtet hat."
        ),
        "data.head": "Woher die Daten kommen",
        "data": (
            "Flugzeuge funken mehrmals pro Sekunde ihre Position; das heisst ADS-B. "
            "Freiwillige auf der ganzen Welt empfangen diese Signale und teilen sie "
            "kostenlos. Das Gerät fragt sie {every}, welche Flugzeuge rund um {place} "
            "unterwegs sind. Das Wetter ist der offizielle Bericht des Flughafens."
        ),
        "privacy.head": "Privatsphäre",
        "privacy": (
            "Das Gerät fragt nur nach den Flugzeugen rund um die Kartenmitte, nach dem "
            "Wetter am Flughafen und nach den Routenlisten der Fluggesellschaften; dafür "
            "nennt es nicht mehr als deren Kürzel. Es hat keine Kamera, kein Mikrofon und "
            "kein Konto. Flugzeuge, deren Halter nicht verfolgt werden wollen, nennt es nie."
        ),
        "privacy.no_routes": (
            "Das Gerät fragt nur nach den Flugzeugen rund um die Kartenmitte und nach dem "
            "Wetter am Flughafen. Es hat keine Kamera, kein Mikrofon und kein Konto. "
            "Flugzeuge, deren Halter nicht verfolgt werden wollen, nennt es nie."
        ),
        "contact.head": "Fragen?",
        "p6.intro": (
            "An manchen Tagen weicht der Titel oben einem Gruss mit einem kleinen Bild. Hat "
            "ein Tag mehrere, wechseln sie sich alle {alternate} Minuten ab."
        ),
        "p6.example": "Zum Beispiel am {day}:",
        "calendars": "Kalender",
        "on": "Ein.",
        "off": "Aus.",
        "swiss.head": "Schweizer Feiertage",
        "swiss": (
            "Heiligabend und Weihnachten, Stephanstag, Silvester und Neujahr, Dreikönigstag, "
            "Karfreitag, Ostern und Ostermontag, Auffahrt, Pfingsten und Pfingstmontag, "
            "Mutter- und Vatertag, Bettag und der Nationalfeiertag am 1.\u00a0August."
        ),
        "zurich.head": "Zürich",
        "zurich": (
            "Berchtoldstag, 1.\u00a0Mai, Sechseläuten, Knabenschiessen, Samichlaus am "
            "6.\u00a0Dezember und die vier Adventssonntage."
        ),
        "seasons.head": "Jahreszeiten",
        "seasons": (
            "Beginn und Ende der Sommerzeit, Frühlings- und Herbstanfang, der längste und "
            "der kürzeste Tag."
        ),
        "aviation.head": "Luftfahrtgeschichte",
        "aviation": "{anniversaries} Jahrestage berühmter Flüge und Premieren, auf Englisch.",
        "calendars.none": (
            "Noch keiner ist eingeschaltet. Wer das Gerät eingerichtet hat, kann sie einschalten."
        ),
        "coming": "Demnächst",
        "surprise": "Dazu kommen ein paar eigene Tage. Welche, wird nicht verraten.",
        "own.head": "Eigene Tage",
        "coming.from": "Die nächsten 12 Monate, ab {day}",
        "countdown": "zählt herunter, jeden Tag einen weniger",
        "more": "… und {more} weitere",
        "own": (
            "Auch eigene Tage lassen sich eintragen, etwa Geburtstage, Jahrestage oder ein "
            "Countdown zu einem Fest. Sie stehen dann hier, mit Datum. Ein Countdown sieht "
            "so aus:"
        ),
        "sample.countdown": "12 TAGE BIS ZUM FEST",
        "card.cover.2": (
            "Er läuft von selbst: keine Knöpfe, nichts einzustellen. Einstecken genügt; er "
            "aktualisiert sich {every}, nachts etwas seltener."
        ),
        "card.cover.2.always": (
            "Er läuft von selbst: keine Knöpfe, nichts einzustellen. Einstecken genügt; er "
            "aktualisiert sich {every}, Tag und Nacht."
        ),
        "card.title": "**Titel** oder ein Gruss",
        "card.clock": "**Uhr**: Stand der Daten",
        "card.centre": "**{place}**, die Mitte",
        "card.rings": "**Ringe** alle {ring}",
        "card.airport": "**{code}**, der Flughafen",
        "card.aircraft": "**Ein Flugzeug**, es zeigt in seine Flugrichtung",
        "card.trail": "**Spur**: wo es gerade war",
        "card.number": "**Nummer**: seine Zeile in der Liste",
        "card.list": "**Die Liste**: die fünf interessantesten",
        "card.footer": "**Flughafenzeile**: Pisten und Wetter",
        "card.next": "Die nächsten zwei Karten erklären die Liste und die Flughafenzeile.",
        "card.p3": "Zeilen und Zeichen",
        "card.callsign": "**Rufzeichen**: {airline_code} für {airline}, {flight} die Flugnummer.",
        "card.altitude.aviation": "**Höhe**, etwa {metres}: <down> sinkend, <up> steigend.",
        "card.altitude.metric": "**Höhe** in Metern: <down> sinkend, <up> steigend.",
        "card.level": (
            "Ab {transition} eine **Flugfläche**, englisch flight level, in Hunderten von "
            "Fuss: `{level}` sind {level_feet}."
        ),
        "card.type": "**Fluggesellschaft und Typ.** <star> heisst selten oder sehr gross.",
        "card.phase": "Ohne bekannte Route: `ARR` landet in {city}, `DEP` ist eben gestartet.",
        "card.arrow": "Sonst ein Pfeil: die Flugrichtung, hier {direction}.",
        "card.p3.airport": "Die Flughafenzeile",
        "card.landing": (
            "Flugzeuge **landen** auf Piste {runway}: Sie zeigt auf {degrees}, etwa nach "
            "{direction}."
        ),
        "card.wind.aviation": (
            "Der **Wind** kommt aus {degrees}, von {direction}, mit {speed}\u00a0Knoten (etwa "
            "{kmh}\u00a0km/h), Böen bis {gust}."
        ),
        "card.wind.metric": (
            "Der **Wind** kommt aus {degrees}, von {direction}, mit {speed}\u00a0km/h, Böen bis "
            "{gust}\u00a0km/h."
        ),
        "card.qnh": (
            "Der **Luftdruck** in Hektopascal: ab 1030 meist beständiges Wetter, unter 1000 "
            "eher wechselhaftes."
        ),
        "card.p4.intro": "Die Buchstaben einer Route sind Flughafen-Codes, wie am Gepäckanhänger.",
        "card.power": (
            "Eingesteckt lassen, Tag und Nacht. Es aktualisiert sich {every}, von {quiet_from} "
            "bis {quiet_to} nur alle {quiet_every}."
        ),
        "card.power.always": "Eingesteckt lassen, Tag und Nacht. Es aktualisiert sich {every}.",
        "card.stale": "Seit {stale} keine Daten. Es probiert weiter.",
        "card.waiting": "Nach {hide} ohne Daten wird die Karte geleert.",
        "card.empty": "In der Nähe fliegt nichts: nachts ganz normal.",
        "card.stuck": (
            "Steht die Uhr tagsüber eine halbe Stunde still: Stecker ziehen, zehn Sekunden "
            "warten, wieder einstecken."
        ),
        "card.wifi": (
            "Es kennt nur sein WLAN. Neuer Router oder Passwort? Frag, wer es eingerichtet hat."
        ),
        "card.privacy.head": "Daten und Privatsphäre",
        "card.privacy": (
            "Von Freiwilligen (ADS-B), vom Flughafen, von Fluggesellschaften. Ohne Kamera, "
            "Mikrofon und Konto."
        ),
        "card.privacy.no_routes": (
            "Von Freiwilligen (ADS-B) und vom Flughafen. Ohne Kamera, Mikrofon und Konto."
        ),
        "card.symbols": (
            "Auf der Karte: ein **Helikopter**; **andere Flugzeuge** als Pfeilspitze, oder als "
            "Punkt bei unbekannter Richtung."
        ),
        "card.calendars.on": "Eingeschaltet: {calendars}.",
        "card.p6.intro": "An manchen Tagen weicht der Titel einem Gruss mit einem kleinen Bild.",
        "and": "und",
    },
}

MONTHS = {
    "en": ("January", "February", "March", "April", "May", "June", "July", "August",
           "September", "October", "November", "December"),
    "de": ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August",
           "September", "Oktober", "November", "Dezember"),
}  # fmt: skip
COMPASS = {
    "en": ("north", "north-east", "east", "south-east", "south", "south-west", "west",
           "north-west"),
    "de": ("Norden", "Nordosten", "Osten", "Südosten", "Süden", "Südwesten", "Westen",
           "Nordwesten"),
}  # fmt: skip
EN_DASH = "\u2013"  # between the first and last day of a countdown
# The default location is spelt without its umlaut for the screen; prose has it back.
PROSE_NAMES = {"Zurich": "Zürich"}

# --- airport codes ----------------------------------------------------------------------------

# Frequent destinations from Zürich Airport, for when no routes are cached: European
# capitals and hubs, and the long-haul flights of Swiss, Edelweiss and the Gulf airlines.
# Roughly the most flown first, so that a shorter list (the postcard's) keeps those.
FIXED_DESTINATIONS = (
    "EGLL", "EHAM", "EDDB", "LOWW", "LFPG", "EDDH", "EDDF", "EDDM", "EDDL", "LEBL",
    "LEMD", "LPPT", "EKCH", "EBBR", "LIRF", "LEPA", "LGAV", "LKPR", "ESSA", "ENGM",
    "EPWA", "LHBP", "LTFM", "EGLC", "EGCC", "EIDW", "LSGG", "LFMN", "LPPR", "LYBE",
    "BKPR", "LLBG", "OMDB", "OTHH", "OMAA", "KJFK", "KEWR", "KORD", "KBOS", "KIAD",
    "KMIA", "KLAX", "KSFO", "CYUL", "WSSS", "VTBS", "VHHH", "RJAA", "VIDP", "VABB",
    "SBGR", "FAOR", "VRMM", "MDPC",
)  # fmt: skip
AIRPORT_COLUMNS = 3
AIRPORT_SLOTS = 54  # 18 rows of three
# ICAO code -> (city in English, city in German, the airport's name where it helps: the same
# in both languages).
# OurAirports names the municipality, which is not always the city a traveller knows.
PLACE_NAMES: dict[str, tuple[str, str, str]] = {
    "BKPR": ("Pristina", "Pristina", ""),
    "CYUL": ("Montreal", "Montreal", "Trudeau"),
    "DTTJ": ("Djerba", "Djerba", ""),
    "EBAW": ("Antwerp", "Antwerpen", ""),
    "EBBR": ("Brussels", "Brüssel", ""),
    "EDAH": ("Usedom", "Usedom", "Heringsdorf"),
    "EDDB": ("Berlin", "Berlin", "Brandenburg"),
    "EDDF": ("Frankfurt", "Frankfurt", ""),
    "EDDH": ("Hamburg", "Hamburg", ""),
    "EDDK": ("Cologne", "Köln", "Köln/Bonn"),
    "EDDL": ("Düsseldorf", "Düsseldorf", ""),
    "EDDM": ("Munich", "München", ""),
    "EDDN": ("Nuremberg", "Nürnberg", ""),
    "EDDP": ("Leipzig", "Leipzig", "Halle"),
    "EDDS": ("Stuttgart", "Stuttgart", ""),
    "EDDV": ("Hanover", "Hannover", ""),
    "EFHK": ("Helsinki", "Helsinki", ""),
    "EGCC": ("Manchester", "Manchester", ""),
    "EGGW": ("London", "London", "Luton"),
    "EGKK": ("London", "London", "Gatwick"),
    "EGLC": ("London", "London", "City"),
    "EGLL": ("London", "London", "Heathrow"),
    "EGPH": ("Edinburgh", "Edinburgh", ""),
    "EGPK": ("Glasgow", "Glasgow", "Prestwick"),
    "EGSS": ("London", "London", "Stansted"),
    "EHAM": ("Amsterdam", "Amsterdam", "Schiphol"),
    "EIDW": ("Dublin", "Dublin", ""),
    "EKCH": ("Copenhagen", "Kopenhagen", "Kastrup"),
    "ELLX": ("Luxembourg", "Luxemburg", "Findel"),
    "ENGM": ("Oslo", "Oslo", "Gardermoen"),
    "EPGD": ("Gdańsk", "Danzig", "Lech Wałęsa"),
    "EPKK": ("Kraków", "Krakau", "John Paul II"),
    "EPWA": ("Warsaw", "Warschau", "Chopin"),
    "EPWR": ("Wrocław", "Breslau", "Copernicus"),
    "ESGG": ("Gothenburg", "Göteborg", "Landvetter"),
    "ESSA": ("Stockholm", "Stockholm", "Arlanda"),
    "FACT": ("Cape Town", "Kapstadt", ""),
    "FAOR": ("Johannesburg", "Johannesburg", "O. R. Tambo"),
    "FIMP": ("Mauritius", "Mauritius", ""),
    "FSIA": ("Mahé", "Mahé", "Seychelles"),
    "GCFV": ("Fuerteventura", "Fuerteventura", ""),
    "GCLA": ("La Palma", "La Palma", ""),
    "GCLP": ("Gran Canaria", "Gran Canaria", ""),
    "GCRR": ("Lanzarote", "Lanzarote", ""),
    "GCTS": ("Tenerife", "Teneriffa", "Sur"),
    "GMMX": ("Marrakesh", "Marrakesch", "Menara"),
    "GVAC": ("Sal", "Sal", "Amílcar Cabral"),
    "GVBA": ("Boa Vista", "Boa Vista", ""),
    "HECA": ("Cairo", "Kairo", ""),
    "HESX": ("Cairo", "Kairo", "Sphinx"),
    "HTKJ": ("Kilimanjaro", "Kilimandscharo", ""),
    "KBOS": ("Boston", "Boston", "Logan"),
    "KEWR": ("New York", "New York", "Newark"),
    "KIAD": ("Washington", "Washington", "Dulles"),
    "KJFK": ("New York", "New York", "John F. Kennedy"),
    "KLAX": ("Los Angeles", "Los Angeles", ""),
    "KMIA": ("Miami", "Miami", ""),
    "KORD": ("Chicago", "Chicago", "O'Hare"),
    "KSFO": ("San Francisco", "San Francisco", ""),
    "LATI": ("Tirana", "Tirana", ""),
    "LCLK": ("Larnaca", "Larnaka", ""),
    "LDZA": ("Zagreb", "Zagreb", ""),
    "LEAL": ("Alicante", "Alicante", ""),
    "LEBL": ("Barcelona", "Barcelona", "El Prat"),
    "LEMD": ("Madrid", "Madrid", "Barajas"),
    "LEMG": ("Málaga", "Málaga", ""),
    "LEMH": ("Menorca", "Menorca", ""),
    "LEPA": ("Palma de Mallorca", "Palma de Mallorca", ""),
    "LEZL": ("Seville", "Sevilla", ""),
    "LFBO": ("Toulouse", "Toulouse", ""),
    "LFBT": ("Lourdes", "Lourdes", ""),
    "LFLL": ("Lyon", "Lyon", "Saint-Exupéry"),
    "LFML": ("Marseille", "Marseille", "Provence"),
    "LFMN": ("Nice", "Nizza", "Côte d'Azur"),
    "LFMT": ("Montpellier", "Montpellier", ""),
    "LFOK": ("Vatry", "Vatry", ""),
    "LFPG": ("Paris", "Paris", "Charles de Gaulle"),
    "LFSB": ("Basel", "Basel", "EuroAirport"),
    "LGAV": ("Athens", "Athen", ""),
    "LGIR": ("Heraklion", "Heraklion", ""),
    "LGKF": ("Kefalonia", "Kefalonia", ""),
    "LGKO": ("Kos", "Kos", ""),
    "LGKR": ("Corfu", "Korfu", ""),
    "LGRP": ("Rhodes", "Rhodos", ""),
    "LGSA": ("Chania", "Chania", ""),
    "LGSM": ("Samos", "Samos", ""),
    "LGSR": ("Santorini", "Santorini", ""),
    "LHBP": ("Budapest", "Budapest", ""),
    "LIMC": ("Milan", "Mailand", "Malpensa"),
    "LIML": ("Milan", "Mailand", "Linate"),
    "LIPX": ("Verona", "Verona", ""),
    "LIPZ": ("Venice", "Venedig", "Marco Polo"),
    "LIRF": ("Rome", "Rom", "Fiumicino"),
    "LIRN": ("Naples", "Neapel", ""),
    "LIRQ": ("Florence", "Florenz", "Peretola"),
    "LJLJ": ("Ljubljana", "Ljubljana", ""),
    "LKPR": ("Prague", "Prag", ""),
    "LLBG": ("Tel Aviv", "Tel Aviv", "Ben Gurion"),
    "LMML": ("Valletta", "Valletta", "Malta"),
    "LOWG": ("Graz", "Graz", ""),
    "LOWK": ("Klagenfurt", "Klagenfurt", ""),
    "LOWW": ("Vienna", "Wien", ""),
    "LPPR": ("Porto", "Porto", ""),
    "LPPT": ("Lisbon", "Lissabon", ""),
    "LROP": ("Bucharest", "Bukarest", "Henri Coandă"),
    "LSGG": ("Geneva", "Genf", ""),
    "LSZA": ("Lugano", "Lugano", ""),
    "LSZH": ("Zürich", "Zürich", ""),
    "LTBJ": ("Izmir", "Izmir", ""),
    "LTFJ": ("Istanbul", "Istanbul", "Sabiha Gökçen"),
    "LTFM": ("Istanbul", "Istanbul", ""),
    "LWSK": ("Skopje", "Skopje", ""),
    "LYBE": ("Belgrade", "Belgrad", ""),
    "MDPC": ("Punta Cana", "Punta Cana", ""),
    "MUHA": ("Havana", "Havanna", ""),
    "OEJN": ("Jeddah", "Dschidda", ""),
    "OERK": ("Riyadh", "Riad", ""),
    "OMAA": ("Abu Dhabi", "Abu Dhabi", ""),
    "OMDB": ("Dubai", "Dubai", ""),
    "OOMS": ("Muscat", "Maskat", ""),
    "OTHH": ("Doha", "Doha", "Hamad"),
    "RJAA": ("Tokyo", "Tokio", "Narita"),
    "RJGG": ("Nagoya", "Nagoya", "Chubu Centrair"),
    "RJNS": ("Shizuoka", "Shizuoka", ""),
    "SBGL": ("Rio de Janeiro", "Rio de Janeiro", "Galeão"),
    "SBGR": ("São Paulo", "São Paulo", "Guarulhos"),
    "ULLI": ("St Petersburg", "Sankt Petersburg", "Pulkovo"),
    "UUDD": ("Moscow", "Moskau", "Domodedovo"),
    "UUEE": ("Moscow", "Moskau", "Sheremetyevo"),
    "VABB": ("Mumbai", "Mumbai", ""),
    "VDSV": ("Sihanoukville", "Sihanoukville", ""),
    "VHHH": ("Hong Kong", "Hongkong", ""),
    "VIDP": ("Delhi", "Delhi", ""),
    "VOGO": ("Goa", "Goa", ""),
    "VRMM": ("Malé, Maldives", "Malé, Malediven", ""),
    "VTBS": ("Bangkok", "Bangkok", "Suvarnabhumi"),
    "VVTS": ("Ho Chi Minh City", "Ho-Chi-Minh-Stadt", ""),
    "WSSS": ("Singapore", "Singapur", "Changi"),
    "ZBAA": ("Beijing", "Peking", ""),
}


def frequent_airports(routes_dir: Path, icao: str, top: int) -> list[Airport]:
    """The *top* airports most often on a cached route through *icao*, most routes first,
    ties by display code. Codes that are not bundled are skipped."""
    home = icao.strip().upper()
    counts: Counter[str] = Counter()
    found: dict[str, Airport] = {}
    for route in cached_routes(routes_dir):
        if home not in route.airports:
            continue
        for code in set(route.airports) - {home}:
            airport = airport_data.lookup(code)
            if airport is not None and airport.icao != home:
                counts[airport.icao] += 1
                found[airport.icao] = airport
    ranked = sorted(found.values(), key=lambda a: (-counts[a.icao], a.display_code))
    return ranked[:top]


def airport_list(config: Config, routes_dir: Path | None) -> list[Airport]:
    """The airports for the codes page: from the routes cached in *routes_dir*, else the
    fixed list of frequent destinations (without the configured airport)."""
    home = config.airport.icao.upper()
    if routes_dir is not None:
        frequent = frequent_airports(routes_dir, home, AIRPORT_SLOTS)
        if frequent:
            return frequent
    fixed = (airport_data.lookup(code) for code in FIXED_DESTINATIONS if code != home)
    return [a for a in fixed if a is not None][:AIRPORT_SLOTS]


def airport_rows(airports: Sequence[Airport], language: str) -> list[tuple[str, str, str]]:
    """(code, city, airport name) for each of *airports*, sorted by code."""
    rows = []
    for airport in airports:
        if airport.icao in PLACE_NAMES:
            english, german, name = PLACE_NAMES[airport.icao]
            city = german if language == "de" else english
        else:
            city = _municipality(airport) or airport.name
            name = "" if _plain(city) in _plain(airport.name) else airport.name  # no repeat
        rows.append((airport.display_code, city, name))
    return sorted(rows)


def _plain(text: str) -> str:
    """*text* in lower case without diacritics, for comparing names."""
    stripped = unicodedata.normalize("NFKD", text.casefold())
    return "".join(c for c in stripped if not unicodedata.combining(c))


def _municipality(airport: Airport) -> str:
    """OurAirports' municipality without the region: "Colombier-Saugnieu, Rhône" -> the
    first part, "Oslo (Gardermoen)" -> "Oslo"."""
    text = re.sub(r"\s*\(.*?\)", "", airport.municipality or "")
    return text.split(",")[0].strip()


# --- special days -----------------------------------------------------------------------------


@dataclass(frozen=True)
class Coming:
    """A personal day or countdown in the coming months, with its text as the header shows
    it (on its first day, for a countdown)."""

    first: date
    last: date | None  # a countdown's last day; None for a single day
    text: str
    icon: str


def coming_days(config: Config, start: date) -> list[Coming]:
    """The personal days and countdowns from *start* for a year, in date order (personal
    days before countdowns on the same day, as the header takes them)."""
    end = dates.yearly(start.year + 1, start.month, start.day)
    name = config.personal.name
    found = []
    for entry in config.days.personal:
        when = personal_date(entry, start.year)
        if when is None or when < start:
            when = personal_date(entry, start.year + 1)
        if when is not None and start <= when < end:
            text = entry.text.format(name=name, years=when.year - (entry.since or 0)).upper()
            found.append(Coming(when, None, text, entry.icon))
    for countdown in config.days.countdowns:
        # a yearly one comes round again; a full-date one is the same span every year
        spans = {countdown_span(countdown, year) for year in range(start.year, start.year + 3)}
        for began, target in sorted(spans):
            first = max(began, start)
            last = target - timedelta(days=1)
            if first <= last and first < end:
                left = (target - first).days
                text = countdown.text_one if left == 1 and countdown.text_one else countdown.text
                text = text.format(days=left, name=name).upper()
                found.append(Coming(first, last, text, countdown.icon))
    return sorted(found, key=lambda c: c.first)


# --- the example screens ----------------------------------------------------------------------


def frame_config(config: Config, language: str) -> Config:
    """What the example screens are drawn with: the configured title, units and radar on
    the default Zürich setup (the synthetic traffic flies there), in *language*. Places on
    the radar that would lie off the default map are left out."""
    defaults = Config()
    radar = config.radar
    places = tuple(p for p in radar.places if in_radar_range(p, defaults.location, radar.range_km))
    return dataclasses.replace(
        defaults,
        location=dataclasses.replace(defaults.location, name=config.location.name),
        display=dataclasses.replace(
            defaults.display,
            title=config.display.title,
            altitude_units=config.display.altitude_units,
            language=language,
        ),
        radar=dataclasses.replace(radar, places=places),
    )


def legend_scene(config: Config) -> Scene:
    """The typical preview scene as the manual shows it: SWR93D's route left out, so that
    its row says ARR, and the data source that the live display names."""
    scene = preview_scene("typical", config)
    swr93d = next(a.icao for a in scene.featured if a.label == "SWR93D")
    routes = {icao: route for icao, route in scene.routes.items() if icao != swr93d}
    return dataclasses.replace(scene, routes=routes, source_label=SOURCE_LABEL)


def _by_label(scene: Scene, label: str) -> Aircraft:
    return next(a for a in scene.aircraft if a.label == label)


def overhead_scene(scene: Scene) -> Scene:
    """*scene* with EDW24, climbing out towards the city, named as overhead."""
    return dataclasses.replace(scene, overhead=_by_label(scene, "EDW24"))


def stale_scene(config: Config) -> Scene:
    return dataclasses.replace(preview_scene("stale", config), source_label=SOURCE_LABEL)


def legend_callouts(config: Config, scene: Scene) -> list[Callout]:
    """The 17 callouts of the screen explained, in the order of its legend.

    1 to 15 point into the frame; most are the docs' anatomy callouts, renumbered. 16 and
    17 point into the two footer strips below it, in the strips' own pixels (see
    :func:`legend_figures`).
    """
    lay = Layout.for_size(config.display.width, config.display.height)
    anatomy = {c.number: c for c in docs.anatomy_callouts(config, scene)}

    def renumbered(number: int, old: int) -> Callout:
        return dataclasses.replace(anatomy[old], number=number)

    title = font(screen.TITLE, bold=True)
    above_text = lay.header_baseline - cap_height(title) - 3.5
    right = lay.width - lay.margin
    assert scene.now is not None
    clock = formatting.clock(scene.now, config.location.timezone)
    clock_width = text_width(clock, title, screen.TRACKING)
    clock_middle = right - clock_width / 2
    callout_2 = Callout(2, "top", ((clock_middle, above_text),))
    airport = renumbered(7, 8)
    north = _north_callout(config, lay, anatomy[4], (anatomy[1], callout_2, airport))

    cap = cap_height(font(screen.CALLSIGN, bold=True))
    row_top = lay.flight_list.top + screen.RADAR_GAP  # cap line of the first row
    star_x = lay.flight_list.left + (screen.BADGE_W - 1) / 2  # under the first badge
    second_line = row_top + cap + screen.LINE_GAP  # its baseline
    between_rows = (second_line + row_top + screen.MAX_ROW_PITCH) / 2
    small = font(screen.SMALL)
    small_middle = cap_height(small) / 2
    source = (scene.source_label or "").upper()
    source_middle = right - text_width(source, small, screen.TRACKING) / 2
    strip_line = lay.footer_baseline - small_middle - STRIP_ROWS[0]  # in a strip
    second_strip = STRIP_ROWS[1] - STRIP_ROWS[0] + STRIP_GAP

    return [
        renumbered(1, 1),
        callout_2,
        renumbered(3, 3),
        north,
        renumbered(5, 5),
        renumbered(6, 7),
        airport,
        renumbered(8, 9),
        renumbered(9, 10),
        renumbered(10, 11),
        Callout(11, "right", ((lay.width - 7.5, row_top + cap / 2),)),
        renumbered(12, 13),
        Callout(13, "right", ((star_x, second_line + 2), (star_x, between_rows))),
        renumbered(14, 14),
        Callout(15, "bottom", ((source_middle, lay.footer_baseline + 4),)),
        Callout(16, "left", ((lay.margin - 4, strip_line),)),
        Callout(17, "right", ((lay.width - 7.5, second_strip + strip_line),)),
    ]


def _north_callout(
    config: Config, lay: Layout, anatomy: Callout, others: Sequence[Callout]
) -> Callout:
    """North's callout: from the "N" right, then up through the header between the title
    and the live dot, as near the title as the other numbers at the top allow."""
    title = font(screen.TITLE, bold=True)
    title_end = lay.margin + text_width(fit.title_text(config), title, screen.TRACKING)
    live_dot = lay.width - lay.margin - fit.clock_width() - screen.LIVE_DOT_GAP
    live_dot -= 2 * screen.LIVE_DOT_RADIUS  # its left edge, for the widest clock
    beside_north = anatomy.path[0]
    ml, mt, mr, mb = FRAME_MARGIN
    size = (FRAME_SCALE * lay.width + ml + mr, FRAME_SCALE * lay.height + mt + mb)

    def canvas_x(x: float) -> float:
        return docs.canvas_point((x, 0), FRAME_SCALE, FRAME_MARGIN)[0]

    taken = [
        docs._number_position(
            [docs.canvas_point(p, FRAME_SCALE, FRAME_MARGIN) for p in c.path], c.side, size,
            FRAME_MARGIN,
        )[0]
        for c in others
    ]  # fmt: skip
    apart = 2 * CALLOUTS.radius + 10  # canvas pixels between the centres of two numbers
    choices = [  # every half pixel of the header between the title and the live dot
        x / 2
        for x in range(math.ceil(2 * (title_end + 6)), math.floor(2 * (live_dot - 6)) + 1)
        if all(abs(canvas_x(x / 2) - t) > apart for t in taken)
    ]
    up = min(choices, key=lambda x: abs(x - (title_end + 15)), default=title_end + 15)
    return Callout(4, "top", (beside_north, (up, beside_north[1])))


@dataclass(frozen=True)
class Figure:
    """A screen picture (the frame, or strips cut from it) with callouts in its margins."""

    screen: Image.Image  # 1-bit, in screen pixels
    callouts: tuple[Callout, ...]
    margin: tuple[int, int, int, int]
    parts: tuple[tuple[int, int, int, int], ...]  # screen boxes to outline: l, t, r, b
    scale: int = FRAME_SCALE
    style: docs.CalloutStyle = CALLOUTS

    @property
    def size(self) -> tuple[int, int]:
        ml, mt, mr, mb = self.margin
        return self.screen.width * self.scale + ml + mr, self.screen.height * self.scale + mt + mb

    def render(self) -> Image.Image:
        """The figure in greys, to be set on a page."""
        canvas = Image.new("RGB", self.size, WHITE)
        canvas.paste(enlarge(self.screen, self.scale).convert("RGB"), self.margin[:2])
        draw = ImageDraw.Draw(canvas)
        for left, top, right, bottom in self.parts:
            x0, y0 = docs.canvas_point((left, top), self.scale, self.margin)
            x1, y1 = docs.canvas_point((right, bottom), self.scale, self.margin)
            half = self.scale / 2
            draw.rectangle((x0 - half - 5, y0 - half - 5, x1 - half + 4, y1 - half + 4),
                           outline=BLACK, width=2)  # fmt: skip
        docs.draw_callouts(canvas, self.callouts, self.scale, self.margin, self.style)
        return canvas.convert("L")


def legend_figures(config: Config, scene: Scene) -> tuple[Figure, Figure]:
    """The screen explained: the frame with callouts 1 to 15, and two strips of its footer
    (an aircraft overhead, and no data) with 16 and 17."""
    renderer = Renderer(config)
    callouts = legend_callouts(config, scene)
    frame = renderer.render(scene)
    strips = [
        renderer.render(s).crop((0, STRIP_ROWS[0], config.display.width, STRIP_ROWS[1]))
        for s in (overhead_scene(scene), stale_scene(config))
    ]
    h = STRIP_ROWS[1] - STRIP_ROWS[0]
    stacked = Image.new("1", (config.display.width, 2 * h + STRIP_GAP), 1)
    stacked.paste(strips[0], (0, 0))
    stacked.paste(strips[1], (0, h + STRIP_GAP))
    w = config.display.width
    return (
        Figure(frame, tuple(callouts[:15]), FRAME_MARGIN, ((0, 0, w, frame.height),)),
        Figure(
            stacked,
            tuple(callouts[15:]),
            STRIP_MARGIN,
            ((0, 0, w, h), (0, h + STRIP_GAP, w, 2 * h + STRIP_GAP)),
        ),
    )


def enlarge(image: Image.Image, scale: int) -> Image.Image:
    """A 1-bit screen image *scale* times enlarged, pixel for pixel, in mode "L"."""
    size = (image.width * scale, image.height * scale)
    return image.convert("L").resize(size, Image.Resampling.NEAREST)


# --- screen labels: words and symbols exactly as the panel draws them ------------------------


@dataclass(frozen=True)
class Label:
    """A piece of screen in screen pixels, with the baseline its text sits on."""

    image: Image.Image  # 1-bit
    baseline: int


_PAD = 2  # screen pixels of blank around a label


def _label_canvas(width: int, face_cap: int) -> tuple[Image.Image, ImageDraw.ImageDraw, int]:
    """A blank label *width* pixels wide (plus padding), its draw and its baseline."""
    image = Image.new("1", (width + 2 * _PAD, face_cap + 2 * _PAD + 3), 1)
    return image, ImageDraw.Draw(image), _PAD + face_cap


def screen_text(text: str, size: int = screen.SMALL, *, bold: bool = False,
                tracking: int = 0) -> Label:  # fmt: skip
    """*text* as the screen sets it."""
    face = font(size, bold=bold)
    image, draw, baseline = _label_canvas(text_width(text, face, tracking), cap_height(face))
    draw_text(draw, _PAD, baseline, text, face, tracking=tracking)
    return Label(image, baseline)


def altitude_label(text: str, climbing: bool | None) -> Label:
    """``▼2800 FT`` as the first line of a row ends."""
    small = font(screen.SMALL)
    width = text_width(text, small)
    trend = 0 if climbing is None else 2 * screen.TREND_SIZE - 1 + screen.SYMBOL_GAP
    image, draw, baseline = _label_canvas(trend + width, cap_height(small))
    if climbing is not None:
        draw_trend(draw, _PAD + screen.TREND_SIZE - 1, baseline - 2, climbing, screen.TREND_SIZE)
    draw_text(draw, _PAD + trend, baseline, text, small)
    return Label(image, baseline)


def described_label(text: str, starred: bool) -> Label:
    """``★ Emirates · A380`` as the second line of a row begins."""
    small = font(screen.SMALL)
    indent = screen.TEXT_INDENT if starred else 0
    image, draw, baseline = _label_canvas(indent + text_width(text, small), cap_height(small))
    if starred:
        draw_star(draw, _PAD + (screen.BADGE_W - STAR_SIZE) // 2, baseline - STAR_SIZE)
    draw_text(draw, _PAD + indent, baseline, text, small)
    return Label(image, baseline)


def arrow_label(track_deg: float) -> Label:
    """The arrow that ends a row without a route or phase, along *track_deg*."""
    image, _, baseline = _label_canvas(ARROW_SIZE, cap_height(font(screen.SMALL)))
    image.paste(0, (_PAD, baseline - ARROW_SIZE), arrow(round(track_deg / 45) % 8))
    return Label(image, baseline)


def header_label(config: Config, greeting: Greeting) -> Label:
    """A greeting with its icon, as the header shows it (without the clock)."""
    lay = Layout.for_size(config.display.width, config.display.height)
    image = Image.new("1", (config.display.width, lay.header_rule_y), 1)
    draw_header(image, lay, config, Scene((), (), None, greeting=greeting))
    width = lay.margin + fit.header_width(greeting.text, icon=True)
    return Label(image.crop((lay.margin - 2, 0, width + 2, lay.header_rule_y - 2)),
                 lay.header_baseline)  # fmt: skip


def stack(labels: Sequence[Label], gap: int) -> Label:
    """*labels* one under the other, left aligned; the baseline is the first one's."""
    width = max(label.image.width for label in labels)
    height = sum(label.image.height for label in labels) + gap * (len(labels) - 1)
    image = Image.new("1", (width, height), 1)
    y = 0
    for label in labels:
        image.paste(label.image, (0, y))
        y += label.image.height + gap
    return Label(image, labels[0].baseline)


# --- typesetting ------------------------------------------------------------------------------


@functools.cache
def _font(size: int) -> ImageFont.FreeTypeFont:
    return docs.caption_font(size)


@functools.cache
def _can_draw(char: str) -> bool:
    """Whether B612 has a glyph for *char* (a missing one is drawn as the same blank box as
    any other code point the font lacks)."""
    font = _font(60)

    def look(c: str) -> tuple[bytes, tuple[int, int, int, int]]:
        return bytes(font.getmask2(c)[0]), font.getbbox(c)

    return char.isspace() or look(char) != look("\uffff")


# Letters without a decomposition that Unicode normalisation can strip.
_LOOKALIKES = str.maketrans({"ł": "l", "Ł": "L", "đ": "d", "Đ": "D", "\u0131": "i", "ø": "o",
                             "Ø": "O", "ß": "ss", "ħ": "h", "Ħ": "H"})  # fmt: skip


@functools.cache
def _drawable(char: str) -> str:
    if _can_draw(char):
        return char
    plain = unicodedata.normalize("NFKD", char).translate(_LOOKALIKES)
    plain = "".join(c for c in plain if not unicodedata.combining(c))
    return plain if plain and all(_can_draw(c) for c in plain) else "?"


def printable(text: str) -> str:
    """*text* with every character the font cannot draw replaced by its letter without the
    diacritic ("Coandă" -> "Coanda"), or by "?" if there is no such letter."""
    return "".join(_drawable(c) for c in text)


def _stroke(size: int) -> int:
    """How much bolder bold is: B612 Regular, outlined by this many pixels."""
    return max(1, round(size / 30))


@functools.cache
def _cap(size: int) -> int:
    return -int(_font(size).getbbox("H", anchor="ls")[1])


@functools.cache
def _inline_symbol(name: str) -> Image.Image:
    """A screen symbol for running text, enlarged to the size of the text."""
    if name == "star":
        image = Image.new("1", (7, 7), 1)
        draw_star(ImageDraw.Draw(image), 0, 0)
    else:
        image = Image.new("1", (7, 4), 1)
        draw_trend(ImageDraw.Draw(image), 3, 4, name == "up", 4)
    return enlarge(image, LABEL_SCALE)


_MARKUP = re.compile(r"\*\*(?P<bold>.+?)\*\*|`(?P<label>.+?)`|<(?P<symbol>up|down|star)>")


@dataclass(frozen=True)
class _Piece:
    kind: str  # "text", "bold", "label" (bold, never broken) or "symbol"
    value: str


def _words(markup: str, *, literal: bool = False) -> list[list[_Piece]]:
    """*markup* cut into words, each a list of pieces set without space between them; with
    *literal*, the text is bold as it is, without markup."""
    markup = printable(markup)
    if literal:
        return [[_Piece("bold", word)] for word in markup.split()]
    pieces, at = [], 0
    for match in _MARKUP.finditer(markup):
        pieces.append(_Piece("text", markup[at : match.start()]))
        kind = match.lastgroup
        assert kind is not None
        pieces.append(_Piece(kind, match[kind]))
        at = match.end()
    pieces.append(_Piece("text", markup[at:]))
    words: list[list[_Piece]] = [[]]
    for piece in pieces:
        if piece.kind in ("label", "symbol"):
            words[-1].append(piece)
            continue
        for i, part in enumerate(piece.value.split(" ")):
            if i:
                words.append([])
            if part:
                words[-1].append(_Piece(piece.kind, part))
    return [word for word in words if word]


def _piece_width(piece: _Piece, size: int) -> float:
    if piece.kind == "symbol":
        return _inline_symbol(piece.value).width
    extra = 2 * _stroke(size) if piece.kind != "text" else 0
    return _font(size).getlength(piece.value) + extra


def text_lines(
    markup: str, size: int, width: float, *, literal: bool = False
) -> list[list[list[_Piece]]]:
    """*markup* broken into lines of at most *width* pixels."""
    space = _font(size).getlength(" ")
    lines: list[list[list[_Piece]]] = []
    line: list[list[_Piece]] = []
    used = 0.0
    for word in _words(markup, literal=literal):
        w = sum(_piece_width(p, size) for p in word)
        if line and used + space + w > width:
            lines.append(line)
            line, used = [], 0.0
        used += (space if line else 0) + w
        line.append(word)
    if line:
        lines.append(line)
    return lines


class Page:
    """One page (A4, or a postcard), drawn in greys and saved in black and white."""

    def __init__(self, paper: Paper = A4) -> None:
        self.paper = paper
        self.image = Image.new("L", paper.size, 255)
        self.draw = ImageDraw.Draw(self.image)

    def _inside(self, box: tuple[float, float, float, float], what: str) -> None:
        """Raise Overflow if *box* (left, top, right, bottom) leaves a strict paper's box."""
        left, top, right, bottom = self.paper.box
        if self.paper.strict and not (
            box[0] >= left and box[1] >= top and box[2] <= right and box[3] <= bottom
        ):
            shown = ", ".join(str(round(v)) for v in box)
            raise Overflow(f"{what} runs into the margin ({shown}; content box {self.paper.box})")

    def text(self, x: float, baseline: float, text: str, size: int, *, bold: bool = False,
             tracking: float = 0, align: str = "left") -> float:  # fmt: skip
        """*text* on *baseline*, starting (or with *align* "right", ending) at *x*."""
        text = printable(text)
        fnt, stroke = _font(size), _stroke(size) if bold else 0
        widths = [fnt.getlength(ch) + tracking for ch in text] if tracking else []
        width = (sum(widths) - tracking if tracking else fnt.getlength(text)) + 2 * stroke
        if align == "right":
            x -= width
        if self.paper.strict and text.strip():
            _, top, _, bottom = fnt.getbbox(text, anchor="ls", stroke_width=stroke)
            self._inside((x, baseline + top, x + width, baseline + bottom), repr(text))
        if not tracking:
            self.draw.text((x + stroke, baseline), text, font=fnt, fill=0, anchor="ls",
                           stroke_width=stroke, stroke_fill=0)  # fmt: skip
        else:
            pen = x + stroke
            for ch, w in zip(text, widths, strict=True):
                self.draw.text((pen, baseline), ch, font=fnt, fill=0, anchor="ls",
                               stroke_width=stroke, stroke_fill=0)  # fmt: skip
                pen += w
        return width

    def paragraph(self, x: float, top: float, width: float, markup: str, size: int = TEXT,
                  leading: int = TEXT_LEADING, *, literal: bool = False) -> float:  # fmt: skip
        """Set *markup* from *top* (its cap line) in lines of at most *width* pixels (with
        *literal*, bold words without markup); returns where the next line would start."""
        baseline = top + _cap(size)
        space = _font(size).getlength(" ")
        for line in text_lines(markup, size, width, literal=literal):
            pen = x
            for word in line:
                for piece in word:
                    if piece.kind == "symbol":
                        symbol = _inline_symbol(piece.value)
                        y = round(baseline - _cap(size) / 2 - symbol.height / 2)
                        self.stamp(symbol, round(pen), y)
                    else:
                        self.text(pen, baseline, piece.value, size, bold=piece.kind != "text")
                    pen += _piece_width(piece, size)
                pen += space
            baseline += leading
        return baseline - _cap(size)

    def stamp(self, image: Image.Image, x: int, y: int) -> None:
        """The dark pixels of *image* (mode "L" or "1") with its top left at (x, y)."""
        ink = image.convert("L").point(lambda v: 255 - v)
        if self.paper.strict and (box := ink.getbbox()) is not None:
            self._inside((x + box[0], y + box[1], x + box[2], y + box[3]), "a picture")
        self.image.paste(0, (x, y), ink)

    def label(self, label: Label, x: int, baseline: float, scale: int = LABEL_SCALE) -> int:
        """A screen label, enlarged, on *baseline*; returns its width."""
        image = enlarge(label.image, scale)
        self.stamp(image, x, round(baseline - label.baseline * scale))
        return image.width

    def rule(self, y: int, x0: int | None = None, x1: int | None = None, width: int = 3) -> None:
        """A rule across the content box, or from *x0* to *x1*."""
        x0 = self.paper.left if x0 is None else x0
        x1 = self.paper.right if x1 is None else x1
        self.draw.rectangle((x0, y, x1 - 1, y + width - 1), fill=0)

    def disc(self, number: int, centre: tuple[float, float], style: docs.CalloutStyle = CALLOUTS
             ) -> None:  # fmt: skip
        """A callout number, as in the figures."""
        r = style.radius
        size = (math.ceil(2 * r) + 8,) * 2
        overlay = docs.Overlay(size)
        mid = (size[0] / 2, size[1] / 2)
        overlay.circle(mid, r, WHITE, BLACK, style.ring)
        overlay.text((mid[0], mid[1] + style.nudge), str(number), style.text, BLACK)
        canvas = Image.new("RGB", size, WHITE)
        overlay.paste_onto(canvas)
        self.stamp(canvas.convert("L"), round(centre[0] - mid[0]), round(centre[1] - mid[1]))

    def finish(self) -> Image.Image:
        """The page in black and white; on a strict paper, checked for ink in the margin."""
        image = self.image.convert("1", dither=Image.Dither.NONE)
        if self.paper.strict:
            box = image.convert("L").point(lambda v: 255 - v).getbbox()
            if box is not None:
                self._inside(box, "ink")
        return image


# --- the manual -------------------------------------------------------------------------------


@dataclass(frozen=True)
class Manual:
    """What every page needs: the settings, the language and the example screen."""

    config: Config  # as configured
    frame: Config  # what the example screens are drawn with
    language: str
    scene: Scene
    start: date
    airports: tuple[Airport, ...]
    postcard: bool = False  # the postcard edition, with its shorter texts

    @functools.cached_property
    def values(self) -> dict[str, str]:
        """The {fields} of the texts that come from the settings."""
        config, lang = self.config, self.language
        home = airport_data.lookup(config.airport.icao)
        city = PLACE_NAMES.get(config.airport.icao, ("", "", ""))[1 if lang == "de" else 0]
        if not city:
            city = (home and _municipality(home)) or config.airport.code
        if home is not None and config.airport.icao not in PLACE_NAMES:
            airport = home.name
        else:
            airport = f"Flughafen {city}" if lang == "de" else f"{city} Airport"
        quiet = config.update.quiet
        return {
            "place": PROSE_NAMES.get(config.location.name, config.location.name),
            "airport": airport,
            "city": city,
            "code": config.airport.code,
            "ring": f"{self.decimal(config.radar.ring_step_km)}\u00a0km",
            "range": f"{self.decimal(config.radar.range_km)}\u00a0km",
            "half": f"{self.decimal(config.radar.range_km / 2)}\u00a0km",
            "every": self.every(config.update.interval_s),
            "quiet_from": quiet.start.strftime("%H:%M") if quiet else "",
            "quiet_to": quiet.end.strftime("%H:%M") if quiet else "",
            "quiet_every": self.duration(config.update.quiet_interval_s),
            "stale": self.duration(config.update.stale_after_s),
            "hide": self.duration(config.update.hide_after_s),
            "welcome": self.duration(config.welcome.duration_s if config.welcome else 0),
            "waiting": i18n.text("waiting_for_data", lang),
            "alternate": str(ALTERNATE_EVERY_MIN),
            "anniversaries": str(len(load_anniversaries())),
        }

    def t(self, key: str, **values: object) -> str:
        """The text *key* in the manual's language, its fields filled in; on the postcards,
        its shorter "card." version where there is one."""
        texts = MANUAL_TEXT[self.language]
        if self.postcard and f"card.{key}" in texts:
            key = f"card.{key}"
        return texts[key].format_map({**self.values, **values})

    def listing(self, items: Sequence[str]) -> str:
        """*items* as prose lists them: "a", "a and b", "a, b and c"."""
        if len(items) < 2:
            return "".join(items)
        return f"{', '.join(items[:-1])} {self.t('and')} {items[-1]}"

    def day(self, when: date, *, year: bool = True) -> str:
        month = MONTHS[self.language][when.month - 1]
        day = f"{when.day}.\u00a0{month}" if self.language == "de" else f"{when.day}\u00a0{month}"
        return f"{day} {when.year}" if year else day

    def city(self, icao: str) -> str:
        """The city of the airport *icao*, as a traveller knows it."""
        names = PLACE_NAMES.get(icao)
        if names is not None:
            return names[1 if self.language == "de" else 0]
        airport = airport_data.lookup(icao)
        return (airport and _municipality(airport)) or icao

    def span(self, first: date, last: date) -> str:
        """From *first* to *last* with an en dash: 1-19 May 2027, 28 May - 3 June 2027, or
        with both years across a new year."""
        if first.year != last.year:
            return f"{self.day(first)} {EN_DASH} {self.day(last)}"
        if first.month != last.month:
            return f"{self.day(first, year=False)} {EN_DASH} {self.day(last)}"
        start = f"{first.day}." if self.language == "de" else str(first.day)
        return f"{start}{EN_DASH}{self.day(last)}"

    def decimal(self, x: float) -> str:
        """*x* without trailing zeros: 1.5 in English, 1,5 in German."""
        text = f"{x:g}"
        return text.replace(".", ",") if self.language == "de" else text

    def duration(self, seconds: float) -> str:
        """A span of time with its unit: 15 seconds, 1 minute, 1.5 minutes (German likewise)."""
        de = self.language == "de"
        if seconds < 60:
            whole = max(round(seconds), 0)
            unit = ("Sekunde", "Sekunden") if de else ("second", "seconds")
            return f"{whole} {unit[0] if whole == 1 else unit[1]}"
        minutes = seconds / 60
        unit = ("Minute", "Minuten") if de else ("minute", "minutes")
        return f"{self.decimal(minutes)} {unit[0] if minutes == 1 else unit[1]}"

    def every(self, seconds: float) -> str:
        """How often the display updates, as prose: every minute, every 30 seconds."""
        if seconds in (1, 60):
            unit = ("Sekunde", "Minute") if self.language == "de" else ("second", "minute")
            return (
                f"jede {unit[seconds == 60]}"
                if self.language == "de"
                else f"every {unit[seconds == 60]}"
            )
        return ("alle " if self.language == "de" else "every ") + self.duration(seconds)

    def compass(self, degrees: float) -> str:
        return COMPASS[self.language][round(degrees / 45) % 8]

    def number(self, n: float) -> str:
        """A whole number as prose writes it: 7,100 in English, 7100 in German."""
        return f"{round(n):,}" if self.language == "en" else str(round(n))


def _header(page: Page, title: str, intro: str) -> float:
    """The top of a page: its title and a line or two of introduction; returns the y below."""
    baseline = TOP + _cap(TITLE)
    page.text(LEFT, baseline, title, TITLE, bold=True)
    return page.paragraph(LEFT, baseline + 64, WIDTH * 0.86, intro, LEAD, LEAD_LEADING) + 40


def _footer(page: Page, manual: Manual, number: int) -> None:
    label = f"ZURICH AIR   ·   {manual.t('manual').upper()}"
    page.text(LEFT, FOOTER_BASELINE, label, NOTE - 6, tracking=4)
    page.text(PAGE_SIZE[0] - RIGHT, FOOTER_BASELINE, str(number), NOTE, bold=True, align="right")


def _heading(page: Page, y: float, text: str) -> float:
    """A section heading over a hairline; returns where its section starts."""
    page.text(LEFT, y + _cap(HEADING), text, HEADING, bold=True)
    page.rule(round(y + _cap(HEADING) + 24), width=3)
    return y + _cap(HEADING) + 64


# --- page 1: the cover ------------------------------------------------------------------------


def cover_page(manual: Manual) -> Page:
    page = Page()
    page.text(LEFT, TOP + _cap(KICKER), "ZURICH AIR", KICKER, bold=True, tracking=KICKER_TRACKING)
    page.text(LEFT, TOP + _cap(KICKER) + 52, manual.t("manual").upper(), KICKER,
              tracking=KICKER_TRACKING)  # fmt: skip
    title = fit.title_text(manual.frame)
    size = TITLE + 16
    while _font(size).getlength(title) + 2 * _stroke(size) > WIDTH and size > 60:
        size -= 2
    baseline = TOP + 300 + _cap(size)
    page.text(LEFT, baseline, title, size, bold=True)
    y = page.paragraph(LEFT, baseline + 64, WIDTH, manual.t("cover.lead"), LEAD, LEAD_LEADING)

    # The screen in its frame, as it will hang on the wall.
    shot = enlarge(Renderer(manual.frame).render(manual.scene), COVER_SCALE)
    frame, mat = 40, 72
    outer = _framed_size(shot, frame, mat)
    x0, y0 = LEFT + (WIDTH - outer[0]) // 2, round(y + 90)
    _framed(page, shot, x0, y0, frame, mat)

    y = y0 + outer[1] + 100
    column, gutter = (WIDTH - 100) / 2, 100
    page.paragraph(LEFT, y, column, manual.t("cover.1"))
    cover_2 = "cover.2" if manual.config.update.quiet else "cover.2.always"
    page.paragraph(LEFT + column + gutter, y, column, manual.t(cover_2))

    pitch = TEXT_LEADING + 8
    y = BOTTOM - 80 - 5 * pitch  # the contents, at the foot of the page
    page.text(LEFT, y + _cap(TEXT), manual.t("contents").upper(), TEXT - 8, bold=True,
              tracking=5)  # fmt: skip
    y += 80
    for number in range(2, 7):
        baseline = y + _cap(TEXT)
        page.text(LEFT, baseline, str(number), TEXT, bold=True)
        page.text(LEFT + 80, baseline, manual.t(f"p{number}"), TEXT)
        y += pitch
    page.text(LEFT, FOOTER_BASELINE, manual.t("invented"), NOTE)
    return page


def _framed_size(shot: Image.Image, frame: int, mat: int) -> tuple[int, int]:
    return shot.width + 2 * (frame + mat), shot.height + 2 * (frame + mat)


def _framed(page: Page, shot: Image.Image, x0: int, y0: int, frame: int, mat: int) -> None:
    """*shot* in a black *frame* with a white *mat*, its outer top left at (x0, y0)."""
    outer = _framed_size(shot, frame, mat)
    page.draw.rectangle((x0, y0, x0 + outer[0] - 1, y0 + outer[1] - 1), fill=0)
    inner = (x0 + frame, y0 + frame, x0 + outer[0] - frame - 1, y0 + outer[1] - frame - 1)
    page.draw.rectangle(inner, fill=255)
    sx, sy = x0 + frame + mat, y0 + frame + mat
    page.draw.rectangle((sx - 8, sy - 8, sx + shot.width + 7, sy + shot.height + 7), outline=0,
                        width=2)  # fmt: skip
    page.stamp(shot, sx, sy)


# --- page 2: the screen at a glance -----------------------------------------------------------


def screen_page(manual: Manual) -> Page:
    page = Page()
    y = _header(page, manual.t("p2"), manual.t("p2.intro"))
    frame, strips = legend_figures(manual.frame, manual.scene)
    picture = frame.render()
    x = LEFT + (WIDTH - picture.width) // 2
    page.stamp(picture, x, round(y))
    y += picture.height + 10
    page.paragraph(x + FRAME_MARGIN[0] - 8, y, WIDTH, manual.t("p2.strips"), NOTE, NOTE_LEADING)
    y += NOTE_LEADING + 4
    picture = strips.render()
    page.stamp(picture, x, round(y))
    y += picture.height + 70

    column, gutter = (WIDTH - 100) / 2, 100
    indent = 2 * CALLOUTS.radius + 26
    per_column = 9
    tops = [y, y]
    for n in range(1, 18):
        col = 0 if n <= per_column else 1
        left = LEFT + col * (column + gutter)
        top = tops[col]
        page.disc(n, (left + CALLOUTS.radius, top + _cap(TEXT) / 2))
        key = "1.own" if n == 1 and manual.config.display.title else str(n)
        tops[col] = page.paragraph(left + indent, top, column - indent, manual.t(key)) + 22
    _footer(page, manual, 2)
    return page


# --- page 3: numbers and symbols --------------------------------------------------------------

LABEL_COLUMN = 470  # px for the screen labels, left of their explanations
ROW_GAP = 24
SYMBOL_SCALE = 6  # the radar's symbols, on their own


def _row(page: Page, y: float, label: Label | None, markup: str, scale: int = LABEL_SCALE,
         gap: float = ROW_GAP, *, column: int = LABEL_COLUMN,
         leading: int = TEXT_LEADING) -> float:  # fmt: skip
    """A screen label and what it means, side by side (the label in a *column* of its own);
    returns the y below."""
    left, width = page.paper.left, page.paper.width
    baseline = y + _cap(TEXT)
    bottom = page.paragraph(left + column, y, width - column, markup, TEXT, leading)
    if label is not None:
        page.label(label, left, baseline, scale)
        label_bottom = baseline + (label.image.height - label.baseline) * scale
        bottom = max(bottom, label_bottom - _cap(TEXT) + 16)
    return bottom + gap


def list_rows(manual: Manual) -> list[tuple[Label, str, bool]]:
    """The rows "In the list" explains: each screen label, what it means, and whether the
    next row follows closely (as the three routes do)."""
    lang, units = manual.language, manual.frame.display.altitude_units
    featured = {a.label: a for a in manual.scene.featured}
    uae, edw, saz = featured["UAE87"], featured["EDW24"], featured["SAZ3"]
    rows = []
    callsign = uae.callsign or uae.label
    rows.append((screen_text(uae.label, screen.CALLSIGN, bold=True), manual.t(
        "callsign", airline_code=callsign[:3], airline=operator_name(callsign) or "",
        flight=callsign[3:],
    ), False))  # fmt: skip
    altitude = formatting.altitude(uae.altitude_ft, units) or ""
    shown_ft = round(uae.altitude_ft or 0, -2)  # as the screen rounds it
    metres = f"{manual.number(round(shown_ft * M_PER_FT, -1))}\u00a0m"
    trend = formatting.vertical_trend(uae.vertical_rate_fpm)
    climbing = None if trend not in ("climb", "descend") else trend == "climb"
    rows.append((altitude_label(altitude, climbing),
                 manual.t(f"altitude.{units}", altitude=altitude, metres=metres),
                 False))  # fmt: skip
    if units == "aviation":
        level = formatting.altitude(edw.altitude_ft, units) or ""
        feet = round(edw.altitude_ft or 0, -2)
        unit = "feet" if lang == "en" else "Fuss"
        transition = f"{manual.number(formatting.TRANSITION_ALTITUDE_FT)}\u00a0{unit}"
        rows.append((altitude_label(level, True), manual.t(
            "level", level=level, transition=transition,
            level_feet=f"{manual.number(feet)}\u00a0{unit}",
            level_metres=f"{manual.number(round(feet * M_PER_FT / 50) * 50)}\u00a0m",
        ), False))  # fmt: skip
    rows.append((described_label(formatting.description(uae), True), manual.t("type"), False))

    for kind, origin, destination in (
        ("arrival", "OMDB", "LSZH"),
        ("departure", "LSZH", "KJFK"),
        ("overflight", "EGLL", "LTFM"),
    ):
        label = formatting.route_label(VerifiedRoute(origin, destination, kind))
        rows.append((screen_text(label, tracking=screen.TRACKING),
                     manual.t(kind, origin=manual.city(origin),
                              destination=manual.city(destination)),
                     kind != "overflight"))  # fmt: skip
    phases = stack([screen_text("ARR", tracking=screen.TRACKING),
                    screen_text("DEP", tracking=screen.TRACKING)], 3)  # fmt: skip
    rows.append((phases, manual.t("phase"), False))
    assert saz.track_deg is not None
    rows.append((arrow_label(saz.track_deg),
                 manual.t("arrow", direction=manual.compass(saz.track_deg)), False))  # fmt: skip
    return rows


def airport_line_rows(manual: Manual) -> list[tuple[Label, str]]:
    """The parts of the airport line, each with what it means."""
    units = manual.frame.display.altitude_units
    weather, use = manual.scene.weather, manual.scene.runways
    assert weather is not None and use is not None and weather.wind_dir_deg is not None
    rows = []
    for key, prefix, runway in (
        ("landing", "LDG", use.arrivals[0]),
        ("taking_off", "DEP", use.departures[0]),
    ):
        degrees = int(runway[:2]) * 10
        rows.append((screen_text(f"{prefix} {runway}", tracking=screen.TRACKING),
                     manual.t(key, runway=runway, degrees=f"{degrees}°",
                              direction=manual.compass(degrees))))  # fmt: skip
    factor = formatting.KMH_PER_KT if units == "metric" else 1
    rows.append((screen_text(formatting.wind(weather, units) or "",
                             tracking=screen.TRACKING), manual.t(
        f"wind.{units}", degrees=f"{weather.wind_dir_deg}°",
        direction=manual.compass(weather.wind_dir_deg),
        speed=round(weather.wind_speed_kt * factor), gust=round((weather.gust_kt or 0) * factor),
        kmh=round(weather.wind_speed_kt * formatting.KMH_PER_KT),
    )))  # fmt: skip
    for part, key in ((formatting.temperature(weather), "temperature"),
                      (formatting.qnh(weather), "qnh")):  # fmt: skip
        rows.append((screen_text(part or "", tracking=screen.TRACKING), manual.t(key)))
    return rows


def symbols_page(manual: Manual) -> Page:
    page = Page()
    y = _header(page, manual.t("p3"), manual.t("p3.intro"))
    y = _heading(page, y, manual.t("p3.list"))
    for label, markup, close in list_rows(manual):
        y = _row(page, y, label, markup, gap=8 if close else ROW_GAP)
    note = manual.t("routes.note")
    y = page.paragraph(LEFT + LABEL_COLUMN, y - 4, WIDTH - LABEL_COLUMN, note, NOTE,
                       NOTE_LEADING) + ROW_GAP  # fmt: skip

    y = _heading(page, y + 16, manual.t("p3.airport"))
    for label, markup in airport_line_rows(manual):
        y = _row(page, y, label, markup)

    y = _heading(page, y + 16, manual.t("p3.map"))
    _map_tiles(page, manual, y)
    _footer(page, manual, 3)
    return page


def _map_tiles(page: Page, manual: Manual, y: float) -> None:
    """Six things on the map, drawn as the radar draws them or cut from an empty radar."""
    config = manual.frame
    lay = Layout.for_size(config.display.width, config.display.height)
    empty = Image.new("1", (lay.width, lay.height), 1)
    plot = draw_radar(empty, lay, config, (), (), {}, count=len(manual.scene.aircraft))
    count = plot.landmarks[3]
    cx, cy = lay.radar_cx, lay.radar_cy

    def cut(left: int, top: int, right: int, bottom: int) -> Image.Image:
        return empty.crop((left, top, right, bottom))

    def drawn(width: int, height: int, paint: Callable[[Image.Image], None]) -> Image.Image:
        image = Image.new("1", (width, height), 1)
        paint(image)
        return image

    def symbols(*placed: tuple[Sprite, int]) -> Callable[[Image.Image], None]:
        return lambda image: [s.stamp(image, x, image.height // 2, halo=False) for s, x in placed]

    def dots(image: Image.Image) -> None:
        draw = ImageDraw.Draw(image)
        draw_dot(draw, 5, 5, screen.LIVE_DOT_RADIUS, True)
        draw_dot(draw, 19, 5, screen.LIVE_DOT_RADIUS, False)

    rng = plot.landmarks[1]
    # The symbols are tiny on the panel, so they are shown larger than the labels.
    tiles = [
        (drawn(24, 24, symbols((helicopter(screen.FEATURED_LENGTH, 225), 12))), SYMBOL_SCALE,
         "helicopter"),
        (drawn(30, 16, symbols((sprite(DART, screen.OTHER_LENGTH, 45), 7),
                               (sprite(_SQUARE, 4, 0), 24))), SYMBOL_SCALE, "others"),
        (cut(cx - 6, cy - 6, cx + 7, cy + 7), SYMBOL_SCALE, "centre"),
        (drawn(25, 11, dots), SYMBOL_SCALE, "dot"),
        (cut(count[0] - 2, count[1] - 2, count[2] + 3, count[3] + 2), LABEL_SCALE, "count"),
        (cut(rng[0] - 16, rng[1] - 6, rng[2] + 17, rng[3] + 2), LABEL_SCALE, "range"),
    ]  # fmt: skip
    column, gutter = (WIDTH - 2 * 80) / 3, 80
    for row in (tiles[:3], tiles[3:]):
        zone = max(image.height * scale for image, scale, _ in row)
        bottom = y
        for i, (image, scale, key) in enumerate(row):
            left = LEFT + i * (column + gutter)
            big = enlarge(image, scale)
            page.stamp(big, round(left), round(y + (zone - big.height) / 2))
            end = page.paragraph(left, y + zone + 34, column, manual.t(key))
            bottom = max(bottom, end)
        y = bottom + 50


# --- page 4: airport codes --------------------------------------------------------------------


def airports_page(manual: Manual) -> Page:
    page = Page()
    y = _header(page, manual.t("p4"), manual.t("p4.intro")) + 20
    rows = airport_rows(manual.airports, manual.language)
    per_column = max(1, math.ceil(len(rows) / AIRPORT_COLUMNS))
    column = WIDTH / AIRPORT_COLUMNS
    source = BOTTOM - _cap(NOTE)  # top of the source line
    pitch = min(150, (source - 60 - y) / per_column)
    for i, (code, city, name) in enumerate(rows):
        left = LEFT + (i // per_column) * column
        baseline = y + (i % per_column) * pitch + _cap(TEXT)
        page.text(left, baseline + 2, code, HEADING - 6, bold=True)
        page.text(left + 150, baseline, city, TEXT)
        if name:
            page.text(left + 150, baseline + 42, name, NOTE - 2)
    page.paragraph(LEFT, source, WIDTH, manual.t("p4.source"), NOTE, NOTE_LEADING)
    _footer(page, manual, 4)
    return page


# --- page 5: everyday use ---------------------------------------------------------------------

SIDE_COLUMN = 520


def _side(page: Page, y: float, head: str | Label, markup: str, gap: float = 40,
          scale: int = LABEL_SCALE, *, column: int = SIDE_COLUMN, leading: int = TEXT_LEADING,
          literal: bool = False) -> float:  # fmt: skip
    """A block with its head (words, or a screen label at *scale*) in the left *column*;
    returns the y below the taller of the two."""
    left, width = page.paper.left, page.paper.width
    bottom = y
    if isinstance(head, Label):
        page.label(head, left, y + _cap(TEXT), scale)
    else:
        bottom = page.paragraph(left, y, column - 50, f"**{head}**", TEXT, leading)
    text = page.paragraph(left + column, y, width - column, markup, TEXT, leading, literal=literal)
    return max(bottom, text) + gap


def messages(manual: Manual, column: int) -> tuple[list[tuple[Label, str]], int]:
    """The three messages the screen can show, each with the key of what it means, and the
    scale that fits the widest in a *column*."""
    since = synthetic.TIMESTAMP - timedelta(minutes=11)  # as the stale scene on page 2
    clock = formatting.clock(since, manual.frame.location.timezone)
    found = [
        (screen_text(i18n.text(word, manual.language, time=clock), bold=True,
                     tracking=screen.TRACKING), key)
        for word, key in (("no_data_since", "stale"), ("waiting_for_data", "waiting"),
                          ("no_aircraft", "empty"))
    ]  # fmt: skip
    widest = max(label.image.width for label, _ in found)
    return found, LABEL_SCALE if widest * LABEL_SCALE <= column - 40 else SMALL_LABEL_SCALE


def _boxed(page: Page, y: float, head: str, markup: str, *, pad: int, column: int,
           leading: int, line: int) -> int:  # fmt: skip
    """*head* and *markup* side by side in a box *pad* inside its *line*; returns its bottom."""
    left, right = page.paper.left, page.paper.right
    page.paragraph(left + pad, y + pad, column - pad - 40, f"**{head}**", TEXT, leading)
    end = page.paragraph(left + column, y + pad, page.paper.width - column - pad, markup, TEXT,
                         leading)  # fmt: skip
    bottom = round(end - leading + _cap(TEXT) + 12 + pad)
    page.draw.rectangle((left, round(y), right - 1, bottom), outline=0, width=line)
    return bottom


def everyday_page(manual: Manual) -> Page:
    page = Page()
    config = manual.config
    y = _header(page, manual.t("p5"), manual.t("p5.intro"))

    y = _heading(page, y, manual.t("p5.setup"))
    start = manual.t("start" if config.welcome is None else "start.welcome")
    y = _side(page, y, manual.t("start.head"), start)
    y = _side(page, y, manual.t("place.head"), manual.t("place"))
    y = _side(page, y, manual.t("power.head"), manual.t("power"))
    rhythm = manual.t("rhythm") if config.update.quiet else manual.t("rhythm.always")
    y = _side(page, y, manual.t("rhythm.head"), rhythm)

    y = _heading(page, y + 20, manual.t("p5.messages"))
    found, scale = messages(manual, SIDE_COLUMN)
    for label, key in found:
        y = _side(page, y, label, manual.t(key), scale=scale)

    # The one rule, in a box.
    bottom = _boxed(page, y + 4, manual.t("stuck.head"), manual.t("stuck"), pad=44,
                    column=SIDE_COLUMN, leading=TEXT_LEADING, line=6)  # fmt: skip
    y = bottom + 70

    y = _heading(page, y, manual.t("p5.know"))
    y = _side(page, y, manual.t("wifi.head"), manual.t("wifi"))
    y = _side(page, y, manual.t("data.head"), manual.t("data"))
    privacy = "privacy" if config.routes.enabled else "privacy.no_routes"
    y = _side(page, y, manual.t("privacy.head"), manual.t(privacy))
    contact = config.manual.contact.strip()
    if contact:  # the configured words as they are, not read as markup
        page.paragraph(LEFT, y, SIDE_COLUMN - 50, f"**{manual.t('contact.head')}**")
        page.paragraph(LEFT + SIDE_COLUMN, y, WIDTH - SIDE_COLUMN, contact, literal=True)
    _footer(page, manual, 5)
    return page


# --- page 6: special days ---------------------------------------------------------------------


def header_strip(config: Config, greeting: Greeting) -> Image.Image:
    """The top of the screen with *greeting* in place of the title, as on the panel."""
    lay = Layout.for_size(config.display.width, config.display.height)
    image = Image.new("1", (config.display.width, lay.header_rule_y + 5), 1)
    now = synthetic.TIMESTAMP
    draw_header(image, lay, config, Scene((), (), now, now=now, greeting=greeting))
    return image


def _strip(page: Page, image: Image.Image, y: float, scale: int = COVER_SCALE) -> float:
    """A strip of screen, enlarged, centred and outlined, from *y*; returns the y below."""
    big = enlarge(image, scale)
    x = page.paper.left + (page.paper.width - big.width) // 2
    page.stamp(big, x, round(y))
    page.draw.rectangle((x - 14, round(y) - 14, x + big.width + 13, round(y) + big.height + 1),
                        outline=0, width=2)  # fmt: skip
    return y + big.height


def _coming(manual: Manual) -> tuple[list[Coming], bool]:
    """The coming personal days and countdowns, and whether they are kept secret: a gift,
    whose personal texts are printed nowhere."""
    coming = coming_days(manual.config, manual.start)
    return coming, bool(coming) and not manual.config.manual.upcoming


def _example(manual: Manual, coming: Sequence[Coming], secret: bool) -> tuple[Greeting, date]:
    """The greeting shown as an example, and its day: the first coming one, unless they are
    secret or there are none; then Christmas Eve."""
    if coming and not secret:
        return Greeting(coming[0].text, coming[0].icon), coming[0].first
    when = synthetic.TIMESTAMP.date()  # 24 December
    return next(g for d, g in calendar_days("swiss", when.year, manual.frame) if d == when), when


def special_days_page(manual: Manual) -> Page:
    page = Page()
    config = manual.config
    y = _header(page, manual.t("p6"), manual.t("p6.intro"))
    coming, secret = _coming(manual)
    example, when = _example(manual, coming, secret)
    y = page.paragraph(LEFT, y, WIDTH, manual.t("p6.example", day=manual.day(when, year=False)))
    y = _strip(page, header_strip(manual.frame, example), y + 30) + 110

    y = _heading(page, y, manual.t("calendars"))
    enabled = set(config.days.calendars)
    for name in ("swiss", "zurich", "seasons", "aviation"):
        on = name in enabled
        page.draw.rectangle((LEFT, round(y), LEFT + 30, round(y) + 30), outline=0, width=4,
                            fill=0 if on else 255)  # fmt: skip
        page.paragraph(LEFT + 54, y, SIDE_COLUMN - 80, f"**{manual.t(name + '.head')}**")
        state = manual.t("on" if on else "off")
        text = f"**{state}** {manual.t(name)}"
        y = page.paragraph(LEFT + SIDE_COLUMN, y, WIDTH - SIDE_COLUMN, text) + 26
    if not enabled:
        y = page.paragraph(LEFT + SIDE_COLUMN, y, WIDTH - SIDE_COLUMN, manual.t("calendars.none"),
                           NOTE, NOTE_LEADING) + 26  # fmt: skip

    y = _heading(page, y + 50, manual.t("coming" if coming else "own.head"))
    if secret:
        page.paragraph(LEFT, y, WIDTH, manual.t("surprise"))
    elif not coming:
        y = page.paragraph(LEFT, y, WIDTH * 0.86, manual.t("own")) + 10
        sample = Greeting(manual.t("sample.countdown"), "gift")
        _strip(page, header_strip(manual.frame, sample), y + 30)
    else:
        y = page.paragraph(LEFT, y, WIDTH, manual.t("coming.from", day=manual.day(manual.start)),
                           NOTE, NOTE_LEADING) + 24  # fmt: skip
        _coming_list(page, manual, coming, y, column=SIDE_COLUMN, leading=TEXT_LEADING,
                     note_leading=NOTE_LEADING)  # fmt: skip
    _footer(page, manual, 6)
    return page


def _coming_list(page: Page, manual: Manual, coming: Sequence[Coming], y: float, *, column: int,
                 leading: int, note_leading: int, gap: int = 40) -> int:  # fmt: skip
    """The coming days from *y* down, each date with its greeting in a *column* of its own,
    and "and n more" for those that do not fit above the bottom of the page's box; returns
    how many are listed."""
    left, bottom = page.paper.left, page.paper.box[3]
    for i, entry in enumerate(coming):
        last = entry.last
        when = manual.day(entry.first) if last is None else manual.span(entry.first, last)
        lines = len(text_lines(f"**{when}**", TEXT, column - 40))
        height = max(lines * leading, 56 + (note_leading if entry.last else 0)) + gap
        room = leading if i < len(coming) - 1 else 0  # for the "and n more" line
        if y + height + room > bottom:
            page.text(left + column, y + _cap(TEXT),
                      manual.t("more", more=len(coming) - i), TEXT)  # fmt: skip
            return i
        label = header_label(manual.frame, Greeting(entry.text, entry.icon))
        baseline = y + _cap(TEXT)
        page.paragraph(left, y, column - 40, f"**{when}**", TEXT, leading)
        page.label(label, left + column, baseline, SMALL_LABEL_SCALE)
        if entry.last is not None:
            page.text(left + column, baseline + 58, manual.t("countdown"), NOTE)
        y += height
    return len(coming)


# --- the postcards ----------------------------------------------------------------------------

# The same type as the A4 pages (TEXT and NOTE), set a little tighter, with smaller headings.
CARD_KICKER = 32  # 7.7 pt
CARD_HEADING = 54  # 13 pt
CARD_TITLE = 104  # the cover's, made smaller only if it must
CARD_LEAD, CARD_LEAD_LEADING = 46, 60
CARD_LEADING = 52  # for TEXT
CARD_NOTE_LEADING = 42  # for NOTE
CARD_GAP = 22  # between the blocks of a card
CARD_FRAME_SCALE = 2  # the screen 68 mm wide: crisp pixels, room for the callouts
CARD_STRIP_SCALE = 3  # strips of screen, across the card
CARD_FRAME_MARGIN = (68, 64, 68, 64)  # left, top, right, bottom
CARD_CALLOUTS = docs.CalloutStyle(
    radius=23, text=32, nudge=1.2, dot=4.5, halo=3.5, line=2.5, ring=3,
    ink=BLACK, paper=WHITE, page=WHITE,
)  # fmt: skip
CARD_LABEL_COLUMN = 430  # px for the screen labels, left of their explanations
CARD_SIDE_COLUMN = 470  # for the heads of everyday use, and the messages
CARD_STRIP_ROWS = (269, 295)  # screen rows of the airport line: its rule and its words
CARD_CODE = 44  # airport codes
CARD_AIRPORT_COLUMNS = 3

# The callouts of the screen card: the number each has on the A4 page, with its text, in
# the card's order. The list and the airport line have cards of their own.
CARD_LEGEND = (
    (1, "card.title"), (2, "card.clock"), (6, "card.centre"), (5, "card.rings"),
    (7, "card.airport"), (8, "card.aircraft"), (9, "card.trail"), (10, "card.number"),
    (11, "card.list"), (14, "card.footer"),
)  # fmt: skip


def _card_header(page: Page, title: str, number: int, total: int) -> float:
    """The kicker, with the card's number at its end, and *title*; returns where the card's
    content starts."""
    left, top, right, _ = page.paper.box
    baseline = top + _cap(CARD_KICKER) + 6  # room for the slash and the bold outline
    page.text(left, baseline, "ZURICH AIR", CARD_KICKER, bold=True, tracking=KICKER_TRACKING)
    page.text(right, baseline, f"{number} / {total}", CARD_KICKER, bold=True, align="right")
    baseline += 30 + _cap(CARD_HEADING)
    page.text(left, baseline, title, CARD_HEADING, bold=True)
    return baseline + 44


def cover_card(manual: Manual, number: int, total: int) -> Page:
    """The title and the screen as it hangs on the wall, with what it is in a few words."""
    page = Page(POSTCARD)
    left, top, right, bottom = POSTCARD.box
    baseline = top + _cap(CARD_KICKER) + 6  # room for the slash and the bold outline
    page.text(left, baseline, "ZURICH AIR", CARD_KICKER, bold=True, tracking=KICKER_TRACKING)
    page.text(left, baseline + 46, manual.t("manual").upper(), CARD_KICKER,
              tracking=KICKER_TRACKING)  # fmt: skip
    title = fit.title_text(manual.frame)
    size = CARD_TITLE
    while _font(size).getlength(title) + 2 * _stroke(size) > POSTCARD.width and size > 60:
        size -= 2
    page.text(left, baseline + 46 + 66 + _cap(size), title, size, bold=True)

    shot = enlarge(Renderer(manual.frame).render(manual.scene), CARD_FRAME_SCALE)
    frame, mat = 20, 34
    outer = _framed_size(shot, frame, mat)
    x0, y0 = right - outer[0], bottom - outer[1]
    _framed(page, shot, x0, y0, frame, mat)

    column = x0 - 64 - left
    y = page.paragraph(left, y0, column, manual.t("cover.lead"), CARD_LEAD, CARD_LEAD_LEADING)
    cover = "cover.2" if manual.config.update.quiet else "cover.2.always"
    page.paragraph(left, y + 26, column, manual.t(cover), TEXT, CARD_LEADING)
    note = manual.t("invented")
    lines = len(text_lines(note, NOTE, column))
    last = bottom - 10  # the last baseline, its descenders inside the box
    page.paragraph(left, last - (lines - 1) * CARD_NOTE_LEADING - _cap(NOTE), column, note,
                   NOTE, CARD_NOTE_LEADING)  # fmt: skip
    return page


def card_figure(config: Config, scene: Scene) -> Figure:
    """The screen card's picture: the frame at CARD_FRAME_SCALE with the callouts of
    CARD_LEGEND, the list's as a bracket along all its rows."""
    lay = Layout.for_size(config.display.width, config.display.height)
    a4 = {c.number: c for c in legend_callouts(config, scene)}
    baselines = row_baselines(lay.flight_list, len(scene.featured))
    first = baselines[0] - cap_height(font(screen.CALLSIGN, bold=True))
    last = baselines[-1] + screen.LINE_GAP  # the second line of the last row
    a4[11] = Callout(11, "right", ((lay.width - 5, (first + last) / 2),), bracket=(first, last))
    callouts = tuple(
        dataclasses.replace(a4[old], number=new) for new, (old, _) in enumerate(CARD_LEGEND, 1)
    )
    frame = Renderer(config).render(scene)
    return Figure(frame, callouts, CARD_FRAME_MARGIN, ((0, 0, frame.width, frame.height),),
                  CARD_FRAME_SCALE, CARD_CALLOUTS)  # fmt: skip


def screen_card(manual: Manual, number: int, total: int) -> Page:
    """The screen with numbered callouts, and what each number is."""
    page = Page(POSTCARD)
    y = _card_header(page, manual.t("p2"), number, total)
    figure = card_figure(manual.frame, manual.scene)
    picture = figure.render()
    style, (ml, mt, mr, _) = figure.style, figure.margin
    # The numbers in the left margin line up with the text, those at the top with the legend.
    x = POSTCARD.left - round(ml / 2 - style.radius)
    page.stamp(picture, x, round(y - (mt / 2 - style.radius)))
    left = x + picture.width - round(mr / 2 - style.radius) + 40
    width = POSTCARD.right - left
    indent = round(2 * style.radius) + 20
    for n, (_, key) in enumerate(CARD_LEGEND, 1):
        page.disc(n, (left + style.radius, y + _cap(TEXT) / 2), style)
        y = page.paragraph(left + indent, y, width - indent, manual.t(key), TEXT,
                           CARD_LEADING) + 12  # fmt: skip
    # Below the picture, at the foot of the card: where the list and the airport line are.
    note, x = manual.t("card.next"), x + ml - 6
    lines = len(text_lines(note, NOTE, left - 40 - x))
    last = POSTCARD.box[3] - 10  # the last baseline, its descenders inside the box
    page.paragraph(x, last - (lines - 1) * CARD_NOTE_LEADING - _cap(NOTE), left - 40 - x, note,
                   NOTE, CARD_NOTE_LEADING)  # fmt: skip
    return page


def rows_card(manual: Manual, number: int, total: int) -> Page:
    """The list, row by row: each part of a row as the screen shows it, and what it means."""
    page = Page(POSTCARD)
    y = _card_header(page, manual.t("p3"), number, total) + 16  # the call sign is taller
    for label, markup, close in list_rows(manual):
        y = _row(page, y, label, markup, gap=6 if close else CARD_GAP - 4, column=CARD_LABEL_COLUMN,
                 leading=CARD_LEADING)  # fmt: skip
    _row(page, y, map_symbols(), manual.t("card.symbols"), LABEL_SCALE,
         column=CARD_LABEL_COLUMN, leading=CARD_LEADING)  # fmt: skip
    return page


def map_symbols() -> Label:
    """A helicopter, another aircraft and one whose direction is unknown, as the radar draws
    them, side by side; the baseline is level with their middle."""
    image = Image.new("1", (62, 24), 1)
    for symbol, x in (
        (helicopter(screen.FEATURED_LENGTH, 225), 12),
        (sprite(DART, screen.OTHER_LENGTH, 45), 40),
        (sprite(_SQUARE, 4, 0), 56),
    ):
        symbol.stamp(image, x, image.height // 2, halo=False)
    return Label(image, 16)


def airport_line_card(manual: Manual, number: int, total: int) -> Page:
    """The airport line across the card, its parts explained, and the aircraft overhead."""
    page = Page(POSTCARD)
    y = _card_header(page, manual.t("p3.airport"), number, total)
    renderer, width = Renderer(manual.frame), manual.frame.display.width

    def strip(scene: Scene) -> Image.Image:
        return renderer.render(scene).crop((0, CARD_STRIP_ROWS[0], width, CARD_STRIP_ROWS[1]))

    y = _strip(page, strip(manual.scene), y + 14, CARD_STRIP_SCALE) + 44
    for label, markup in airport_line_rows(manual):
        y = _row(page, y, label, markup, gap=CARD_GAP - 6, column=CARD_LABEL_COLUMN,
                 leading=CARD_LEADING)  # fmt: skip
    y = page.paragraph(POSTCARD.left, y + 22, POSTCARD.width, manual.t("16"), TEXT, CARD_LEADING)
    _strip(page, strip(overhead_scene(manual.scene)), y + 10, CARD_STRIP_SCALE)
    return page


def codes_card(manual: Manual, number: int, total: int) -> Page:
    """As many of the airport codes as fit legibly, in three columns, sorted by code."""
    page = Page(POSTCARD)
    left, _, right, bottom = POSTCARD.box
    y = _card_header(page, manual.t("p4"), number, total)
    y = page.paragraph(left, y, POSTCARD.width, manual.t("p4.intro"), TEXT, CARD_LEADING) + 20
    source = bottom - 10 - _cap(NOTE)  # the cap line of the source, at the foot of the card
    rows = int((source - 24 - y) // CARD_LEADING)
    column = POSTCARD.width / CARD_AIRPORT_COLUMNS
    codes = [airport.display_code for airport in manual.airports] or ["WWW"]
    widest = max(_font(CARD_CODE).getlength(code) for code in codes) + 2 * _stroke(CARD_CODE)
    city_x = round(widest) + 22  # the cities line up beside the widest code
    chosen = []
    for airport in manual.airports:  # most often seen first
        _, city, _ = airport_rows([airport], manual.language)[0]
        if len(chosen) < rows * CARD_AIRPORT_COLUMNS and (
            city_x + _font(TEXT).getlength(printable(city)) <= column - 24
        ):
            chosen.append(airport)
    entries = airport_rows(chosen, manual.language)
    per_column = max(1, math.ceil(len(entries) / CARD_AIRPORT_COLUMNS))
    space = _font(TEXT).getlength(" ")
    for i, (code, city, name) in enumerate(entries):
        x = left + (i // per_column) * column
        baseline = y + (i % per_column) * CARD_LEADING + _cap(TEXT)
        page.text(x, baseline, code, CARD_CODE, bold=True)
        end = x + city_x + page.text(x + city_x, baseline, city, TEXT) + space
        room = (x + column - 24 if i // per_column < CARD_AIRPORT_COLUMNS - 1 else right) - end
        if name and _font(NOTE).getlength(printable(name)) <= room:
            page.text(end, baseline, name, NOTE)
    page.paragraph(left, source, POSTCARD.width, manual.t("p4.source"), NOTE, CARD_NOTE_LEADING)
    return page


def everyday_card(manual: Manual, number: int, total: int) -> Page:
    """Power (day and night), the messages, the one rule, Wi-Fi, data and whom to ask."""
    page = Page(POSTCARD)
    config = manual.config
    y = _card_header(page, manual.t("p5"), number, total)

    def side(y: float, head: str | Label, markup: str, scale: int = LABEL_SCALE,
             literal: bool = False) -> float:  # fmt: skip
        return _side(page, y, head, markup, CARD_GAP - 4, scale, column=CARD_SIDE_COLUMN,
                     leading=CARD_LEADING, literal=literal)  # fmt: skip

    y = side(y, manual.t("power.head"), manual.t("power" if config.update.quiet else
                                                 "power.always"))  # fmt: skip
    found, scale = messages(manual, CARD_SIDE_COLUMN)
    for label, key in found:
        y = side(y, label, manual.t(key), scale)
    y = _boxed(page, y, manual.t("stuck.head"), manual.t("stuck"), pad=24,
               column=CARD_SIDE_COLUMN, leading=CARD_LEADING, line=5) + CARD_GAP + 10  # fmt: skip
    y = side(y, manual.t("wifi.head"), manual.t("wifi"))
    privacy = "privacy" if config.routes.enabled else "privacy.no_routes"
    y = side(y, manual.t("privacy.head"), manual.t(privacy))
    contact = config.manual.contact.strip()
    if contact:  # the configured words as they are, not read as markup
        side(y, manual.t("contact.head"), contact, literal=True)
    return page


def special_days_shown(manual: Manual) -> bool:
    """Whether the postcards have a card of special days: with a calendar switched on, or
    with days of one's own in the coming year (listed, or kept a surprise)."""
    return bool(manual.config.days.calendars) or bool(_coming(manual)[0])


def days_card(manual: Manual, number: int, total: int) -> Page:
    """A greeting as an example, the calendars switched on, and the coming days (or that they
    are a surprise). The example makes way when the coming days need its room."""
    page, complete = _days_card(manual, number, total, example=True)
    return page if complete else _days_card(manual, number, total, example=False)[0]


def _days_card(manual: Manual, number: int, total: int, *, example: bool) -> tuple[Page, bool]:
    """The card of special days, with or without the *example*, and whether it lists all
    the coming days."""
    page = Page(POSTCARD)
    left, width = POSTCARD.left, POSTCARD.width
    y = _card_header(page, manual.t("p6"), number, total)
    coming, secret = _coming(manual)
    greeting, when = _example(manual, coming, secret)
    intro = manual.t("p6.intro")
    if example:
        intro += f" {manual.t('p6.example', day=manual.day(when, year=False))}"
    y = page.paragraph(left, y, width, intro, TEXT, CARD_LEADING)
    if example:
        y = _strip(page, header_strip(manual.frame, greeting), y + 18, CARD_STRIP_SCALE) + 44
    else:
        y += CARD_GAP
    enabled = set(manual.config.days.calendars)
    names = [f"**{manual.t(n + '.head')}**" for n in ("swiss", "zurich", "seasons", "aviation")
             if n in enabled]  # fmt: skip
    if names:
        on = manual.t("card.calendars.on", calendars=manual.listing(names))
        y = page.paragraph(left, y, width, on, TEXT, CARD_LEADING) + CARD_GAP
    if secret:
        page.paragraph(left, y, width, manual.t("surprise"), TEXT, CARD_LEADING)
    elif coming:
        baseline = y + _cap(TEXT)
        head = page.text(left, baseline, manual.t("coming"), TEXT, bold=True)
        page.text(left + head + 30, baseline, manual.t("coming.from", day=manual.day(manual.start)),
                  NOTE)  # fmt: skip
        listed = _coming_list(page, manual, coming, y + CARD_LEADING + 30,
                              column=CARD_SIDE_COLUMN + 100, leading=CARD_LEADING,
                              note_leading=CARD_NOTE_LEADING, gap=32)  # fmt: skip
        return page, listed == len(coming)
    return page, True


CARDS = (cover_card, screen_card, rows_card, airport_line_card, codes_card, everyday_card,
         days_card)  # fmt: skip


def render_cards(
    config: Config, language: str, airports: Sequence[Airport], start: date
) -> list[Image.Image]:
    """The postcards, 1-bit at 300 dpi; the card of special days only when there are some.
    Raises Overflow if a text does not fit its card."""
    manual = make_manual(config, language, airports, start, postcard=True)
    makers = [m for m in CARDS if m is not days_card or special_days_shown(manual)]
    cards = []
    for n, make in enumerate(makers, 1):
        try:
            cards.append(make(manual, n, len(makers)).finish())
        except Overflow as exc:
            raise Overflow(f"card {n} ({make.__name__}): {exc}") from None
    return cards


def save_jpegs(cards: Sequence[Image.Image], pdf: Path) -> list[Path]:
    """Each card as <stem>-1.jpg, -2.jpg, ... beside *pdf*, in RGB at 300 dpi, for photo
    printers that print from a memory card, a USB stick or a phone; older numbers beyond
    the last card are removed, so that no stale card is printed."""
    paths = []
    for n, card in enumerate(cards, 1):
        path = pdf.with_name(f"{pdf.stem}-{n}.jpg")
        card.convert("RGB").save(path, "JPEG", quality=95, dpi=(DPI, DPI))
        paths.append(path)
    n = len(cards) + 1
    while (stale := pdf.with_name(f"{pdf.stem}-{n}.jpg")).exists():
        stale.unlink()
        n += 1
    return paths


# --- main -------------------------------------------------------------------------------------

PAGES = (cover_page, screen_page, symbols_page, airports_page, everyday_page, special_days_page)
PAPERS = ("a4", "postcard")


def render_pages(
    config: Config, language: str, airports: Sequence[Airport], start: date
) -> list[Image.Image]:
    """The six pages, 1-bit at 300 dpi: *config* as configured, the manual in *language*,
    *airports* on the codes page and the coming special days from *start*."""
    manual = make_manual(config, language, airports, start)
    return [make(manual).finish() for make in PAGES]


def make_manual(config: Config, language: str, airports: Sequence[Airport], start: date, *,
                postcard: bool = False) -> Manual:  # fmt: skip
    """What the pages (or with *postcard*, the cards) of *config*'s manual in *language* are
    made from."""
    frame = frame_config(config, language)
    return Manual(config, frame, language, legend_scene(frame), start, tuple(airports), postcard)


def save_pdf(pages: Sequence[Image.Image], out: Path, language: str) -> None:
    """*pages* as a PDF with a fixed title and no dates, so that it is reproducible; each
    page is as large as its image at 300 dpi."""
    out.parent.mkdir(parents=True, exist_ok=True)
    pages[0].save(
        out, "PDF", resolution=DPI, save_all=True, append_images=list(pages[1:]),
        title=PDF_TITLE[language], creationDate=None, modDate=None,
    )  # fmt: skip


def _date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a date; use YYYY-MM-DD") from None


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--config", type=Path, help="settings file (default: the built-in ones)")
    parser.add_argument("--language", choices=LANGUAGES, help="default: display.language")
    parser.add_argument("--paper", choices=PAPERS, default="a4",
                        help="A4 pages, or 148 x 100 mm postcards and a JPEG of each")  # fmt: skip
    parser.add_argument("--out", type=Path,
                        help="PDF to write (default: previews/manual.pdf, or "
                             "previews/manual-postcard.pdf)")  # fmt: skip
    parser.add_argument("--from", dest="start", type=_date,
                        help="first day of the next twelve months (default: today)")  # fmt: skip
    parser.add_argument("--no-route-cache", action="store_true",
                        help="list the fixed airport codes, whatever is cached")  # fmt: skip
    args = parser.parse_args(argv)
    try:
        config = load_config(args.config)
    except ConfigError as exc:
        parser.error(str(exc))
    language = args.language or config.display.language
    start = args.start or date.today()  # the only clock the manual reads
    routes_dir = None if args.no_route_cache else Path(config.routes.cache_dir)
    airports = airport_list(config, routes_dir)
    if args.paper == "a4":
        out = args.out or DEFAULT_OUT
        save_pdf(render_pages(config, language, airports, start), out, language)
        print(out)
        return 0
    out = args.out or DEFAULT_OUT.with_name("manual-postcard.pdf")
    try:
        cards = render_cards(config, language, airports, start)
    except Overflow as exc:
        parser.exit(1, f"{parser.prog}: a card overflows: {exc}\n")
    save_pdf(cards, out, language)
    print(out)
    for path in save_jpegs(cards, out):
        print(path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
