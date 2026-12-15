"""End-to-end tests of the web UI against the REAL backend (Playwright, Python).

Prerequisites: API on :8000 (real PostgreSQL data + model) and the Vite dev server on :5173.

    pip install pytest playwright && python -m playwright install chromium
    python -m pytest frontend/e2e -q                       # E2E_BASE=http://127.0.0.1:5173

Player photos are loaded from Transfermarkt's CDN; the tests block that host so they do not
depend on internet access (the UI then shows initials avatars). Console errors caused by the
blocked photos are the only ones ignored.
"""
from __future__ import annotations

import json
import os
import re
import urllib.request

import pytest
from playwright.sync_api import Page, expect, sync_playwright

BASE = os.environ.get("E2E_BASE", "http://127.0.0.1:5173")
PHOTO_HOST = "img.a.transfermarkt.technology"
GEORGIAN = re.compile("[ა-ჰ]")


def api(path: str):
    with urllib.request.urlopen(f"{BASE}/api/v1{path}", timeout=20) as r:
        return json.loads(r.read())


try:  # skip the whole module when the stack is not running
    api("/health")
    STACK_UP = True
except Exception:  # noqa: BLE001
    STACK_UP = False
pytestmark = pytest.mark.skipif(not STACK_UP, reason=f"frontend/backend not reachable at {BASE}")


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch()
        yield b
        b.close()


@pytest.fixture()
def page(browser):
    """A fresh page that records console errors (photos from the CDN are blocked)."""
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ka-GE")
    pg = ctx.new_page()
    pg.route(f"**/{PHOTO_HOST}/**", lambda route: route.abort())
    pg.console_errors = []
    pg.on("console", lambda m: m.type == "error" and PHOTO_HOST not in (m.location or {}).get("url", "")
          and pg.console_errors.append(m.text))
    pg.on("pageerror", lambda e: pg.console_errors.append(str(e)))
    yield pg
    ctx.close()


def goto(pg: Page, path: str):
    pg.goto(BASE + path)
    pg.wait_for_load_state("networkidle")


def star_id() -> int:
    return api("/players?q=haaland&page_size=1")["items"][0]["player_id"]


# ------------------------------------------------------------------ every page
@pytest.mark.parametrize("path, heading", [
    ("/", "ფეხბურთელების ძიება"),
    ("/undervalued", "ნაკლებად შეფასებული ფეხბურთელები"),
    ("/compare", None),
    ("/predict", "ღირებულების კალკულატორი"),
    ("/about", "მოდელის შესახებ"),
    ("/player/{star}", "Erling Haaland"),
])
def test_page_loads_without_console_errors(page, path, heading):
    goto(page, path.format(star=star_id()))
    if heading:
        expect(page.get_by_role("heading", level=1)).to_contain_text(heading)
    assert page.console_errors == []


# ------------------------------------------------------------------ main flow
def test_search_player_similar_compare_flow(page):
    goto(page, "/")
    page.fill("#q", "kvaratskhelia")
    link = page.get_by_role("link", name="Khvicha Kvaratskhelia")
    link.click()
    expect(page).to_have_url(re.compile(r"/player/\d+$"))
    expect(page.get_by_role("heading", level=1)).to_have_text("Khvicha Kvaratskhelia")
    expect(page.get_by_text("რატომ ასეთი შეფასება?")).to_be_visible()
    # explanation is rendered and refers to the same model as the listed value
    expect(page.get_by_text("ჯვარედინი ვალიდაციის მოდელი")).to_be_visible()
    # similar players -> open the first one
    sim = page.locator("section[aria-labelledby=sim-title] a").first
    expect(sim).to_be_visible()
    sim_name = sim.locator("div.font-semibold").inner_text()
    sim.click()
    expect(page.get_by_role("heading", level=1)).to_have_text(sim_name)
    # compare with another player
    page.get_by_role("link", name="შედარება სხვა ფეხბურთელთან").click()
    expect(page).to_have_url(re.compile(r"/compare\?a=\d+"))
    box = page.locator("input[role=combobox]").last
    box.fill("saka")
    page.get_by_role("option").first.click()
    expect(page.get_by_text("პროფილი, პროცენტილი პოზიციაზე")).to_be_visible()
    expect(page).to_have_url(re.compile(r"a=\d+.*b=\d+|b=\d+.*a=\d+"))
    assert page.console_errors == []


