import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import { PolarAngleAxis, PolarGrid, PolarRadiusAxis, Radar, RadarChart, ResponsiveContainer, Tooltip } from "recharts";
import { api } from "../api/client";
import type { PlayerDetail, PlayerSummary, RadarRow } from "../api/types";
import { Avatar } from "../components/Avatar";
import { PageHeader } from "../components/Layout";
import { PlayerSearch } from "../components/PlayerSearch";
import { EmptyState, ErrorState, Skeleton } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import { age, money, num, pct } from "../lib/format";
import { useApi, useDocumentTitle } from "../lib/hooks";
import { FOOT_KA, positionKa } from "../lib/labels";
import { useChartColors } from "../lib/theme";

// player colours (c1 / c2) come from useChartColors()

function RadarTip({ active, payload, names }: { active?: boolean; payload?: { payload: RadarRow }[]; names: [string, string] }) {
  const { c1: C1, c2: C2 } = useChartColors();
  if (!active || !payload?.length) return null;
  const r = payload[0].payload;
  return (
    <div className="bg-surface border border-line rounded-md shadow-sm px-3 py-2 text-[13px]">
      <div className="font-semibold mb-1">{r.label_ka}</div>
      <div className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full" style={{ background: C1 }} />{names[0]}: <b className="tnum">{r.p1 == null ? "—" : Math.round(r.p1)}</b></div>
      <div className="flex items-center gap-1.5"><span className="w-2.5 h-2.5 rounded-full" style={{ background: C2 }} />{names[1]}: <b className="tnum">{r.p2 == null ? "—" : Math.round(r.p2)}</b></div>
      <div className="text-[12px] text-ink-3 mt-1">პროცენტილი საკუთარ პოზიციაზე</div>
    </div>
  );
}

/** Angle-axis label that wraps long Georgian labels onto two lines. */
function AngleTick(props: { x?: number; y?: number; payload?: { value: string }; textAnchor?: string }) {
  const { x = 0, y = 0, payload, textAnchor = "middle" } = props;
  const c = useChartColors();
  const words = String(payload?.value ?? "").split(" ");
  const lines: string[] = [];
  let cur = "";
  for (const w of words) {
    if ((cur + " " + w).trim().length > 14 && cur) {
      lines.push(cur);
      cur = w;
    } else cur = (cur + " " + w).trim();
  }
  if (cur) lines.push(cur);
  const dy = y < 200 ? -(lines.length - 1) * 14 : 0;
  return (
    <text x={x} y={y + dy} textAnchor={textAnchor as "start" | "middle" | "end"} fontSize={12} fill={c.text2}>
      {lines.map((l, i) => (
        <tspan key={i} x={x} dy={i === 0 ? 4 : 14}>{l}</tspan>
      ))}
    </text>
  );
}

type RowDef = { label: string; get: (p: PlayerDetail) => number | null | undefined; fmt: (v: number | null | undefined) => string; higherBetter?: boolean };
const ROWS: RowDef[] = [
  { label: "ფაქტობრივი ღირებულება", get: (p) => p.market_value_eur, fmt: money },
  { label: "მოდელის შეფასება", get: (p) => p.predicted_value_eur, fmt: money },
  { label: "სხვაობა", get: (p) => p.diff_pct, fmt: (v) => pct(v, 1), higherBetter: true },
  { label: "ასაკი", get: (p) => p.age, fmt: (v) => age(v) },
  { label: "მატჩები", get: (p) => p.appearances, fmt: (v) => num(v), higherBetter: true },
  { label: "წუთები", get: (p) => p.minutes, fmt: (v) => num(v), higherBetter: true },
  { label: "გოლები", get: (p) => p.goals, fmt: (v) => num(v), higherBetter: true },
  { label: "საგოლე გადაცემები", get: (p) => p.assists, fmt: (v) => num(v), higherBetter: true },
  { label: "G+A 90 წუთზე", get: (p) => p.ga_per90, fmt: (v) => num(v, 2), higherBetter: true },
  { label: "მატჩები ნაკრებში", get: (p) => p.international_caps, fmt: (v) => num(v), higherBetter: true },
  { label: "კონტრაქტი (თვე)", get: (p) => p.contract_months_left, fmt: (v) => num(v) },
  { label: "EA FC რეიტინგი", get: (p) => p.fc_overall, fmt: (v) => num(v), higherBetter: true },
  { label: "EA FC პოტენციალი", get: (p) => p.fc_potential, fmt: (v) => num(v), higherBetter: true },
];

