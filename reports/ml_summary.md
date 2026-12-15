# ScoutValue — Data & ML summary

All numbers below come from the run on 14 Dec 2026 (`ml/artifacts/etl_stats.json` and `ml/artifacts/metrics.json`).
To reproduce, run these from the project root (about 4 minutes on 2 CPU cores):

```bash
python -m ml.etl          # raw CSV -> data/processed/*.parquet           (~12 s)
python -m ml.similarity   # similarity index                               (~3 s)
python -m ml.tune         # optional: Optuna search -> ml/artifacts/best_params.json (~20 min)
python -m ml.train        # 3 models x 2 variants x 3 validation schemes   (~170 s)
python -m ml.figures      # reports/figures/*.png                          (~8 s)
python -m pytest ml/tests -q   # 40 tests
```

## 1. Data sources

| Source | File | Rows | Notes |
|---|---|---|---|
| Kaggle `davidcariboo/player-scores` (Transfermarkt) | players.csv | 50,149 | static player info, current contract, caps |
| | player_valuations.csv | 656,301 | market-value history, 2000-01-20 → 2026-06-12 |
| | appearances.csv | 1,894,350 | per-match minutes, goals, assists and cards, 2012-07 → 2026-06 |
| | clubs.csv / competitions.csv | 796 / 65 | names, domestic league of each club |
| Kaggle `stefanoleone992/ea-sports-fc-24-complete-player-dataset` | male_players.csv | 180,021 | FIFA 15 … FC 24, one update per version, 53,111 distinct players |

The team downloaded these files from Kaggle (see `data/raw/SOURCES.md`). No data was synthesised.

## 2. ETL and cleaning decisions (`ml/etl.py`)

* **Season**: season S runs from 1 Jul S to 30 Jun S+1. The latest season is **2025/26**.
* **Snapshot**: a player's *last* valuation in a season (value > 0). This gives one row per player per season.
* **League coverage**: `appearances.csv` only covers 14 domestic leagues (EPL, LaLiga, Serie A, Bundesliga, Ligue 1, Eredivisie, Liga Portugal, Jupiler Pro League, Süper Lig, RPL, Scottish Premiership, Greek Super League, UPL, Danish Superliga), plus their cups and UEFA competitions. Snapshots in other leagues have no stats, so they are excluded.
* **Stale league labels (problem found and fixed)**: a valuation's league comes from the club's *current* league in clubs.csv. That label is wrong for relegated clubs. For example, Leicester, Southampton and Ipswich are still tagged `GB1` in 2025/26. In the first version, 814 app players from second-division clubs were labelled as top-flight, and their "season stats" were only cup games. **Fix**: a snapshot is kept only if its club played at least one match in that league in that season. This removed 34,686 of 132,958 panel snapshots.
* **Inactive players (problem found and fixed)**: the first version used `season >= S-1`. 156 players had their last valuation in 2024/25. Inspecting the most valuable of them showed retired, suspended or deceased players (e.g. Hummels, Jesús Navas, Diogo Jota). App players must now have a valuation in the latest season.
* **Season stats**: aggregated from all appearances (league, cups and Europe) of the snapshot season, but only those dated on or before the valuation date. The model therefore never sees matches played after the valuation.
* **minutes_share** = minutes / (90 × number of games the snapshot club has played so far in the season).
* **Age** is computed at the valuation date. The EA FC age is never used.
* **league_strength** (data-driven, varies by season) = median market value, in € million, of all valued players whose club really played in that league that season. For 2025/26: EPL 18.0, Serie A 5.0, Ligue 1 4.5, Bundesliga 4.0, LaLiga 3.5, Belgium 1.2, Portugal / Türkiye / Russia 1.0, Netherlands 0.9, Denmark 0.7, Greece 0.5, Scotland / Ukraine 0.4. We chose this over a hand-made UEFA-coefficient map because it is reproducible and tracks changes such as the post-2022 decline of the Russian league. Each player's own value is one of roughly 450 values in the median, so the leakage is negligible. The map is saved to `ml/artifacts/league_strength.json` for the /predict calculator.
* **No target leakage in history features**: `peak_market_value_eur` is the maximum valuation **strictly before** the snapshot date. `prev_value_eur` is the latest valuation **at least 182 days** before the snapshot.
* **contract_months_left**: players.csv only holds the *current* contract. It is therefore filled only for a player's latest snapshot. Older panel rows get NaN, because filling them would leak future contracts. 12.3 % of app players have no contract date.
* **Data errors handled**: one valuation with value 0, duplicate (player, date) valuations, duplicate (game, player) appearances, minutes outside 0–130, heights outside 150–210 cm, 183 snapshots with missing DOB, unknown position or age outside 15–45.

