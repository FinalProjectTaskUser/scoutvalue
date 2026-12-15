const nf1 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 1 });
const nf0 = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });

/** Georgian-style money: "€12.5 მლნ", "€850 ათ.", "€1.2 მლრდ". */
export function money(v: number | null | undefined): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  const sign = v < 0 ? "−" : "";
  const a = Math.abs(v);
  if (a >= 1e9) return `${sign}€${nf1.format(a / 1e9)} მლრდ`;
  if (a >= 1e6) return `${sign}€${nf1.format(a / 1e6)} მლნ`;
  if (a >= 1e3) return `${sign}€${nf0.format(a / 1e3)} ათ.`;
  return `${sign}€${nf0.format(a)}`;
}

/**
 * Money range with the unit written once when both ends share it:
 * "€8.1–12.9 მლნ", "€850 ათ.–€1.2 მლნ".  Returns "" when a bound is missing.
 */
export function moneyRange(lo: number | null | undefined, hi: number | null | undefined): string {
  if (lo == null || hi == null || !Number.isFinite(lo) || !Number.isFinite(hi)) return "";
  const a = money(lo), b = money(hi);
  const unit = (s: string) => s.replace(/^[^ ]+ ?/, "");
  const ua = unit(a), ub = unit(b);
  if (ua && ua === ub) return `${a.slice(0, a.length - ua.length - 1)}–${b.slice(1)}`;
  return `${a}–${b}`;
}

/** 0.8 -> "80%" */
export function levelPct(level: number | null | undefined): string {
  return `${Math.round((level ?? 0.8) * 100)}%`;
}

/** Signed money for SHAP impacts: "+€1.2 მლნ" / "−€300 ათ." */
export function moneySigned(v: number): string {
  return v > 0 ? `+${money(v)}` : money(v);
}

/** Compact axis label without the currency word clutter: "€12 მლნ" */
export function moneyAxis(v: number): string {
  return money(v);
}

export function pct(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || !Number.isFinite(v)) return "—";
  const s = Math.abs(v).toFixed(digits);
  return `${v > 0 ? "+" : v < 0 ? "−" : ""}${s}%`;
}

/**
 * Percent difference for tables. Above +300 % the exact number is noise (it happens only for
 * players with a tiny actual value, e.g. EUR 25k), so it is shown as "> +300%".
 */
export const DIFF_DISPLAY_CAP = 300;
export function pctCapped(v: number | null | undefined, digits = 0): string {
  if (v !== null && v !== undefined && Number.isFinite(v) && v > DIFF_DISPLAY_CAP) return `> +${DIFF_DISPLAY_CAP}%`;
  return pct(v, digits);
}

export function num(v: number | null | undefined, digits = 0): string {
  if (v === null || v === undefined || !Number.isFinite(Number(v))) return "—";
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: digits, minimumFractionDigits: 0 }).format(Number(v));
}

export function age(v: number | null | undefined): string {
  if (v === null || v === undefined) return "—";
  return String(Math.floor(v));
}

const MONTHS_KA = ["იან", "თებ", "მარ", "აპრ", "მაი", "ივნ", "ივლ", "აგვ", "სექ", "ოქტ", "ნოე", "დეკ"];
export function dateKa(d: string): string {
  const dt = new Date(d);
  if (Number.isNaN(dt.getTime())) return d;
  return `${MONTHS_KA[dt.getMonth()]} ${dt.getFullYear()}`;
}
export function dateKaLong(d: string): string {
  const dt = new Date(d);
  if (Number.isNaN(dt.getTime())) return d;
  return `${dt.getDate()} ${MONTHS_KA[dt.getMonth()]}. ${dt.getFullYear()}`;
}

export function initials(name: string): string {
  const all = name.trim().split(/\s+/).filter(Boolean);
  const alpha = all.filter((w) => /^\p{L}/u.test(w));
  const parts = alpha.length ? alpha : all;
  if (!parts.length) return "?";
  const first = parts[0][0] ?? "";
  const last = parts.length > 1 ? parts[parts.length - 1][0] : "";
  return (first + last).toUpperCase();
}

/** "Nice" axis ticks covering [lo, hi] (1-2-2.5-5 steps). */
export function niceTicks(lo: number, hi: number, count = 5): number[] {
  if (hi === lo) return [lo];
  const raw = (hi - lo) / Math.max(1, count - 1);
  const mag = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * mag).find((s) => s >= raw) ?? 10 * mag;
  const start = Math.floor(lo / step) * step;
  const end = Math.ceil(hi / step) * step;
  const out: number[] = [];
  for (let v = start; v <= end + step / 2; v += step) out.push(Math.round(v * 1e6) / 1e6);
  return out;
}
