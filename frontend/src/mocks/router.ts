// In-browser mock of the backend REST API (PLAN.md). Enabled with VITE_USE_MOCKS=1.
import playersJson from "./fixtures/players.json";
import metaJson from "./fixtures/meta.json";
import type { Contribution, Explanation, Meta, PlayerDetail, PlayerSummary, RadarRow, Status } from "../api/types";
import { FEATURE_LABELS } from "../lib/labels";

type MockPlayer = Omit<PlayerDetail, "age" | "club_name" | "market_value_eur" | "predicted_value_eur" | "diff_pct"> & {
  age: number;
  club_name: string;
  market_value_eur: number;
  predicted_value_eur: number;
  diff_pct: number;
};
const players = playersJson as unknown as MockPlayer[];
const meta = metaJson as unknown as Meta;
const delay = (ms: number) => new Promise((r) => setTimeout(r, ms));

const summary = (p: MockPlayer): PlayerSummary => ({
  player_id: p.player_id,
  name: p.name,
  age: p.age,
  position: p.position,
  club_name: p.club_name,
  league_name: p.league_name,
  market_value_eur: p.market_value_eur,
  predicted_value_eur: p.predicted_value_eur,
  diff_pct: p.diff_pct,
  status: p.status,
  image_url: p.image_url,
  low_minutes: p.low_minutes ?? false,
});

const statusOf = (d: number): Status => (d > 20 ? "undervalued" : d < -20 ? "overvalued" : "fair");
const BASE = 1_450_000;
// 0..1 position of a league strength (EUR million) between the weakest and strongest league
const quality = (s: number) => Math.log(s / 0.4) / Math.log(18 / 0.4);

function explainFor(p: Partial<PlayerDetail> & { predicted_value_eur: number }): Explanation {
  const total = Math.log1p(p.predicted_value_eur) - Math.log1p(BASE);
  const raw: [string, number, number | string | null][] = [
    ["league_strength", (quality(p.league_strength ?? 1) - 0.4) * 2.4, p.league_strength ?? null],
    ["age", -0.012 * ((p.age ?? 25) - 24) ** 2 + 0.15, p.age ?? null],
    ["minutes", ((p.minutes ?? 1500) - 1500) / 2500, p.minutes ?? null],
    ["ga_per90", ((p.ga_per90 ?? 0.2) - 0.2) * 1.3, p.ga_per90 ?? null],
    ["peak_market_value_eur", p.peak_market_value_eur ? (Math.log(p.peak_market_value_eur) - Math.log(BASE)) * 0.35 : -0.05, p.peak_market_value_eur ?? null],
    ["fc_overall", p.fc_overall ? (p.fc_overall - 68) * 0.05 : 0, p.fc_overall ?? null],
    ["fc_potential", p.fc_potential ? (p.fc_potential - 72) * 0.025 : 0, p.fc_potential ?? null],
    ["contract_months_left", p.contract_months_left != null ? (p.contract_months_left - 20) * 0.006 : 0, p.contract_months_left ?? null],
    ["international_caps", ((p.international_caps ?? 0) - 6) * 0.01, p.international_caps ?? null],
    ["appearances", ((p.appearances ?? 20) - 20) * 0.008, p.appearances ?? null],
  ];
  const rawSum = raw.reduce((s, r) => s + r[1], 0);
  const adj = (total - rawSum) / raw.length;
  const sorted = raw.map(([f, s, v]) => [f, s + adj, v] as const).sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  let cum = 0;
  const contributions: Contribution[] = sorted.map(([feature, shap_log, value]) => {
    const before = BASE * Math.exp(cum);
    cum += shap_log;
    return {
      feature,
      label_ka: FEATURE_LABELS[feature] ?? feature,
      value,
      shap_log: Math.round(shap_log * 1000) / 1000,
      impact_eur: Math.round(BASE * Math.exp(cum) - before),
    };
  });
  return { base_value_eur: BASE, predicted_value_eur: p.predicted_value_eur, contributions };
}

function pct(values: number[], v: number): number {
  if (!values.length) return 0;
  const below = values.filter((x) => x < v).length;
  const eq = values.filter((x) => x === v).length;
  return Math.round(((below + eq / 2) / values.length) * 100);
}

