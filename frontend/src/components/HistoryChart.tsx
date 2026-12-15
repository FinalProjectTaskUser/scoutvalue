import { CartesianGrid, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ValuationPoint } from "../api/types";
import { dateKa, dateKaLong, levelPct, money, moneyRange, niceTicks } from "../lib/format";
import { useChartColors } from "../lib/theme";

function Tip({ active, payload }: { active?: boolean; payload?: { payload: ValuationPoint }[] }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="bg-surface border border-line rounded-md shadow-sm px-3 py-2 text-[13px]">
      <div className="text-ink-3">{dateKaLong(p.date)}</div>
      <div className="font-semibold tnum text-ink">{money(p.value_eur)}</div>
    </div>
  );
}

export function HistoryChart({
  data,
  predicted,
  range,
  level,
}: {
  data: ValuationPoint[];
  predicted?: number;
  /** prediction interval of the model estimate, drawn as a band around the dashed line */
  range?: [number, number];
  level?: number | null;
}) {
  const c = useChartColors();
  const sorted = [...data].sort((a, b) => a.date.localeCompare(b.date));
  const max = Math.max(...sorted.map((d) => d.value_eur), predicted ?? 0, range?.[1] ?? 0);
  const ticks = niceTicks(0, max * 1.05, 5);
  return (
    <div className="h-[260px]" role="img" aria-label={`საბაზრო ღირებულების ისტორია, ${sorted.length} შეფასება`}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={sorted} margin={{ top: 16, right: 16, bottom: 0, left: 8 }}>
          <CartesianGrid vertical={false} stroke={c.grid} />
          <XAxis dataKey="date" padding={{ left: 18, right: 18 }} tickFormatter={dateKa} tick={{ fontSize: 11.5, fill: c.muted }} tickLine={false} axisLine={{ stroke: c.axis }} minTickGap={24} />
          <YAxis
            tickFormatter={(v: number) => money(v)}
            tick={{ fontSize: 11.5, fill: c.muted }}
            tickLine={false}
            axisLine={false}
            width={92}
            ticks={ticks}
            domain={[0, ticks[ticks.length - 1]]}
          />
          <Tooltip content={<Tip />} cursor={{ stroke: c.ref, strokeWidth: 1 }} />
          {predicted !== undefined && range && (
            <ReferenceArea
              y1={range[0]}
              y2={range[1]}
              fill={c.band}
              fillOpacity={c.bandOpacity}
              stroke="none"
              ifOverflow="extendDomain"
              label={{ value: `${levelPct(level)}: ${moneyRange(range[0], range[1])}`, position: "insideBottomRight", fill: c.muted, fontSize: 11.5 }}
            />
          )}
          {predicted !== undefined && (
            <ReferenceLine
              y={predicted}
              stroke={c.refLine}
              strokeDasharray="6 4"
              strokeWidth={1.5}
              label={{ value: `მოდელის შეფასება ${money(predicted)}`, position: "insideTopLeft", fill: c.text2, fontSize: 12 }}
            />
          )}
          <Line
            type="monotone"
            dataKey="value_eur"
            stroke={c.line}
            strokeWidth={2}
            dot={{ r: 4, fill: c.line, stroke: c.surface, strokeWidth: 2 }}
            activeDot={{ r: 6, fill: c.line, stroke: c.surface, strokeWidth: 2 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
