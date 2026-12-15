"""
Report figures (reports/figures/*.png, dpi 150).

Titles are Georgian; DejaVu Sans (matplotlib's default font) contains the Georgian
Mkhedruli block, so no glyphs are lost (checked with fontTools in figures.check_font).

Run:  python -m ml.figures      (after ml.etl, ml.train, ml.similarity)
"""
from __future__ import annotations

import json
import logging

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import matplotlib.ticker as mticker  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from ml import config as C  # noqa: E402
from ml import explain as E  # noqa: E402

log = logging.getLogger("figures")

# palette (validated reference palette of the dataviz guideline)
BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
RED = "#ec4647"
INK, INK2, GRID = "#191919", "#666666", "#e6e6e6"
MODEL_COLORS = {"linear": BLUE, "random_forest": ORANGE, "xgboost": AQUA}
MODEL_TITLES = {"linear": "LinearRegression", "random_forest": "RandomForest", "xgboost": "XGBoost"}
SPLIT_KA = {"random_split": "შემთხვევითი 80/20", "cv5": "5-fold CV", "temporal": "დროითი (2025/26)"}
VARIANT_KA = {"full": "სრული (ისტორიით)", "stats_only": "მხოლოდ სტატისტიკა"}

plt.rcParams.update({
    "font.family": "DejaVu Sans", "font.size": 10, "axes.titlesize": 12, "axes.titleweight": "bold",
    "axes.edgecolor": INK2, "axes.labelcolor": INK, "xtick.color": INK2, "ytick.color": INK2,
    "text.color": INK, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
    "savefig.dpi": 150, "savefig.bbox": "tight", "figure.dpi": 100,
})

def _fmt_eur(v, _=None):
    """€ axis labels with Georgian abbreviations: ათ. (thousand), მლნ (million)."""
    if v == 0:
        return "€0"
    if abs(v) < 1e6:
        return f"€{v / 1e3:,.0f} ათ."
    return f"€{v / 1e6:,.1f} მლნ".replace(".0 მლნ", " მლნ")


eur_m = mticker.FuncFormatter(_fmt_eur)


def check_font() -> bool:
    """True if the font used for figures contains all Georgian letters."""
    from fontTools.ttLib import TTFont
    from matplotlib.font_manager import findfont
    cmap = TTFont(findfont("DejaVu Sans")).getBestCmap()
    return all(ord(ch) in cmap for ch in "აბგდევზთიკლმნოპჟრსტუფქღყშჩცძწჭხჯჰ")


def save(fig, name):
    path = C.FIGURES_DIR / name
    fig.savefig(path)
    plt.close(fig)
    log.info("saved %s", path)


# ---------------------------------------------------------------------------
# EDA
# ---------------------------------------------------------------------------
def fig_value_distribution(d):
    fig, ax = plt.subplots(1, 2, figsize=(11, 4))
    ax[0].hist(d.market_value_eur / 1e6, bins=60, color=BLUE, edgecolor="white", linewidth=0.5)
    ax[0].set(title="საბაზრო ღირებულება (ნედლი)", xlabel="ღირებულება, მლნ €", ylabel="ფეხბურთელები")
    ax[1].hist(np.log1p(d.market_value_eur), bins=60, color=BLUE, edgecolor="white", linewidth=0.5)
    ax[1].set(title="საბაზრო ღირებულება (log1p)", xlabel="log1p(ღირებულება €)", ylabel="ფეხბურთელები")
    fig.suptitle(f"სამიზნე ცვლადის განაწილება (n = {len(d):,})", fontweight="bold")
    save(fig, "eda_value_distribution.png")


def fig_value_by_age(d):
    a = d.assign(age_i=d.age.round().astype(int)).query("17 <= age_i <= 38")
    g = a.groupby("age_i").market_value_eur
    med, q1, q3 = g.median(), g.quantile(0.25), g.quantile(0.75)
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ax.fill_between(med.index, q1, q3, color=BLUE, alpha=0.18, linewidth=0, label="კვარტილთაშორისი დიაპაზონი")
    ax.plot(med.index, med, color=BLUE, linewidth=2, marker="o", markersize=4, label="მედიანა")
    ax.yaxis.set_major_formatter(eur_m)
    ax.set(title="საბაზრო ღირებულება ასაკის მიხედვით", xlabel="ასაკი", ylabel="ღირებულება")
    ax.legend(frameon=False)
    save(fig, "eda_value_by_age.png")


