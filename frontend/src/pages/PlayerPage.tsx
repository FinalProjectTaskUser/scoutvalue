import { Link, useParams } from "react-router-dom";
import { api } from "../api/client";
import type { PlayerDetail } from "../api/types";
import { Avatar } from "../components/Avatar";
import { HistoryChart } from "../components/HistoryChart";
import { IntervalRange, IntervalSignal } from "../components/IntervalRange";
import { ShapChart, shapSummary } from "../components/ShapChart";
import { EmptyState, ErrorState, LoadingBlock, Skeleton } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import { ValueGauge } from "../components/ValueGauge";
import { age, money, num, pct } from "../lib/format";
import { useApi, useDocumentTitle } from "../lib/hooks";
import { FOOT_KA, positionKa, SUB_POSITION_KA } from "../lib/labels";

function Fact({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div>
      <dt className="text-[12.5px] text-ink-3">{label}</dt>
      <dd className="text-[14.5px] text-ink font-medium">{value}</dd>
    </div>
  );
}

function Stat({ label, value, sub }: { label: string; value: React.ReactNode; sub?: string }) {
  return (
    <div className="px-4 py-3.5">
      <div className="text-[12.5px] text-ink-3 leading-4 min-h-[16px] truncate" title={label}>{label}</div>
      <div className="figure text-[24px] leading-8 text-ink mt-1 whitespace-nowrap">{value}</div>
      {sub && <div className="text-[12px] text-ink-3">{sub}</div>}
    </div>
  );
}

const FC_ATTRS: [keyof PlayerDetail, string][] = [
  ["fc_pace", "სისწრაფე"],
  ["fc_shooting", "დარტყმა"],
  ["fc_passing", "პასი"],
  ["fc_dribbling", "დრიბლინგი"],
  ["fc_defending", "დაცვა"],
  ["fc_physic", "ფიზიკა"],
];

function FcAttributes({ p }: { p: PlayerDetail }) {
  if (p.fc_overall == null) {
    return <p className="hint">EA FC ატრიბუტები ამ ფეხბურთელისთვის ვერ დაკავშირდა. შეფასება ეყრდნობა მხოლოდ Transfermarkt-ის სტატისტიკას.</p>;
  }
  return (
    <div>
      <div className="flex items-baseline gap-4 mb-3">
        <div>
          <span className="figure text-[30px] text-ink">{p.fc_overall}</span>
          <span className="text-[12.5px] text-ink-3 ml-1.5">საერთო</span>
        </div>
        {p.fc_potential != null && (
          <div>
            <span className="figure text-[30px] text-ink-2">{p.fc_potential}</span>
            <span className="text-[12.5px] text-ink-3 ml-1.5">პოტენციალი</span>
          </div>
        )}
      </div>
      <dl className="space-y-2">
        {FC_ATTRS.map(([k, label]) => {
          const v = p[k] as number | null | undefined;
          return (
            <div key={k} className="grid grid-cols-[96px_1fr_28px] items-center gap-3 text-[13px]">
              <dt className="text-ink-2">{label}</dt>
              <dd className="h-2 rounded-full bg-model-soft overflow-hidden" aria-hidden="true">
                <div className="h-full rounded-full bg-model" style={{ width: `${v ?? 0}%` }} />
              </dd>
              <dd className="tnum text-right font-medium">{v ?? "—"}</dd>
            </div>
          );
        })}
      </dl>
    </div>
  );
}

/** Shown for players with < 300 minutes: they were not used for training. */
function LowMinutesNote({ minutes }: { minutes?: number | null }) {
  return (
    <div role="note" data-testid="low-minutes-note" className="mt-3 flex gap-2 rounded-md border border-caution-line bg-caution-soft px-3 py-2 text-[13px] leading-5 text-caution">
      <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" className="mt-0.5 shrink-0">
        <path d="M8 1.5 15 14H1z" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
        <path d="M8 6v3.5M8 11.5v.5" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      </svg>
      <span>
        <b className="font-semibold">ცოტა წუთი ნათამაშები — შეფასება ნაკლებად სანდოა.</b>{" "}
        ამ სეზონში {minutes != null ? `${num(minutes)} წუთი` : "300 წუთზე ნაკლები"}; მოდელი ასეთ ფეხბურთელებზე არ გაწვრთნილა.
      </span>
    </div>
  );
}