def test_georgian_script_search(page):
    goto(page, "/?q=" + "კვარაცხელია")
    expect(page.get_by_role("link", name="Khvicha Kvaratskhelia")).to_be_visible()


# ------------------------------------------------------------------ undervalued
def first_names(pg: Page, n=5) -> list[str]:
    pg.wait_for_load_state("networkidle")
    return pg.locator("tbody tr a.font-semibold").all_inner_texts()[:n]


def test_undervalued_filters_change_results(page):
    goto(page, "/undervalued")
    default = first_names(page)
    low_badge = page.locator("tbody span[title^='< 300']")             # "ცოტა წუთი" marker
    assert default and low_badge.count() == 0                         # low minutes hidden by default
    rows = page.locator("tbody tr a.font-semibold")
    before = rows.all_inner_texts()
    page.get_by_role("radio", name="U21").click()
    expect(rows).not_to_have_text(before)      # waits for the re-fetched list (no race)
    u21 = first_names(page)
    assert u21 != default
    assert "age_max=21" in page.url
    before = rows.all_inner_texts()
    page.get_by_label("ცოტა წუთის (< 300) მქონე ფეხბურთელების ჩართვა", exact=False).check()
    page.get_by_role("radio", name="ნებისმიერი").last.click()   # minimum value: any
    page.wait_for_load_state("networkidle")
    assert "low_minutes=1" in page.url and "value_min=0" in page.url
    expect(rows).not_to_have_text(before)
    assert first_names(page) != u21
    assert low_badge.count() > 0
    assert page.console_errors == []


def test_back_forward_keeps_filters(page):
    goto(page, "/?position=Defender&age_max=23")
    expect(page.locator("#f-position, select").first).to_be_visible()
    page.locator("tbody tr a.font-semibold").first.click()
    expect(page).to_have_url(re.compile(r"/player/\d+"))
    page.go_back()
    expect(page).to_have_url(re.compile(r"position=Defender.*age_max=23|age_max=23.*position=Defender"))
    assert page.locator("select").filter(has_text="მცველი").count() >= 1
    page.go_forward()
    expect(page).to_have_url(re.compile(r"/player/\d+"))


# ------------------------------------------------------------------ calculator
def test_calculator_valid_submit(page):
    goto(page, "/predict")
    page.get_by_role("button", name="ღირებულების შეფასება").click()
    variant = page.get_by_test_id("model-variant")
    expect(variant).to_contain_text("მხოლოდ სტატისტიკის მოდელი")
    expect(page.get_by_text("რა განაპირობებს შეფასებას")).to_be_visible()
    expect(page.get_by_test_id("league-note")).to_contain_text("ექსტრაპოლაცია")
    # giving a previous value switches to the full model
    page.fill("#f-prev_value_eur", "1.5")
    page.get_by_role("button", name="ღირებულების შეფასება").click()
    expect(variant).to_contain_text("სრული მოდელი")
    assert page.console_errors == []


def test_confidence_range_player_calculator_undervalued(page):
    """80 % prediction interval: player page (text + gauge band), table, calculator, strong filter."""
    pid = star_id()
    p = api(f"/players/{pid}")
    assert p["predicted_low_eur"] < p["predicted_value_eur"] < p["predicted_high_eur"]
    goto(page, f"/player/{pid}")
    rng = page.get_by_test_id("interval-range").first
    expect(rng).to_contain_text("სანდოობის დიაპაზონი (80%)")
    expect(rng).to_contain_text(re.compile(r"€[\d.]+–[\d.]+ მლნ"))
    expect(page.get_by_test_id("gauge-interval")).to_be_visible()
    # calculator result shows the range around the estimate
    goto(page, "/predict")
    page.get_by_role("button", name="ღირებულების შეფასება").click()
    expect(page.get_by_test_id("interval-range")).to_contain_text("სანდოობის დიაპაზონი (80%)")
    # search table: small range under the model estimate
    goto(page, "/")
    assert page.get_by_test_id("table-interval").count() > 0
    # undervalued: "strong signal only" keeps players whose actual value is below the range
    goto(page, "/undervalued")
    page.get_by_test_id("strong-only").check()
    page.wait_for_load_state("networkidle")
    assert "strong=1" in page.url
    strong = api("/undervalued?strong_only=true&limit=50")
    assert strong and all(i["market_value_eur"] < i["predicted_low_eur"] for i in strong)
    expect(page.locator("tbody tr a.font-semibold")).to_have_text([i["name"] for i in strong])
    assert page.console_errors == []