def fig_value_by_position(d):
    order = C.POSITIONS
    data = [d.loc[d.position == p, "market_value_eur"] for p in order]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    bp = ax.boxplot(data, orientation="vertical", patch_artist=True, showfliers=False, widths=0.5,
                    medianprops=dict(color=INK, linewidth=1.5))
    for b in bp["boxes"]:
        b.set(facecolor=BLUE, alpha=0.35, edgecolor=BLUE)
    ax.set_xticks(range(1, 5), [f"{C.POSITIONS_KA[p]}\n(n={len(x):,})" for p, x in zip(order, data)])
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(eur_m)
    ax.set(title="ღირებულება პოზიციის მიხედვით (log სკალა)", ylabel="ღირებულება")
    save(fig, "eda_value_by_position.png")


def fig_value_by_league(d):
    s = d.groupby("league_name").market_value_eur.median().sort_values()
    fig, ax = plt.subplots(figsize=(8, 5.2))
    ax.barh(s.index, s.values, color=BLUE, height=0.65)
    for y, v in enumerate(s.values):
        ax.text(v, y, f"  €{v / 1e6:.1f} მლნ", va="center", color=INK2, fontsize=8)
    ax.xaxis.set_major_formatter(eur_m)
    ax.grid(axis="y", visible=False)
    ax.set(title="მედიანური ღირებულება ლიგის მიხედვით", xlabel="მედიანური ღირებულება")
    save(fig, "eda_value_by_league.png")


# ---------------------------------------------------------------------------
# Model evaluation
# ---------------------------------------------------------------------------
def fig_model_comparison(m):
    res = m["results"]
    models = ["linear", "random_forest", "xgboost"]
    splits = ["random_split", "cv5", "temporal"]

    def val(v, mo, sp, key):
        r = res[v][mo][sp]
        return r[key]["mean"] if sp == "cv5" else r[key]

    fig, axes = plt.subplots(2, 2, figsize=(12, 7.5))
    for row, v in enumerate(["full", "stats_only"]):
        for col, (key, title) in enumerate([("r2_log", "R² (log სკალა)"), ("mae_eur", "MAE (€)")]):
            ax = axes[row, col]
            x = np.arange(len(splits))
            w = 0.26
            for i, mo in enumerate(models):
                vals = [val(v, mo, sp, key) for sp in splits]
                bars = ax.bar(x + (i - 1) * w, vals, w * 0.92, color=MODEL_COLORS[mo], label=MODEL_TITLES[mo])
                for b, vv in zip(bars, vals):
                    txt = f"{vv:.3f}" if key == "r2_log" else f"{vv / 1e6:.2f}"
                    ax.text(b.get_x() + b.get_width() / 2, b.get_height(), txt, ha="center", va="bottom",
                            fontsize=7, color=INK2)
            ax.set_xticks(x, [SPLIT_KA[s] for s in splits])
            ax.set_title(f"{VARIANT_KA[v]} — {title}")
            ax.grid(axis="x", visible=False)
            if key == "r2_log":
                lo = min(val(v, mo, sp, key) for mo in models for sp in splits)
                ax.set_ylim(max(0, lo - 0.1), 1.0)
            else:
                ax.yaxis.set_major_formatter(eur_m)
    handles, labels = axes[0, 0].get_legend_handles_labels()
    fig.suptitle("მოდელების შედარება (MAE ზოლებზე — მლნ €)", fontweight="bold", fontsize=14)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    fig.legend(handles, labels, loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(0.5, 0.955))
    save(fig, "model_comparison.png")


