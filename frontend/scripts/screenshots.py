"""Screenshots of every page against the REAL backend (final set for the report).

Usage (API on :8000 and `npm run dev` on :5173 running):
    python frontend/scripts/screenshots.py [base_url] [out_dir]
Defaults: http://localhost:5173  ->  docs/screenshots/final/

THEMES=1 saves the light/dark set instead (OS colour scheme emulated, i.e. the default "follow the OS"
behaviour) into docs/screenshots/final/dark/:
    THEMES=1 BLOCK_PHOTOS=1 python frontend/scripts/screenshots.py http://localhost:8000

Player photos come from Transfermarkt's CDN. Set BLOCK_PHOTOS=1 when the machine has no internet
access: the UI then shows initials avatars (which is how the final screenshots were taken).
"""
from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from playwright.sync_api import Page, sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:5173"
OUT = Path(sys.argv[2]) if len(sys.argv) > 2 else Path(__file__).resolve().parents[2] / "docs" / "screenshots" / "final"
PHOTO_HOST = "img.a.transfermarkt.technology"
DESKTOP = {"width": 1440, "height": 900}
MOBILE = {"width": 390, "height": 844}


def api(path: str):
    with urllib.request.urlopen(BASE + "/api/v1" + path, timeout=20) as r:
        return json.loads(r.read())


def player_id(name: str) -> int:
    return api(f"/players?q={urllib.parse.quote(name)}&page_size=1")["items"][0]["player_id"]


# ------------------------------------------------------------------ page actions
def predict_valid(pg: Page):
    pg.get_by_role("button", name="ღირებულების შეფასება").click()
    pg.get_by_test_id("model-variant").wait_for()
    pg.mouse.move(0, 0)                       # no hover tooltip over the chart
    pg.wait_for_timeout(800)
    pg.evaluate("window.scrollTo(0, 0)")      # sticky sidebar at the top of the full-page shot
    pg.wait_for_timeout(300)


def predict_invalid(pg: Page):
    pg.fill("#f-age", "14")
    pg.fill("#f-minutes", "5000")
    pg.fill("#f-appearances", "10")
    pg.get_by_role("radio", name="სიძლიერის მითითება").click()
    pg.fill("#f-league_strength", "0.1")
    pg.get_by_role("button", name="ღირებულების შეფასება").click()
    pg.wait_for_timeout(500)
    pg.evaluate("window.scrollTo(0, 0)")


def backend_down(pg: Page):
    """Simulates a stopped API (requests to /api fail) to show the error state."""
    pg.route("**/api/v1/players**", lambda r: r.abort())
    pg.reload()
    pg.wait_for_timeout(1500)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    star, star2 = player_id("Erling Haaland"), player_id("Kylian Mbappé")
    # an interesting young undervalued player: first U21 candidate worth at least EUR 2M
    young = api("/undervalued?age_max=21&value_min=2000000&limit=1")[0]["player_id"]
    low = next(p["player_id"] for p in api("/undervalued?include_low_minutes=true&value_min=1000000&limit=200")
               if p["low_minutes"])

    # (file, path, viewport, action, full_page, description)
    shots = [
        ("01_home.png", "/", DESKTOP, None, False, "home: search, filters and the player table"),
        ("02_home_georgian_search.png", "/?q=" + urllib.parse.quote("კვარაცხელია"), DESKTOP, None, False,
         "search typed in Georgian script finds Khvicha Kvaratskhelia"),
        ("03_player_star.png", f"/player/{star}", DESKTOP, None, True, "profile of a star (Haaland)"),
        ("04_player_young_undervalued.png", f"/player/{young}", DESKTOP, None, True,
         "profile of a young undervalued player"),
        ("05_player_low_minutes.png", f"/player/{low}", DESKTOP, None, False,
         "low-minutes warning on the profile"),
        ("06_undervalued_u23.png", "/undervalued?age_max=23", DESKTOP, None, True, "undervalued list, U23 filter"),
        ("07_compare.png", f"/compare?a={star}&b={star2}", DESKTOP, None, True, "comparison of two real players"),
        ("08_predict_result.png", "/predict", DESKTOP, predict_valid, True, "calculator result + SHAP"),
        ("09_predict_errors.png", "/predict", DESKTOP, predict_invalid, False, "calculator: Georgian validation errors"),
        ("10_about.png", "/about", DESKTOP, None, True, "about the model: variants and metrics"),
        ("11_player_404.png", "/player/999999999", DESKTOP, None, False, "unknown player (404)"),
        ("12_home_empty.png", "/?q=zzzzqqq", DESKTOP, None, False, "search without results"),
        ("13_backend_down.png", "/", DESKTOP, backend_down, False, "API unreachable"),
        ("14_mobile_home.png", "/", MOBILE, None, True, "home at 390 px"),
        ("15_mobile_player.png", f"/player/{star}", MOBILE, None, False, "profile at 390 px"),
    ]
    schemes = {name: "light" for name, *_ in shots}
    out = OUT
    if os.environ.get("THEMES"):
        out = OUT / "dark"
        pick = [("01_home", "01_home.png"), ("02_player", "03_player_star.png"), ("03_undervalued", "06_undervalued_u23.png"),
                ("04_compare", "07_compare.png"), ("05_predict_result", "08_predict_result.png"), ("06_about", "10_about.png"),
                ("07_player_404", "11_player_404.png"), ("08_backend_down", "13_backend_down.png")]
        by_name = {s[0]: s for s in shots}
        themed = []
        for theme in ("dark", "light"):
            for stem, src in pick:
                themed.append((f"{stem}_{theme}.png", *by_name[src][1:]))
                schemes[f"{stem}_{theme}.png"] = theme
        themed.append(("09_mobile_home_dark.png", *by_name["14_mobile_home.png"][1:]))
        schemes["09_mobile_home_dark.png"] = "dark"
        themed.append(("10_mobile_player_dark.png", *by_name["15_mobile_player.png"][1:]))
        schemes["10_mobile_player_dark.png"] = "dark"
        shots = themed
    out.mkdir(parents=True, exist_ok=True)
    errors: list[str] = []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for name, path, viewport, action, full, _ in shots:
            ctx = browser.new_context(viewport=viewport, device_scale_factor=1, locale="ka-GE", color_scheme=schemes[name])
            pg = ctx.new_page()
            if os.environ.get("BLOCK_PHOTOS"):
                pg.route(f"**/{PHOTO_HOST}/**", lambda r: r.abort())
            # expected network errors: the 404 page and the simulated API outage
            pg.on("console", lambda m, n=name: m.type == "error" and PHOTO_HOST not in (m.location or {}).get("url", "")
                  and not any(k in n for k in ("404", "backend_down")) and errors.append(f"{n}: {m.text}"))
            pg.goto(BASE + path, wait_until="networkidle")
            pg.wait_for_timeout(700)
            if action:
                action(pg)
            pg.screenshot(path=str(out / name), full_page=full)
            print("saved", name)
            ctx.close()
        browser.close()
    print("console errors:", errors or "none")


if __name__ == "__main__":
    main()