function Header({ p }: { p: PlayerDetail }) {
  const diffClass = p.status === "undervalued" ? "text-under" : p.status === "overvalued" ? "text-over" : "text-ink-2";
  return (
    <section className="panel overflow-hidden">
      <div className="grid lg:grid-cols-[1fr_440px]">
        <div className="p-5 lg:p-7">
          <div className="flex items-start gap-4">
            <Avatar name={p.name} src={p.image_url} size={72} />
            <div className="min-w-0">
              <h1 className="display text-[34px] lg:text-[40px] leading-[1.05]">{p.name}</h1>
              <p className="mt-1.5 text-[15px] text-ink-2">
                {SUB_POSITION_KA[p.sub_position ?? ""] ?? positionKa(p.position)}, {p.club_name}
              </p>
              <p className="text-[13.5px] text-ink-3">{p.league_name}{p.season ? `, სეზონი ${p.season}/${String(p.season + 1).slice(-2)}` : ""}</p>
            </div>
          </div>
          <dl className="grid grid-cols-2 sm:grid-cols-3 gap-x-6 gap-y-3 mt-6">
            <Fact label="ასაკი" value={`${age(p.age)} წლის`} />
            <Fact label="მოქალაქეობა" value={p.nationality ?? "—"} />
            <Fact label="წამყვანი ფეხი" value={p.foot ? FOOT_KA[p.foot] ?? p.foot : "—"} />
            <Fact label="სიმაღლე" value={p.height_cm ? `${num(p.height_cm)} სმ` : "—"} />
            <Fact label="კონტრაქტი" value={p.contract_months_left != null ? `${num(p.contract_months_left)} თვე დარჩა` : "უცნობია"} />
            <Fact label="ლიგის სიძლიერე" value={p.league_strength != null ? num(p.league_strength, 2) : "—"} />
          </dl>
        </div>
        <div className="bg-paper/70 border-t lg:border-t-0 lg:border-l border-line p-5 lg:p-7 flex flex-col">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-[13.5px] font-semibold text-ink-2">ღირებულება</h2>
            <StatusBadge status={p.status} />
          </div>
          <div className="grid grid-cols-2 sm:grid-cols-[auto_1fr] gap-4 sm:gap-x-7 mt-3">
            <div>
              <div className="text-[12.5px] text-ink-3">ფაქტობრივი (Transfermarkt)</div>
              <div className="figure text-[28px] sm:text-[34px] leading-10 whitespace-nowrap">{money(p.market_value_eur)}</div>
            </div>
            <div>
              <div className="text-[12.5px] text-ink-3">მოდელის შეფასება</div>
              <div className="figure text-[28px] sm:text-[34px] leading-10 text-model whitespace-nowrap">{money(p.predicted_value_eur)}</div>
              <IntervalRange low={p.predicted_low_eur} high={p.predicted_high_eur} level={p.interval_level} className="mt-1" />
            </div>
          </div>
          {p.diff_pct != null && (
            <p className="text-[13.5px] text-ink-2 mt-2">
              <span className={`font-semibold tnum ${diffClass}`}>{pct(p.diff_pct, 1)}</span>{" "}
              {Math.abs(p.diff_pct) < 0.5
                ? "შეფასება ფაქტობრივს ემთხვევა"
                : p.diff_pct > 0
                  ? "მოდელი ფეხბურთელს ფაქტობრივზე მაღლა აფასებს"
                  : "მოდელი ფეხბურთელს ფაქტობრივზე დაბლა აფასებს"}
            </p>
          )}
          <IntervalSignal actual={p.market_value_eur} low={p.predicted_low_eur} high={p.predicted_high_eur} status={p.status} />
          {p.low_minutes && <LowMinutesNote minutes={p.minutes} />}
          {p.market_value_eur && p.predicted_value_eur ? (
            <div className="mt-auto pt-4">
              <ValueGauge
                variant="full"
                actual={p.market_value_eur}
                predicted={p.predicted_value_eur}
                range={p.predicted_low_eur != null && p.predicted_high_eur != null ? [p.predicted_low_eur, p.predicted_high_eur] : null}
                level={p.interval_level}
              />
            </div>
          ) : null}
        </div>
      </div>
    </section>
  );
}