Resulting tables (`data/processed/`):

| Table | Rows |
|---|---|
| snapshots_panel.parquet (seasons 2016/17 … 2025/26) | 98,089 |
| players_features.parquet (app players, latest season 2025/26) | **6,514** (Defender 2,173 · Midfield 1,826 · Attack 1,793 · Goalkeeper 722) |
| of which ≥ 300 minutes, used for training | **5,222** |
| of which < 300 minutes (`low_minutes=True`, kept in the app with a prediction) | 1,292 |
| valuation_history.parquet | 120,934 |

Target `market_value_eur` (app players): median €1.5 M, mean €6.4 M, max €200 M. The distribution is strongly right-skewed (`eda_value_distribution.png`), so the target is z = log1p(value).

## 3. Entity resolution: Transfermarkt ↔ EA FC (`ml/entity_resolution.py`)

| Pass | Rule | Matches |
|---|---|---|
| 1 exact | normalised full name (unidecode, lowercase, letters only) + identical DOB | 11,021 |
| 2 dob_fuzzy | identical DOB + max(token_sort, token_set ratio vs long_name; token_sort vs short_name) ≥ 90 | 7,231 |
| 3 year_fuzzy | same birth year + token_sort_ratio ≥ 90 + club name partial ratio ≥ 70 | 118 |
| **Total** | 1-to-1 (each EA id used at most once; ambiguous exact matches skipped) | **18,370 of 26,841 TM players (68 %)** |

* **App players** (2025/26): **64.5 % matched**, and 59.9 % have FC attributes for the needed version. Among players ≥ 25 years old the rate is 74.7 %, but among players under 21 it is only 9 %. These young players were not yet in FC 24 (September 2023).
* A manual check of 24 random pass-2 and pass-3 matches found no false matches. Typical pass-2 cases: "Igor Julio" ↔ "Igor Júlio dos Santos de Paulo", "Manu Trigueros" ↔ "Manuel Trigueros Muñoz". Pass 3 catches DOBs that differ between the sources by a few days or with day and month swapped.
* **Version alignment**: FIFA/FC version V describes season 1999+V. Each panel snapshot gets the attributes of the matching version, falling back at most one version. 2024/25 and 2025/26 use FC 24, which is **1–2 seasons stale**.
* Unmatched players get NaN FC attributes. The pipeline imputes the position median and adds an `fc_matched` indicator. Goalkeepers have no outfield face stats in EA data, so these are set to 0.

## 4. Model

* **Pipeline** (saved as one sklearn Pipeline, `ml/features.py`): `FeatureBuilder` (per-90 rates, minutes per match, age², log of previous and peak value, league-strength lookup by league_id) → `GroupMedianImputer` (median by position) → `ColumnTransformer` (StandardScaler + OneHot for position, sub_position and foot) → regressor. Inference therefore applies exactly the same preprocessing as training.
* **Two variants**:
  * `full` uses the valuation history (`prev_value_eur`, `peak_market_value_eur`). It is used for players in the database.
  * `stats_only` has no history features. It is used by the /predict calculator, where a user enters a player with no history.
* **Models**: LinearRegression (baseline), RandomForest (300 trees, min_samples_leaf=2, max_features=0.5) and XGBoost (700 trees, lr 0.04, depth 6, subsample/colsample 0.8; the stats_only variant uses Optuna-tuned params, see section 4a). The target is log1p(EUR), and predictions are converted back with expm1.
* **Validation**: random 80/20 split and 5-fold CV, both on the 5,222 training players. Temporal split: train on panel snapshots from 2016/17–2024/25 (43,323 rows ≥ 300 min), test on 2025/26 (5,222 rows).
* **Selection rule**: highest mean CV R² (log), full variant → **XGBoost**.

### Metrics (EUR scale unless stated; MdAPE = median absolute % error)