function PlayerHead({ p, color }: { p: PlayerDetail; color: string }) {
  return (
    <div className="flex items-center gap-3 min-w-0">
      <span className="w-3 h-3 rounded-full shrink-0" style={{ background: color }} aria-hidden="true" />
      <Avatar name={p.name} src={p.image_url} size={32} />
      <div className="min-w-0">
        <Link to={`/player/${p.player_id}`} className="font-semibold hover:underline underline-offset-4 block truncate">{p.name}</Link>
        <div className="text-[12.5px] text-ink-3 truncate">{positionKa(p.position)}, {p.club_name}</div>
      </div>
    </div>
  );
}

export function ComparePage() {
  useDocumentTitle("შედარება");
  const c = useChartColors();
  const { c1: C1, c2: C2 } = c;
  const [sp, setSp] = useSearchParams();
  const [a, setA] = useState<PlayerSummary | null>(null);
  const [b, setB] = useState<PlayerSummary | null>(null);
  const aId = sp.get("a"), bId = sp.get("b");

  // hydrate pickers from URL (?a=..&b=..)
  useEffect(() => {
    if (aId && Number(aId) !== a?.player_id) api.player(aId).then(setA).catch(() => setA(null));
    if (!aId) setA(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [aId]);
  useEffect(() => {
    if (bId && Number(bId) !== b?.player_id) api.player(bId).then(setB).catch(() => setB(null));
    if (!bId) setB(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [bId]);

  const pickA = (p: PlayerSummary | null) => {
    setA(p);
    const n = new URLSearchParams(sp);
    if (p) n.set("a", String(p.player_id)); else n.delete("a");
    setSp(n, { replace: true });
  };
  const pickB = (p: PlayerSummary | null) => {
    setB(p);
    const n = new URLSearchParams(sp);
    if (p) n.set("b", String(p.player_id)); else n.delete("b");
    setSp(n, { replace: true });
  };

  const ready = !!(aId && bId);
  const cmp = useApi(() => api.compare(Number(aId), Number(bId)), [aId, bId], ready);
  const [p1, p2] = cmp.data?.players ?? [];
  const names: [string, string] = [p1?.name ?? "", p2?.name ?? ""];

  return (
    <>
      <PageHeader title="ფეხბურთელების შედარება" lead="აირჩიეთ ორი ფეხბურთელი. რადარი აჩვენებს პროცენტილს თითოეულის პოზიციაზე: 100 ნიშნავს საუკეთესოს ბაზაში." />
      <section className="panel p-4 lg:p-5 grid md:grid-cols-2 gap-4 mb-5" aria-label="ფეხბურთელების არჩევა">
        <PlayerSearch label="პირველი ფეხბურთელი" value={a} onChange={pickA} excludeId={b?.player_id} accent={C1} />
        <PlayerSearch label="მეორე ფეხბურთელი" value={b} onChange={pickB} excludeId={a?.player_id} accent={C2} />
      </section>

      {!ready && (
        <div className="panel">
          <EmptyState title="აირჩიეთ ორი ფეხბურთელი შესადარებლად">
            ჩაწერეთ სახელი ზემოთ მოცემულ ველებში. შედარება ასევე შეგიძლიათ დაიწყოთ ფეხბურთელის პროფილიდან.
          </EmptyState>
        </div>
      )}
      {ready && cmp.loading && <Skeleton className="h-[420px] w-full" />}
      {ready && cmp.error && (
        <div className="panel"><ErrorState error={cmp.error} onRetry={cmp.reload} notFoundText="ერთ-ერთი ფეხბურთელი ვერ მოიძებნა" /></div>
      )}
      {cmp.data && p1 && p2 && !cmp.loading && (
        <div className="grid lg:grid-cols-[minmax(0,5fr)_minmax(0,6fr)] gap-5">
          <section className="panel p-5" aria-labelledby="radar-title">
            <h2 id="radar-title" className="panel-title">პროფილი, პროცენტილი პოზიციაზე</h2>
            <div className="flex flex-wrap gap-x-5 gap-y-1 mt-2 text-[13px] text-ink-2">
              <span className="inline-flex items-center gap-1.5"><span className="w-3 h-3 rounded-full" style={{ background: C1 }} />{p1.name}</span>
              <span className="inline-flex items-center gap-1.5"><span className="w-3 h-3 rounded-full" style={{ background: C2 }} />{p2.name}</span>
            </div>
            <div className="h-[480px]" role="img" aria-label={`რადარი: ${cmp.data.radar.map((r) => `${r.label_ka} ${Math.round(r.p1 ?? 0)} და ${Math.round(r.p2 ?? 0)}`).join("; ")}`}>
              <ResponsiveContainer width="100%" height="100%">
                <RadarChart data={cmp.data.radar} outerRadius="72%" margin={{ top: 20, right: 30, bottom: 20, left: 30 }}>
                  <PolarGrid stroke={c.polarGrid} />
                  <PolarAngleAxis dataKey="label_ka" tick={<AngleTick />} />
                  <PolarRadiusAxis domain={[0, 100]} tickCount={5} tick={{ fontSize: 10, fill: c.muted }} axisLine={false} angle={90 - 180 / Math.max(3, cmp.data.radar.length)} />
                  <Radar name={p1.name} dataKey="p1" stroke={C1} strokeWidth={2} fill={C1} fillOpacity={0.12} dot={{ r: 3.5, fill: C1, stroke: c.surface, strokeWidth: 1.5 }} isAnimationActive={false} />
                  <Radar name={p2.name} dataKey="p2" stroke={C2} strokeWidth={2} fill={C2} fillOpacity={0.12} dot={{ r: 3.5, fill: C2, stroke: c.surface, strokeWidth: 1.5 }} isAnimationActive={false} />
                  <Tooltip content={<RadarTip names={names} />} />
                </RadarChart>
              </ResponsiveContainer>
            </div>
          </section>

          <section className="panel overflow-hidden" aria-labelledby="cmp-table-title">
            <h2 id="cmp-table-title" className="sr-only">მაჩვენებლების ცხრილი</h2>
            <table className="w-full text-[14px] table-fixed">
              <thead>
                <tr className="border-b border-line">
                  <th scope="col" className="w-[30%] px-4 py-3 text-left text-[12.5px] font-medium text-ink-3">მაჩვენებელი</th>
                  <th scope="col" className="px-3 py-3 text-left font-normal"><PlayerHead p={p1} color={C1} /></th>
                  <th scope="col" className="px-3 py-3 text-left font-normal"><PlayerHead p={p2} color={C2} /></th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-b border-line">
                  <th scope="row" className="px-4 py-2 text-left font-normal text-ink-2">სტატუსი</th>
                  <td className="px-3 py-2"><StatusBadge status={p1.status} size="sm" wrap /></td>
                  <td className="px-3 py-2"><StatusBadge status={p2.status} size="sm" wrap /></td>
                </tr>
                <tr className="border-b border-line">
                  <th scope="row" className="px-4 py-2 text-left font-normal text-ink-2">ლიგა</th>
                  <td className="px-3 py-2 truncate">{p1.league_name}</td>
                  <td className="px-3 py-2 truncate">{p2.league_name}</td>
                </tr>
                <tr className="border-b border-line">
                  <th scope="row" className="px-4 py-2 text-left font-normal text-ink-2">წამყვანი ფეხი</th>
                  <td className="px-3 py-2">{p1.foot ? FOOT_KA[p1.foot] ?? p1.foot : "—"}</td>
                  <td className="px-3 py-2">{p2.foot ? FOOT_KA[p2.foot] ?? p2.foot : "—"}</td>
                </tr>
                {ROWS.map((r) => {
                  const v1 = r.get(p1), v2 = r.get(p2);
                  const both = v1 != null && v2 != null && v1 !== v2;
                  const w1 = r.higherBetter && both && v1! > v2!;
                  const w2 = r.higherBetter && both && v2! > v1!;
                  return (
                    <tr key={r.label} className="border-b border-line last:border-0">
                      <th scope="row" className="px-4 py-2 text-left font-normal text-ink-2">{r.label}</th>
                      <td className={`px-3 py-2 tnum ${w1 ? "font-bold" : ""}`}>
                        {r.fmt(v1)}{w1 && <span className="sr-only"> (უკეთესი)</span>}
                        {w1 && <span aria-hidden="true" className="inline-block w-1.5 h-1.5 rounded-full ml-1.5 align-middle" style={{ background: C1 }} />}
                      </td>
                      <td className={`px-3 py-2 tnum ${w2 ? "font-bold" : ""}`}>
                        {r.fmt(v2)}{w2 && <span className="sr-only"> (უკეთესი)</span>}
                        {w2 && <span aria-hidden="true" className="inline-block w-1.5 h-1.5 rounded-full ml-1.5 align-middle" style={{ background: C2 }} />}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </section>
        </div>
      )}
    </>
  );
}