function ExplainPanel({ id }: { id: string }) {
  const exp = useApi(() => api.explain(id), [id]);
  return (
    <section className="panel p-5 lg:p-6" aria-labelledby="shap-title">
      <h2 id="shap-title" className="panel-title">რატომ ასეთი შეფასება?</h2>
      {exp.loading && (
        <div className="mt-3 space-y-2">
          <Skeleton className="h-5 w-3/4" />
          <Skeleton className="h-64 w-full" />
        </div>
      )}
      {exp.error && <ErrorState error={exp.error} onRetry={exp.reload} />}
      {exp.data && (
        <>
          <p className="mt-1.5 text-[15px] leading-6 text-ink max-w-3xl">{shapSummary(exp.data)}</p>
          <p className="hint mt-1 mb-4 max-w-3xl">
            თითოეული ზოლი აჩვენებს, რამდენით ცვლის ნიშანი შეფასებას საშუალო ფეხბურთელთან შედარებით (SHAP მნიშვნელობები, გადაყვანილი ევროში).{" "}
            {exp.data.model_scope === "out_of_fold"
              ? "ახსნილია ზუსტად ის მოდელი, რომლის შეფასებაც ზემოთაა: ჯვარედინი ვალიდაციის მოდელი, რომელსაც ეს ფეხბურთელი სწავლებისას არ უნახავს."
              : exp.data.model_scope === "full_model"
                ? "ეს ფეხბურთელი სწავლებაში არ მონაწილეობდა; ახსნილია საბოლოო მოდელის შეფასება."
                : ""}
          </p>
          <ShapChart exp={exp.data} />
        </>
      )}
    </section>
  );
}

