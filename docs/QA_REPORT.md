# ScoutValue — final QA report (14 Dec 2026)

Integration, QA and refinement on the final data (6,514 app players, 5,222 training players).

## Bugs found and fixed (each has a regression test)

| # | Bug | Fix |
|---|---|---|
| 1 | `/explain` explained the in-sample full model, but tables list out-of-fold (OOF) predictions (Haaland: €196M explained vs €142M listed) | `ml/train.py` saves the 5 CV fold models and each player's fold (`model_<variant>_folds.joblib`). `explain(player_id=…)` uses the fold model that did not see the player, and low-minute players use the full model. The explanation now equals the listed value to the cent (300/300 players checked). OOF predictions are bit-identical to the previous run, so the metrics are unchanged. |
| 2 | The calculator's `league_strength` bound was hard-coded to 0.15–12, which rejected the Premier League (18.0) | The bound is now the training range from the artifacts (0.4–18.0). It is published in `/meta` (`league_strength_range`, `league_strengths`) and the frontend uses it. |
| 3 | The undervalued list was dominated by €25k players with few minutes showing +2000 % | New defaults `value_min=500000` (28th percentile; below €200k, 51 % of players are flagged as undervalued) and `include_low_minutes=false`. Both have Georgian UI filters. The table caps the displayed difference at "> +300%". |
| 4 | Status badge clipped / values wrapping in the home table at 1440 px | Cells use `nowrap`, the mini gauge appears only at ≥ 1536 px, and the name width is bounded. Phones get a compact layout. |
| 5 | **Windows:** `ml/inference.py` read `feature_list.json` (Georgian text) with the default cp1252 encoding, so the model would silently fail to load (503) | Every file read and write now passes `encoding="utf-8"`, and a static test enforces this. |
| 6 | README said Python 3.11+, but the pinned numpy/scipy/xgboost/shap need ≥ 3.12 (verified with a pip resolve for win_amd64) | README states Python 3.12–3.14. Added `run_windows.bat` and `.gitignore`. |
| 7 | `q` containing a NUL byte caused a 500 on PostgreSQL | Control characters are stripped. |
| 8 | Georgian-script search found nothing | Georgian is transliterated, and every word of the query must match. |
| 9 | Cross-field 422 errors had `field: ""` | Each error is mapped to its form field. |
| 10 | The About page parsed `metrics.json` wrongly and showed a single row named "summary" | Rewritten: both model variants with their top features, plus LR/RF/XGB CV and temporal metrics. |
| 11 | Age filter placeholders showed raw floats (16.421); the search placeholder promised club search | Fixed. |
| 12 | Mock data invented an "Erovnuli Liga" strength and fake metrics | Mocks now use the real league scale and the real `metrics.json`. |
| 13 | SHAP chart: "other features" row showed "n/a", previous/peak values were not formatted as money, a long label was clipped | Fixed. |

The player page shows the low-minutes note "ცოტა წუთი ნათამაშები — შეფასება ნაკლებად სანდოა". The calculator shows which model variant it used and explains that leagues weaker than the training leagues (e.g. Erovnuli Liga) are extrapolations.

## Tests (all passing)
- Backend `pytest`: **168** (was 131; new `test_edge_cases.py` plus real-model tests asserting explain == listed prediction within €1)
- ML `pytest ml/tests`: **40** (was 25)
- E2E Playwright `frontend/e2e`: **21**
- `npm run build`: passes with no TypeScript errors
- Live fuzz (109 odd requests): no 5xx and no NaN in JSON after the fixes

## Performance (live API, PostgreSQL, 2 cores; median of 30 warm calls)

| Endpoint | Time |
|---|---|
| Startup (model, fold explainers, similarity index) | 5.7 s |
| `/players` list | 21 ms |
| search | 5 ms |
| detail | 5 ms |
| `/explain` | 127 ms (182 ms on the first call) |
| `/similar` | 6 ms |
| `/compare` | 18 ms |
| `/undervalued` | 11 ms |
| `/predict` | 171 ms (244 ms on the first call) |

## Final metrics (unchanged)
XGBoost, full variant:
- 5-fold CV R² (log scale) 0.960 ± 0.003
- MAE €1.54M
- Median absolute percentage error 17.5 %
- Temporal R² (log scale) 0.957

Stats-only variant: CV R² (log scale) 0.860, median absolute percentage error 36.5 %.

Status labels: fair 3,324 · undervalued 1,943 · overvalued 1,247.

## Remaining limitations
- The full model leans on previous value (52 % of gain).
- The EA FC attributes are stale (FC 24) and missing for 40 % of players.
- Only 14 leagues are covered, so leagues weaker than 0.4 (e.g. Georgia) are clamped to the weakest league.
- Player photos need internet access.
- `run_windows.bat` was checked for wheel and dependency resolution only; it was not run on a real Windows machine.
- Old pre-final screenshots in `docs/screenshots/` (root and `real_backend/`) are superseded by `docs/screenshots/final/`; deleting them was blocked.