def test_calculator_invalid_submit_shows_georgian_errors(page):
    goto(page, "/predict")
    page.fill("#f-age", "14")
    page.get_by_role("button", name="ღირებულების შეფასება").click()
    expect(page.get_by_role("alert")).to_contain_text("შეასწორეთ")
    expect(page.locator("#f-age-err")).to_have_text("ასაკი უნდა იყოს 15-დან 45 წლამდე")
    # custom league strength outside the training range (bounds come from /meta)
    page.fill("#f-age", "21")
    page.get_by_role("radio", name="სიძლიერის მითითება").click()
    page.fill("#f-league_strength", "0.1")
    page.get_by_role("button", name="ღირებულების შეფასება").click()
    lo, hi = api("/meta")["league_strength_range"]
    expect(page.locator("#f-league_strength-err")).to_contain_text(f"{lo:g}-დან {hi:g}-მდე")


# ------------------------------------------------------------------ error states
def test_player_404(page):
    goto(page, "/player/999999999")
    expect(page.get_by_text("ფეხბურთელი ვერ მოიძებნა").first).to_be_visible()
    expect(page.get_by_role("link", name="ძიების გვერდზე გადასვლა")).to_be_visible()


def test_unknown_route(page):
    goto(page, "/no-such-page")
    assert GEORGIAN.search(page.locator("main").inner_text())


def test_low_minutes_note_on_player_page(page):
    pid = api("/undervalued?include_low_minutes=true&value_min=0&limit=200")
    pid = next(p["player_id"] for p in pid if p["low_minutes"])
    goto(page, f"/player/{pid}")
    expect(page.get_by_test_id("low-minutes-note")).to_contain_text(
        "ცოტა წუთი ნათამაშები — შეფასება ნაკლებად სანდოა")


# ------------------------------------------------------------------ mobile
@pytest.mark.parametrize("path", ["/", "/undervalued", "/compare", "/predict", "/about", "/player/{star}"])
def test_mobile_390_has_no_horizontal_overflow(browser, path):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True)
    pg = ctx.new_page()
    pg.route(f"**/{PHOTO_HOST}/**", lambda route: route.abort())
    pg.goto(BASE + path.format(star=star_id()))
    pg.wait_for_load_state("networkidle")
    overflow = pg.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
    ctx.close()
    assert overflow <= 0, f"{path}: page is {overflow}px wider than the viewport"


# ------------------------------------------------------------------ theme
def test_theme_follows_os_and_toggle_is_remembered(browser):
    """Default follows prefers-color-scheme; the sidebar toggle switches and persists in localStorage."""
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ka-GE", color_scheme="dark")
    pg = ctx.new_page()
    pg.route(f"**/{PHOTO_HOST}/**", lambda route: route.abort())
    goto(pg, "/")
    html = pg.locator("html")
    expect(html).to_have_class(re.compile(r"\bdark\b"))
    toggle = pg.get_by_role("button", name="ღია თემა")
    expect(toggle).to_be_visible()
    toggle.click()
    expect(html).not_to_have_class(re.compile(r"\bdark\b"))
    assert pg.evaluate("localStorage.getItem('sv-theme')") == "light"
    goto(pg, "/about")  # full reload: the stored choice wins over the dark OS setting, before React mounts
    expect(html).not_to_have_class(re.compile(r"\bdark\b"))
    pg.get_by_role("button", name="მუქი თემა").click()
    expect(html).to_have_class(re.compile(r"\bdark\b"))
    ctx.close()
