
## User-supplied Kaggle files (downloaded by the team from kaggle.com on 2026-12-14)
- Transfermarkt — kaggle.com/datasets/davidcariboo/player-scores: players.csv (50,149 rows), player_valuations.csv (656,301 rows, 2000-01-20 → 2026-06-12), appearances.csv (1,894,350 rows), clubs.csv, competitions.csv
- EA Sports FC 24 — kaggle.com/datasets/stefanoleone992/ea-sports-fc-24-complete-player-dataset: male_players.csv (180,021 rows, 109 cols; all FIFA versions 15–24, use fifa_version 24 / latest per player)
These are the PRIMARY data sources. Any GitHub mirror is superseded.

## How the ML pipeline uses these files (ml/etl.py)
- Snapshot date of the files as observed in the data: player_valuations.csv max date 2026-06-12; appearances.csv 2012-07-03 → 2026-06-28 (seasons 2012/13 – 2025/26 complete).
- appearances.csv only covers 14 domestic leagues (GB1, ES1, IT1, L1, FR1, NL1, PO1, BE1, TR1, RU1, SC1, GR1, UKR1, DK1) plus their cups and UEFA competitions, so only snapshots in those leagues are used.
- male_players.csv: FIFA 15 … EA FC 24 (one update per version, latest = 2023-09-22). Version V is mapped to season 1999+V (FC 24 → 2023/24); seasons 2024/25 and 2025/26 reuse FC 24 attributes (stale by 1–2 seasons; documented limitation). FC age is never used.
- No data was synthesised; GitHub mirrors were not used.
