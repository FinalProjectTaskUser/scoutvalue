"""Regenerate backend/API_EXAMPLES.md from a RUNNING server (real requests, real responses).

    uvicorn app.main:app --port 8000          # in another terminal
    python backend/scripts/make_api_examples.py [--base http://localhost:8000]

Long JSON arrays are truncated so the document stays readable in the report.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

OUT = Path(__file__).resolve().parents[1] / "API_EXAMPLES.md"
MAX_ITEMS = 2
MAX_DEPTH = 3
KEEP_FULL = {"radar", "errors", "positions"}  # short, and interesting for the report


def call(base: str, method: str, path: str, body: Any = None) -> tuple[int, Any, float]:
    data = json.dumps(body, ensure_ascii=False).encode() if body is not None else None
    req = urllib.request.Request(base + path, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data else {})
    t0 = dt.datetime.now()
    try:
        with urllib.request.urlopen(req) as r:
            status, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        status, raw = e.code, e.read()
    ms = (dt.datetime.now() - t0).total_seconds() * 1000
    return status, json.loads(raw), ms


def truncate(obj: Any, notes: list[str], path: str = "", depth: int = 0) -> Any:
    """Cut long lists to MAX_ITEMS, collapse deep objects, round floats; note what was cut."""
    if isinstance(obj, list):
        if len(obj) > MAX_ITEMS + 2 and path.split(".")[-1] not in KEEP_FULL:
            notes.append(f"`{path or 'response'}`: showing {MAX_ITEMS} of {len(obj)} items")
            obj = obj[:MAX_ITEMS]
        return [truncate(x, notes, path, depth) for x in obj]
    if isinstance(obj, dict):
        if depth >= MAX_DEPTH and obj:
            notes.append(f"`{path}`: nested object collapsed")
            return "{…}"
        return {k: truncate(v, notes, f"{path}.{k}" if path else k, depth + 1)
                for k, v in obj.items()}
    if isinstance(obj, float):
        return round(obj, 4)
    return obj


def curl(base: str, method: str, path: str, body: Any) -> str:
    url = base + path
    if method == "GET":
        return f"curl -s '{url}'"
    return (f"curl -s -X {method} '{url}' \\\n  -H 'Content-Type: application/json' \\\n"
            f"  -d '{json.dumps(body, ensure_ascii=False)}'")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8000")
    args = ap.parse_args()
    base, api = args.base, "/api/v1"

    # pick real ids from the loaded data
    _, top, _ = call(base, "GET", f"{api}/players?sort=market_value_eur&order=desc&page_size=20&position=Attack")
    a, b = top["items"][0]["player_id"], top["items"][1]["player_id"]
    _, meta, _ = call(base, "GET", f"{api}/meta")
    league = next((lg["id"] for lg in meta["leagues"] if lg["id"] == "GB1"), meta["leagues"][0]["id"])
    q = urllib.parse.quote(top["items"][0]["name"].split()[-1].lower()[:5])

    good_input = {"age": 23, "position": "Attack", "sub_position": "Left Winger", "league_id": league,
                  "minutes": 2400, "appearances": 30, "goals": 12, "assists": 7, "height_cm": 180,
                  "foot": "right", "contract_months_left": 30, "international_caps": 12,
                  "market_value_eur": 35_000_000}
    examples: list[tuple[str, str, str, Any]] = [
        ("Health check", "GET", f"{api}/health", None),
        ("Filter metadata (leagues, clubs, positions, model metrics)", "GET", f"{api}/meta", None),
        ("Search + filter + sort + paginate", "GET",
         f"{api}/players?position=Attack&age_max=23&sort=predicted_value_eur&order=desc&page=1&page_size=5", None),
        ("Name search (accent-insensitive, every word must match)", "GET", f"{api}/players?q={q}&page_size=3", None),
        ("Name search in Georgian script (transliterated)", "GET",
         f"{api}/players?q={urllib.parse.quote('კვარაცხელია')}&page_size=3", None),
        ("Player profile (stats + valuation history)", "GET", f"{api}/players/{a}", None),
        ("SHAP explanation (out-of-fold model: sums exactly to the listed prediction)", "GET",
         f"{api}/players/{a}/explain?top_k=5", None),
        ("Similar players (cosine similarity, same position)", "GET", f"{api}/players/{a}/similar?k=3", None),
        ("Compare two players (radar = percentile within position)", "GET", f"{api}/compare?ids={a},{b}", None),
        ("Undervalued players (diff_pct > +20 %, sorted desc; defaults value_min=500000, "
         "include_low_minutes=false)", "GET",
         f"{api}/undervalued?position=Midfield&age_max=24&budget_max=10000000&limit=3", None),
        ("Undervalued incl. low-minute and cheap players (opt-in)", "GET",
         f"{api}/undervalued?include_low_minutes=true&value_min=0&limit=3", None),
        ("Value calculator (stats_only variant: no value history given)", "POST", f"{api}/predict", good_input),
        ("Value calculator with a custom league strength (inside the training range)", "POST", f"{api}/predict",
         {k: v for k, v in good_input.items() if k != "league_id"} | {"league_strength": 0.4}),
        ("Value calculator with value history (full variant)", "POST", f"{api}/predict",
         {**good_input, "prev_value_eur": 20_000_000, "peak_market_value_eur": 25_000_000}),
        ("Error: unknown player (404)", "GET", f"{api}/players/999999999", None),
        ("Error: sort column not in whitelist (422)", "GET", f"{api}/players?sort=password", None),
        ("Error: compare needs exactly two ids (422)", "GET", f"{api}/compare?ids={a}", None),
        ("Error: invalid calculator input (422, Georgian messages)", "POST", f"{api}/predict",
         {"age": 14, "position": "Striker", "league_id": league, "minutes": -5, "appearances": 10,
          "goals": "ბევრი", "assists": 1}),
        ("Error: implausible combination (422)", "POST", f"{api}/predict",
         {**good_input, "minutes": 4000, "appearances": 10}),
        ("Error: league strength outside the training range (422)", "POST", f"{api}/predict",
         {k: v for k, v in good_input.items() if k != "league_id"} | {"league_strength": 0.1}),
        ("Error: conflicting filters (422)", "GET", f"{api}/players?age_min=30&age_max=20", None),
    ]

    lines = [
        "# ScoutValue API — request/response examples",
        "",
        f"Captured from the running server ({base}) on {dt.date.today().isoformat()} with "
        "`backend/scripts/make_api_examples.py`. Long arrays are truncated, floats rounded to 4 decimals. "
        "Interactive documentation (OpenAPI/Swagger): `GET /docs`.",
        "",
        "All errors share one shape: `{\"detail\": \"<Georgian text>\", \"errors\": [{\"field\", \"message\", \"type\"}]}` "
        "(`errors` only for 422).",
        "",
    ]
    for i, (title, method, path, body) in enumerate(examples, 1):
        status, resp, ms = call(base, method, path, body)
        notes: list[str] = []
        shown = truncate(resp, notes)
        lines += [f"## {i}. {title}", "", "```bash", curl(base, method, path, body), "```", "",
                  f"HTTP **{status}** · {ms:.0f} ms", "", "```json",
                  json.dumps(shown, ensure_ascii=False, indent=2), "```"]
        if notes:
            lines += ["", "_Truncated: " + "; ".join(dict.fromkeys(notes)) + "._"]
        lines.append("")
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