| Variant | Model | Split | R² log | R² € | MAE € M | RMSE € M | MdAPE % |
|---|---|---|---|---|---|---|---|
| full | Linear | random 80/20 | 0.935 | 0.615 | 2.14 | 9.55 | 24.1 |
| full | Linear | 5-fold CV | 0.934 ± 0.001 | 0.676 ± 0.264 | 2.11 ± 0.27 | 7.76 | 23.6 |
| full | Linear | temporal | 0.924 | 0.573 | 2.76 | 9.53 | 25.0 |
| full | RandomForest | random 80/20 | 0.957 | 0.897 | 1.66 | 4.93 | 18.0 |
| full | RandomForest | 5-fold CV | 0.958 ± 0.004 | 0.915 ± 0.013 | 1.60 ± 0.15 | 4.26 | 17.2 |
| full | RandomForest | temporal | 0.956 | **0.929** | **1.54** | **3.88** | **17.3** |
| full | **XGBoost** | random 80/20 | **0.961** | **0.919** | **1.55** | **4.37** | 19.3 |
| full | **XGBoost** | 5-fold CV | **0.960 ± 0.003** | **0.927 ± 0.013** | **1.54 ± 0.14** | **3.94** | 17.5 |
| full | **XGBoost** | temporal | **0.957** | 0.924 | 1.61 | 4.03 | 18.6 |
| stats_only | Linear | random 80/20 | 0.762 | −34.7 | 7.85 | 91.9 | 48.9 |
| stats_only | Linear | 5-fold CV | 0.761 ± 0.008 | −8.8 ± 13.2 | 5.97 ± 1.38 | 37.2 | 48.6 |
| stats_only | Linear | temporal | 0.660 | −11.5 | 8.79 | 51.6 | 54.0 |
| stats_only | RandomForest | random 80/20 | 0.839 | 0.675 | 3.36 | 8.78 | 39.1 |
| stats_only | RandomForest | 5-fold CV | 0.837 ± 0.006 | 0.680 ± 0.021 | 3.27 ± 0.21 | 8.24 | 39.6 |
| stats_only | RandomForest | temporal | 0.810 | 0.698 | 3.44 | 8.02 | 43.8 |
| stats_only | XGBoost (tuned) | random 80/20 | 0.862 | 0.804 | 2.91 | 6.81 | 38.1 |
| stats_only | XGBoost (tuned) | 5-fold CV | 0.864 ± 0.003 | 0.799 ± 0.025 | 2.84 ± 0.24 | 6.51 | 36.2 |
| stats_only | XGBoost (tuned) | temporal | 0.820 | 0.712 | 3.39 | 7.83 | 40.9 |
| naive "value = prev. value" | — | random 80/20 test (rows with history, n=1,041) | 0.833 | 0.850 | 2.54 | 5.97 | 31.8 |

Out-of-fold predictions of the final XGBoost (all 5,222 training players):

| Variant | R² log | R² € | MAE € M | MdAPE % |
|---|---|---|---|---|
| full | 0.960 | 0.925 | 1.54 | 17.5 |
| stats_only | 0.864 | 0.799 | 2.84 | 36.2 |

Per-position MAE (XGBoost full, random split): Goalkeeper €0.77 M, Defender €1.41 M, Midfield €1.75 M, Attack €1.76 M.
Per-league MAE tracks the price level of the league: Premier League €5.06 M, Ligue 1 €3.41 M, Bundesliga €2.04 M, LaLiga €2.05 M, Serie A €1.87 M … Greece €0.21 M. All values are in `metrics.json → results.full.xgboost.random_split.by_league`.

## 4a. Hyperparameter optimisation (Optuna, `ml/tune.py`)

* **Method**: Optuna 5.1 TPE sampler (multivariate, seed 42) with a median pruner. Objective = mean 5-fold CV R² (log). The search uses **only the 80 % training part** of the random 80/20 split (4,177 players; same split and KFold seed as `ml/train.py`). The 20 % hold-out was never seen, so the random-split column below is a clean before/after test. The CV and temporal sets share rows with the tuning data, so tuned numbers there are slightly optimistic. The defaults were trial 0 of every study.
* **Search space (XGBoost)**: n_estimators 200–1500, learning_rate 0.01–0.2 (log), max_depth 3–10, min_child_weight 1–30, subsample 0.5–1, colsample_bytree 0.3–1, reg_alpha, reg_lambda, gamma (log). **RandomForest**: n_estimators 150–450, min_samples_leaf 1–10, max_features 0.15–0.9, max_samples 0.5–1.
* **Reduced budget (deadline)**: the search was stopped early. XGBoost/full ran 43 trials (450 s), RandomForest/full ran 13 trials (150 s), XGBoost/stats_only was stopped after 15 trials, and RandomForest/stats_only was not run (it keeps its defaults). With more trials the stats_only result could still change.
* **Inner-CV result** (`ml/artifacts/best_params.json`): XGBoost full 0.9579 → 0.9599. XGBoost stats_only 0.8527 → 0.8583. RandomForest full: no trial beat the defaults (0.9559).
* **Best XGBoost stats_only params** (used by `ml.train`): n_estimators 1150, learning_rate 0.017, max_depth 6, min_child_weight 28, subsample 0.70, colsample_bytree 0.42, reg_alpha 0.05, reg_lambda 0.03, gamma 0.62. This means more, slower and more strongly regularised trees.
* **Tuned full params were rejected.** The best full-variant params (max_depth 8, min_child_weight 1.4, lr 0.017, 750 trees) slightly improved accuracy. However, they broke a sanity test: 194 of 5,222 players were valued *lower* in the strongest league than in the weakest. A gain of +0.001 CV R² does not justify that, so the full variant keeps the default params (`"applied": false` in best_params.json). The deployed full model is therefore unchanged.

