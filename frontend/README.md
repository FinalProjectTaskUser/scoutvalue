# ScoutValue — Frontend

React 18 + Vite + TypeScript + Tailwind CSS + Recharts + react-router. The interface is in Georgian (ქართული).
The Georgian font (Noto Sans Georgian, variable) is bundled through `@fontsource-variable/noto-sans-georgian`,
so it renders offline too.

## Pages

| Route | Page |
|---|---|
| `/` | ძიება: search, filters (league, club, position, age, value, status), sortable paginated table |
| `/player/:id` | ფეხბურთელის პროფილი: actual vs predicted value, status, SHAP explanation, value history, EA FC attributes, similar players |
| `/undervalued` | ნაკლებად შეფასებულები: scout filters (max age U19/U21/U23, budget, minimum value — default €500k, include players with < 300 minutes — off by default, position, league) |
| `/compare?a=ID&b=ID` | შედარება: two players picked by autocomplete, radar (percentile within position) and a side-by-side table |
| `/predict` | კალკულატორი: custom player form; league from the 14 training leagues or a custom strength inside `/meta` `league_strength_range`, with a note that weaker leagues (e.g. Erovnuli Liga) are extrapolations; shows which model variant was used; client-side validation mirrors the backend |
| `/about` | მოდელის შესახებ: the two model variants (full / stats-only) with their top features, LR / RF / XGBoost metrics (CV + temporal) from `/meta`, method, disclaimer |

## Light / dark theme

The theme follows the OS (`prefers-color-scheme`) by default. The sun/moon button in the sidebar (top bar on
mobile; "ღია თემა" / "მუქი თემა") switches light ↔ dark and stores the choice in `localStorage` (`sv-theme`).
An inline script in `index.html` sets the `dark` class on `<html>` before React mounts, so there is no flash.
Palette colours are CSS variables (`src/index.css`: light on `:root`, dark on `html.dark`) used by
`tailwind.config.js` (`darkMode: "class"`); Recharts colours come from `useChartColors()` in `src/lib/theme.tsx`.
Dark/light screenshots: `THEMES=1 BLOCK_PHOTOS=1 python frontend/scripts/screenshots.py <base_url>` →
`docs/screenshots/final/dark/`.

## Run without Docker

```bash
cd frontend
npm install
npm run dev            # http://localhost:5173, proxies /api -> http://localhost:8000
npm run dev:mock       # same, but with the in-browser mock API (no backend needed)
npm run build          # type-check + production build into dist/
npm run preview        # serve dist/ on :4173 (also proxies /api)
```

Environment variables (see `.env.example`):

- `VITE_USE_MOCKS=1` uses the mock API in `src/mocks/` (fixtures in `src/mocks/fixtures/*.json`,
  regenerate with `node scripts/gen-mocks.mjs`). The mock code is not included in a normal build.
- `VITE_BACKEND_URL` sets where the dev/preview proxy sends `/api` (default `http://localhost:8000`).
- `VITE_API_BASE` overrides the API prefix (default `/api/v1`).

## Run with Docker

```bash
docker build -t scoutvalue-frontend ./frontend
docker run -p 3000:80 -e BACKEND_URL=http://backend:8000 scoutvalue-frontend
```

The image is a multi-stage build: Node builds `dist/`, then nginx serves it, falls back to `index.html`
for client-side routes, and proxies `/api/` to `BACKEND_URL` (default `http://backend:8000`, the
docker-compose service name). docker-compose entry:

```yaml
  frontend:
    build: ./frontend
    ports: ["3000:80"]
    environment:
      BACKEND_URL: http://backend:8000
    depends_on: [backend]
```

Add `--build-arg VITE_USE_MOCKS=1` to build a demo image that does not need the backend.

## End-to-end tests

`e2e/test_e2e.py` (pytest + Playwright, Python) drives the real UI against the real backend:
every page without console errors, search → player → similar player → compare, undervalued
filters, calculator valid/invalid input, 404, back/forward with filters, 390 px mobile overflow.

```bash
python -m pytest frontend/e2e -q        # API on :8000 and `npm run dev` on :5173 must be running
```

## Screenshots

`scripts/screenshots.py` uses Playwright to save 1440×900 screenshots of every page (final set: `docs/screenshots/final/`):

```bash
pip install playwright && python -m playwright install chromium
python scripts/screenshots.py http://localhost:5173                           # real backend
MOCK=1 python scripts/screenshots.py http://localhost:5173                    # dev server started with dev:mock
```

## Structure

```
src/api/         REST client (client.ts) and types that mirror PLAN.md
src/mocks/       mock router + JSON fixtures (VITE_USE_MOCKS=1)
src/components/  Layout, PlayerTable, ValueGauge, ShapChart, HistoryChart, PlayerSearch, StatusBadge, States
src/pages/       one file per route
src/lib/         formatting (€12.5 მლნ / €850 ათ.), Georgian labels, validation, hooks
```

Error handling: a backend that is down gives "სერვერთან კავშირი ვერ დამყარდა" with a retry button, an unknown
player gives "ფეხბურთელი ვერ მოიძებნა", and 422 responses (`{"detail", "errors":[{field, message}]}`) are
shown next to the matching form fields. A missing or broken player photo falls back to an initials avatar.