def fig_pred_vs_actual(d, preds):
    x = d.merge(preds, on="player_id")
    x = x[x.prediction_type == "out_of_fold"]
    fig, ax = plt.subplots(1, 2, figsize=(12, 5.2))
    for a, col, title in [(ax[0], "predicted_value_eur", VARIANT_KA["full"]),
                          (ax[1], "predicted_value_stats_only_eur", VARIANT_KA["stats_only"])]:
        a.scatter(x.market_value_eur, x[col], s=8, alpha=0.35, color=BLUE, linewidths=0)
        lim = [1e4, 3e8]
        a.plot(lim, lim, color=INK2, linewidth=1, linestyle="--", label="იდეალური (y = x)")
        a.plot(lim, [v * 1.2 for v in lim], color=RED, linewidth=0.8, linestyle=":", label="±20 %")
        a.plot(lim, [v * 0.8 for v in lim], color=RED, linewidth=0.8, linestyle=":")
        a.set(xscale="log", yscale="log", xlim=lim, ylim=lim, title=title,
              xlabel="ფაქტობრივი ღირებულება (€)", ylabel="პროგნოზი (€, out-of-fold)")
        a.xaxis.set_major_formatter(eur_m)
        a.yaxis.set_major_formatter(eur_m)
        a.legend(frameon=False, loc="upper left")
    fig.suptitle(f"პროგნოზი vs ფაქტობრივი ღირებულება (n = {len(x):,})", fontweight="bold")
    save(fig, "pred_vs_actual.png")


def fig_residuals(d, preds):
    x = d.merge(preds, on="player_id")
    x = x[x.prediction_type == "out_of_fold"]
    res = np.log1p(x.predicted_value_eur) - np.log1p(x.market_value_eur)
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.3))
    ax[0].scatter(np.log1p(x.predicted_value_eur), res, s=8, alpha=0.35, color=BLUE, linewidths=0)
    ax[0].axhline(0, color=INK2, linewidth=1, linestyle="--")
    ax[0].set(title="ნაშთები vs პროგნოზი", xlabel="log1p(პროგნოზი)", ylabel="ნაშთი (log: პროგნოზი − ფაქტი)")
    ax[1].hist(res, bins=70, color=BLUE, edgecolor="white", linewidth=0.4)
    ax[1].axvline(0, color=INK2, linewidth=1, linestyle="--")
    ax[1].set(title=f"ნაშთების განაწილება (σ = {res.std():.3f})", xlabel="ნაშთი (log)", ylabel="ფეხბურთელები")
    fig.suptitle("XGBoost (სრული ვარიანტი), out-of-fold ნაშთები", fontweight="bold")
    save(fig, "residuals.png")


def fig_feature_importance(m):
    imp = m.get("feature_importance_gain", {}).get("full")
    if not imp:
        return
    s = pd.Series(imp).sort_values().tail(15)
    fig, ax = plt.subplots(figsize=(8, 5.5))
    ax.barh([C.FEATURE_LABELS_KA.get(k, k) for k in s.index], s.values, color=BLUE, height=0.65)
    ax.xaxis.set_major_formatter(mticker.PercentFormatter(1.0))
    ax.grid(axis="y", visible=False)
    ax.set(title="ნიშნების მნიშვნელობა (XGBoost gain, სრული ვარიანტი)", xlabel="gain-ის წილი")
    save(fig, "feature_importance.png")

    imp2 = m["feature_importance_gain"].get("stats_only")
    if imp2:
        s = pd.Series(imp2).sort_values().tail(15)
        fig, ax = plt.subplots(figsize=(8, 5.5))
        ax.barh([C.FEATURE_LABELS_KA.get(k, k) for k in s.index], s.values, color=BLUE, height=0.65)
        ax.xaxis.set_major_formatter(mticker.PercentFormatter(1.0))
        ax.grid(axis="y", visible=False)
        ax.set(title="ნიშნების მნიშვნელობა (XGBoost gain, მხოლოდ სტატისტიკა)", xlabel="gain-ის წილი")
        save(fig, "feature_importance_stats_only.png")


def _xgb_pipe(variant, best):
    name = f"model_{variant}.joblib" if best == "xgboost" else f"xgb_{variant}.joblib"
    return joblib.load(C.ARTIFACTS_DIR / name)


def fig_shap_summary(m, variant="full"):
    import shap
    pipe = _xgb_pipe(variant, m["best_model"])
    bg = joblib.load(C.ARTIFACTS_DIR / "shap_background.joblib")
    expl = E.make_explainer(pipe)
    phi, _ = E.shap_grouped(pipe, expl, bg)
    feats = pipe.named_steps["impute"].transform(pipe.named_steps["features"].transform(bg))
    feats = feats[phi.columns].copy()
    for c in C.CATEGORICAL_INPUTS:                      # colour categorical features by category code
        feats[c] = feats[c].astype("category").cat.codes
    plt.figure()
    shap.summary_plot(phi.values, feats.values.astype(float),
                      feature_names=[C.FEATURE_LABELS_KA.get(c, c) for c in phi.columns],
                      max_display=15, show=False, plot_size=(9, 6.5))
    plt.title(f"SHAP შეჯამება — {VARIANT_KA[variant]} (n = {len(bg)})", fontweight="bold")
    plt.xlabel("SHAP მნიშვნელობა (log1p სივრცეში)")
    cbar = plt.gcf().axes[-1]                       # translate shap's colour bar
    cbar.set_ylabel("ნიშნის მნიშვნელობა")
    cbar.set_yticklabels(["დაბალი", "მაღალი"])
    save(plt.gcf(), f"shap_summary{'' if variant == 'full' else '_stats_only'}.png")