function radarFor(a: MockPlayer, b: MockPlayer): RadarRow[] {
  const metrics: [keyof MockPlayer, string][] = [
    ["goals_per90", "გოლები 90 წთ-ზე"],
    ["assists_per90", "საგოლე გადაცემები 90 წთ-ზე"],
    ["minutes", "ნათამაშები წუთები"],
    ["appearances", "მატჩები"],
    ["fc_overall", "EA FC რეიტინგი"],
    ["fc_pace", "სისწრაფე"],
    ["fc_passing", "პასი"],
    ["fc_defending", "დაცვა"],
  ];
  return metrics.map(([m, label]) => {
    const vals1 = players.filter((p) => p.position === a.position).map((p) => Number(p[m] ?? 0));
    const vals2 = players.filter((p) => p.position === b.position).map((p) => Number(p[m] ?? 0));
    return { metric: String(m), label_ka: label, p1: pct(vals1, Number(a[m] ?? 0)), p2: pct(vals2, Number(b[m] ?? 0)) };
  });
}

const NOT_FOUND = { status: 404, body: { detail: "ფეხბურთელი ვერ მოიძებნა" } };

export async function mockRoute(method: string, fullPath: string, body?: unknown): Promise<{ status: number; body: unknown }> {
  await delay(180);
  const url = new URL(fullPath, "http://mock");
  const path = url.pathname;
  const q = url.searchParams;
  const num = (k: string) => (q.get(k) !== null && q.get(k) !== "" ? Number(q.get(k)) : undefined);

  if (path === "/health") return { status: 200, body: { status: "ok", players: players.length, model: "xgboost" } };
  if (path === "/meta") return { status: 200, body: meta };

  if (path === "/players") {
    let list = players.slice();
    const text = (q.get("q") ?? "").trim().toLowerCase();
    if (text) list = list.filter((p) => p.name.toLowerCase().includes(text) || p.club_name.toLowerCase().includes(text));
    if (q.get("league_id")) list = list.filter((p) => p.league_id === q.get("league_id"));
    if (q.get("club_id")) list = list.filter((p) => String(p.club_id) === q.get("club_id"));
    if (q.get("position")) list = list.filter((p) => p.position === q.get("position"));
    if (q.get("status")) list = list.filter((p) => p.status === q.get("status"));
    const amin = num("age_min"), amax = num("age_max"), vmin = num("value_min"), vmax = num("value_max");
    if (amin !== undefined) list = list.filter((p) => p.age >= amin);
    if (amax !== undefined) list = list.filter((p) => p.age <= amax);
    if (vmin !== undefined) list = list.filter((p) => p.market_value_eur >= vmin);
    if (vmax !== undefined) list = list.filter((p) => p.market_value_eur <= vmax);
    const sort = (q.get("sort") ?? "market_value_eur") as keyof MockPlayer;
    const dir = q.get("order") === "asc" ? 1 : -1;
    list.sort((a, b) => {
      const x = a[sort], y = b[sort];
      if (typeof x === "string" && typeof y === "string") return x.localeCompare(y) * dir;
      return ((x as number) - (y as number)) * dir;
    });
    const page = num("page") ?? 1, size = num("page_size") ?? 20;
    return { status: 200, body: { items: list.slice((page - 1) * size, page * size).map(summary), total: list.length, page, page_size: size } };
  }

  let m = path.match(/^\/players\/(\d+)(\/explain|\/similar)?$/);
  if (m) {
    const p = players.find((x) => x.player_id === Number(m![1]));
    if (!p) return NOT_FOUND;
    if (!m[2]) return { status: 200, body: p };
    if (m[2] === "/explain") return { status: 200, body: explainFor(p) };
    const k = num("k") ?? 5;
    const sims = players
      .filter((x) => x.player_id !== p.player_id && x.position === p.position)
      .map((x) => ({
        ...summary(x),
        similarity:
          Math.round(
            (1 - Math.min(1, Math.abs(x.age - p.age) / 15 * 0.4 + Math.abs((x.ga_per90 ?? 0) - (p.ga_per90 ?? 0)) * 0.4 + Math.abs((x.league_strength ?? 0) - (p.league_strength ?? 0)) * 0.5)) * 1000,
          ) / 1000,
      }))
      .sort((a, b) => b.similarity - a.similarity)
      .slice(0, k);
    return { status: 200, body: sims };
  }

  if (path === "/compare") {
    const ids = (q.get("ids") ?? "").split(",").map(Number);
    const a = players.find((x) => x.player_id === ids[0]);
    const b = players.find((x) => x.player_id === ids[1]);
    if (!a || !b) return NOT_FOUND;
    return { status: 200, body: { players: [a, b], radar: radarFor(a, b) } };
  }

  if (path === "/undervalued") {
    let list = players.filter((p) => p.status === "undervalued");
    if (q.get("position")) list = list.filter((p) => p.position === q.get("position"));
    if (q.get("league_id")) list = list.filter((p) => p.league_id === q.get("league_id"));
    const amax = num("age_max"), bmax = num("budget_max");
    if (amax !== undefined) list = list.filter((p) => p.age <= amax);
    if (bmax !== undefined) list = list.filter((p) => p.market_value_eur <= bmax);
    // same scout defaults as the backend: value >= EUR 500k, no low-minute players
    const vmin = num("value_min") ?? 500_000;
    list = list.filter((p) => p.market_value_eur >= vmin);
    if (q.get("include_low_minutes") !== "true") list = list.filter((p) => !p.low_minutes);
    list.sort((a, b) => b.diff_pct - a.diff_pct);
    return { status: 200, body: list.slice(0, num("limit") ?? 50).map(summary) };
  }

  if (path === "/predict" && method === "POST") {
    const b = (body ?? {}) as Record<string, number | string | undefined>;
    // Same response shape as backend/app/errors.py: {"detail": "<ka text>", "errors": [{field, message, type}]}
    const errors: { field: string; message: string; type: string }[] = [];
    const n = (k: string) => (b[k] === undefined || b[k] === null ? undefined : Number(b[k]));
    const err = (field: string, message: string) => errors.push({ field, message, type: "value_error" });
    const age = n("age");
    if (age === undefined) err("age", "სავალდებულო ველი „ასაკი“ არ არის მითითებული");
    else if (age < 15 || age > 45) err("age", "ასაკი უნდა იყოს 15-დან 45 წლამდე");
    if (!b.position) err("position", "სავალდებულო ველი „პოზიცია“ არ არის მითითებული");
    for (const [k, label] of [["minutes", "სათამაშო წუთები"], ["appearances", "მატჩების რაოდენობა"], ["goals", "გოლები"], ["assists", "საგოლე გადაცემები"]]) {
      const v = n(k);
      if (v === undefined) err(k, `სავალდებულო ველი „${label}“ არ არის მითითებული`);
      else if (v < 0) err(k, `${label} უნდა იყოს მინიმუმ 0`);
    }
    if (!errors.length) {
      if (!b.league_id && b.league_strength === undefined) err("", "მიუთითეთ ლიგა (league_id) ან ლიგის სიძლიერე (league_strength)");
      else if ((n("minutes") ?? 0) > (n("appearances") ?? 0) * 120) err("", "სათამაშო წუთები ვერ აღემატება მატჩების რაოდენობას × 120 წუთს");
    }
    if (errors.length) return { status: 422, body: { detail: errors.map((e) => e.message).join("; "), errors } };
    const lg = meta.league_strengths?.find((l) => l.id === b.league_id);
    const strength = n("league_strength") ?? lg?.league_strength ?? 1;
    const [lo, hi] = meta.league_strength_range ?? [0.4, 18];
    if (strength < lo || strength > hi)
      return { status: 422, body: { detail: `ლიგის სიძლიერე უნდა იყოს ${lo}-დან ${hi}-მდე (მოდელის სასწავლო მონაცემების დიაპაზონი)`, errors: [{ field: "league_strength", message: `ლიგის სიძლიერე უნდა იყოს ${lo}-დან ${hi}-მდე (მოდელის სასწავლო მონაცემების დიაპაზონი)` }] } };
    const minutes = n("minutes")!;
    const ga90 = minutes ? ((n("goals")! + n("assists")!) / minutes) * 90 : 0;
    const ovr = n("fc_overall");
    const logv = 12.6 + 3.2 * quality(strength) + 1.1 * ga90 - 0.012 * (age! - 25) ** 2 + 0.00012 * minutes + (ovr ? 0.06 * (ovr - 65) : 0);
    const pred = Math.round(Math.exp(logv) / 1000) * 1000;
    const actual = n("market_value_eur");
    const diff = actual ? Math.round(((pred - actual) / actual) * 1000) / 10 : null;
    return {
      status: 200,
      body: {
        predicted_value_eur: pred,
        model_variant: n("prev_value_eur") !== undefined || n("peak_market_value_eur") !== undefined ? "full" : "stats_only",
        league_strength: strength,
        market_value_eur: actual ?? null,
        diff_pct: diff,
        status: diff === null ? null : statusOf(diff),
        explanation: explainFor({ ...(b as Partial<PlayerDetail>), league_strength: strength, ga_per90: ga90, fc_overall: ovr ?? null, predicted_value_eur: pred }),
      },
    };
  }
  return { status: 404, body: { detail: "Not Found" } };
}