XGBoost, default vs tuned (MAE in € M, MdAPE in %):

| Variant | Params | Random 80/20: R² log / R² € / MAE / MdAPE | 5-fold CV: R² log / R² € / MAE / MdAPE | Temporal: R² log / R² € / MAE / MdAPE |
|---|---|---|---|---|
| full | default (**deployed**) | 0.961 / 0.919 / 1.55 / 19.3 | 0.960 / 0.927 / 1.54 / 17.5 | 0.957 / 0.924 / 1.61 / 18.6 |
| full | tuned (rejected) | 0.962 / 0.914 / 1.53 / 17.3 | 0.961 / 0.927 / 1.52 / 16.9 | 0.959 / 0.934 / 1.51 / 17.0 |
| stats_only | default | 0.862 / 0.805 / 2.87 / 37.6 | 0.860 / 0.796 / 2.88 / 36.5 | 0.824 / 0.713 / 3.35 / 40.8 |
| stats_only | tuned (**deployed**) | 0.862 / 0.804 / 2.91 / 38.1 | 0.864 / 0.799 / 2.84 / 36.2 | 0.820 / 0.712 / 3.39 / 40.9 |

**Finding: tuning brings no meaningful gain.** The changes are within one CV standard deviation (±0.003 R² log). For stats_only, the clean hold-out and the temporal test are flat or slightly worse, even though CV improves slightly. The hand-picked defaults were already close to optimal for this dataset, and the remaining error comes from the features, not the hyperparameters. Memory with all models loaded and warmed up stays at 267 MB (before: 272 MB).

![Optuna](figures/optuna_history.png)

## 4b. Confidence range (prediction interval, `ml/intervals.py`)

* **Method**: Mondrian split-conformal prediction on the **out-of-fold** log residuals of the final model, equal tails, nominal level 80 % (90 % also stored). Quantiles are computed separately per group (position × age band; players with < 300 minutes form their own group), falling back to the global quantile for small groups. Range in EUR = expm1(log prediction ± q), so it is asymmetric in euros.
* **Measured coverage (80 % nominal)**: full model 80.3 % on held-out folds (90 % level: 90.2 %), 77.8 % when calibrated on 2024/25 and tested on 2025/26; median range −32 % / +43 % of the estimate. Calculator (stats_only) model: 80.6 % / 76.0 %, median range −54 % / +107 % (wider because there is no value history).
* **Use**: every estimate in the API and UI shows its range; `outside_interval` marks a player whose actual value lies outside it, and `/undervalued?strong_only=true` keeps only players priced below the range. The ±20 % status rule of Assignment 2 is unchanged.
* Re-run `python -m ml.intervals` after every retraining (a fingerprint test fails if the ranges are stale).

## 5. Findings

