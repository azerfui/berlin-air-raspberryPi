"""The printable user manual: six A4 pages in both languages, and its public copies."""

from __future__ import annotations

import dataclasses
import importlib.util
import re
import string
import sys
from datetime import date
from pathlib import Path

import pytest
from PIL import Image

from zurich_air.config import (
    Config,
    Countdown,
    DaysConfig,
    DisplayConfig,
    LocationConfig,
    ManualConfig,
    PersonalConfig,
    PersonalDay,
    Place,
    RadarConfig,
    RoutesConfig,
    UpdateConfig,
    WelcomeConfig,
)
from zurich_air.data.airports import lookup
from zurich_air.days.calendars import calendar_entries
from zurich_air.processing.geo import distance_km
from zurich_air.rendering import fit

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "render-manual.py"
PUBLIC = ROOT / "docs" / "manual"
ROUTES = (
    "callsign,airports\n"
    "SWR8,LSZH-KJFK\n"
    "SWR9,KJFK-LSZH\n"
    "SWR14,LSZH-EGLL\n"
    "EDW24,LSZH-MDPC\n"
    "DLH5,EDDF-EGLL\n"
)
START = date(2026, 12, 19)


@pytest.fixture(scope="module")
def manual():
    """The script as a module (its file name is not importable)."""
    spec = importlib.util.spec_from_file_location("render_manual", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module  # dataclasses look their module up here
    try:
        spec.loader.exec_module(module)
        yield module
    finally:
        del sys.modules[spec.name]


@pytest.fixture
def routes(tmp_path):
    (tmp_path / "SWR-all.csv").write_text(ROUTES)
    return tmp_path


def fields(text: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(text) if name}


def widest_title() -> str:
    title = ""
    while fit.header_width(title + "W") <= fit.header_room(400):
        title += "W"
    return title


# --- airports -----------------------------------------------------------------------------


def test_frequent_airports_through_the_home_airport(manual, routes):
    found = manual.frequent_airports(routes, "LSZH", 10)
    assert [a.display_code for a in found] == ["JFK", "LHR", "PUJ"]
    assert [a.display_code for a in manual.frequent_airports(routes, "LSZH", 2)] == ["JFK", "LHR"]


def test_without_cached_routes_the_fixed_list(manual, routes, tmp_path):
    config = Config()
    assert manual.frequent_airports(tmp_path / "empty", "LSZH", 60) == []
    fixed = manual.airport_list(config, None)
    assert manual.airport_list(config, tmp_path / "empty") == fixed
    assert [a.display_code for a in manual.airport_list(config, routes)] == ["JFK", "LHR", "PUJ"]
    codes = [a.icao for a in fixed]
    assert len(codes) == len(set(codes)) == manual.AIRPORT_SLOTS
    assert "LSZH" not in codes


def test_every_fixed_airport_is_bundled_and_named_in_both_languages(manual):
    for icao in manual.FIXED_DESTINATIONS:
        assert lookup(icao) is not None, icao
        assert icao in manual.PLACE_NAMES, icao
    for icao, (english, german, airport) in manual.PLACE_NAMES.items():
        assert english and german and "ß" not in german + airport, icao


def test_airport_rows_are_sorted_by_code_in_plain_words(manual):
    rows = manual.airport_rows([lookup(c) for c in ("EDDM", "EGLL", "LICJ", "LIPE")], "de")
    assert rows == [
        ("BLQ", "Bologna", ""),  # not curated; the airport's name would repeat the city
        ("LHR", "London", "Heathrow"),
        ("MUC", "München", ""),
        ("PMO", "Palermo", "Falcone\u2013Borsellino Airport"),  # not curated
    ]


@pytest.mark.parametrize(
    ("icao", "english", "german"),
    [
        ("EPKK", "Kraków", "Krakau"),
        ("LROP", "Bucharest", "Bukarest"),
        ("EDDN", "Nuremberg", "Nürnberg"),
        ("LIRQ", "Florence", "Florenz"),
        ("LIRN", "Naples", "Neapel"),
        ("LIPZ", "Venice", "Venedig"),
        ("ESGG", "Gothenburg", "Göteborg"),
        ("LCLK", "Larnaca", "Larnaka"),
        ("LFLL", "Lyon", "Lyon"),  # OurAirports: Colombier-Saugnieu
        ("LIMC", "Milan", "Mailand"),  # OurAirports: Ferno
    ],
)
def test_cities_are_named_as_travellers_know_them(manual, icao, english, german):
    airport = lookup(icao)
    assert manual.airport_rows([airport], "en")[0][1] == english
    assert manual.airport_rows([airport], "de")[0][1] == german


# --- texts --------------------------------------------------------------------------------


def test_texts_in_both_languages(manual):
    en, de = manual.MANUAL_TEXT["en"], manual.MANUAL_TEXT["de"]
    assert set(en) == set(de) >= {str(n) for n in range(1, 18)}
    for key in en:
        assert en[key].strip() and de[key].strip(), key
        assert fields(en[key]) == fields(de[key]), key
    assert not any("ß" in text for text in de.values())


# What each calendar's one-line description in the manual says for each special day id.
DAY_WORDS = {
    "christmas_eve": ("Christmas Eve", "Heiligabend"),
    "christmas_day": ("and Christmas", "Weihnachten"),
    "st_stephens_day": ("St Stephen", "Stephanstag"),
    "new_years_eve": ("New Year's Eve", "Silvester"),
    "new_years_day": ("and New Year,", "Neujahr"),
    "epiphany": ("Epiphany", "Dreikönigstag"),
    "good_friday": ("Good Friday", "Karfreitag"),
    "easter_sunday": ("Easter and", "Ostern und"),
    "easter_monday": ("Easter Monday", "Ostermontag"),
    "ascension": ("Ascension", "Auffahrt"),
    "whit_sunday": ("Pentecost", "Pfingsten"),
    "whit_monday": ("Whit Monday", "Pfingstmontag"),
    "mothers_day": ("Mother's", "Mutter"),
    "fathers_day": ("Father's", "Vatertag"),
    "federal_fast": ("Federal Fast", "Bettag"),
    "swiss_national_day": ("National Day", "Nationalfeiertag"),
    "berchtolds_day": ("Berchtold", "Berchtoldstag"),
    "labour_day": ("Labour Day", "1.\u00a0Mai"),
    "sechselaeuten": ("Sechseläuten", "Sechseläuten"),
    "knabenschiessen": ("Knabenschiessen", "Knabenschiessen"),
    "samichlaus": ("Samichlaus", "Samichlaus"),
    "advent_1": ("Sundays of Advent", "Adventssonntage"),
    "summer_time_begins": ("summer time", "Sommerzeit"),
    "summer_time_ends": ("summer time", "Sommerzeit"),
    "march_equinox": ("spring", "Frühlings"),
    "september_equinox": ("autumn", "Herbstanfang"),
    "june_solstice": ("longest", "längste"),
    "december_solstice": ("shortest", "kürzeste"),
}


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize("name", ["swiss", "zurich", "seasons"])
def test_calendar_descriptions_name_every_day_the_calendar_shows(manual, name, language):
    config = Config(display=DisplayConfig(language=language))
    text = manual.MANUAL_TEXT[language][name]
    ids = {i for _, i, _ in calendar_entries(name, 2027, config) if i} - {
        f"advent_{n}" for n in (2, 3, 4)
    }
    for special_id in ids:
        word = DAY_WORDS[special_id][language == "de"]
        assert word in text, (name, special_id, word)
    assert set(DAY_WORDS) >= ids  # a new day needs a word here, and so a mention in the text


def test_characters_the_font_lacks_lose_their_diacritic_not_become_boxes(manual):
    assert manual.printable("Henri Coandă") == "Henri Coanda"
    assert manual.printable("București Țară łódź Győr") == "Bucuresti Tara lódz Gyor"
    assert manual.printable("Zürich Köln Genève Málaga São") == "Zürich Köln Genève Málaga São"
    assert manual.printable("Ж") == "?"
    for char in "ășțłő":
        assert manual.printable(char).isascii()
    page = manual.Page()
    assert page.text(0, 100, "ășțłő", 60) == page.text(0, 100, "astlo", 60)


# --- the screen explained -----------------------------------------------------------------


@pytest.mark.parametrize("title", ["", "ALEX'S SKY", widest_title()])
def test_callouts_are_numbered_and_apart(manual, title):
    config = Config(display=DisplayConfig(title=title))
    scene = manual.legend_scene(config)
    callouts = manual.legend_callouts(config, scene)
    assert [c.number for c in callouts] == list(range(1, 18))
    figures = manual.legend_figures(config, scene)
    assert [c for f in figures for c in f.callouts] == callouts
    radius = manual.CALLOUTS.radius
    for figure in figures:
        problems = manual.docs.callout_problems(
            figure.callouts, figure.scale, figure.size, figure.margin, radius
        )
        assert problems == []


def test_places_off_the_default_map_are_left_out_of_the_examples(manual):
    """A place on the radar of a display that stands elsewhere can lie off the default map
    that the examples are drawn on: it is left out, and the manual still renders."""
    home = LocationConfig(name="EASTVILLE", latitude=47.458, longitude=8.814)
    near = Place("NEAR HILL", 47.42, 8.70)
    far = Place("FAR HILL", 47.458, 9.41)
    config = Config(location=home, radar=RadarConfig(places=(near, far)))
    airport = config.airport
    assert 15 < distance_km(airport.latitude, airport.longitude, home.latitude, home.longitude) < 25
    assert distance_km(home.latitude, home.longitude, far.latitude, far.longitude) < 50
    default = Config().location
    assert distance_km(default.latitude, default.longitude, far.latitude, far.longitude) > 60
    assert manual.frame_config(config, "en").radar.places == (near,)
    pages = manual.render_pages(config, "en", (), START)
    assert len(pages) == 6


def test_the_example_shows_an_arrival_and_the_real_source(manual):
    config = Config()
    scene = manual.legend_scene(config)
    swr93d = next(a for a in scene.featured if a.label == "SWR93D")
    assert swr93d.icao not in scene.routes  # so its row says ARR
    assert scene.phases[swr93d.icao] == "arrival"
    assert scene.source_label == "ADSB.FI"


def test_the_texts_match_the_example(manual):
    """Page 3 names the A380 in the first row and explains a flight level with EDW24."""
    scene = manual.legend_scene(Config())
    featured = {a.label: a for a in scene.featured}
    assert scene.featured[0].label == "UAE87" and featured["UAE87"].type_code == "A388"
    assert featured["EDW24"].altitude_ft >= 7000 and featured["SAZ3"].track_deg is not None
    assert scene.weather is not None and scene.weather.gust_kt  # "with gusts up to …"


# --- special days -------------------------------------------------------------------------


def test_the_next_twelve_months(manual):
    config = Config(
        personal=PersonalConfig(name="Alex"),
        days=DaysConfig(
            personal=(
                PersonalDay("05-17", "HAPPY BIRTHDAY {name}", "cake"),
                PersonalDay("2026-12-24", "WELCOME HOME", "heart"),
                PersonalDay("2026-12-18", "YESTERDAY", "star"),
                PersonalDay("2027-12-19", "A YEAR ON", "star"),
                PersonalDay("02-29", "LEAP DAY", "star"),
                PersonalDay("12-19", "TODAY", "star"),
            ),
            countdowns=(
                Countdown("2027-05-01", "2027-06-12", "{days} DAYS TO THE PARTY", icon="gift"),
                Countdown("2026-12-01", "2026-12-25", "{days} DAYS TO GO", "LAST DAY"),
            ),
        ),
    )
    coming = manual.coming_days(config, START)
    assert [(d.first, d.last, d.text, d.icon) for d in coming] == [
        (date(2026, 12, 19), None, "TODAY", "star"),  # personal days first, as in the header
        (date(2026, 12, 19), date(2026, 12, 24), "6 DAYS TO GO", "star"),
        (date(2026, 12, 24), None, "WELCOME HOME", "heart"),
        (date(2027, 2, 28), None, "LEAP DAY", "star"),  # 2027 has no 29 February
        (date(2027, 5, 1), date(2027, 6, 11), "42 DAYS TO THE PARTY", "gift"),
        (date(2027, 5, 17), None, "HAPPY BIRTHDAY ALEX", "cake"),
    ]
    assert manual.coming_days(Config(), START) == []


def test_coming_yearly_countdowns(manual):
    config = Config(
        days=DaysConfig(
            countdowns=(
                Countdown("", "01-02", "{days} DAYS TO THE HOLIDAYS", days_before=20),
                Countdown("", "07-14", "{days} DAYS TO GO", "LAST DAY", days_before=5),
            )
        )
    )
    coming = manual.coming_days(config, START)  # 2026-12-19
    assert [(c.first, c.last, c.text) for c in coming] == [
        (date(2026, 12, 19), date(2027, 1, 1), "14 DAYS TO THE HOLIDAYS"),  # already running
        (date(2027, 7, 9), date(2027, 7, 13), "5 DAYS TO GO"),
        (date(2027, 12, 13), date(2028, 1, 1), "20 DAYS TO THE HOLIDAYS"),  # the next round
    ]


def test_coming_days_count_years(manual):
    config = Config(
        days=DaysConfig(
            personal=(
                PersonalDay("05-17", "{years}. JUBILEE", "star", since=2010),
                PersonalDay("12-19", "{years}. TODAY", "star", since=2026),
                PersonalDay("06-01", "{years}. NEW", "star", since=2027),
            )
        )
    )
    assert [(c.first, c.text) for c in manual.coming_days(config, START)] == [
        (date(2027, 5, 17), "17. JUBILEE"),
    ]


def test_coming_days_honour_from_and_until_year(manual):
    config = Config(
        days=DaysConfig(
            personal=(
                PersonalDay("05-17", "LATER", "star", from_year=2030),
                PersonalDay("05-18", "EARLIER", "star", until_year=2026),
                PersonalDay("05-19", "NOW", "star", from_year=2027, until_year=2027),
            )
        )
    )
    assert [c.text for c in manual.coming_days(config, START)] == ["NOW"]


# --- pages and the PDF --------------------------------------------------------------------


def test_six_a4_pages_in_black_and_white(manual):
    config = Config()
    pages = manual.render_pages(config, "en", manual.airport_list(config, None), START)
    assert [p.size for p in pages] == [manual.PAGE_SIZE] * 6
    assert {p.mode for p in pages} == {"1"}


def busy_config() -> Config:
    """Everything the pages can show at once, and more special days than fit."""
    days = tuple(PersonalDay(f"{m:02d}-17", f"DAY {m} FOR {{name}}", "star") for m in range(1, 13))
    countdowns = tuple(
        Countdown(f"2027-0{m}-01", f"2027-0{m}-20", "{days} DAYS TO THE PARTY", "PARTY TOMORROW")
        for m in range(1, 9)
    )
    return Config(
        display=DisplayConfig(title=widest_title(), altitude_units="metric", language="de"),
        personal=PersonalConfig(name="Alex"),
        days=DaysConfig(
            calendars=("swiss", "zurich", "seasons", "aviation"),
            personal=days,
            countdowns=countdowns,
        ),
        manual=ManualConfig(contact="Questions? Ask **SAM** <star> `any time`, by phone."),
        welcome=WelcomeConfig(passenger="{name}", destination="WINTERTHUR"),
    )


def crowded_config() -> Config:
    """All calendars, about twenty personal days (some with a years count) and several yearly
    countdowns: far more entries in twelve months than the page holds."""
    personal = tuple(
        PersonalDay(f"{m:02d}-{d:02d}", f"{{years}}. FIRMENJUBILÄUM {m}", "star", since=2000 + m)
        for m, d in [(m, d) for m in range(1, 11) for d in (3, 21)]
    )
    countdowns = tuple(
        Countdown(
            "", f"{m:02d}-15", "NOCH {days} TAGE BIS ZU DEN FERIEN", "MORGEN GEHT ES LOS",
            days_before=45, icon="gift",
        )
        for m in (2, 5, 8, 11)
    )  # fmt: skip
    return Config(
        display=DisplayConfig(language="de"),
        days=DaysConfig(
            calendars=("swiss", "zurich", "seasons", "aviation"),
            personal=personal,
            countdowns=countdowns,
        ),
    )


@pytest.mark.parametrize("language", ["en", "de"])
def test_a_crowded_special_days_page_stays_inside_the_margin(manual, language):
    config = crowded_config()
    assert len(manual.coming_days(config, START)) >= 24
    pages = manual.render_pages(config, language, manual.airport_list(config, None), START)
    band = (0, manual.BOTTOM + 12, manual.PAGE_SIZE[0], manual.FOOTER_BASELINE - 40)
    assert pages[5].crop(band).getextrema() == (255, 255)


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize("busy", [False, True], ids=["defaults", "busy"])
def test_nothing_runs_into_the_bottom_margin(manual, language, busy):
    config = busy_config() if busy else Config()
    pages = manual.render_pages(config, language, manual.airport_list(config, None), START)
    for number, page in enumerate(pages, 1):
        band = (0, manual.BOTTOM + 12, manual.PAGE_SIZE[0], manual.FOOTER_BASELINE - 40)
        assert page.crop(band).getextrema() == (255, 255), f"page {number}"


def test_personal_settings_change_the_pages(manual):
    plain = Config()
    personal = Config(
        display=DisplayConfig(title="ALEX'S SKY", altitude_units="metric"),
        personal=PersonalConfig(name="Alex"),
        days=DaysConfig(
            calendars=("swiss",), personal=(PersonalDay("05-17", "HAPPY BIRTHDAY {name}"),)
        ),
        manual=ManualConfig(contact="Questions? Ask SAM."),
    )
    airports = manual.airport_list(plain, None)
    before = [p.tobytes() for p in manual.render_pages(plain, "en", airports, START)]
    after = [p.tobytes() for p in manual.render_pages(personal, "en", airports, START)]
    changed = [i + 1 for i, (b, a) in enumerate(zip(before, after, strict=True)) if b != a]
    assert changed == [1, 2, 3, 5, 6]  # the airport codes stay


def secret_config(text: str, *, upcoming: bool) -> Config:
    return Config(
        personal=PersonalConfig(name=text),
        days=DaysConfig(
            calendars=("swiss",),
            personal=(PersonalDay("05-17", f"{text} IS HERE", "cake"),),
            countdowns=(Countdown("2027-05-01", "2027-06-12", f"{{days}} DAYS FOR {text}"),),
        ),
        manual=ManualConfig(upcoming=upcoming),
    )


@pytest.mark.parametrize("language", ["en", "de"])
def test_upcoming_false_keeps_personal_texts_out_of_every_page(manual, language, monkeypatch):
    seen: list[str] = []
    for name in ("header_strip", "header_label"):
        original = getattr(manual, name)

        def spy(config, greeting, original=original):
            seen.append(greeting.text)
            return original(config, greeting)

        monkeypatch.setattr(manual, name, spy)
    pages = {
        text: manual.render_pages(secret_config(text, upcoming=False), language, (), START)
        for text in ("ALEX", "ZED")
    }
    assert not any("ALEX" in t or "ZED" in t for t in seen)
    # nothing personal reaches any page: changing every personal text changes no pixel
    assert [p.tobytes() for p in pages["ALEX"]] == [p.tobytes() for p in pages["ZED"]]
    listed = manual.render_pages(secret_config("ALEX", upcoming=True), language, (), START)
    assert listed[5].tobytes() != pages["ALEX"][5].tobytes()


def test_upcoming_false_says_the_days_are_a_surprise(manual):
    for language, line in (
        ("en", "Plus a few days of your own. Which ones is a surprise."),
        ("de", "Dazu kommen ein paar eigene Tage. Welche, wird nicht verraten."),
    ):
        assert manual.make_manual(Config(), language, (), START).t("surprise") == line
    said: list[str] = []
    original = manual.Page.paragraph

    def spy(self, x, top, width, markup, *args, **kwargs):
        said.append(markup)
        return original(self, x, top, width, markup, *args, **kwargs)

    manual.Page.paragraph = spy
    try:
        manual.render_pages(secret_config("ALEX", upcoming=False), "en", (), START)
        assert "Plus a few days of your own. Which ones is a surprise." in said
        said.clear()
        manual.render_pages(secret_config("ALEX", upcoming=True), "en", (), START)
        assert "Plus a few days of your own. Which ones is a surprise." not in said
    finally:
        manual.Page.paragraph = original


def test_upcoming_changes_nothing_without_personal_days(manual):
    on = manual.render_pages(Config(), "en", (), START)
    off = manual.render_pages(Config(manual=ManualConfig(upcoming=False)), "en", (), START)
    assert [p.tobytes() for p in on] == [p.tobytes() for p in off]


def test_numbers_are_written_as_each_language_writes_them(manual):
    config = Config(
        radar=RadarConfig(range_km=45, ring_step_km=15),
        welcome=WelcomeConfig(passenger="ALEX", duration_s=90),
    )
    en = manual.make_manual(config, "en", (), START).values
    de = manual.make_manual(config, "de", (), START).values
    assert (en["welcome"], en["half"]) == ("1.5 minutes", "22.5\u00a0km")
    assert (de["welcome"], de["half"]) == ("1,5 Minuten", "22,5\u00a0km")


@pytest.mark.parametrize(
    ("language", "expected"),
    [
        ("en", ("every 30 seconds", "15 seconds", "30 minutes", "5 minutes")),
        ("de", ("alle 30 Sekunden", "15 Sekunden", "30 Minuten", "5 Minuten")),
    ],
)
def test_durations_use_seconds_below_a_minute(manual, language, expected):
    config = Config(
        update=UpdateConfig(interval_s=30, quiet_interval_s=1800, stale_after_s=300),
        welcome=WelcomeConfig(passenger="ALEX", duration_s=15),
    )
    values = manual.make_manual(config, language, (), START).values
    assert (values["every"], values["welcome"], values["quiet_every"], values["stale"]) == expected


@pytest.mark.parametrize(("language", "text"), [("en", "every minute"), ("de", "jede Minute")])
def test_a_minute_is_still_every_minute(manual, language, text):
    config = Config(update=UpdateConfig(interval_s=60))
    assert manual.make_manual(config, language, (), START).values["every"] == text


def test_cover_and_privacy_follow_the_settings(manual):
    """The cover promises quieter nights only with quiet hours, and the privacy note names
    the route lists only while routes are looked up."""
    pages = {
        name: manual.render_pages(config, "en", (), START)
        for name, config in (
            ("defaults", Config()),
            ("no quiet hours", Config(update=UpdateConfig(quiet_hours=""))),
            ("no routes", Config(routes=RoutesConfig(enabled=False))),
        )
    }
    assert pages["defaults"][0].tobytes() != pages["no quiet hours"][0].tobytes()
    assert pages["defaults"][4].tobytes() != pages["no routes"][4].tobytes()


def test_language_follows_the_config_unless_given(manual, tmp_path, monkeypatch):
    seen = []

    def render(config, language, airports, start):
        seen.append((language, start))
        return [Image.new("1", manual.PAGE_SIZE, 1)]

    monkeypatch.setattr(manual, "render_pages", render)
    config = tmp_path / "config.toml"
    config.write_text('[display]\nlanguage = "de"\n')
    out = str(tmp_path / "manual.pdf")
    assert manual.main(["--config", str(config), "--out", out, "--from", "2027-01-02"]) == 0
    assert manual.main(["--config", str(config), "--out", out, "--language", "en"]) == 0
    assert seen == [("de", date(2027, 1, 2)), ("en", date.today())]


@pytest.mark.parametrize("argv", [["--from", "2027-13-01"], ["--config", "no-such-file.toml"]])
def test_bad_arguments_are_usage_errors(manual, argv, tmp_path, capsys):
    with pytest.raises(SystemExit) as exit_info:
        manual.main([*argv, "--out", str(tmp_path / "x.pdf")])
    assert exit_info.value.code == 2
    assert capsys.readouterr().err


@pytest.mark.parametrize("paper", [[], ["--paper", "a4"]], ids=["default", "a4"])
@pytest.mark.parametrize("language", ["en", "de"])
def test_public_copies_are_up_to_date(manual, tmp_path, language, paper):
    out = tmp_path / f"manual-{language}.pdf"
    argv = [*paper, "--language", language, "--no-route-cache", "--out", str(out)]
    assert manual.main(argv) == 0
    public = PUBLIC / f"zurich-air-manual-{language}.pdf"
    assert out.read_bytes() == public.read_bytes(), (
        f"{public.relative_to(ROOT)} is out of date: regenerate it with "
        f"uv run python scripts/render-manual.py --no-route-cache --language {language} "
        f"--out {public.relative_to(ROOT)}"
    )


@pytest.mark.parametrize("language", ["en", "de"])
def test_public_copies_have_six_pages_a_title_and_no_dates(language):
    data = (PUBLIC / f"zurich-air-manual-{language}.pdf").read_bytes()
    assert data.startswith(b"%PDF-")
    assert len(re.findall(rb"/Type\s*/Page\b(?!s)", data)) == 6
    assert b"/CreationDate" not in data and b"/ModDate" not in data
    assert b"/Title" in data and b"zurich-air-manual" not in data  # not the file name
    assert len(data) < 1_500_000


# --- the postcards ------------------------------------------------------------------------

CARD_MM = (148, 100)
MM_PER_PT = 25.4 / 72


def postcard_configs() -> dict[str, Config]:
    """The default settings, everything at once, more days than fit, and a surprise."""
    secret = dataclasses.replace(
        secret_config("ALEX", upcoming=False),
        manual=ManualConfig(upcoming=False, contact="Ask Sam or Kim: 000 000 00 00, any time."),
        routes=RoutesConfig(enabled=False),
        update=UpdateConfig(quiet_hours=""),
    )
    return {
        "defaults": Config(),
        "busy": busy_config(),
        "crowded": crowded_config(),
        "secret": secret,
    }


def edge_bands(card: Image.Image, band: int) -> list[tuple[int, int, int, int]]:
    w, h = card.size
    return [(0, 0, w, band), (0, h - band, w, h), (0, 0, band, h), (w - band, 0, w, h)]


@pytest.mark.parametrize("language", ["en", "de"])
def test_postcards_in_both_languages(manual, language):
    config = Config()
    cards = manual.render_cards(config, language, manual.airport_list(config, None), START)
    assert manual.CARD_SIZE == (1748, 1181)  # 148 x 100 mm at 300 dpi, landscape
    assert [card.size for card in cards] == [manual.CARD_SIZE] * 6  # no special days
    assert {card.mode for card in cards} == {"1"}


@pytest.mark.parametrize("language", ["en", "de"])
@pytest.mark.parametrize("name", ["defaults", "busy", "crowded", "secret"])
def test_nothing_on_a_card_comes_near_its_edge(manual, language, name):
    """A borderless print crops 2-3 mm at each edge: the outer 7 mm stay white. A text that
    does not fit would have raised Overflow."""
    assert manual.CARD_MARGIN >= manual.CARD_SAFE >= 83
    config = postcard_configs()[name]
    cards = manual.render_cards(config, language, manual.airport_list(config, None), START)
    assert len(cards) == (6 if name == "defaults" else 7)
    for number, card in enumerate(cards, 1):
        for band in edge_bands(card, manual.CARD_SAFE):
            assert card.crop(band).convert("L").getextrema() == (255, 255), f"card {number}"


def test_postcards_list_the_cached_airport_codes(manual, routes):
    config = Config()
    airports = manual.airport_list(config, routes)
    assert len(manual.render_cards(config, "en", airports, START)) == 6  # JFK, LHR, PUJ


def test_text_past_the_edge_of_a_card_is_an_overflow(manual):
    card = manual.Page(manual.POSTCARD)
    left, _, right, bottom = manual.POSTCARD.box
    with pytest.raises(manual.Overflow):
        card.paragraph(left, bottom - 80, 900, "a line too many " * 12)
    with pytest.raises(manual.Overflow):
        card.text(right - 40, 500, "too wide", manual.TEXT)
    with pytest.raises(manual.Overflow):
        card.stamp(Image.new("L", (20, 20), 0), 10, 500)
    a4 = manual.Page()  # its footer sits below BOTTOM on purpose
    a4.paragraph(manual.LEFT, manual.BOTTOM, 900, "a line too many " * 12)


def test_a_card_that_overflows_is_named(manual, monkeypatch):
    monkeypatch.setitem(manual.MANUAL_TEXT["en"], "card.power", "far too long " * 80)
    with pytest.raises(manual.Overflow, match=r"card 6 \(everyday_card\)"):
        manual.render_cards(Config(), "en", (), START)


def test_card_type_is_legible(manual):
    """Body text at least 9 pt, notes at least 7.5 pt, headings about 13 pt (1 pt is 4.17 px)."""
    assert manual.TEXT >= 38 and manual.NOTE >= 31 and manual.CARD_KICKER >= 31
    assert 50 <= manual.CARD_HEADING <= 58
    assert manual.CARD_FRAME_SCALE == 2 and manual.CARD_STRIP_SCALE == 3


def test_postcards_use_their_shorter_texts(manual):
    a4 = manual.make_manual(Config(), "de", (), START)
    card = manual.make_manual(Config(), "de", (), START, postcard=True)
    assert len(card.t("stale")) < len(a4.t("stale"))
    assert card.t("temperature") == a4.t("temperature")  # no card text of its own


@pytest.mark.parametrize("title", ["", widest_title()])
def test_card_callouts_are_numbered_and_apart(manual, title):
    config = Config(display=DisplayConfig(title=title))
    figure = manual.card_figure(config, manual.legend_scene(config))
    assert [c.number for c in figure.callouts] == list(range(1, len(manual.CARD_LEGEND) + 1))
    problems = manual.docs.callout_problems(
        figure.callouts, figure.scale, figure.size, figure.margin, figure.style.radius
    )
    assert problems == []


def test_the_special_days_card_only_with_special_days(manual):
    def shown(config: Config) -> bool:
        return manual.special_days_shown(manual.make_manual(config, "en", (), START, postcard=True))

    assert not shown(Config())
    assert not shown(Config(manual=ManualConfig(upcoming=False)))
    assert shown(Config(days=DaysConfig(calendars=("seasons",))))
    assert shown(secret_config("ALEX", upcoming=False))  # a surprise, but there are some
    assert shown(secret_config("ALEX", upcoming=True))


@pytest.mark.parametrize("language", ["en", "de"])
def test_upcoming_false_keeps_personal_texts_off_the_cards(manual, language, monkeypatch):
    seen: list[str] = []
    for name in ("header_strip", "header_label"):
        original = getattr(manual, name)

        def spy(config, greeting, original=original):
            seen.append(greeting.text)
            return original(config, greeting)

        monkeypatch.setattr(manual, name, spy)
    cards = {
        text: manual.render_cards(secret_config(text, upcoming=False), language, (), START)
        for text in ("ALEX", "ZED")
    }
    assert not any("ALEX" in t or "ZED" in t for t in seen)
    assert [c.tobytes() for c in cards["ALEX"]] == [c.tobytes() for c in cards["ZED"]]
    listed = manual.render_cards(secret_config("ALEX", upcoming=True), language, (), START)
    assert listed[-1].tobytes() != cards["ALEX"][-1].tobytes()


def render_postcards(manual, out: Path) -> None:
    argv = ["--paper", "postcard", "--no-route-cache", "--language", "de", "--from",
            START.isoformat(), "--out", str(out)]  # fmt: skip
    assert manual.main(argv) == 0


def test_postcards_as_a_pdf_and_a_jpeg_of_each(manual, tmp_path):
    out = tmp_path / "cards.pdf"
    (tmp_path / "cards-7.jpg").write_bytes(b"from an earlier run with seven cards")
    render_postcards(manual, out)
    data = out.read_bytes()
    assert data.startswith(b"%PDF-") and b"/CreationDate" not in data
    boxes = re.findall(rb"/MediaBox\s*\[\s*0 0 ([\d.]+) ([\d.]+)\s*\]", data)
    assert len(boxes) == 6
    for width, height in boxes:  # about 419.5 x 283.5 pt
        assert abs(float(width) * MM_PER_PT - CARD_MM[0]) < 0.1
        assert abs(float(height) * MM_PER_PT - CARD_MM[1]) < 0.1
    jpegs = sorted(tmp_path.glob("cards-*.jpg"))
    assert [p.name for p in jpegs] == [f"cards-{n}.jpg" for n in range(1, 7)]  # no stale 7
    for path in jpegs:
        with Image.open(path) as image:
            assert (image.format, image.mode, image.size) == ("JPEG", "RGB", manual.CARD_SIZE)
            assert tuple(round(v) for v in image.info["dpi"]) == (300, 300)


def test_postcards_are_reproducible(manual, tmp_path):
    first, second = tmp_path / "1" / "cards.pdf", tmp_path / "2" / "cards.pdf"
    render_postcards(manual, first)
    render_postcards(manual, second)
    files = sorted(p.name for p in first.parent.iterdir())
    assert files == sorted(p.name for p in second.parent.iterdir())
    for name in files:
        assert (first.parent / name).read_bytes() == (second.parent / name).read_bytes(), name
