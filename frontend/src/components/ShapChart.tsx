import { Bar, BarChart, Cell, LabelList, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { Contribution, Explanation } from "../api/types";
import { money, moneySigned, niceTicks, num } from "../lib/format";
import { featureKa, FOOT_KA, positionKa } from "../lib/labels";
import { useChartColors } from "../lib/theme";

// bar colours (raises / lowers value) come from useChartColors(): up / down

/** Displayed value of a feature next to its SHAP bar ("" for the "other features" remainder). */
export function formatFeatureValue(feature: string, v: Contribution["value"], nFeatures?: number | null): string {
  if (feature === "_other") return nFeatures ? `${nFeatures} ნიშანი` : "";
  if (v === null || v === undefined || v === "") return "არ არის";
  if (typeof v === "boolean") return v ? "კი" : "არა";
  if (typeof v === "string") {
    if (feature === "position") return positionKa(v);
    if (feature === "foot") return FOOT_KA[v] ?? v;
    return v;
  }
  // log_prev_value / log_peak_value are displayed on the EUR scale by the API (ml/explain.py)
  if (feature.endsWith("_eur") || feature === "log_prev_value" || feature === "log_peak_value") return money(v);
  if (feature === "minutes_share") return `${Math.round(v * 100)}%`;
  if (feature === "league_strength" || feature.endsWith("per90")) return num(v, 2);
  if (feature === "height_cm") return `${num(v)} სმ`;
  return num(v, 1);
}

const label = (c: Contribution) => c.label_ka || featureKa(c.feature);

function joinKa(items: string[]): string {
  if (items.length <= 1) return items.join("");
  return `${items.slice(0, -1).join(", ")} და ${items[items.length - 1]}`;
}

/** One-sentence plain-language summary. */
export function shapSummary(exp: Explanation): string {
  const ups = exp.contributions.filter((c) => c.impact_eur > 0).sort((a, b) => b.impact_eur - a.impact_eur).slice(0, 2);
  const downs = exp.contributions.filter((c) => c.impact_eur < 0).sort((a, b) => a.impact_eur - b.impact_eur).slice(0, 2);
  const parts: string[] = [];
  if (ups.length) parts.push(`ფასს ყველაზე მეტად ზრდის ${joinKa(ups.map((c) => `${label(c)} (${moneySigned(c.impact_eur)})`))}`);
  if (downs.length) parts.push(`ყველაზე მეტად ამცირებს ${joinKa(downs.map((c) => `${label(c)} (${moneySigned(c.impact_eur)})`))}`);
  if (!parts.length) return "მოდელის შეფასება საშუალო მნიშვნელობასთან ახლოსაა.";
  return parts.join(", ხოლო ") + ".";
}

interface Row {
  name: string;
  impact: number;
  valueText: string;
  feature: string;
}

function BarShape(props: { x?: number; y?: number; width?: number; height?: number; fill?: string }) {
  const { x = 0, y = 0, width = 0, height = 0, fill } = props;
  // Recharts gives negative width for negative bars; normalise and round only the data end.
  const w = Math.abs(width);
  const left = width < 0 ? x + width : x;
  const r = Math.min(4, w / 2, height / 2);
  const neg = width < 0;
  if (w < 0.5) return null;
  const d = neg
    ? `M${left + w},${y} H${left + r} Q${left},${y} ${left},${y + r} V${y + height - r} Q${left},${y + height} ${left + r},${y + height} H${left + w} Z`
    : `M${left},${y} H${left + w - r} Q${left + w},${y} ${left + w},${y + r} V${y + height - r} Q${left + w},${y + height} ${left + w - r},${y + height} H${left} Z`;
  return <path d={d} fill={fill} />;
}

function TooltipBox({ active, payload }: { active?: boolean; payload?: { payload: Row }[] }) {
  const { up: UP, down: DOWN } = useChartColors();
  if (!active || !payload?.length) return null;
  const r = payload[0].payload;
  return (
    <div className="bg-surface border border-line rounded-md shadow-sm px-3 py-2 text-[13px] max-w-[260px]">
      <div className="font-semibold text-ink">{r.name}</div>
      <div className="text-ink-3">მნიშვნელობა: {r.valueText}</div>
      <div className="mt-1 flex items-center gap-1.5 text-ink">
        <span className="w-2.5 h-2.5 rounded-sm" style={{ background: r.impact >= 0 ? UP : DOWN }} />
        გავლენა: <span className="tnum font-semibold">{moneySigned(r.impact)}</span>
      </div>
    </div>
  );
}

export function ShapChart({ exp, topK = 10 }: { exp: Explanation; topK?: number }) {
  const c = useChartColors();
  const { up: UP, down: DOWN } = c;
  const rows: Row[] = [...exp.contributions]
    .sort((a, b) => Math.abs(b.impact_eur) - Math.abs(a.impact_eur))
    .slice(0, topK)
    .map((c) => ({ name: label(c), impact: c.impact_eur, valueText: formatFeatureValue(c.feature, c.value, c.n_features), feature: c.feature }));
  const lo0 = Math.min(0, ...rows.map((r) => r.impact));
  const hi0 = Math.max(0, ...rows.map((r) => r.impact));
  const span = Math.max(1, hi0 - lo0);
  // room for the value labels at bar ends
  const ticks = niceTicks(lo0 < 0 ? lo0 - span * 0.12 : 0, hi0 > 0 ? hi0 + span * 0.12 : 0, 5);
  const domain: [number, number] = [Math.min(ticks[0], lo0 - (lo0 < 0 ? span * 0.22 : 0)), Math.max(ticks[ticks.length - 1], hi0 + (hi0 > 0 ? span * 0.22 : 0))];
  const height = rows.length * 38 + 40;

  return (
    <div>
      <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[12.5px] text-ink-2 mb-2">
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-sm" style={{ background: UP }} aria-hidden="true" /> ზრდის ფასს
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="w-3 h-3 rounded-sm" style={{ background: DOWN }} aria-hidden="true" /> ამცირებს ფასს
        </span>
        <span className="text-ink-3">
          საწყისი წერტილი (საშუალო): <span className="tnum">{money(exp.base_value_eur)}</span>
        </span>
      </div>
      <div style={{ height }} role="img" aria-label={`SHAP ახსნა: ${shapSummary(exp)}`}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 12, bottom: 4, left: 0 }} barCategoryGap={9}>
            <XAxis
              type="number"
              domain={domain}
              ticks={ticks}
              tickFormatter={(v: number) => (v === 0 ? "0" : moneySigned(v))}
              tick={{ fontSize: 11.5, fill: c.muted }}
              axisLine={false}
              tickLine={false}
            />
            <YAxis
              type="category"
              dataKey="name"
              width={280}
              tickLine={false}
              axisLine={false}
              interval={0}
              tick={(p: { x: number; y: number; payload: { value: string; index: number } }) => {
                const r = rows[p.payload.index];
                return (
                  <g transform={`translate(${p.x},${p.y})`}>
                    <text x={-10} y={-2} textAnchor="end" fontSize={13} fill={c.text}>
                      <title>{p.payload.value}</title>
                      {p.payload.value.length > 30 ? `${p.payload.value.slice(0, 29)}…` : p.payload.value}
                    </text>
                    <text x={-10} y={13} textAnchor="end" fontSize={11.5} fill={c.muted}>
                      {r?.valueText}
                    </text>
                  </g>
                );
              }}
            />
            <ReferenceLine x={0} stroke={c.ref} strokeWidth={1} />
            <Tooltip cursor={{ fill: c.cursorFill }} content={<TooltipBox />} />
            <Bar dataKey="impact" shape={<BarShape />} maxBarSize={22} isAnimationActive={false}>
              {rows.map((r) => (
                <Cell key={r.feature} fill={r.impact >= 0 ? UP : DOWN} />
              ))}
              <LabelList
                dataKey="impact"
                content={(p) => {
                  const { x = 0, y = 0, width = 0, height = 0, value } = p as { x?: number; y?: number; width?: number; height?: number; value?: number };
                  const v = Number(value);
                  const end = Number(x) + Number(width);
                  const pos = v >= 0;
                  return (
                    <text
                      x={pos ? end + 6 : end - 6}
                      y={Number(y) + Number(height) / 2}
                      dominantBaseline="central"
                      textAnchor={pos ? "start" : "end"}
                      fontSize={12}
                      fill={c.text}
                      style={{ fontVariantNumeric: "tabular-nums" }}
                    >
                      {moneySigned(v)}
                    </text>
                  );
                }}
              />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>
    </div>
  );
}