function SimilarPanel({ id }: { id: string }) {
  const sim = useApi(() => api.similar(id, 5), [id]);
  return (
    <section className="panel" aria-labelledby="sim-title">
      <div className="px-5 pt-5 pb-3">
        <h2 id="sim-title" className="panel-title">მსგავსი ფეხბურთელები</h2>
        <p className="hint">იგივე პოზიცია, მსგავსი სტატისტიკა და ატრიბუტები</p>
      </div>
      {sim.loading && <LoadingBlock rows={5} />}
      {sim.error && <ErrorState error={sim.error} onRetry={sim.reload} />}
      {sim.data && sim.data.length === 0 && <EmptyState title="მსგავსი ფეხბურთელი ვერ მოიძებნა" />}
      {sim.data && sim.data.length > 0 && (
        <ul className="border-t border-line">
          {sim.data.map((s) => (
            <li key={s.player_id} className="border-b border-line last:border-0">
              <Link to={`/player/${s.player_id}`} className="flex items-center gap-3 px-5 py-2.5 hover:bg-paper/70 dark:hover:bg-fair-soft/60">
                <Avatar name={s.name} src={s.image_url} size={32} />
                <div className="min-w-0 flex-1">
                  <div className="text-[14px] font-semibold truncate">{s.name}</div>
                  <div className="text-[12.5px] text-ink-3 truncate">
                    {age(s.age)} წლის, {s.club_name}
                  </div>
                </div>
                <div className="text-right shrink-0">
                  <div className="text-[13.5px] tnum font-medium">{money(s.market_value_eur)}</div>
                  <div className="text-[12px] tnum text-ink-3">მსგავსება {Math.round(s.similarity * 100)}%</div>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

export function PlayerPage() {
  const { id = "" } = useParams();
  const res = useApi(() => api.player(id), [id]);
  useDocumentTitle(res.data?.name ?? "ფეხბურთელი");
  const p = res.data;

  return (
    <>
      <div className="flex items-center justify-between gap-3 mb-4">
        <Link to="/" className="inline-flex items-center gap-1.5 text-[13.5px] text-ink-2 hover:text-ink">
          <svg width="14" height="14" viewBox="0 0 14 14" aria-hidden="true">
            <path d="M9 2 4 7l5 5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
          ძიებაზე დაბრუნება
        </Link>
        {p && (
          <Link to={`/compare?a=${p.player_id}`} className="btn-outline h-9 text-[13.5px] hidden sm:inline-flex">
            შედარება სხვა ფეხბურთელთან
          </Link>
        )}
      </div>
      {res.loading && (
        <div className="space-y-4">
          <Skeleton className="h-60 w-full" />
          <Skeleton className="h-28 w-full" />
        </div>
      )}
      {res.error && (
        <div className="panel">
          <ErrorState error={res.error} onRetry={res.reload} notFoundText="ფეხბურთელი ვერ მოიძებნა" />
          {res.error.status === 404 && (
            <div className="text-center pb-10 -mt-6">
              <Link to="/" className="btn-primary">ძიების გვერდზე გადასვლა</Link>
            </div>
          )}
        </div>
      )}
      {p && (
        <div className="space-y-5">
          <Header p={p} />

          <section aria-label="ძირითადი სტატისტიკა" className="panel grid grid-cols-2 sm:grid-cols-4 lg:grid-cols-8 divide-x divide-y lg:divide-y-0 divide-line">
            <Stat label="მატჩები" value={num(p.appearances)} />
            <Stat label="წუთები" value={num(p.minutes)} />
            <Stat label="გოლები" value={num(p.goals)} />
            <Stat label="საგოლე პასები" value={num(p.assists)} />
            <Stat label="G+A 90 წუთზე" value={num(p.ga_per90, 2)} />
            <Stat label="წუთების წილი" value={p.minutes_share != null ? `${Math.round(p.minutes_share * 100)}%` : "—"} />
            <Stat label="ნაკრებში" value={num(p.international_caps)} sub="მატჩი" />
            <Stat label="პიკური ფასი" value={money(p.peak_market_value_eur)} />
          </section>

          <ExplainPanel id={id} />

          <div className="grid lg:grid-cols-[1fr_380px] gap-5">
            <section className="panel p-5 lg:p-6" aria-labelledby="hist-title">
              <h2 id="hist-title" className="panel-title">საბაზრო ღირებულების ისტორია</h2>
              <p className="hint mb-3">
                Transfermarkt-ის შეფასებები დროში; წყვეტილი ხაზი — მოდელის მიმდინარე შეფასება
                {p.predicted_low_eur != null && p.predicted_high_eur != null ? ", ფერადი ზოლი — მისი სანდოობის დიაპაზონი" : ""}
              </p>
              {p.valuation_history?.length ? (
                <HistoryChart
                  data={p.valuation_history}
                  predicted={p.predicted_value_eur ?? undefined}
                  range={p.predicted_low_eur != null && p.predicted_high_eur != null ? [p.predicted_low_eur, p.predicted_high_eur] : undefined}
                  level={p.interval_level}
                />
              ) : (
                <EmptyState title="ისტორიული შეფასებები არ არის" />
              )}
            </section>
            <div className="space-y-5">
              <section className="panel p-5" aria-labelledby="fc-title">
                <h2 id="fc-title" className="panel-title mb-3">EA FC ატრიბუტები</h2>
                <FcAttributes p={p} />
              </section>
            </div>
          </div>
          <SimilarPanel id={id} />
        </div>
      )}
    </>
  );
}
