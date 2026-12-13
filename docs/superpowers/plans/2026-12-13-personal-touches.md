# Personal Touches Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Ten opt-in personal touches (title, centre ring, metric wind, German text, special days, welcome card, overhead line, ★ marks, rotating highlights, printable legend) that leave today's public defaults unchanged apart from the centre ring.

**Architecture:** One early task adds every new setting, its validation and the header-fit rules (`rendering/fit.py`); a second adds the shared interfaces with inert defaults (new `Scene` fields, `rendering/header.py` and `rendering/footer.py` split out of `renderer.py`, hook stubs called from `pipeline.py`, rotation state threaded through `app.py`). After those two land, six tracks fill in the stubs in separate worktrees without touching each other's files, and a final phase updates the docs and adds the legend script.

**Tech Stack:** Python ≥ 3.11, uv, Pillow (only runtime dependency), stdlib `tomllib`, `zoneinfo`, `importlib.resources`, `hashlib`; pytest, ruff.

**Spec:** `docs/superpowers/specs/2026-12-13-personal-touches-design.md`

## Global Constraints

- Python ≥ 3.11: no 3.12+ syntax (no `type` statements, no nested same-quote f-strings). Runtime dependency stays Pillow only; no new network requests.
- Screen: 400×300, mode "1", B612 only, drawn through `fonts.draw_text` / `fonts.text_width` (BASIC layout engine). Screen text uses only the type-scale sizes 9, 10, 13, 14 (`TINY`, `SMALL`, `TITLE`/`LONG_CALLSIGN`, `CALLSIGN`).
- Determinism: previews and docs images pixel-identical across macOS and Linux. No `hash()` (randomised per process), no unseeded randomness, no wall-clock reads inside rendering; every time comes in as a parameter.
- Public defaults stay exactly as today: header `ZURICH · LIVE AIR TRAFFIC`, English, aviation units, `ranking.rotate = false`, no calendars, no `[welcome]`. "Clutter: nothing new on screen on an ordinary day except the centre ring."
- **Personal data (hard rule):** no real person's names, places other than the Zürich defaults, birthdays or messages anywhere in code, tests, fixtures, docs or commit messages. Neutral samples only: name `Alex` / passenger `ALEX`, place `WINTERTHUR`, birthday `05-17`, signature `SAM`, one-off `2026-12-24 "WELCOME HOME"`, countdown "… TO THE PARTY" / "… BIS ZUM FEST". Real values live only in the git-ignored `config.toml`.
- Language: `display.language` is `"en"` (default) or `"de"`. German uses Swiss spelling: `ss`, never `ß` (header texts are upper-cased with `str.upper()`, which also turns `ß` into `SS`). Aviation vocabulary stays English in both languages: callsigns, `ARR`/`DEP`, `LDG`/`DEP`, `FT`/`M`/`KT`/`KM/H`, `FL`, `GND`, `CALM`, `VRB`, `QNH`, `17 AIRCRAFT`, `EMERGENCY`, `BOARDING PASS` and its field labels, route arrows. Aviation anniversaries are English.
- Header fit (one rule everywhere): a header text fits when `fit.header_width(text, icon=…) <= fit.header_room(config.display.width)`; `header_room(400) == 313`. An over-long configured text is a `ConfigError` whose message starts with the key (`display.title: …`), so `zurich-air doctor` reports a FAIL.
- `src/zurich_air/config.py`, `config.example.toml` and `docs/configuration.md` are edited **only by Task 1**. `config.example.toml` must keep loading equal to `Config()` (existing test), so optional sections stay commented out.
- Every task ends green: `uv run pytest -q`, `uv run ruff check`, `uv run ruff format --check`.
- Commits: imperative sentence subject in the repo's style (e.g. "Add the welcome card"), no personal data, and the message ends with these two lines:

  ```
  Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
  Claude-Session: https://claude.ai/code/session_01LhAPNMYbBo67CskrhFTzt5
  ```

## Review Focus

1. **Unquoted TOML dates** (`target = 2027-06-12`, which `tomllib` returns as `datetime.date`) must load like the quoted string, not fail with a type error. Test: Task 1 `test_unquoted_toml_dates_are_accepted`.
2. **Plugged in without Wi-Fi or before time sync** (no RTC on the Pi: the clock restarts at the last saved time): the welcome card must not print a wrong DATE. It leaves the date out until the clock is plausible *and* synchronised, then redraws. Test: Task 15 `test_card_without_date_until_the_clock_is_synced`.
3. **Privacy aircraft overhead** (LADD/PIA) must never be named in the overhead line, exactly as they are never featured. Test: Task 5 `test_not_overhead[privacy]`.
4. **Yearly `02-29`** (personal days, anniversaries) in a common year is shown on 28 February, never skipped or crashing. Test: Task 10 `test_february_29_in_common_years`.
5. **Rotation edge cases**: more pinned aircraft than rows, fewer identified aircraft than free rows, unidentified aircraft, an aircraft leaving mid-window: rows are never duplicated, never more than `aircraft.featured`, never an unidentified row. Tests: Task 13 `test_more_pinned_than_rows`, `test_unidentified_aircraft_never_rotate_in`, `test_a_row_that_leaves_is_refilled_at_once`.

---

## Amendments (13 December 2026, approved with the plan)

These override the tasks below where they differ.

