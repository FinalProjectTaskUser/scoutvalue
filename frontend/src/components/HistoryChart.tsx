import { CartesianGrid, Line, LineChart, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ValuationPoint } from "../api/types";
import { dateKa, dateKaLong, money, niceTicks } from "../lib/format";

function Tip({ active, payload }: { active?: boolean; payload?: { payload: ValuationPoint }[] }) {
  if (!active || !payload?.length) return null;
  const p = payload[0].payload;
  return (
    <div className="bg-white border border-line rounded-md shadow-sm px-3 py-2 text-[13px]">
      <div className="text-ink-3">{dateKaLong(p.date)}</div>
      <div className="font-semibold tnum text-ink">{money(p.value_eur)}</div>
    </div>
  );
}

export function HistoryChart({ data, predicted }: { data: ValuationPoint[]; predicted?: number }) {
  const sorted = [...data].sort((a, b) => a.date.localeCompare(b.date));
  const max = Math.max(...sorted.map((d) => d.value_eur), predicted ?? 0);
  const ticks = niceTicks(0, max * 1.05, 5);
  return (
    <div className="h-[260px]" role="img" aria-label={`საბაზრო ღირებულების ისტორია, ${sorted.length} შეფასება`}>
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={sorted} margin={{ top: 16, right: 16, bottom: 0, left: 8 }}>
          <CartesianGrid vertical={false} stroke="#E7ECE9" />
          <XAxis dataKey="date" padding={{ left: 18, right: 18 }} tickFormatter={dateKa} tick={{ fontSize: 11.5, fill: "#5F6B66" }} tickLine={false} axisLine={{ stroke: "#C3CCC7" }} minTickGap={24} />
          <YAxis
            tickFormatter={(v: number) => money(v)}
            tick={{ fontSize: 11.5, fill: "#5F6B66" }}
            tickLine={false}
            axisLine={false}
            width={92}
            ticks={ticks}
            domain={[0, ticks[ticks.length - 1]]}
          />
          <Tooltip content={<Tip />} cursor={{ stroke: "#9AA6A0", strokeWidth: 1 }} />
          {predicted !== undefined && (
            <ReferenceLine
              y={predicted}
              stroke="#5F6B66"
              strokeDasharray="6 4"
              strokeWidth={1.5}
              label={{ value: `მოდელის შეფასება ${money(predicted)}`, position: "insideTopLeft", fill: "#45524C", fontSize: 12 }}
            />
          )}
          <Line
            type="monotone"
            dataKey="value_eur"
            stroke="#14201B"
            strokeWidth={2}
            dot={{ r: 4, fill: "#14201B", stroke: "#fff", strokeWidth: 2 }}
            activeDot={{ r: 6, fill: "#14201B", stroke: "#fff", strokeWidth: 2 }}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