1. **Valuation history dominates.** In the full variant, previous value (52 % of XGBoost gain) and peak value (11 %) are the top features. Market values are strongly autocorrelated. Even so, the model clearly beats the naive "value stays the same" rule: R² log 0.961 vs 0.833, and MdAPE 19 % vs 32 %. Age, league strength, minutes, contract length and form add the rest.
2. **Without history** the best signals are league strength (24 % gain), EA FC potential (13 %), number of appearances, sub-position, age and contract length (`feature_importance_stats_only.png`, `shap_summary_stats_only.png`). Even so, a player's price is only predictable to about ±37 % (MdAPE).
3. **The age curve** peaks at 24–29 years (median ≈ €2–2.5 M) and falls sharply after 30 (`eda_value_by_age.png`). Correspondingly, SHAP shows age as the 2nd most influential feature in the full model: older age pushes the value down.
4. **Tree ensembles > linear model.** In log space the linear model is competitive (0.935), but back-transforming its extrapolations with expm1 gives very large errors in EUR. In the stats-only variant a handful of extreme predictions make R² € negative. Trees cannot extrapolate beyond the training range, so they do not show this problem.
5. **Temporal validation** (train on seasons ≤ 2024/25, predict 2025/26) loses little: 0.957 vs 0.960 R² log for the full model, and 0.824 vs 0.860 for stats-only. The model therefore generalises to a future season. RandomForest has the best EUR MAE on the temporal split (1.54 vs 1.61), but XGBoost wins on all log-scale metrics and on CV, and exact TreeSHAP is fast for it. Both models are within one CV standard deviation of each other on MAE.
6. **Status labels** (out-of-fold for training players; ±20 % rule) on 6,514 app players: fair 3,324 · undervalued 1,943 · overvalued 1,247. The ±20 % band is narrower than the model's typical error (MdAPE 17.5 %), so roughly half of the players fall outside it. In the UI the labels should be read as "the model disagrees by > 20 %", not as a certainty.

## 6. Explainability and similarity

* **SHAP** (`ml/explain.py`): exact TreeSHAP on XGBoost in log1p space, computed with XGBoost's built-in `pred_contribs=True` (numerically identical to `shap.TreeExplainer`, max difference 0.0; avoids loading the `shap` library in the API, which keeps the server under 512 MB). The `shap` library is still used offline for the summary/waterfall figures. One-hot columns are summed back to their original feature.
  * **EUR conversion by secant scaling**: impact_i = φ_i · (expm1(z_pred) − expm1(z_base)) / (z_pred − z_base). The impacts sum *exactly* to prediction − base, every impact keeps the sign of its SHAP value, and the ranking is unchanged.
  * The base value (≈ €2.4 M) is expm1 of the mean log prediction, i.e. roughly the geometric-mean player.
  * `explain()` returns the top-k contributions plus a "სხვა ნიშნები" (other features) remainder, so the contributions always add up. Example: `shap_waterfall_example.png`, Bukayo Saka, base €2.5 M → predicted €105.4 M vs actual €110 M.
  * **Which model is explained.** The app lists out-of-fold predictions, so a training player is explained with the one of the 5 CV fold models that did not see him (`model_full_folds.joblib` stores the 5 fold pipelines and each player's fold; `ValuationModel.explain(row, player_id=…)` picks it). The explanation therefore sums to the listed value to the cent (tested for every sampled player). An earlier version explained the in-sample final model, which disagreed with the listed value (Haaland: €196 M explained vs €142 M listed at the time). Low-minute players are explained with the final model, which also produced their listed value.
* **Similar players** (`ml/similarity.py`): cosine similarity on z-scored features, with a separate feature set per position (e.g. shooting and dribbling for attackers, defending and physic for defenders). Log market value is included with weight 0.5. The top 50 neighbours are pre-computed in `similarity_index.joblib` (same-position and any-position). Sanity check: Donnarumma → Alisson, E. Martínez, Courtois; Van Dijk → Gabriel, Akanji, Pau Torres.

## 7. Limitations

* **EA FC attributes are a September 2023 snapshot.** For 2025/26 they are up to 2 seasons stale, and they are missing for 40 % of app players, mostly young players. They are used as weak features only.
* **International caps** are the *current* count from players.csv. For historical panel rows (temporal-split training only) this is mild look-ahead information. Contract length is only known for the latest snapshot.
* **Coverage**: only the 14 leagues with match data. Second divisions, MLS, the Saudi league and others are not in the app.
* **Stats include cups and European matches**, without opponent strength. There is no xG or other event data.
* **Circularity**: Transfermarkt values are themselves expert estimates. The model learns to reproduce the Transfermarkt consensus, so "undervalued" means "below what similar profiles are valued at on Transfermarkt", not a true transfer fee.
* **Calculator and leagues outside the data.** `league_strength` is only accepted inside the training range 0.4–18.0 (€ M). A league weaker than the weakest training league (Scotland / Ukraine, 0.4), such as Georgia's Erovnuli Liga, is outside it; tree models would value it exactly like the weakest league (verified by a test), so the estimate is at best an upper bound. No strength number is invented for leagues without data.
* **The full model leans on previous value.** A sudden breakout (e.g. Carlos Espí €2 M → €20 M) is predicted as "overvalued" because the history has not caught up yet.