1. **Task 15 also adds `zurich-air preview --date YYYY-MM-DD`**: renders the chosen scene as if
   on that local date (same time of day as the scene), so special days, countdowns and the
   welcome card's date can be checked without waiting. Tests: `preview --scene typical --date
   2026-12-24` with the Swiss calendar enabled shows the Christmas greeting in the header; an
   invalid date is a usage error (exit 2).
2. **Task 17 becomes a user manual, not a one-page legend**: `scripts/render-manual.py
   --config PATH [--language en|de] [--out PATH]`, A4 portrait at 300 dpi, Pillow + B612
   only, deterministic. Pages: (1) cover: title from the config and a rendered example frame;
   (2) the screen explained: annotated frame with numbered callouts (reuse the docs-image
   callout helpers); (3) numbers and symbols: LDG/DEP runways, wind direction and speed,
   temperature, QNH, altitudes (FT/FL or M per config), ▲▼, `DXB →` / `→ JFK` / `LHR → IST`,
   ARR/DEP, ★, helicopter symbol, centre ring, live dot, aircraft count, range rings;
   (4) airport codes most often seen (bundled OurAirports data ranked by the route cache when
   present, else a fixed list of the busiest destinations from the configured airport);
   (5) everyday use: placement, power, quiet hours, NO DATA SINCE / WAITING FOR DATA, "if it
   looks stuck: unplug it and plug it back in", changing Wi-Fi, data sources and privacy, and
   the optional `manual.contact` line; (6) special days: the enabled calendars and, when the
   config has personal days or countdowns, the dates and texts of the next 12 months.
   Language follows `--language`, else `display.language`; aviation vocabulary stays English.
   Public copies: `docs/manual/zurich-air-manual-en.pdf` and `docs/manual/zurich-air-manual-de.pdf`
   from the default config, linked from `README.md` and `docs/README.md`, and a test that
   regenerates both and compares bytes. Task 1 adds the `[manual] contact = ""` setting.
3. **Base commits**: worktree workers start from the integration branch's SHA given to them,
   never from `origin/main`.
4. **Neutral samples only** in code, tests, docs and commit messages (e.g. passenger "ALEX",
   place "WINTERTHUR", birthday "05-17"). A local pre-push hook refuses private words.

## Execution: phases, tracks and file ownership

Work happens on an integration branch `personal-touches` (from `main`). **Push it (or hand each worker the base SHA) before starting a worktree**: worktree agents otherwise branch from `origin/main`.

| Phase / track | Tasks (in order) | May run in parallel with | Owns (only this track edits) |
| --- | --- | --- | --- |
| **Phase 0** (sequential, on the integration branch) | 1 → 2 | nothing | Task 1: `config.py`, `config.example.toml`, `docs/configuration.md`, `rendering/fit.py`, `rendering/layout.py`. Task 2: `rendering/{renderer,scene,header,footer}.py`, `pipeline.py`, `app.py`, `days/{__init__,select}.py`, `processing/{overhead,rotation}.py` (stubs), `data/reference.py`, `tests/conftest.py`, `tests/test_pipeline.py` |
| **A Footer & list** | 3 → 4 → 5 → 6 | B, C, D, E, W | `i18n.py`, `rendering/footer.py`, `rendering/flight_list.py`, `rendering/formatting.py`, `rendering/symbols.py`, `processing/overhead.py`; tests `test_i18n.py`, `test_footer.py`, `test_flight_list.py`, `test_formatting.py`, `test_overhead.py`, `test_symbols.py` |
| **B Header** | 7 → 8 | A, C, D, E, W | `rendering/fonts.py`, `rendering/icons.py`, `rendering/header.py`; tests `test_fonts.py`, `test_icons.py`, `test_header.py` |
| **D Special days** | 9 → 10 | A, B, C, E, W | `days/dates.py`, `days/calendars.py`, `days/select.py`; tests `test_days_dates.py`, `test_days_calendars.py`, `test_days_select.py` |
| **E Aviation data** | 11 (starts once the research result has arrived **and** Task 9 has merged) | A, B, C, W, Task 10 | `assets/days/aviation.toml`; `tests/test_days_aviation_data.py` |
| **C Radar & rotation** | 12 → 13 | A, B, D, E, W1 | `rendering/radar.py`, `processing/ranking.py`, `processing/rotation.py`, `cli.py` (explain); tests `test_radar.py`, `test_ranking.py`, `test_rotation.py`, `test_cli.py` |
| **W Welcome** | 14 → 15; **15 starts after 13 has merged** (both edit `cli.py`, `tests/test_cli.py`) | A, B, D, E; C until 13 merges | `rendering/welcome.py`, `rendering/fit.py` (welcome hook only), `app.py`, `cli.py` (preview); tests `test_welcome.py`, `test_app.py`, `test_cli.py` |
| **Phase 2** (after every track has merged) | 16 ‖ 17 | each other | 16: `docs/*.md` (any), `README.md`, `ROADMAP.md`, `scripts/render-docs-images.py`, `docs/images/*`, `tests/test_docs_images.py`. 17: `scripts/render-legend.py`, `tests/test_legend.py` |

Merge each track back into `personal-touches` when its last task is approved; rebase the next worktree on the result. Task 16 must not rename the docs-script helpers Task 17 imports (`Overlay`, `Callout`, `_number_position`, `epaper`, `caption_font`, `save_png`, `INK`, `PAPER`, `PAGE`).

New source layout (all under `src/zurich_air/`): `i18n.py`; `days/{__init__,dates,calendars,select}.py`; `assets/days/aviation.toml`; `processing/{overhead,rotation}.py`; `rendering/{scene,header,footer,fit,icons,welcome}.py`; `scripts/render-legend.py`.

---

## Phase 0

### Task 1: Config schema, validation and the header-fit rule

**Files:**
- Modify: `src/zurich_air/config.py`
- Modify: `src/zurich_air/rendering/layout.py` (header constants only)
- Create: `src/zurich_air/rendering/fit.py`
- Modify: `config.example.toml`, `docs/configuration.md`
- Test: `tests/test_config.py`, `tests/test_fit.py` (new), `tests/test_doctor.py`

**Interfaces:**
- Consumes: `fonts.font`, `fonts.text_width`, `layout.MARGIN`, `layout.TITLE`, `layout.TRACKING`.
- Produces (`config.py`):
  ```python
  LANGUAGES = ("en", "de")
  CALENDAR_NAMES = ("swiss", "zurich", "seasons", "aviation")
  ICON_NAMES = ("tree", "cake", "heart", "rings", "star", "egg", "swiss", "candle",
                "sun", "moon", "clock", "plane", "bell", "gift")
  RadarConfig.overhead_km: float = 2.5          # 0 turns the overhead line off
  RadarConfig.overhead_ceiling_m: float = 3000.0
  DisplayConfig.title: str = ""                 # "" = "{LOCATION} · LIVE AIR TRAFFIC"
  DisplayConfig.language: str = "en"
  RankingConfig.rotate: bool = False
  RankingConfig.rotate_every_s: float = 120.0
  @dataclass(frozen=True) class PersonalConfig: name: str = ""
  @dataclass(frozen=True) class PersonalDay: date: str = ""; text: str = ""; icon: str = "star"
  @dataclass(frozen=True) class Countdown: start: str = ""; target: str = ""; text: str = ""; text_one: str = ""; icon: str = "star"
  @dataclass(frozen=True) class DaysConfig:
      calendars: tuple[str, ...] = (); sechselaeuten: tuple[str, ...] = ()   # "YYYY-MM-DD" overrides
      personal: tuple[PersonalDay, ...] = (); countdowns: tuple[Countdown, ...] = ()
  @dataclass(frozen=True) class WelcomeConfig:
      passenger: str = ""; origin: str = ""; destination: str = ""; gate: str = "1"
      message: str = ""; signed: str = ""; duration_s: float = 120.0
  Config.personal: PersonalConfig; Config.days: DaysConfig; Config.welcome: WelcomeConfig | None = None
  def parse_day(text: str) -> tuple[int | None, int, int]   # "MM-DD" -> (None, m, d); "YYYY-MM-DD" -> (y, m, d); ValueError otherwise; "02-29" allowed
  def placeholders(text: str) -> set[str]                   # field names via string.Formatter().parse; ValueError on unbalanced braces
  ```
  TOML shape: `[personal]`, `[days]` with `[[days.personal]]` and `[[days.countdowns]]` arrays of tables, `[welcome]`. Array entries are named 1-based in errors: `days.personal[1].date`.
- Produces (`layout.py`): `LIVE_DOT_RADIUS = 3`, `LIVE_DOT_GAP = 6` (today's literals in the header), `HEADER_GAP = 12`, `ICON_SIZE = 13`, `ICON_GAP = 5`.
- Produces (`rendering/fit.py`; at module level it imports only `fonts` and `layout` (separator `f" {fonts.MIDDLE_DOT} "`), `Config` only under `TYPE_CHECKING`; `config.py` imports it inside `_validate` to avoid the cycle):
  ```python
  def title_text(config: Config) -> str            # display.title, else f"{location.name}{SEPARATOR}LIVE AIR TRAFFIC"; upper-cased
  def clock_width() -> int                         # widest "HH:MM" of all 1440 in bold TITLE with TRACKING (cached) == 39
  def header_room(width: int) -> int               # width - 2*MARGIN - clock_width() - LIVE_DOT_GAP - 2*LIVE_DOT_RADIUS - HEADER_GAP
  def header_width(text: str, *, icon: bool = False) -> int   # of text.upper(); + ICON_SIZE + ICON_GAP with icon
  def header_problem(text: str, width: int, *, icon: bool = False) -> str | None
      # None, or "'TEXT' is 320 px wide; the header has room for 313 px beside the clock"
  def header_texts(config: Config) -> list[tuple[str, str, bool]]
      # (key, upper-case text in its widest form, has icon): the title (key "display.title",
      # or "location.name" when the title is empty); each days.personal[i].text with {name};
      # each days.countdowns[i].text at the largest day count (target - start).days, and text_one
  def welcome_problems(config: Config) -> list[tuple[str, str]]   # returns [] here; Task 14 fills it
  def problems(config: Config) -> list[tuple[str, str]]           # header problems + welcome_problems
  ```

- [ ] **Step 1: Write the failing tests**

`tests/test_fit.py`:
```python
def test_header_room_at_400_px():
    assert fit.clock_width() == 39
    assert fit.header_room(400) == 313

def test_default_title_is_todays():
    assert fit.title_text(Config()) == "ZURICH · LIVE AIR TRAFFIC"
    assert fit.header_width("ZURICH · LIVE AIR TRAFFIC") == 188

def test_custom_title_is_upper_cased():
    config = Config(display=DisplayConfig(title="Winterthur · live air traffic"))
    assert fit.title_text(config) == "WINTERTHUR · LIVE AIR TRAFFIC"
    assert fit.header_width("Frohe Weihnachten") == fit.header_width("FROHE WEIHNACHTEN") == 156

def test_icon_adds_its_size_and_gap():
    assert fit.header_width("X", icon=True) == fit.header_width("X") + ICON_SIZE + ICON_GAP

def test_problem_names_width_and_room():
    assert fit.header_problem("ZURICH · LIVE AIR TRAFFIC", 400) is None
    problem = fit.header_problem("W" * 40, 400)
    assert problem is not None and "313 px" in problem

def test_countdown_is_measured_at_its_longest():
    config = Config(days=DaysConfig(countdowns=(
        Countdown("2026-12-24", "2027-06-12", "Noch {days} Tage bis zum Fest", "Morgen ist das Fest"),)))
    assert ("days.countdowns[1].text", "NOCH 170 TAGE BIS ZUM FEST", True) in fit.header_texts(config)
    assert ("days.countdowns[1].text_one", "MORGEN IST DAS FEST", True) in fit.header_texts(config)
```

`tests/test_config.py` (add; import the new dataclasses):
```python
def test_new_defaults_keep_todays_screen():
    cfg = Config()
    assert (cfg.display.title, cfg.display.language) == ("", "en")
    assert (cfg.radar.overhead_km, cfg.radar.overhead_ceiling_m) == (2.5, 3000.0)
    assert (cfg.ranking.rotate, cfg.ranking.rotate_every_s) == (False, 120.0)
    assert cfg.personal == PersonalConfig() and cfg.days == DaysConfig()
    assert cfg.welcome is None

PERSONAL = '''
[personal]
name = "Alex"
[days]
calendars = ["swiss", "seasons"]
[[days.personal]]
date = "05-17"
text = "Happy birthday, {name}"
icon = "cake"
[[days.personal]]
date = "2026-12-24"
text = "Welcome home"
[[days.countdowns]]
start = "2026-12-01"
target = "2026-12-31"
text = "{days} days to the party"
text_one = "One day to the party"
[welcome]
passenger = "{name}"
destination = "WINTERTHUR"
message = "Enjoy watching the planes"
signed = "SAM"
'''

def test_personal_days_countdowns_and_welcome_load(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text(PERSONAL)
    cfg = load_config(path)
    assert cfg.days.calendars == ("swiss", "seasons")
    assert cfg.days.personal == (
        PersonalDay("05-17", "Happy birthday, {name}", "cake"),
        PersonalDay("2026-12-24", "Welcome home", "star"),
    )
    assert cfg.days.countdowns == (
        Countdown("2026-12-01", "2026-12-31", "{days} days to the party", "One day to the party"),)
    assert cfg.welcome == WelcomeConfig(passenger="{name}", destination="WINTERTHUR",
                                        message="Enjoy watching the planes", signed="SAM")

def test_unquoted_toml_dates_are_accepted(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('[[days.countdowns]]\nstart = 2026-12-01\ntarget = 2026-12-31\ntext = "{days} TO GO"\n')
    assert load_config(path).days.countdowns[0].start == "2026-12-01"

def test_rotation_interval_is_only_checked_when_rotating(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text("[ranking]\nrotate_every_s = 90\n")
    assert load_config(path).ranking.rotate_every_s == 90.0

@pytest.mark.parametrize(("toml", "key"), [
    ('[display]\nlanguage = "fr"\n', "display.language"),
    ('[display]\ntitle = "' + "W" * 40 + '"\n', "display.title"),
    ('[location]\nname = "' + "W" * 30 + '"\n', "location.name"),
    ('[radar]\noverhead_km = -1\n', "radar.overhead_km"),
    ('[radar]\noverhead_ceiling_m = 0\n', "radar.overhead_ceiling_m"),
    ('[ranking]\nrotate = true\nrotate_every_s = 90\n', "ranking.rotate_every_s"),
    ('[days]\ncalendars = ["mars"]\n', "days.calendars"),
    ('[days]\ncalendars = ["swiss", "swiss"]\n', "days.calendars"),
    ('[days]\nsechselaeuten = ["2027-13-01"]\n', "days.sechselaeuten"),
    ('[[days.personal]]\ndate = "13-05"\ntext = "X"\n', "days.personal[1].date"),
    ('[[days.personal]]\ntext = "X"\n', "days.personal[1].date"),
    ('[[days.personal]]\ndate = "05-17"\ntext = ""\n', "days.personal[1].text"),
    ('[[days.personal]]\ndate = "05-17"\ntext = "HI {name}"\n', "days.personal[1].text"),  # personal.name unset
    ('[personal]\nname = "Alex"\n[[days.personal]]\ndate = "05-17"\ntext = "HI {nmae}"\n', "days.personal[1].text"),
    ('[[days.personal]]\ndate = "05-17"\ntext = "HI"\nicon = "unicorn"\n', "days.personal[1].icon"),
    ('[[days.personal]]\ndate = "05-17"\ntext = "' + "W" * 30 + '"\n', "days.personal[1].text"),
    ('[[days.personal]]\ndate = "05-17"\ntext = "HI"\nwhen = "x"\n', "days.personal[1].when"),
    ('[[days.countdowns]]\nstart = "2027-06-12"\ntarget = "2026-12-24"\ntext = "{days} TO GO"\n', "days.countdowns[1]"),
    ('[[days.countdowns]]\nstart = "2026-12-24"\ntarget = "2027-06-12"\ntext = "SOON"\n', "days.countdowns[1].text"),
    ('[welcome]\nmessage = "Hi"\n', "welcome.passenger"),
    ('[welcome]\npassenger = "ALEX"\nduration_s = 5\n', "welcome.duration_s"),
    ('[welcome]\npassenger = "{name}"\n', "welcome.passenger"),  # personal.name unset
])
def test_invalid_personal_settings_name_the_key(tmp_path, toml, key):
    path = tmp_path / "config.toml"
    path.write_text(toml)
    with pytest.raises(ConfigError, match=re.escape(key)):
        load_config(path)

def test_example_config_shows_every_new_setting():
    text = (ROOT / "config.example.toml").read_text()
    for snippet in ("title =", "language =", "overhead_km =", "overhead_ceiling_m =", "rotate =",
                    "rotate_every_s =", "[personal]", "[days]", "# [[days.personal]]",
                    "# [[days.countdowns]]", "# [welcome]"):
        assert snippet in text, snippet
```

`tests/test_doctor.py` (add):
```python
def test_config_check_fails_on_a_title_that_does_not_fit(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('[display]\ntitle = "' + "W" * 40 + '"\n')
    result, config = doctor.check_config(path)
    assert result.status == "FAIL" and config is None
    assert result.detail.startswith("display.title")
```

- [ ] **Step 2: Run them to see them fail**

Run: `uv run pytest tests/test_fit.py tests/test_config.py tests/test_doctor.py -q`
Expected: FAIL (`ModuleNotFoundError: zurich_air.rendering.fit`, missing names in `config`).

- [ ] **Step 3: Implement**

`config.py`:
- `_build`: unwrap `X | None` hints whose `X` is a dataclass and build `X`; in `_coerce`, a `tuple[D, ...]` of dataclasses builds each table with prefix `f"{key}[{i}]."` (1-based; a non-table entry is `ConfigError(f"{key}[{i}] must be a table")`); a `datetime.date` that is not a `datetime` given for a `str` key becomes `value.isoformat()`.
- `_validate` (add): language in `LANGUAGES`; `overhead_km >= 0`; `overhead_ceiling_m > 0`; when `ranking.rotate`: `rotate_every_s >= update.interval_s` and an integer multiple of it (message names both keys and the interval); `_validate_days(cfg)`; `_validate_welcome(cfg)` when `cfg.welcome is not None` (passenger non-empty after placeholders, `10 <= duration_s <= 3600`, placeholders in every text field ⊆ `{name}`); then `for key, problem in fit.problems(cfg): raise ConfigError(f"{key}: {problem}")` (import `zurich_air.rendering.fit` inside the function).
- `_validate_days`: calendars ⊆ `CALENDAR_NAMES`, no repeats; each `sechselaeuten` entry a valid `YYYY-MM-DD`, at most one per year; each personal day: `parse_day(date)` valid (missing → "days.personal[1].date: missing; use \"MM-DD\" or \"YYYY-MM-DD\""), text non-empty, placeholders ⊆ `{name}`, icon in `ICON_NAMES`; each countdown: start/target full dates, `start < target` (message key `days.countdowns[1]`), `{days}` in text, text placeholders ⊆ `{days, name}`, text_one placeholders ⊆ `{name}`, icon valid. Any `{name}` while `personal.name` is empty: `ConfigError("<key> uses {name}, but personal.name is not set")`.

`fit.py`: as in Interfaces; header texts are formatted with `name=config.personal.name` and `days=…` before upper-casing.

`config.example.toml`: `title = ""` and `language = "en"` in `[display]` (comment: German uses Swiss spelling; aviation words stay English); `overhead_km`, `overhead_ceiling_m` in `[radar]`; `rotate`, `rotate_every_s` in `[ranking]`; `[personal]` with `name = ""`; `[days]` with `calendars = []` (comment listing the four names) and `sechselaeuten = []`; commented-out `# [[days.personal]]`, `# [[days.countdowns]]` and `# [welcome]` examples with the neutral samples above. Also note that `altitude_units = "metric"` now switches the wind to km/h.

`docs/configuration.md`: rows for every new key in `[display]`, `[radar]`, `[ranking]` (with the rotation rules of Task 13: pinned emergencies, notable, helicopters, rescue, military, vintage; the rest rotate least recently shown first); new sections `[personal]`, `[days]` (a table of every built-in date with its rule, copied from Task 9's table, plus the Sechseläuten override), `[[days.personal]]`, `[[days.countdowns]]`, `[welcome]` (shown at start when the system has been up for less than 5 minutes, for `duration_s`, then the radar; the date only once the clock is synchronised); update the reference index; replace "The header does not shorten it" with the fit rule (an over-long title or greeting stops the program at start with a message naming the key); rename the recipe "Show altitudes in metres" to "Metric units" (altitudes in metres and wind in km/h); add a recipe "Make it yours" using only the neutral samples.

- [ ] **Step 4: Run the tests and the whole suite**

Run: `uv run pytest -q && uv run ruff check && uv run ruff format --check`
Expected: all pass (including `test_example_config_loads_and_matches_defaults`).

- [ ] **Step 5: Commit**

```bash
git add src/zurich_air/config.py src/zurich_air/rendering/layout.py src/zurich_air/rendering/fit.py \
  config.example.toml docs/configuration.md tests/test_config.py tests/test_fit.py tests/test_doctor.py
git commit   # "Add the settings for titles, special days, the welcome card and rotation" + trailer lines
```

### Task 2: Shared interfaces with inert defaults

**Files:**
- Create: `src/zurich_air/rendering/scene.py`, `src/zurich_air/rendering/header.py`, `src/zurich_air/rendering/footer.py`, `src/zurich_air/days/__init__.py`, `src/zurich_air/days/select.py`, `src/zurich_air/processing/overhead.py`, `src/zurich_air/processing/rotation.py`
- Modify: `src/zurich_air/rendering/renderer.py`, `src/zurich_air/pipeline.py`, `src/zurich_air/app.py`, `src/zurich_air/data/reference.py`, `tests/conftest.py`
- Test: `tests/test_renderer.py`, `tests/test_pipeline.py`, `tests/test_app.py`, `tests/test_reference.py`, `tests/test_header.py` (new)

**Interfaces:**
- Consumes: Task 1's `fit.title_text`, layout constants, config fields.
- Produces:
  ```python
  # days/__init__.py
  @dataclass(frozen=True) class Greeting: text: str; icon: str   # text upper-case, icon in ICON_NAMES
  # days/select.py  (stub; Task 10 implements)
  def greeting(config: Config, now: datetime) -> Greeting | None: return None
  # processing/overhead.py  (stub; Task 5 implements)
  def overhead_aircraft(aircraft: Sequence[Aircraft], config: Config) -> Aircraft | None: return None
  # processing/rotation.py  (types final; select_rows a stub; Task 13 implements)
  PinReason = Literal["emergency", "notable", "helicopter", "rescue", "military", "vintage"]
  PIN_ORDER: tuple[PinReason, ...] = ("emergency", "notable", "helicopter", "rescue", "military", "vintage")
  @dataclass(frozen=True) class RotationState:
      window: int | None = None                # rotation window of the current rotating rows
      rows: tuple[str, ...] = ()               # their ICAO addresses, in display order
      last_shown: Mapping[str, float] = field(default_factory=dict)   # ICAO -> epoch s
  def select_rows(candidates: Sequence[Candidate], config: Config, previous: Sequence[str],
                  state: RotationState, now: datetime
                  ) -> tuple[list[Candidate], dict[str, PinReason], RotationState]:
      return list(candidates[: config.aircraft.featured]), {}, state      # stub
  # rendering/scene.py: Scene moved here unchanged, plus
  greeting: Greeting | None = None                  # replaces the title for this frame
  overhead: Aircraft | None = None                  # replaces the airport line for this frame
  pinned: Mapping[str, PinReason] = field(default_factory=dict)   # featured ICAO -> why pinned
  rotation: RotationState | None = None             # state after this frame; None when not rotating
  # rendering/renderer.py re-exports Scene; Renderer.render calls:
  def draw_header(image: Image.Image, layout: Layout, config: Config, scene: Scene) -> None   # header.py
  def draw_footer(draw: ImageDraw.ImageDraw, layout: Layout, config: Config, scene: Scene) -> None   # footer.py
  def footer_status(config: Config, scene: Scene) -> tuple[str, Face] | None   # footer.py (was Renderer._footer_status)
  # pipeline.build_scene(..., *, weather=None, runways=None, rotation: RotationState | None = None)
  # app.App.rotation: RotationState | None  (passed in, replaced by scene.rotation after each build)
  # data/reference.py
  VINTAGE_TYPES: frozenset[str]          # DC3, JU52, DC6, CONI, B17, P51, SPIT, HUNT, VAMP, T6
  def is_notable_type(code: str | None) -> bool   # in NOTABLE_TYPES, any case
  def is_vintage_type(code: str | None) -> bool   # in VINTAGE_TYPES, any case
  # tests/conftest.py
  @dataclass(frozen=True) class Drawn: module, x, baseline, text, width, align (+ left/right)   # moved
  @pytest.fixture def recorded_text(monkeypatch) -> list[Drawn]   # draw_text in header, footer, radar, flight_list
  ```
- `pipeline.py` imports `select_rows` and `overhead_aircraft` by name (`from … import select_rows`), so tests can monkeypatch `pipeline.select_rows`.
- `build_scene` rules: `greeting=select.greeting(config, now)` on **every** scene, waiting ones included; `overhead=overhead_aircraft(aircraft, config)` only when the status is `"live"`; when `config.ranking.rotate`, `featured, pinned, rotation = select_rows(rank(...), config, previous_featured, rotation or RotationState(), now)`, otherwise exactly today's `rank(...)[:n]` with `pinned={}` and `rotation=None`.
- Vintage designators: verify each against ICAO Doc 8643 (aircraft type designators) and drop any that cannot be verified; add each kept one to `AIRCRAFT_TYPES` with a short name (`"JU52": "Ju 52"`, `"DC3": "DC-3"`, …).

- [ ] **Step 1: Record today's frames**

Run (before any change):
```bash
uv run python -c "import hashlib; from zurich_air.cli import preview_scene; from zurich_air.config import Config; from zurich_air.data import synthetic; from zurich_air.rendering.renderer import Renderer; c=Config(); [print(n, hashlib.sha256(Renderer(c).render(preview_scene(n, c)).tobytes()).hexdigest()) for n in synthetic.SCENE_NAMES]" > previews/hashes-before.txt
```
Expected: six lines, one per scene (`previews/` is git-ignored).

- [ ] **Step 2: Write the failing tests**

Move `Drawn`/`record_text` from `tests/test_renderer.py` into the `recorded_text` fixture in `tests/conftest.py`; `test_renderer.footer()` filters `d.module == "footer"`. Then add:
```python
# tests/test_header.py
def test_custom_title_in_the_header(recorded_text):
    config = Config(display=DisplayConfig(title="Winterthur · live air traffic"))
    Renderer(config).render(preview_scene("typical", config))
    title = next(d for d in recorded_text if d.module == "header" and d.align == "left")
    assert (title.text, title.x, title.baseline) == ("WINTERTHUR · LIVE AIR TRAFFIC", LAYOUT.margin, LAYOUT.header_baseline)

# tests/test_pipeline.py
def test_hooks_are_inert_by_default():
    scene = preview_scene("typical", CONFIG)
    assert (scene.greeting, scene.overhead, dict(scene.pinned), scene.rotation) == (None, None, {}, None)
    assert build_scene(None, None, CONFIG, T0).greeting is None

def test_rotating_config_gets_a_rotation_state():
    rotating = dataclasses.replace(CONFIG, ranking=dataclasses.replace(CONFIG.ranking, rotate=True))
    data = synthetic.scene("typical")
    scene = build_scene(data.snapshot, None, rotating, data.now)
    assert scene.rotation == RotationState()
    assert [a.icao for a in scene.featured] == [a.icao for a in build_scene(data.snapshot, None, CONFIG, data.now).featured]

# tests/test_app.py
def test_rotation_state_is_carried_between_ticks(monkeypatch):
    seen, sentinel = [], RotationState(window=7)
    def fake_select(candidates, config, previous, state, now):
        seen.append(state)
        return list(candidates[:5]), {}, sentinel
    monkeypatch.setattr(pipeline, "select_rows", fake_select)
    config = dataclasses.replace(CONFIG, ranking=dataclasses.replace(CONFIG.ranking, rotate=True))
    app = App(config, FakeProvider(snapshot(), snapshot()), MemoryDisplay())
    app.tick(T0); app.tick(T0 + timedelta(minutes=1))
    assert seen == [RotationState(), sentinel] and app.rotation is sentinel

# tests/test_reference.py
def test_vintage_types_are_named_and_apart_from_the_notable_ones():
    assert VINTAGE_TYPES and VINTAGE_TYPES <= set(AIRCRAFT_TYPES)
    assert not VINTAGE_TYPES & NOTABLE_TYPES and not VINTAGE_TYPES & HELICOPTER_TYPES
    assert is_vintage_type("ju52") and is_notable_type("a388")
    assert not is_vintage_type(None) and not is_notable_type("A320")
```

- [ ] **Step 3: Run them to see them fail**

Run: `uv run pytest tests/test_header.py tests/test_pipeline.py tests/test_app.py tests/test_reference.py tests/test_renderer.py -q`
Expected: FAIL (missing modules and names).

- [ ] **Step 4: Implement** the files above. `header.py` draws today's header with `fit.title_text(config)` and the `LIVE_DOT_*` constants (ignores `scene.greeting` for now); `footer.py` is today's `_draw_footer`/`_footer_status` moved. Pixel output must not change.

- [ ] **Step 5: Verify identical frames, tests and lint**

Run: the Step 1 command with `> previews/hashes-after.txt`, then `diff previews/hashes-before.txt previews/hashes-after.txt && uv run pytest -q && uv run ruff check && uv run ruff format --check`
Expected: no diff; all tests pass.

- [ ] **Step 6: Commit**

```bash
git add src/zurich_air tests
git commit   # "Split the header and footer out and add hooks for the personal touches" + trailer lines
```

Then push `personal-touches` and record its SHA for the track worktrees.

---

## Track A: Footer and list

### Task 3: German status lines and notes

**Files:**
- Create: `src/zurich_air/i18n.py`
- Modify: `src/zurich_air/rendering/footer.py`, `src/zurich_air/rendering/flight_list.py`
- Test: `tests/test_i18n.py`, `tests/test_footer.py`, `tests/test_flight_list.py` (all new)

**Interfaces:**
- Consumes: `config.LANGUAGES`, `config.display.language`, `recorded_text` fixture.
- Produces: `i18n.STRINGS: dict[str, dict[str, str]]`; `i18n.text(key: str, language: str, **values: str) -> str` (`str.format(**values)`; unknown key → `KeyError`). Exact strings:

| key | en | de |
| --- | --- | --- |
| `no_data` | `NO DATA` | `KEINE DATEN` |
| `no_data_since` | `NO DATA SINCE {time}` | `KEINE DATEN SEIT {time}` |
| `waiting_for_data` | `WAITING FOR DATA` | `WARTEN AUF DATEN` |
| `no_aircraft` | `NO AIRCRAFT` | `KEINE FLUGZEUGE` |
| `within` | `within {distance}` | `im Umkreis von {distance}` |
| `overhead` | `OVERHEAD` | `ÜBER DEINEM HAUS` |

(`17 AIRCRAFT` on the radar and `EMERGENCY` in a row stay English: aviation vocabulary.)

- [ ] **Step 1: Write the failing tests**
```python
# tests/test_i18n.py
def test_every_string_has_both_languages_and_swiss_spelling():
    for key, by_language in i18n.STRINGS.items():
        assert set(by_language) == set(LANGUAGES), key
        assert "ß" not in by_language["de"], key

def test_strings():
    assert i18n.text("no_data_since", "en", time="15:31") == "NO DATA SINCE 15:31"
    assert i18n.text("no_data_since", "de", time="15:31") == "KEINE DATEN SEIT 15:31"
    assert i18n.text("within", "de", distance="60 km") == "im Umkreis von 60 km"

# tests/test_footer.py
GERMAN = Config(display=DisplayConfig(language="de"))
def test_stale_footer_in_german(recorded_text):
    Renderer(GERMAN).render(preview_scene("stale", GERMAN))
    right = footer(recorded_text)[-1]
    assert right.text == "KEINE DATEN SEIT 15:31"

# tests/test_flight_list.py
def test_notes_in_german_fit_the_list(recorded_text):
    Renderer(GERMAN).render(build_scene(None, None, GERMAN, NOW))
    Renderer(GERMAN).render(preview_scene("empty", GERMAN))
    notes = [d for d in recorded_text if d.module == "flight_list"]
    assert [d.text for d in notes] == ["WARTEN AUF DATEN", "KEINE FLUGZEUGE", "im Umkreis von 60 km"]
    assert all(d.width <= LAYOUT.flight_list.width for d in notes)

def test_aviation_words_stay_english(recorded_text):
    Renderer(GERMAN).render(preview_scene("degraded", GERMAN))
    texts = {d.text for d in recorded_text}
    assert "EMERGENCY" in texts and any(t.endswith(" AIRCRAFT") for t in texts)
```
(`footer()` helper: copy of the one in `test_renderer.py`; `LAYOUT`, `NOW = synthetic.TIMESTAMP`.)

- [ ] **Step 2: Run them to see them fail** — `uv run pytest tests/test_i18n.py tests/test_footer.py tests/test_flight_list.py -q`; Expected: FAIL (`No module named 'zurich_air.i18n'`).
- [ ] **Step 3: Implement** `i18n.py`; `footer_status` and `flight_list._draw_note` callers use `i18n.text(..., config.display.language)`.
- [ ] **Step 4: Run** `uv run pytest -q && uv run ruff check && uv run ruff format --check` — Expected: all pass (English output unchanged).
- [ ] **Step 5: Commit** `src/zurich_air/i18n.py src/zurich_air/rendering/footer.py src/zurich_air/rendering/flight_list.py tests/test_i18n.py tests/test_footer.py tests/test_flight_list.py` — "Show the status lines in German when asked".

### Task 4: Wind in km/h with metric units

**Files:**
- Modify: `src/zurich_air/rendering/formatting.py`, `src/zurich_air/rendering/footer.py`
- Test: `tests/test_formatting.py`, `tests/test_footer.py`

**Interfaces:**
- Produces: `formatting.KMH_PER_KT = 1.852`; `wind(weather: Weather | None, units: str = "aviation") -> str | None` (metric: `round(kt * KMH_PER_KT)`, unit `KM/H`, gusts converted the same way); `airport_parts(weather, use, units: str = "aviation") -> list[str]`. The footer passes `config.display.altitude_units`. `explain` keeps knots (it prints the raw METAR beside it).

- [ ] **Step 1: Write the failing tests**
```python
@pytest.mark.parametrize(("report", "expected"), [
    (weather(270, 8, 18), "270° 15 KM/H G33"),
    (weather(None, 12, variable=True), "VRB 22 KM/H"),
    (weather(None, 0), "CALM"),
    (weather(None, 5), "9 KM/H"),
])
def test_wind_in_kmh_with_metric_units(report, expected):
    assert formatting.wind(report, "metric") == expected

def test_wind_in_knots_by_default():
    assert formatting.wind(weather(270, 8, 18)) == "270° 8 KT G18"

# tests/test_footer.py
def test_metric_footer_shows_kmh(recorded_text):
    metric = Config(display=DisplayConfig(altitude_units="metric"))
    Renderer(metric).render(preview_scene("typical", metric))
    line = footer(recorded_text)[0].text
    assert "270° 15 KM/H G33" in line and " KT" not in line
```
- [ ] **Step 2: Run them to see them fail** — `uv run pytest tests/test_formatting.py tests/test_footer.py -q`; Expected: FAIL (`wind() takes 1 positional argument`).
- [ ] **Step 3: Implement** as in Interfaces.
- [ ] **Step 4: Run** the full suite and lint — Expected: all pass.
- [ ] **Step 5: Commit** — "Show the wind in km/h with metric units".

### Task 5: The overhead line

**Files:**
- Modify: `src/zurich_air/processing/overhead.py` (replace the stub), `src/zurich_air/rendering/formatting.py`, `src/zurich_air/rendering/footer.py`
- Test: `tests/test_overhead.py` (new), `tests/test_footer.py`

**Interfaces:**
- Consumes: `Scene.overhead`, `Scene.routes`, `i18n.text("overhead", …)`, `processing.geo.distance_km`, `M_PER_FT`, `reference.operator_name`, `type_family`.
- Produces:
  ```python
  def overhead_aircraft(aircraft: Sequence[Aircraft], config: Config) -> Aircraft | None
      # closest to location within radar.overhead_km (None when 0), altitude known and
      # altitude_ft * M_PER_FT < overhead_ceiling_m, not on the ground, not a.privacy; ties by ICAO
  def formatting.overhead_lines(aircraft: Aircraft, route: VerifiedRoute | None, language: str) -> list[str]
      # most to least complete, without repeats or empty parts:
      # f"{P}: {IDENT} {FAMILY} {ROUTE}", f"{P}: {IDENT} {FAMILY}", f"{P}: {IDENT}"
      # P = i18n "overhead"; IDENT = operator_name(callsign) or aircraft.label, upper-cased;
      # FAMILY = type_family(code) or type_name(code), upper-cased; ROUTE = route_label(route)
  ```
  The footer draws the first overhead line that fits left of the status; if none fits, the airport line as usual.

- [ ] **Step 1: Write the failing tests**
```python
def near_centre(dist_km, altitude_ft=2000, icao="4b0f01", **kwargs):
    lat, lon = destination(CONFIG.location.latitude, CONFIG.location.longitude, 90, dist_km)
    return Aircraft(icao=icao, lat=lat, lon=lon, callsign="SWR318", type_code="BCS3",
                    altitude_ft=altitude_ft, **kwargs)

def test_closest_low_aircraft_is_overhead():
    assert overhead_aircraft([near_centre(2.0, icao="a"), near_centre(1.0, icao="b")], CONFIG).icao == "b"

@pytest.mark.parametrize("kwargs", [
    {"dist_km": 3.0}, {"dist_km": 1.0, "altitude_ft": 10_000}, {"dist_km": 1.0, "altitude_ft": None},
    {"dist_km": 1.0, "on_ground": True}, {"dist_km": 1.0, "privacy": True},
], ids=["far", "high", "unknown-altitude", "ground", "privacy"])
def test_not_overhead(kwargs):
    assert overhead_aircraft([near_centre(**kwargs)], CONFIG) is None

def test_ceiling_is_in_metres():
    assert overhead_aircraft([near_centre(1.0, altitude_ft=9_800)], CONFIG) is not None   # 2987 m
    assert overhead_aircraft([near_centre(1.0, altitude_ft=9_900)], CONFIG) is None       # 3018 m

def test_zero_distance_turns_it_off():
    off = dataclasses.replace(CONFIG, radar=dataclasses.replace(CONFIG.radar, overhead_km=0.0))
    assert overhead_aircraft([near_centre(0.1)], off) is None

def test_overhead_lines():
    route = VerifiedRoute("LSZH", "EGLL", "departure")
    assert formatting.overhead_lines(near_centre(1.0), route, "en") == [
        "OVERHEAD: SWISS A220 → LHR", "OVERHEAD: SWISS A220", "OVERHEAD: SWISS"]
    assert formatting.overhead_lines(near_centre(1.0), route, "de")[0] == "ÜBER DEINEM HAUS: SWISS A220 → LHR"
    light = Aircraft(icao="4b0f02", lat=0, lon=0, callsign="HBCXB", type_code="C172")
    assert formatting.overhead_lines(light, None, "en")[0] == "OVERHEAD: HBCXB CESSNA"

def test_overhead_only_while_live():
    data = synthetic.scene("typical")
    extra = near_centre(1.0)
    live = dataclasses.replace(data.snapshot, aircraft=(*data.snapshot.aircraft, extra))
    assert build_scene(live, None, CONFIG, data.now).overhead.icao == extra.icao
    old = dataclasses.replace(live, timestamp=data.now - timedelta(minutes=11))
    assert build_scene(old, None, CONFIG, data.now).overhead is None

# tests/test_footer.py
def test_overhead_line_replaces_the_airport_line(recorded_text):
    scene = preview_scene("typical", CONFIG)
    swr = next(a for a in scene.aircraft if a.label == "SWR93D")
    Renderer(CONFIG).render(dataclasses.replace(scene, overhead=swr))
    left, right = footer(recorded_text)
    assert left.text == "OVERHEAD: SWISS A220 LHR →" and right.text == "SYNTHETIC DATA"
```
(`SWR93D` is a Swiss A220-300 whose route `LHR →` is verified in the typical preview; `route_label` of an arrival reads `LHR →`.)

- [ ] **Step 2: Run them to see them fail** — `uv run pytest tests/test_overhead.py tests/test_footer.py -q`; Expected: FAIL.
- [ ] **Step 3: Implement** as in Interfaces.
- [ ] **Step 4: Run** the full suite and lint — Expected: all pass.
- [ ] **Step 5: Commit** — "Name the aircraft right overhead in the footer".

### Task 6: ★ for notable and vintage aircraft

**Files:**
- Modify: `src/zurich_air/rendering/symbols.py`, `src/zurich_air/rendering/flight_list.py`
- Test: `tests/test_symbols.py`, `tests/test_flight_list.py`

**Interfaces:**
- Consumes: `reference.is_notable_type`, `is_vintage_type` (Task 2).
- Produces:
  ```python
  STAR = ("...#...", "..###..", "#######", ".#####.", "..###..", ".##.##.", ".#...#.")   # symbols.py
  STAR_SIZE = 7
  def draw_star(draw: ImageDraw.ImageDraw, left: int, top: int) -> None
  def flight_list.row_baselines(box: Box, count: int) -> list[int]   # first-line baselines (the pitch logic, extracted)
  ```
  The star sits in the badge column under the badge, on the second line: `draw_star(draw, box.left + (BADGE_W - STAR_SIZE) // 2, second_baseline - STAR_SIZE)`. Helicopters get no star (they keep their radar symbol). Rows without a star are unchanged.

- [ ] **Step 1: Write the failing tests**
```python
# tests/test_symbols.py
def test_star_is_seven_pixels_and_symmetric():
    assert len(STAR) == STAR_SIZE == 7
    assert all(len(row) == 7 and row == row[::-1] for row in STAR)

# tests/test_flight_list.py
def star_ink(image, box, baseline):
    second = baseline + LINE_GAP
    area = image.crop((box.left, second - STAR_SIZE, box.left + BADGE_W, second))
    return area.histogram()[0]   # black pixels

def test_notable_and_vintage_rows_get_a_star():
    scene = preview_scene("typical", CONFIG)          # rows: UAE87 (A388), SWR8, EDW24, SAZ3 (EC45), SWR93D
    image = Renderer(CONFIG).render(scene)
    box = LAYOUT.flight_list
    inks = [star_ink(image, box, b) for b in flight_list.row_baselines(box, len(scene.featured))]
    assert inks[0] > 0 and inks[1:] == [0, 0, 0, 0]

def test_vintage_type_gets_a_star():
    ju = Aircraft(icao="4b0f03", lat=CONFIG.location.latitude + 0.05, lon=CONFIG.location.longitude,
                  callsign="HBXJU", type_code="JU52", altitude_ft=3000)
    scene = Scene(aircraft=[ju], featured=[ju], updated_at=NOW, now=NOW)
    image = Renderer(CONFIG).render(scene)
    assert star_ink(image, LAYOUT.flight_list, flight_list.row_baselines(LAYOUT.flight_list, 1)[0]) > 0
```
- [ ] **Step 2: Run them to see them fail** — `uv run pytest tests/test_symbols.py tests/test_flight_list.py -q`; Expected: FAIL.
- [ ] **Step 3: Implement** as in Interfaces.
- [ ] **Step 4: Run** the full suite and lint — Expected: all pass.
- [ ] **Step 5: Commit** — "Mark rare and vintage aircraft with a star".

---

## Track B: Header

### Task 7: Two distinct dots on bold umlauts

**Files:**
- Modify: `src/zurich_air/rendering/fonts.py` (`Face.render`)
- Test: `tests/test_fonts.py` (new)

**Interfaces:**
- Produces: unchanged signatures. `Face.render` with `bold=True`: each of `Ä Ö Ü ä ö ü` is drawn as its base letter (`A O U a o u`), struck twice like every bold letter, plus a diaeresis drawn **once**: two dots, each as wide as the regular glyph's dots (at least 1 px), at least one blank column apart, centred over the emboldened base letter, with at least one blank row between dots and letter. Untracked text places each diaeresis at its character's pen position (`face.font.getlength(text[:i], mode="1")`). Regular (non-bold) text is untouched.

- [ ] **Step 1: Write the failing tests**
```python
def ink(face, text):
    image = Image.new("1", (80, 40), 255)
    face.render(ImageDraw.Draw(image), 10, 30, text, 0)
    return {(x, y) for x in range(80) for y in range(40) if image.getpixel((x, y)) == 0}

def runs(xs):
    xs = sorted(xs)
    return 1 + sum(b - a > 1 for a, b in itertools.pairwise(xs))

@pytest.mark.parametrize("size", [TINY, SMALL, TITLE, CALLSIGN])
@pytest.mark.parametrize(("letter", "base"), [("Ä", "A"), ("Ö", "O"), ("Ü", "U")])
def test_bold_umlauts_have_two_dots(size, letter, base):
    face = font(size, bold=True)
    umlaut, plain = ink(face, letter), ink(face, base)
    top = min(y for _, y in plain)
    assert {p for p in umlaut if p[1] >= top} == plain
    dots = {p for p in umlaut if p[1] < top}
    assert dots and max(y for _, y in dots) <= top - 2
    assert runs({x for x, _ in dots}) == 2

def test_dots_sit_over_their_letter_in_untracked_text():
    face = font(TITLE, bold=True)
    word, plain = ink(face, "SCHÖNEN"), ink(face, "SCHONEN")
    top = min(y for _, y in plain)
    assert {p for p in word if p[1] >= top} == plain
    o = ink(face, "SCH")
    assert min(x for x, y in word if y < top) > max(x for x, _ in o)

def test_regular_umlauts_are_unchanged():
    face = font(SMALL)
    image = Image.new("1", (80, 40), 255)
    ImageDraw.Draw(image).text((10, 30), "ÄÖÜ", font=face.font, anchor="ls", fill=0)
    assert ink(face, "ÄÖÜ") == {(x, y) for x in range(80) for y in range(40) if image.getpixel((x, y)) == 0}
```
- [ ] **Step 2: Run them to see them fail** — `uv run pytest tests/test_fonts.py -q`; Expected: FAIL on the bold cases.
- [ ] **Step 3: Implement** in `Face.render` (the dots' pixel art is yours; only the tested rules are fixed).
- [ ] **Step 4: Run** the full suite and lint — Expected: all pass.
- [ ] **Step 5: Commit** — "Draw two distinct dots on bold umlauts".

### Task 8: Icons and the greeting in the header

**Files:**
- Create: `src/zurich_air/rendering/icons.py`
- Modify: `src/zurich_air/rendering/header.py`
- Test: `tests/test_icons.py` (new), `tests/test_header.py`

**Interfaces:**
- Consumes: `Scene.greeting: Greeting | None`, `config.ICON_NAMES`, `layout.ICON_SIZE`, `ICON_GAP`.
- Produces:
  ```python
  ICONS: dict[str, tuple[str, ...]]          # 13 rows of 13 chars, "#" ink, "." paper, one per ICON_NAMES
  def icon_mask(name: str) -> Image.Image    # mode "1", ICON_SIZE square, white = ink (cached)
  def draw_icon(image: Image.Image, left: int, top: int, name: str) -> None
  ```
  With a greeting, the header draws the icon at `left = margin`, `top = header_baseline - cap - (ICON_SIZE - cap) // 2` (cap of bold `TITLE`, so `top == 11` at 400×300) and the greeting text at `x = margin + ICON_SIZE + ICON_GAP`, instead of the title. Clock and live dot unchanged. Pixel art is yours: recognisable at 13 px, centred, symmetric where the object is.

- [ ] **Step 1: Write the failing tests**
```python
# tests/test_icons.py
def test_one_icon_per_name():
    assert set(icons.ICONS) == set(ICON_NAMES)

@pytest.mark.parametrize("name", ICON_NAMES)
def test_icon_is_a_13_px_bitmap(name):
    rows = icons.ICONS[name]
    assert len(rows) == ICON_SIZE and all(len(r) == ICON_SIZE and set(r) <= {"#", "."} for r in rows)
    assert sum(r.count("#") for r in rows) >= 20

def test_icons_are_distinct():
    assert len({icons.ICONS[n] for n in ICON_NAMES}) == len(ICON_NAMES)

# tests/test_header.py
def test_greeting_replaces_the_title(recorded_text):
    scene = dataclasses.replace(preview_scene("typical", CONFIG), greeting=Greeting("FROHE WEIHNACHTEN", "tree"))
    image = Renderer(CONFIG).render(scene)
    header = [d for d in recorded_text if d.module == "header"]
    assert [d.text for d in header] == ["FROHE WEIHNACHTEN", "15:42"]
    assert header[0].x == LAYOUT.margin + ICON_SIZE + ICON_GAP
    box = (LAYOUT.margin, 11, LAYOUT.margin + ICON_SIZE, 11 + ICON_SIZE)
    assert ImageChops.invert(image.crop(box).convert("L")).convert("1").tobytes() == icons.icon_mask("tree").tobytes()

def test_greeting_shows_while_waiting(recorded_text):
    scene = dataclasses.replace(build_scene(None, None, CONFIG, NOW), greeting=Greeting("HAPPY NEW YEAR", "star"))
    Renderer(CONFIG).render(scene)
    assert "HAPPY NEW YEAR" in [d.text for d in recorded_text if d.module == "header"]
```
- [ ] **Step 2: Run them to see them fail** — `uv run pytest tests/test_icons.py tests/test_header.py -q`; Expected: FAIL.
- [ ] **Step 3: Implement** `icons.py` and the greeting branch of `draw_header`.
- [ ] **Step 4: Look at the icons.** Write a contact sheet of all 14 icons at 8× to `previews/icons.png` (one-off `uv run python -c …`, not committed) and check each reads as its name; fix and re-run tests.
- [ ] **Step 5: Run** the full suite and lint — Expected: all pass.
- [ ] **Step 6: Commit** — "Draw greetings with a small icon in the header".

---

## Track D: Special days

### Task 9: Computed dates and the built-in calendars

**Files:**
- Create: `src/zurich_air/days/dates.py`, `src/zurich_air/days/calendars.py`
- Test: `tests/test_days_dates.py`, `tests/test_days_calendars.py` (new)

**Interfaces:**
- Consumes: `Greeting`, `config.display.language`, `config.location.{timezone,latitude}`, `config.days.sechselaeuten`, `fit.header_width/header_room` (tests only).
- Produces:
  ```python
  # days/dates.py (pure; no config)
  def easter(year: int) -> date                                   # anonymous Gregorian algorithm
  def nth_weekday(year: int, month: int, weekday: int, n: int) -> date   # weekday 0 = Monday, n >= 1
  def advent_sundays(year: int) -> tuple[date, date, date, date]  # 4th = last Sunday before 25 Dec
  def solstices(year: int, timezone: str) -> tuple[date, date]    # local dates, June and December
      # Meeus, Astronomical Algorithms ch. 27: JDE0 (table 27.B) + periodic terms (27.C); TT ~ UTC (ΔT 69 s)
  def clock_changes(year: int, timezone: str) -> list[tuple[date, bool]]
      # days whose noon UTC offset differs from the previous day's noon; True = clocks forward
  def sechselaeuten(year: int, overrides: Sequence[str] = ()) -> date   # third Monday of April unless an override is in that year
  # days/calendars.py
  @dataclass(frozen=True) class Anniversary: month: int; day: int; year: int; text: str; icon: str; source: str
  ANNIVERSARY_FILE: Traversable = resources.files("zurich_air") / "assets" / "days" / "aviation.toml"
  def load_anniversaries(path: Traversable | Path = ANNIVERSARY_FILE) -> tuple[Anniversary, ...]
      # [[anniversary]] tables with date "MM-DD", year, text, icon, source; a missing or invalid
      # file logs one warning and yields () (Track E delivers the file)
  def calendar_days(name: str, year: int, config: Config) -> list[tuple[date, Greeting]]
      # name in CALENDAR_NAMES; texts in config.display.language, aviation always English with
      # {years} = year - anniversary.year; a 02-29 anniversary falls on 28 Feb in common years
  ```
- Built-in texts (exact copy; German keeps Ä/Ö/Ü, never ß). South of the equator (`location.latitude < 0`) the two solstice rows swap text and icon.

| calendar | date | icon | en | de |
| --- | --- | --- | --- | --- |
| swiss | 24 Dec | tree | HAPPY CHRISTMAS EVE | SCHÖNEN HEILIGABEND |
| swiss | 25 Dec | tree | MERRY CHRISTMAS | FROHE WEIHNACHTEN |
| swiss | 26 Dec | tree | HAPPY ST STEPHEN'S DAY | SCHÖNEN STEPHANSTAG |
| swiss | 31 Dec | bell | HAPPY NEW YEAR'S EVE | GUTEN RUTSCH INS NEUE JAHR |
| swiss | 1 Jan | star | HAPPY NEW YEAR | GUTES NEUES JAHR |
| swiss | Easter Sunday | egg | HAPPY EASTER | FROHE OSTERN |
| swiss | Easter Monday | egg | HAPPY EASTER MONDAY | SCHÖNEN OSTERMONTAG |
| swiss | first Sunday of June | heart | HAPPY FATHER'S DAY | ALLES GUTE ZUM VATERTAG |
| swiss | 1 Aug | swiss | HAPPY SWISS NATIONAL DAY | ALLES GUTE ZUM NATIONALFEIERTAG |
| zurich | Sechseläuten | bell | HAPPY SECHSELÄUTEN | SCHÖNES SECHSELÄUTEN |
| zurich | 6 Dec | star | HAPPY ST NICHOLAS DAY | SCHÖNEN SAMICHLAUSTAG |
| zurich | Advent Sundays 1–4 | candle | FIRST / SECOND / THIRD / FOURTH SUNDAY OF ADVENT | ERSTER / ZWEITER / DRITTER / VIERTER ADVENT |
| seasons | clocks forward | clock | SUMMER TIME BEGINS | BEGINN DER SOMMERZEIT |
| seasons | clocks back | clock | SUMMER TIME ENDS | ENDE DER SOMMERZEIT |
| seasons | June solstice | sun | LONGEST DAY OF THE YEAR | LÄNGSTER TAG DES JAHRES |
| seasons | December solstice | moon | SHORTEST DAY OF THE YEAR | KÜRZESTER TAG DES JAHRES |

- [ ] **Step 1: Write the failing tests**
```python
# tests/test_days_dates.py
@pytest.mark.parametrize(("year", "expected"), [(2024, (3, 31)), (2025, (4, 20)), (2026, (4, 5)),
    (2027, (3, 28)), (2028, (4, 16)), (2038, (4, 25)), (2285, (3, 22))])
def test_easter(year, expected):
    assert dates.easter(year) == date(year, *expected)

@pytest.mark.parametrize(("year", "first", "fourth"), [(2023, (12, 3), (12, 24)),
    (2026, (11, 29), (12, 20)), (2027, (11, 28), (12, 19))])
def test_advent(year, first, fourth):
    sundays = dates.advent_sundays(year)
    assert (sundays[0], sundays[3]) == (date(year, *first), date(year, *fourth))
    assert all((b - a).days == 7 for a, b in itertools.pairwise(sundays))

def test_first_sunday_of_june_and_sechselaeuten():
    assert [dates.nth_weekday(y, 6, 6, 1) for y in (2025, 2026, 2027)] == [date(2025, 6, 1), date(2026, 6, 7), date(2027, 6, 6)]
    assert dates.sechselaeuten(2026) == date(2026, 4, 20) and dates.sechselaeuten(2027) == date(2027, 4, 19)
    assert dates.sechselaeuten(2027, ["2027-04-26"]) == date(2027, 4, 26)
    assert dates.sechselaeuten(2026, ["2027-04-26"]) == date(2026, 4, 20)

@pytest.mark.parametrize(("year", "june", "december"), [(2024, 20, 21), (2025, 21, 21),
    (2026, 21, 21), (2027, 21, 22), (2028, 20, 21)])
def test_solstices_in_zurich(year, june, december):
    assert dates.solstices(year, "Europe/Zurich") == (date(year, 6, june), date(year, 12, december))

def test_solstice_date_follows_the_time_zone():   # 2027-12-22 02:42 UTC
    assert dates.solstices(2027, "America/New_York")[1] == date(2027, 12, 21)

@pytest.mark.parametrize(("zone", "year", "expected"), [
    ("Europe/Zurich", 2026, [(date(2026, 3, 29), True), (date(2026, 10, 25), False)]),
    ("Europe/Zurich", 2027, [(date(2027, 3, 28), True), (date(2027, 10, 31), False)]),
    ("America/New_York", 2026, [(date(2026, 3, 8), True), (date(2026, 11, 1), False)]),
    ("Asia/Tokyo", 2026, []),
])
def test_clock_changes(zone, year, expected):
    assert dates.clock_changes(year, zone) == expected

# tests/test_days_calendars.py
def german(**days):
    return Config(display=DisplayConfig(language="de"), days=DaysConfig(**days))

def test_swiss_calendar_2026():
    entries = dict(calendar_days("swiss", 2026, Config()))
    assert entries[date(2026, 12, 24)] == Greeting("HAPPY CHRISTMAS EVE", "tree")
    assert entries[date(2026, 4, 6)] == Greeting("HAPPY EASTER MONDAY", "egg")
    assert entries[date(2026, 6, 7)] == Greeting("HAPPY FATHER'S DAY", "heart")
    assert dict(calendar_days("swiss", 2026, german()))[date(2026, 8, 1)] == Greeting("ALLES GUTE ZUM NATIONALFEIERTAG", "swiss")

def test_zurich_calendar_uses_the_override():
    entries = dict(calendar_days("zurich", 2027, german(sechselaeuten=("2027-04-26",))))
    assert entries[date(2027, 4, 26)] == Greeting("SCHÖNES SECHSELÄUTEN", "bell")
    assert entries[date(2027, 12, 19)] == Greeting("VIERTER ADVENT", "candle")

def test_seasons_swap_south_of_the_equator():
    sydney = Config(location=LocationConfig(name="Sydney", latitude=-33.87, longitude=151.21, timezone="Australia/Sydney"))
    june = next(g for d, g in calendar_days("seasons", 2026, sydney) if d.month == 6)
    assert june == Greeting("SHORTEST DAY OF THE YEAR", "moon")

@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("south", [False, True])
def test_every_builtin_text_fits_the_header(language, south):
    location = LocationConfig(latitude=-33.87, timezone="Australia/Sydney") if south else LocationConfig()
    config = Config(location=location, display=DisplayConfig(language=language))
    for name in ("swiss", "zurich", "seasons"):
        for year in (2026, 2027):
            for _, greeting in calendar_days(name, year, config):
                assert greeting.text == greeting.text.upper() and "ß" not in greeting.text
                assert fit.header_width(greeting.text, icon=True) <= fit.header_room(400), greeting.text

ANNIVERSARY = '[[anniversary]]\ndate = "12-17"\nyear = 1903\ntext = "FIRST POWERED FLIGHT, {years} YEARS AGO"\nicon = "plane"\nsource = "https://example.org/a"\n'

def test_aviation_calendar_reads_the_data_file(tmp_path, monkeypatch):
    path = tmp_path / "aviation.toml"
    path.write_text(ANNIVERSARY)
    monkeypatch.setattr(calendars, "ANNIVERSARY_FILE", path)
    assert calendar_days("aviation", 2026, german()) == [
        (date(2026, 12, 17), Greeting("FIRST POWERED FLIGHT, 123 YEARS AGO", "plane"))]

def test_missing_data_file_means_no_anniversaries(tmp_path, monkeypatch, caplog):
    monkeypatch.setattr(calendars, "ANNIVERSARY_FILE", tmp_path / "missing.toml")
    assert calendar_days("aviation", 2026, Config()) == []
    assert "aviation.toml" in caplog.text or "missing.toml" in caplog.text
```
(If the anniversary loader caches, key the cache on the path so the monkeypatch takes effect.) If a solstice expectation disagrees with your implementation, check the published time (USNO or timeanddate.com) before touching the test.

- [ ] **Step 2: Run them to see them fail** — `uv run pytest tests/test_days_dates.py tests/test_days_calendars.py -q`; Expected: FAIL (`No module named 'zurich_air.days.dates'`).
- [ ] **Step 3: Implement** `dates.py` and `calendars.py`.
- [ ] **Step 4: Run** the full suite and lint — Expected: all pass.
- [ ] **Step 5: Commit** — "Compute Swiss, Zürich and seasonal special days".

### Task 10: Today's greeting: personal days, countdowns, alternation

**Files:**
- Modify: `src/zurich_air/days/select.py` (replace the stub)
- Test: `tests/test_days_select.py` (new)

**Interfaces:**
- Consumes: `config.parse_day`, `calendar_days` (Task 9), `Greeting`.
- Produces:
  ```python
  ALTERNATE_EVERY_MIN = 15
  def greetings_on(day: date, config: Config) -> list[Greeting]
      # personal days (config order), then countdowns (config order), then each calendar in
      # days.calendars order; texts formatted ({name}, {days}) and upper-cased
  def greeting(config: Config, now: datetime) -> Greeting | None
      # local = now in location.timezone; entries = greetings_on(local.date());
      # entries[((local.hour * 60 + local.minute) // ALTERNATE_EVERY_MIN) % len(entries)], or None
  ```
  Rules: a yearly `MM-DD` matches every year, `02-29` matches 28 Feb in common years; a one-off `YYYY-MM-DD` only that day; a countdown shows on `start <= day < target` with `days = (target - day).days`, using `text_one` (if set) when `days == 1`.

- [ ] **Step 1: Write the failing tests**
```python
CFG = Config(
    personal=PersonalConfig("Alex"),
    days=DaysConfig(
        calendars=("swiss",),
        personal=(PersonalDay("05-17", "Happy birthday, {name}", "cake"),
                  PersonalDay("2026-12-24", "Welcome home", "gift")),
        countdowns=(Countdown("2026-12-01", "2026-12-31", "{days} days to the party", "One day to the party"),),
    ),
)
ZRH = ZoneInfo("Europe/Zurich")

def test_yearly_entry_every_year():
    assert greetings_on(date(2027, 5, 17), CFG) == [Greeting("HAPPY BIRTHDAY, ALEX", "cake")]

def test_one_off_entry_only_on_its_date():
    assert Greeting("WELCOME HOME", "gift") in greetings_on(date(2026, 12, 24), CFG)
    assert Greeting("WELCOME HOME", "gift") not in greetings_on(date(2027, 12, 24), CFG)

def test_february_29_in_common_years():
    leap = Config(days=DaysConfig(personal=(PersonalDay("02-29", "Leap day", "star"),)))
    assert greetings_on(date(2027, 2, 28), leap) == [Greeting("LEAP DAY", "star")]
    assert greetings_on(date(2028, 2, 29), leap) == [Greeting("LEAP DAY", "star")]
    assert greetings_on(date(2028, 2, 28), leap) == []

def test_countdown_counts_down_and_stops_the_day_before():
    assert greetings_on(date(2026, 11, 30), CFG) == []
    assert greetings_on(date(2026, 12, 1), CFG) == [Greeting("30 DAYS TO THE PARTY", "star")]
    assert greetings_on(date(2026, 12, 30), CFG) == [Greeting("ONE DAY TO THE PARTY", "star")]
    assert greetings_on(date(2026, 12, 31), CFG) == [Greeting("HAPPY NEW YEAR'S EVE", "bell")]

def test_personal_first_then_countdowns_then_calendars():
    assert greetings_on(date(2026, 12, 24), CFG) == [
        Greeting("WELCOME HOME", "gift"), Greeting("7 DAYS TO THE PARTY", "star"),
        Greeting("HAPPY CHRISTMAS EVE", "tree")]

@pytest.mark.parametrize(("hh_mm", "text"), [("00:00", "WELCOME HOME"), ("00:15", "7 DAYS TO THE PARTY"),
    ("00:30", "HAPPY CHRISTMAS EVE"), ("00:45", "WELCOME HOME"), ("15:42", "HAPPY CHRISTMAS EVE")])
def test_alternates_every_15_minutes(hh_mm, text):
    h, m = map(int, hh_mm.split(":"))
    assert greeting(CFG, datetime(2026, 12, 24, h, m, tzinfo=ZRH)).text == text

def test_local_date_decides():
    assert greeting(CFG, datetime(2026, 12, 23, 23, 30, tzinfo=UTC)).text == "HAPPY CHRISTMAS EVE"   # 00:30 in Zürich

def test_ordinary_days_have_no_greeting():
    assert greeting(Config(), datetime(2026, 12, 24, 12, 0, tzinfo=ZRH)) is None
    assert greeting(CFG, datetime(2026, 3, 3, 12, 0, tzinfo=ZRH)) is None

def test_every_scene_gets_the_greeting():
    assert build_scene(None, None, CFG, synthetic.TIMESTAMP).greeting == Greeting("HAPPY CHRISTMAS EVE", "tree")
```
- [ ] **Step 2: Run them to see them fail** — `uv run pytest tests/test_days_select.py -q`; Expected: FAIL (stub returns None).
- [ ] **Step 3: Implement** `select.py`.
- [ ] **Step 4: Run** the full suite and lint — Expected: all pass.
- [ ] **Step 5: Commit** — "Greet on special days, personal days first".

---

## Track E: Aviation data

### Task 11: Sourced aviation anniversaries

Input: the research result (dates with sources) handed to the implementer. Only facts whose source page states the date and year go in; drop the rest.

**Files:**
- Create: `src/zurich_air/assets/days/aviation.toml`
- Test: `tests/test_days_aviation_data.py` (new)

**Interfaces:**
- Consumes: `config.ICON_NAMES`, `fit.header_width/header_room`, `config.placeholders`.
- Produces: the data file read by `calendars.load_anniversaries` (Task 9), one table per fact:
  ```toml
  # Aviation anniversaries for the "aviation" calendar. Every entry cites a source that
  # states its date and year. Texts are English, upper case, and may use {years}.
  [[anniversary]]
  date = "MM-DD"
  year = 1903
  text = "FIRST POWERED FLIGHT, {years} YEARS AGO"
  icon = "plane"
  source = "https://…"
  ```

- [ ] **Step 1: Write the test**
```python
DATA = tomllib.loads((ROOT / "src/zurich_air/assets/days/aviation.toml").read_text("utf-8"))["anniversary"]

def test_there_are_anniversaries():
    assert len(DATA) >= 1

@pytest.mark.parametrize("entry", DATA, ids=lambda e: e["text"])
def test_entry_is_complete_and_sourced(entry):
    assert set(entry) == {"date", "year", "text", "icon", "source"}
    assert entry["source"].startswith("https://")
    month, day = map(int, re.fullmatch(r"(\d{2})-(\d{2})", entry["date"]).groups())
    date(entry["year"], month, day)                       # a real date in that year
    assert entry["year"] <= 2026 and entry["icon"] in ICON_NAMES
    plain = entry["text"].replace("{years}", "")
    assert plain == plain.upper() and placeholders(entry["text"]) <= {"years"}

@pytest.mark.parametrize("entry", DATA, ids=lambda e: e["text"])
def test_entry_fits_the_header_for_years_to_come(entry):
    for year in range(2026, 2100):
        text = entry["text"].format(years=year - entry["year"])
        assert fit.header_width(text, icon=True) <= fit.header_room(400), text

def test_no_fact_twice():
    keys = [(e["date"], e["year"]) for e in DATA]
    assert len(keys) == len(set(keys))

def test_the_calendar_reads_it():
    assert calendar_days("aviation", 2026, Config())   # Task 9's loader, real file
```
- [ ] **Step 2: Write the data file** from the research result, shortening texts until the fit test passes (never by changing a fact).
- [ ] **Step 3: Run** `uv run pytest tests/test_days_aviation_data.py -q` — Expected: PASS. Spot-check three sources: each page states the date and year.
- [ ] **Step 4: Run** the full suite and lint — Expected: all pass.
- [ ] **Step 5: Commit** — "Add sourced aviation anniversaries".

---

## Track C: Radar and rotation

### Task 12: The centre ring

**Files:**
- Modify: `src/zurich_air/rendering/radar.py` (`_draw_centre`)
- Test: `tests/test_radar.py`

**Interfaces:**
- Produces: `CENTRE_RING = ("..###..", ".#...#.", "#.....#", "#..#..#", "#.....#", ".#...#.", "..###..")` drawn centred on `(radar_cx, radar_cy)`; `_draw_centre` returns the landmark `(cx - 3, cy - 3, cx + 3, cy + 3)` (still `landmarks[2]`). No label.

- [ ] **Step 1: Write the failing tests**
```python
def empty_radar():
    image = Image.new("1", (LAYOUT.width, LAYOUT.height), 255)
    return image, draw_radar(image, LAYOUT, CONFIG, [], [], {}, count=None)

def test_centre_is_a_ring_with_a_dot():
    image, _ = empty_radar()
    cx, cy = LAYOUT.radar_cx, LAYOUT.radar_cy
    assert image.getpixel((cx, cy)) == 0
    assert all(image.getpixel((cx + dx, cy + dy)) == 255
               for dx in (-1, 0, 1) for dy in (-1, 0, 1) if (dx, dy) != (0, 0))
    assert all(image.getpixel((cx + dx, cy + dy)) == 0 for dx, dy in ((3, 0), (-3, 0), (0, 3), (0, -3)))
    assert all(image.getpixel((cx + dx, cy + dy)) == 255 for dx in (-3, 3) for dy in (-3, 3))

def test_centre_ring_is_a_landmark():
    _, plot = empty_radar()
    cx, cy = LAYOUT.radar_cx, LAYOUT.radar_cy
    assert plot.landmarks[2] == (cx - 3, cy - 3, cx + 3, cy + 3)
```
- [ ] **Step 2: Run them to see them fail** — `uv run pytest tests/test_radar.py -q`; Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the full suite and lint — Expected: all pass (badge tests still hold with the larger landmark).
- [ ] **Step 5: Commit** — "Mark the radar centre with a ring and a dot".

### Task 13: Rotating highlights with pinned specials

**Files:**
- Modify: `src/zurich_air/processing/rotation.py` (replace the stub), `src/zurich_air/processing/ranking.py`, `src/zurich_air/cli.py` (`explain_ranking`)
- Test: `tests/test_rotation.py` (new), `tests/test_ranking.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `RotationState`, `PinReason`, `PIN_ORDER`, `Scene.pinned`, `Scene.rotation`, `build_scene(..., rotation=)`, `reference.is_notable_type/is_vintage_type/is_helicopter/is_rescue`, `ranking.keep_rows`.
- Produces:
  ```python
  FORGET_AFTER_S = 3600.0
  def pin_reason(aircraft: Aircraft) -> PinReason | None   # first that applies, in PIN_ORDER
  def select_rows(candidates, config, previous, state, now) -> tuple[list[Candidate], dict[str, PinReason], RotationState]
  ```
  `ranking.notable_type`: a vintage type returns `Reason(f"vintage {code}", weights.notable_type)` (vintage joins the notable types).

  `select_rows` algorithm (`n = aircraft.featured`, `t = now.timestamp()`):
  1. `window = int(t // ranking.rotate_every_s)`.
  2. Pinned: candidates with a pin reason, sorted by `(PIN_ORDER.index(reason), c.sort_key)`, first `n`; display order `keep_rows(pinned, previous)`.
  3. Pool: other candidates with a callsign or a type code (identified).
  4. Kept: if `window == state.window`, the rows of `state.rows` still in the pool, in that order, at most `n - len(pinned)`.
  5. Fill the remaining slots from the pool (not kept), sorted by `(state.last_shown.get(icao, -inf), c.sort_key)`: least recently shown first, ties by score. A row that left mid-window is refilled at once.
  6. New state: `window`, the rotating rows' ICAO addresses, `last_shown` = old entries younger than `FORGET_AFTER_S` updated with `t` for **every** row shown (pinned too).
  7. Return `pinned + rotating`, `{icao: reason}` for pinned rows, the new state.

  `explain`: with `ranking.rotate = true` the table gains a `ROW` column after `#`: `pin:<reason>` for pinned rows, `rotating` for rotating rows, empty for the rest; featured rows are listed in display order, then the others by score. Earlier `--snapshot`s carry the rotation state forward like the flight list. With `rotate = false` the output is unchanged.

- [ ] **Step 1: Write the failing tests**
```python
ROTATE = Config(ranking=RankingConfig(rotate=True))
T = synthetic.TIMESTAMP                     # 14:42:00 UTC: starts a 120 s window
DATA = synthetic.scene("typical")

def frame(seconds, before=None):
    now = T + timedelta(seconds=seconds)
    snapshot = dataclasses.replace(DATA.snapshot, timestamp=now)
    previous = [a.icao for a in before.featured] if before else ()
    return build_scene(snapshot, None, ROTATE, now, None, previous, rotation=before.rotation if before else None)

def labels(scene):
    return [a.label for a in scene.featured]

def test_rotate_off_is_todays_list():
    for name in synthetic.SCENE_NAMES:
        data = synthetic.scene(name)
        scene = build_scene(data.snapshot, None, Config(), data.now)
        assert [a.icao for a in scene.featured] == [a.icao for a in select_featured(visible_aircraft(data.snapshot.aircraft, Config()), Config())]

def test_special_aircraft_are_pinned_first():
    scene = frame(0)
    icao = {a.label: a.icao for a in scene.aircraft}
    assert labels(scene) == ["UAE87", "SAZ3", "SWR8", "EDW24", "SWR93D"]
    assert dict(scene.pinned) == {icao["UAE87"]: "notable", icao["SAZ3"]: "helicopter"}

def test_rows_stay_for_the_whole_window():
    first = frame(0)
    assert labels(frame(60, first)) == labels(first)

def test_every_identified_aircraft_gets_its_turn():
    scenes = [frame(0)]
    for k in range(1, 6):
        scenes.append(frame(120 * k, scenes[-1]))
    assert [labels(s)[2:] for s in scenes] == [
        ["SWR8", "EDW24", "SWR93D"], ["OAW726", "DLH5LU", "HBCXB"], ["BAW8KN", "AUA57T", "ETD19"],
        ["QTR4CY", "EZS14QA", "AFR56GW"], ["WZZ1UA", "THY7HJ", "RYR4TR"], ["SWR8", "EDW24", "SWR93D"]]

def test_a_row_that_leaves_is_refilled_at_once():
    first = frame(0)
    gone = next(a for a in DATA.snapshot.aircraft if a.label == "EDW24")
    snapshot = dataclasses.replace(DATA.snapshot, timestamp=T + timedelta(seconds=60),
                                   aircraft=tuple(a for a in DATA.snapshot.aircraft if a is not gone))
    scene = build_scene(snapshot, None, ROTATE, T + timedelta(seconds=60), None,
                        [a.icao for a in first.featured], rotation=first.rotation)
    assert labels(scene) == ["UAE87", "SAZ3", "SWR8", "SWR93D", "OAW726"]

def test_unidentified_aircraft_never_rotate_in():
    data = synthetic.scene("degraded")
    scene, seen = None, set()
    for k in range(10):
        now = data.now + timedelta(seconds=120 * k)
        snapshot = dataclasses.replace(data.snapshot, timestamp=now)
        scene = build_scene(snapshot, None, ROTATE, now, None, [a.icao for a in scene.featured] if scene else (),
                            rotation=scene.rotation if scene else None)
        seen |= {a.icao for a in scene.featured if not a.callsign and not a.type_code}
        assert len(scene.featured) == len({a.icao for a in scene.featured}) <= 5
    assert seen == set()

def test_emergency_is_pinned_above_everything():
    data = synthetic.scene("degraded")
    scene = build_scene(data.snapshot, None, ROTATE, data.now)
    assert scene.featured[0].label == "SWR2RJ" and scene.pinned[scene.featured[0].icao] == "emergency"

def test_more_pinned_than_rows():
    heavies = [Aircraft(icao=f"4b0e{i:02x}", lat=47.3 + i / 50, lon=8.5, callsign=f"UAE{i + 1}",
                        type_code="A388", altitude_ft=20_000) for i in range(7)]
    snapshot = TrafficSnapshot(aircraft=tuple(heavies), timestamp=T, source="x")
    scene = build_scene(snapshot, None, ROTATE, T)
    assert len(scene.featured) == 5 and set(scene.pinned.values()) == {"notable"}
    assert len(scene.pinned) == 5

# tests/test_ranking.py
def test_vintage_types_join_the_notable_ones():
    ju = at(90, 10, type_code="JU52")
    assert reason(ranking.notable_type, ju) == Reason("vintage JU52", W.notable_type)
    assert pin_reason(ju) == "vintage"

# tests/test_cli.py
def test_explain_shows_pinned_and_rotating_rows(tmp_path, capsys):
    path = tmp_path / "config.toml"
    path.write_text("[ranking]\nrotate = true\n")
    assert main(["explain", "--scene", "typical", "--config", str(path)]) == 0
    out = capsys.readouterr().out
    line = {l.split()[2]: l for l in out.splitlines() if l[:3].strip().isdigit()}
    assert "pin:notable" in line["UAE87"] and "pin:helicopter" in line["SAZ3"]
    assert "rotating" in line["SWR8"] and "ROW" in out
```
(Window labels come from the typical scene's scores: SWR8 70, EDW24 69, SWR93D 50, OAW726 45, DLH5LU 42, HBCXB 24, BAW8KN 18, AUA57T 18, ETD19 16, QTR4CY 11, EZS14QA 10, AFR56GW 7, WZZ1UA 4, THY7HJ 3, RYR4TR 3; ties by ICAO.)

- [ ] **Step 2: Run them to see them fail** — `uv run pytest tests/test_rotation.py tests/test_ranking.py tests/test_cli.py -q`; Expected: FAIL.
- [ ] **Step 3: Implement** `rotation.py`, the vintage reason and the `explain` column.
- [ ] **Step 4: Run** the full suite and lint — Expected: all pass.
- [ ] **Step 5: Commit** — "Rotate the flight list through the sky, keeping special aircraft pinned".

---

## Track W: Welcome card

### Task 14: The boarding-pass card

**Files:**
- Create: `src/zurich_air/rendering/welcome.py`
- Modify: `src/zurich_air/rendering/fit.py` (`welcome_problems` delegates here)
- Test: `tests/test_welcome.py` (new)

**Interfaces:**
- Consumes: `WelcomeConfig`, `config.personal.name`, `fonts`, `layout` type scale, `symbols.sprite(AIRLINER, …)` for a small aeroplane (do not depend on Track B's icons).
- Produces:
  ```python
  SAMPLE = WelcomeConfig(passenger="ALEX", destination="WINTERTHUR", gate="A1",
                         message="Enjoy watching the planes", signed="SAM")
  MESSAGE_LINES = 3
  def card_date(now: datetime, timezone: str) -> str                 # "24 DEC 2026" (English month)
  def barcode(seed: str, width: int) -> list[tuple[int, int]]        # (x, bar width) within width; from hashlib.sha256(seed)
  def welcome_fields(config: Config, welcome: WelcomeConfig) -> dict[str, str]
      # passenger, origin (default airport.code), destination (default location.name), gate,
      # signed: {name} filled, upper-cased; message: {name} filled, case kept
  def welcome_problems(config: Config, welcome: WelcomeConfig) -> list[tuple[str, str]]
      # ("welcome.<field>", problem) for each value wider than its box; message: word-wrapped
      # into at most MESSAGE_LINES lines of its box (a word wider than a line is a problem)
  def render_welcome(config: Config, welcome: WelcomeConfig, now: datetime | None) -> Image.Image
      # 1-bit, display size; DATE label and value left out when now is None
  ```
  Must show: `BOARDING PASS`, `PASSENGER`, `FROM`, `TO`, `DATE` (today), `GATE` with their values, the message, the signature, a decorative barcode. Layout is yours (spec: "the exact layout of the boarding pass" is left to the builder); only type-scale sizes; labels English. Every label and every field value is drawn by its own `draw_text` call (the tests record them); the signature is drawn as the plain value (`SAM`).

- [ ] **Step 1: Write the failing tests**
```python
T = synthetic.TIMESTAMP

def drawn(monkeypatch, config, welcome, now):
    texts, original = [], welcome_mod.draw_text
    def record(draw, x, baseline, text, *args, **kwargs):
        texts.append(text)
        return original(draw, x, baseline, text, *args, **kwargs)
    monkeypatch.setattr(welcome_mod, "draw_text", record)
    image = render_welcome(config, welcome, now)
    return image, texts

def test_card_is_a_deterministic_one_bit_frame():
    image = render_welcome(Config(), SAMPLE, T)
    assert image.mode == "1" and image.size == (400, 300)
    assert image.tobytes() == render_welcome(Config(), SAMPLE, T).tobytes()

def test_card_shows_the_boarding_pass_fields(monkeypatch):
    _, texts = drawn(monkeypatch, Config(), SAMPLE, T)
    assert {"BOARDING PASS", "PASSENGER", "FROM", "TO", "DATE", "GATE", "ALEX", "ZRH",
            "WINTERTHUR", "A1", "24 DEC 2026", "SAM"} <= set(texts)

def test_without_a_known_date_it_is_left_out(monkeypatch):
    _, texts = drawn(monkeypatch, Config(), SAMPLE, None)
    assert "DATE" not in texts and "24 DEC 2026" not in texts

def test_fields_default_to_the_airport_and_place_and_fill_the_name():
    fields = welcome_fields(Config(personal=PersonalConfig("Alex")), WelcomeConfig(passenger="{name}"))
    assert (fields["passenger"], fields["origin"], fields["destination"]) == ("ALEX", "ZRH", "ZURICH")

def test_barcode_is_stable_and_personal():
    assert barcode("ALEX", 200) == barcode("ALEX", 200) != barcode("SAM", 200)
    assert all(0 <= x and x + w <= 200 for x, w in barcode("ALEX", 200))

def test_message_wraps_into_three_lines():
    assert welcome_problems(Config(), dataclasses.replace(SAMPLE, message="Enjoy " * 6)) == []
    problems = welcome_problems(Config(), dataclasses.replace(SAMPLE, message="Enjoy " * 60))
    assert [key for key, _ in problems] == ["welcome.message"]

def test_too_long_passenger_is_a_config_error(tmp_path):
    path = tmp_path / "config.toml"
    path.write_text('[welcome]\npassenger = "' + "W" * 40 + '"\n')
    with pytest.raises(ConfigError, match=r"^welcome\.passenger"):
        load_config(path)
```
(`welcome_mod` is `zurich_air.rendering.welcome`. Six "Enjoy " words must fit three lines in any sensible layout; if not, the message box is too small.)

- [ ] **Step 2: Run them to see them fail** — `uv run pytest tests/test_welcome.py -q`; Expected: FAIL.
- [ ] **Step 3: Implement** `welcome.py`; `fit.welcome_problems(config)` returns `welcome.welcome_problems(config, config.welcome)` when set (import inside the function).
- [ ] **Step 4: Look at it.** `uv run python -c` to save `render_welcome(Config(), SAMPLE, synthetic.TIMESTAMP)` at 2× to `previews/welcome@2x.png`; check it reads as a boarding pass; iterate.
- [ ] **Step 5: Run** the full suite and lint — Expected: all pass.
- [ ] **Step 6: Commit** — "Draw the welcome card as a boarding pass".

### Task 15: Show the card on plug-in, and `preview --scene welcome`

Start only after Task 13 has merged (shared `cli.py`, `tests/test_cli.py`).

**Files:**
- Modify: `src/zurich_air/app.py`, `src/zurich_air/cli.py`
- Test: `tests/test_app.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `render_welcome`, `SAMPLE`, `schedule.clock_is_plausible`, the existing `App._show`, `App._sleep`, `Notifier`.
- Produces:
  ```python
  UPTIME_FILE = Path("/proc/uptime")
  TIMESYNC_MARKER = Path("/run/systemd/timesync/synchronized")   # created by systemd-timesyncd once synced
  SYSTEMD_RUNTIME = Path("/run/systemd/system")
  WELCOME_MAX_UPTIME_S = 300.0      # plugged in, not a watchdog restart
  WELCOME_REFRESH_S = 30.0          # redraw while shown, so the date appears once the clock syncs
  def read_uptime(path: Path = UPTIME_FILE) -> float | None        # first number of the file; None if unreadable
  def clock_synced(marker: Path = TIMESYNC_MARKER, runtime: Path = SYSTEMD_RUNTIME) -> bool   # True off systemd
  App(..., uptime: Callable[[], float | None] = read_uptime, synced: Callable[[], bool] = clock_synced)
  ```
  `App.run`: after `notifier.ready()` and before the loop, when `config.welcome is not None` and `uptime()` is not None and `< WELCOME_MAX_UPTIME_S`: show `render_welcome(config, config.welcome, now if plausible and synced() else None)` via `_show`, then `_sleep(stop, min(WELCOME_REFRESH_S, remaining))`, repeating until `welcome.duration_s` has passed or `stop` is set; then the normal loop. Unknown uptime (macOS) means no card. `once` never shows it. Log one INFO line when the card is shown.
  CLI: `preview --scene welcome` writes `welcome.png` (and the `--scale` copy) from `config.welcome or SAMPLE` at `synthetic.TIMESTAMP`; `--scene all` stays the six traffic scenes.

- [ ] **Step 1: Write the failing tests**
```python
WELCOME = Config(welcome=WelcomeConfig(passenger="ALEX"))

def test_read_uptime(tmp_path):
    path = tmp_path / "uptime"
    path.write_text("123.45 678.90\n")
    assert read_uptime(path) == 123.45
    assert read_uptime(tmp_path / "missing") is None
    path.write_text("garbage")
    assert read_uptime(path) is None

def test_clock_synced_off_systemd(tmp_path):
    assert clock_synced(tmp_path / "marker", tmp_path / "no-systemd") is True
    (tmp_path / "systemd").mkdir()
    assert clock_synced(tmp_path / "marker", tmp_path / "systemd") is False

def run_with(config, uptime, synced=lambda: True):
    clock = FakeTime(T0)
    stop = InstantStop(clock)
    fetched_at = []
    class Provider:
        def fetch(self, lat, lon, radius_km):
            fetched_at.append(clock.now)
            stop.set()
            return snapshot(clock.now)
    display, notifier = MemoryDisplay(), FakeNotifier()
    app = App(config, Provider(), display, notifier=notifier, clock=clock, uptime=uptime, synced=synced)
    assert app.run(stop, handle_signals=False) == 0
    return display, fetched_at, notifier

def test_welcome_card_first_after_plug_in():
    display, fetched_at, notifier = run_with(WELCOME, lambda: 42.0)
    assert display.frames[0].tobytes() == render_welcome(WELCOME, WELCOME.welcome, T0).tobytes()
    assert fetched_at[0] >= T0 + timedelta(seconds=120)
    assert notifier.sent.count("WATCHDOG=1") >= 120 / WELCOME_REFRESH_S

@pytest.mark.parametrize(("config", "uptime"), [(WELCOME, 600.0), (WELCOME, None), (CONFIG, 42.0)],
                         ids=["watchdog-restart", "unknown-uptime", "no-welcome-section"])
def test_no_card(config, uptime):
    display, fetched_at, _ = run_with(config, lambda: uptime)
    assert fetched_at == [T0] and len(display.frames) == 1

def test_card_without_date_until_the_clock_is_synced():
    answers = iter([False, True, True, True])
    display, _, _ = run_with(WELCOME, lambda: 42.0, synced=lambda: next(answers))
    assert display.frames[0].tobytes() == render_welcome(WELCOME, WELCOME.welcome, None).tobytes()
    assert display.frames[1].tobytes() == render_welcome(WELCOME, WELCOME.welcome, T0 + timedelta(seconds=30)).tobytes()

# tests/test_cli.py
def test_preview_welcome_scene(tmp_path):
    assert main(["preview", "--scene", "welcome", "--out", str(tmp_path), "--scale", "2"]) == 0
    with Image.open(tmp_path / "welcome.png") as image:
        assert image.size == (400, 300)
    assert (tmp_path / "welcome@2x.png").exists()
```
- [ ] **Step 2: Run them to see them fail** — `uv run pytest tests/test_app.py tests/test_cli.py -q`; Expected: FAIL.
- [ ] **Step 3: Implement** as in Interfaces.
- [ ] **Step 4: Run** the full suite and lint — Expected: all pass (existing `run` tests unaffected: `CONFIG` has no `[welcome]`).
- [ ] **Step 5: Commit** — "Show the welcome card when the display is plugged in".

---

## Phase 2

### Task 16: Docs, docs images and the reading guide

**Files:**
- Modify: `docs/reading-the-display.md`, `docs/how-it-works.md`, `docs/development.md`, `docs/configuration.md` (only cross-links or corrections), `README.md`, `ROADMAP.md`, `scripts/render-docs-images.py`, `docs/images/*`
- Test: `tests/test_docs_images.py`

**Interfaces:**
- Consumes: `fit.title_text`, `rendering.welcome.SAMPLE`/`render_welcome`, `Greeting`, `Scene.greeting`.
- Produces: `render_welcome_doc` → `docs/images/welcome.png` (card at 2×, e-paper tones via `epaper`), `render_greeting` → `docs/images/greeting.png` (typical scene with `Greeting("HAPPY CHRISTMAS EVE", "tree")` at 2×), both in `RENDERERS`. Keep the helper names listed in the Execution section.

- [ ] **Step 1: Write the failing test**
```python
def test_personal_touch_images(docs, images):
    s = docs.ANATOMY_SCALE
    assert size_of(images / "welcome.png") == (s * 400, s * 300)
    assert size_of(images / "greeting.png") == (s * 400, s * 300)
    for name in ("welcome.png", "greeting.png"):
        assert (images / name).stat().st_size < 300_000
```
- [ ] **Step 2: Run it to see it fail** — `uv run pytest tests/test_docs_images.py -q`; Expected: FAIL (missing files).
- [ ] **Step 3: Update the script**: `title_end` from `fit.title_text(config)`; callout 7's path starts just outside the ring, `(cx + 4, cy - 4)`; the two new renderers.
- [ ] **Step 4: Regenerate** `uv run python scripts/render-docs-images.py` — Expected: every image rewritten (the ring changes each frame; `git status` shows `preview.png`, `preview@2x.png`, `hero.png`, `anatomy.png`, `states.png`, `timelapse.gif` modified, `welcome.png`, `greeting.png` new). Look at `anatomy.png`: callout 7 points at the ring.
- [ ] **Step 5: Update the docs**: reading guide items 1 (title or greeting) and 7 ("a small ring with a dot: the centre, you are here"); ★ in "The list"; rotation in "How the five are chosen"; the overhead line and km/h in "The airport line"; a section "Special days and the welcome card" with the two images; German display text; how to print the legend (`uv run python scripts/render-legend.py --config config.toml`, writes `previews/legend.pdf`). `how-it-works.md`: centre ring, overhead selection, rotation algorithm under "Order and stickiness", special days, welcome on plug-in (uptime < 5 min, date only once synced). `development.md` layout tree: the new modules and the legend script. README feature list and ROADMAP: one line each. Neutral samples only.
- [ ] **Step 6: Run** the full suite and lint — Expected: all pass.
- [ ] **Step 7: Commit** — "Document the personal touches and redraw the docs images".

### Task 17: The printable legend

**Files:**
- Create: `scripts/render-legend.py`
- Test: `tests/test_legend.py` (new)

**Interfaces:**
- Consumes: the docs script loaded with `importlib` (as `tests/test_docs_images.py` does): `Overlay`, `Callout`, `_number_position`, `epaper`, `caption_font`, `INK`, `PAPER`, `PAGE`; `cli.preview_scene`, `Renderer`, `radar.draw_radar` (`RadarPlot`), `Layout`, `airports.lookup`, `load_config`.
- Produces:
  ```python
  PAGE_SIZE = (2480, 3508)          # A4 at 300 dpi
  FRAME_SCALE = 4
  LEGEND_TEXT: dict[str, dict[str, str]]   # language -> {"heading", "airports", "1".."17", ...}; plain words, <= 40 words each
  def legend_scene(config: Config) -> Scene
      # typical preview scene; SWR93D's route removed (so a row shows ARR); source label "ADSB.FI"
  def legend_callouts(config: Config, scene: Scene) -> list[Callout]   # numbers 1..17, see below
  def frequent_airports(routes_dir: Path, icao: str, top: int) -> list[Airport]
      # count, over the cached route files (*.csv, "callsign,AAAA-BBBB" lines), every other airport
      # on a route through icao; most routes first, ties by display code; unknown codes skipped
  def render_pages(config: Config, airports: Sequence[Airport]) -> list[Image.Image]   # 1 page, or 2 with airports
  def main(argv: Sequence[str] | None = None) -> int
      # --config PATH (default built-in), --out PATH (default previews/legend.pdf),
      # --routes-dir DIR (default routes.cache_dir), --top N (default 60; 0 = no airport page).
      # No cached route through airport.icao and --top > 0: message naming the dir on stderr, exit 1.
  ```
  Page 1: heading; the example frame at 4× with numbered callouts; under it two cropped footer strips of the same frame, one with `overhead=` an aircraft over the centre (callout 16) and one stale (`NO DATA SINCE`, callout 17); numbered explanations in two columns. Callouts: 1 title or greeting, 2 live dot and clock, 3 aircraft count, 4 north and ticks, 5 range rings and range, 6 centre ring, 7 airport glyph, runways and code, 8 aircraft symbol (also helicopter and square), 9 trail, 10 number badge, 11 first row line (callsign, altitude, ▲/▼), 12 second row line (airline and type; `DXB →` / `→ JFK` / `LHR → IST`; `ARR`/`DEP`; arrow), 13 ★, 14 airport line (`LDG`/`DEP` runways, wind direction and speed, temperature, `QNH`), 15 data source, 16 overhead line, 17 `NO DATA` states. Page 2: "Airport codes" table (code, city, airport name) of `frequent_airports`, sorted by code, three columns. Language from `display.language` (Swiss spelling); title, units and greetings from the config, so a personal `config.toml` yields the personal legend and nothing personal enters the repository. Save with Pillow: `pages[0].save(out, "PDF", resolution=300, save_all=True, append_images=pages[1:])`.

- [ ] **Step 1: Write the failing tests**
```python
# legend fixture: the script as a module, as in test_docs_images.py
ROUTES = "callsign,airports\nSWR8,LSZH-KJFK\nSWR9,KJFK-LSZH\nSWR14,LSZH-EGLL\nEDW24,LSZH-MDPC\nDLH5,EDDF-EGLL\n"

@pytest.fixture
def routes(tmp_path):
    (tmp_path / "SWR-all.csv").write_text(ROUTES)
    return tmp_path

def test_frequent_airports_through_the_home_airport(legend, routes):
    assert [a.display_code for a in legend.frequent_airports(routes, "LSZH", 10)] == ["JFK", "LHR", "PUJ"]

def test_two_a4_pages(legend, routes):
    pages = legend.render_pages(Config(), legend.frequent_airports(routes, "LSZH", 60))
    assert [p.size for p in pages] == [legend.PAGE_SIZE] * 2

def test_writes_a_two_page_pdf(legend, routes, tmp_path):
    out = tmp_path / "legend.pdf"
    assert legend.main(["--out", str(out), "--routes-dir", str(routes)]) == 0
    data = out.read_bytes()
    assert data.startswith(b"%PDF-") and len(re.findall(rb"/Type\s*/Page\b(?!s)", data)) == 2