def fig_shap_waterfall(m, players, variant="full", player_name="Bukayo Saka"):
    # same explanation as the web app: the out-of-fold model behind the listed prediction
    from ml.inference import ValuationModel
    row = players[players.name == player_name]
    if row.empty:
        row = players.sort_values("market_value_eur").iloc[[-10]]
    ex = ValuationModel(C.ARTIFACTS_DIR, variant=variant).explain(
        row, top_k=8, player_id=int(row.player_id.iloc[0]))
    contrib = ex["contributions"][::-1]
    fig, ax = plt.subplots(figsize=(9.5, 5.5))
    start = ex["base_value_eur"]
    # draw from base to prediction: cumulative order = list order (largest first)
    cum = start
    steps = []
    for c in ex["contributions"]:
        steps.append((c, cum, cum + c["impact_eur"]))
        cum += c["impact_eur"]
    for y, (c, a, b) in enumerate(steps[::-1]):
        color = AQUA if c["impact_eur"] >= 0 else RED
        ax.barh(y, b - a, left=a, color=color, height=0.6)
        val = c["value"]
        vtxt = "" if val is None else (f" = €{val / 1e6:.1f} მლნ" if c["feature"] in ("log_prev_value", "log_peak_value")
                                       else f" = {val:.4g}" if isinstance(val, float) else f" = {val}")
        ax.text(max(a, b), y, f"  {c['impact_eur'] / 1e6:+.1f} მლნ", ha="left", va="center",
                fontsize=8, color=INK2)
        ax.text(-0.01, y, c["label_ka"] + vtxt, transform=ax.get_yaxis_transform(), ha="right",
                va="center", fontsize=8.5)
    ax.set_yticks([])
    lo = min(min(x[1], x[2]) for x in steps)
    hi = max(max(x[1], x[2]) for x in steps)
    ax.set_xlim(min(0, lo), hi + 0.15 * (hi - min(0, lo)))     # room for the value labels
    ax.axvline(ex["base_value_eur"], color=INK2, linestyle="--", linewidth=1)
    ax.axvline(ex["predicted_value_eur"], color=INK, linewidth=1.2)
    ax.xaxis.set_major_formatter(eur_m)
    ax.grid(axis="y", visible=False)
    name = row.name.iloc[0]
    actual = row.market_value_eur.iloc[0]
    ax.set_title(f"SHAP waterfall — {name}: საბაზისო €{ex['base_value_eur'] / 1e6:.1f} მლნ → "
                 f"პროგნოზი €{ex['predicted_value_eur'] / 1e6:.1f} მლნ (ფაქტი €{actual / 1e6:.1f} მლნ)",
                 fontsize=10.5)
    ax.set_xlabel("ღირებულება (€); ზოლი = ნიშნის წვლილი ევროში")
    save(fig, "shap_waterfall_example.png")
    return ex


def run():
    C.FIGURES_DIR.mkdir(parents=True, exist_ok=True)
    assert check_font(), "font lacks Georgian glyphs"
    d = pd.read_parquet(C.PLAYERS_FEATURES_PATH)
    preds = pd.read_parquet(C.PREDICTIONS_PATH)
    m = json.loads((C.ARTIFACTS_DIR / "metrics.json").read_text(encoding="utf-8"))
    fig_value_distribution(d)
    fig_value_by_age(d)
    fig_value_by_position(d)
    fig_value_by_league(d)
    fig_model_comparison(m)
    fig_pred_vs_actual(d, preds)
    fig_residuals(d, preds)
    fig_feature_importance(m)
    fig_shap_summary(m, "full")
    fig_shap_summary(m, "stats_only")
    fig_shap_waterfall(m, d)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(message)s")
    run()