def test_without_cached_routes_it_says_where_it_looked(legend, tmp_path, capsys):
    assert legend.main(["--out", str(tmp_path / "x.pdf"), "--routes-dir", str(tmp_path)]) == 1
    assert str(tmp_path) in capsys.readouterr().err
    assert legend.main(["--out", str(tmp_path / "x.pdf"), "--routes-dir", str(tmp_path), "--top", "0"]) == 0

def test_texts_in_both_languages(legend):
    en, de = legend.LEGEND_TEXT["en"], legend.LEGEND_TEXT["de"]
    assert set(en) == set(de) >= {str(n) for n in range(1, 18)} | {"heading", "airports"}
    assert all(v.strip() for v in (*en.values(), *de.values()))
    assert not any("ß" in v for v in de.values())

def test_callouts_are_numbered_and_apart(legend):
    scene = legend.legend_scene(Config())
    callouts = legend.legend_callouts(Config(), scene)
    assert [c.number for c in callouts] == list(range(1, 18))
```
(Extend the last test with the margin and spacing checks of `test_callout_numbers_sit_in_the_margin_apart` for this page's geometry.)

- [ ] **Step 2: Run them to see them fail** — `uv run pytest tests/test_legend.py -q`; Expected: FAIL (script missing).
- [ ] **Step 3: Implement** the script; write the en text from `docs/reading-the-display.md`, the de text as a translation in Swiss spelling.
- [ ] **Step 4: Look at it.** `uv run python scripts/render-legend.py --routes-dir <a dir with the fixture or a real cache>`; open `previews/legend.pdf`; check page 1 at print size (frame about 13.5 cm wide), leaders clear, nothing cut off; repeat with a `config.toml` setting `language = "de"` and `altitude_units = "metric"`.
- [ ] **Step 5: Run** the full suite and lint — Expected: all pass.
- [ ] **Step 6: Commit** — "Add a printable legend for the display".

---

## Self-review notes

- Spec coverage: goal 1 → Tasks 1, 2, 7; 2 → 12 (+16 docs); 3 → 4; 4 → 3, 5, 9; 5 → 1, 8, 9, 10, 11; 6 → 1, 14, 15; 7 → 1, 2, 5; 8 → 2, 6; 9 → 1, 2, 13; 10 → 17. Anti-goals: fits validated at load (1, 14), sourced aviation dates (11), computed dates tested across years (9), no personal data (constraint).
- Decisions the spec left open (also listed in the hand-off): defaults title stays English with `de`; `NO AIRCRAFT` note is localised while the radar's `17 AIRCRAFT` stays English; `explain` keeps knots; unknown uptime (macOS) shows no card; card date needs a synchronised clock; ★ under the badge on line 2; overhead line uses the type family; frequent airports from the route cache.
