import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { UndervaluedQuery } from "../api/types";
import { PageHeader } from "../components/Layout";
import { PlayerTable, TableLegend } from "../components/PlayerTable";
import { EmptyState, ErrorState, LoadingBlock } from "../components/States";
import { useApi, useDocumentTitle } from "../lib/hooks";
import { money } from "../lib/format";
import { POSITION_KA } from "../lib/labels";
import { useMeta } from "../lib/meta";

const AGE_PRESETS = [
  { v: "", label: "ნებისმიერი" },
  { v: "19", label: "U19" },
  { v: "21", label: "U21" },
  { v: "23", label: "U23" },
  { v: "27", label: "≤ 27" },
];
// Minimum actual value. The backend default is EUR 500k: below it a few hundred thousand euros
// of model error already read as "+1000 %", so the list would be dominated by EUR 25k players.
const VALUE_MIN_DEFAULT = "500000";
const VALUE_MIN_PRESETS = [
  { v: "0", label: "ნებისმიერი" },
  { v: "250000", label: money(250000) },
  { v: VALUE_MIN_DEFAULT, label: `${money(500000)} (ნაგულისხმევი)` },
  { v: "1000000", label: money(1000000) },
  { v: "5000000", label: money(5000000) },
];
const BUDGET_PRESETS = [
  { v: "", label: "შეზღუდვის გარეშე" },
  { v: "250000", label: money(250000) },
  { v: "500000", label: money(500000) },
  { v: "1000000", label: money(1000000) },
  { v: "5000000", label: money(5000000) },
  { v: "20000000", label: money(20000000) },
];

function Chips({ name, options, value, onChange }: { name: string; options: { v: string; label: string }[]; value: string; onChange: (v: string) => void }) {
  return (
    <div role="radiogroup" aria-label={name} className="flex flex-wrap gap-1.5">
      {options.map((o) => {
        const on = o.v === value;
        return (
          <button
            key={o.v || "any"}
            type="button"
            role="radio"
            aria-checked={on}
            onClick={() => onChange(o.v)}
            className={`h-9 px-3 rounded-md text-[13.5px] border transition-colors tnum ${
              on ? "bg-turf-800 border-turf-800 text-chalk font-semibold" : "bg-surface border-line-strong text-ink-2 hover:border-ink-3"
            }`}
          >
            {o.label}
          </button>
        );
      })}
    </div>
  );
}

export function UndervaluedPage() {
  useDocumentTitle("ნაკლებად შეფასებულები");
  const meta = useMeta();
  const [sp, setSp] = useSearchParams();
  const get = (k: string) => sp.get(k) ?? "";
  const set = (k: string, v: string) => {
    const n = new URLSearchParams(sp);
    if (v) n.set(k, v);
    else n.delete(k);
    setSp(n, { replace: true });
  };
  const q: UndervaluedQuery = { limit: 50 };
  if (get("position")) q.position = get("position");
  if (get("age_max")) q.age_max = get("age_max");
  if (get("budget_max")) q.budget_max = get("budget_max");
  if (get("league_id")) q.league_id = get("league_id");
  q.value_min = get("value_min") || VALUE_MIN_DEFAULT;
  if (get("low_minutes") === "1") q.include_low_minutes = "true";
  if (get("strong") === "1") q.strong_only = "true";
  const res = useApi(() => api.undervalued(q), [JSON.stringify(q)]);
  const positions = meta.data?.positions?.length ? meta.data.positions : Object.keys(POSITION_KA);

  return (
    <>
      <PageHeader
        title="ნაკლებად შეფასებული ფეხბურთელები"
        lead="ფეხბურთელები, რომელთა მოდელით შეფასებული ღირებულება ფაქტობრივს 20%-ზე მეტით აღემატება. ნაგულისხმევად ნაჩვენებია მხოლოდ ≥ 300 წუთის მქონე და ≥ €500 ათ. ღირებულების ფეხბურთელები: იაფ და ცოტა ნათამაშებ მოთამაშეებზე პროცენტული სხვაობა ძირითადად ხმაურია."
      />

      <section aria-label="სკაუტის ფილტრები" className="panel p-4 lg:p-5 mb-5 grid gap-5 lg:grid-cols-[1fr_1fr]">
        <div>
          <span className="field-label">მაქსიმალური ასაკი</span>
          <Chips name="მაქსიმალური ასაკი" options={AGE_PRESETS} value={get("age_max")} onChange={(v) => set("age_max", v)} />
        </div>
        <div>
          <span className="field-label">ბიუჯეტი (ფაქტობრივი ღირებულება მაქს.)</span>
          <Chips name="ბიუჯეტი" options={BUDGET_PRESETS} value={get("budget_max")} onChange={(v) => set("budget_max", v)} />
        </div>
        <div>
          <span className="field-label">პოზიცია</span>
          <Chips
            name="პოზიცია"
            options={[{ v: "", label: "ყველა" }, ...positions.map((p) => ({ v: p, label: POSITION_KA[p] ?? p }))]}
            value={get("position")}
            onChange={(v) => set("position", v)}
          />
        </div>
        <div>
          <span className="field-label">მინიმალური ფაქტობრივი ღირებულება</span>
          <Chips name="მინიმალური ღირებულება" options={VALUE_MIN_PRESETS} value={get("value_min") || VALUE_MIN_DEFAULT}
            onChange={(v) => set("value_min", v === VALUE_MIN_DEFAULT ? "" : v)} />
        </div>
        <div className="flex flex-col justify-end gap-3">
          <label className="inline-flex items-start gap-2.5 text-[13.5px] text-ink-2 cursor-pointer select-none max-w-md">
            <input
              type="checkbox"
              data-testid="strong-only"
              className="mt-0.5 h-4 w-4 accent-turf-800 dark:accent-[#63D485]"
              checked={get("strong") === "1"}
              onChange={(e) => set("strong", e.target.checked ? "1" : "")}
            />
            <span>
              მხოლოდ ძლიერი სიგნალი
              <span className="block text-[12px] text-ink-3">
                ფაქტობრივი ღირებულება მოდელის 80%-იანი სანდოობის დიაპაზონის ქვედა ზღვარზე დაბალია, ე.ი. სხვაობა მოდელის ჩვეულებრივ ცდომილებას აღემატება
              </span>
            </span>
          </label>
          <label className="inline-flex items-start gap-2.5 text-[13.5px] text-ink-2 cursor-pointer select-none max-w-md">
            <input
              type="checkbox"
              className="mt-0.5 h-4 w-4 accent-turf-800 dark:accent-[#63D485]"
              checked={get("low_minutes") === "1"}
              onChange={(e) => set("low_minutes", e.target.checked ? "1" : "")}
            />
            <span>
              ცოტა წუთის (&lt; 300) მქონე ფეხბურთელების ჩართვა
              <span className="block text-[12px] text-ink-3">მათი შეფასება ნაკლებად სანდოა: მოდელი მათზე არ გაწვრთნილა</span>
            </span>
          </label>
        </div>
        <div>
          <label className="field-label" htmlFor="u-league">ლიგა</label>
          <select id="u-league" className="input max-w-sm" value={get("league_id")} onChange={(e) => set("league_id", e.target.value)}>
            <option value="">ყველა ლიგა</option>
            {meta.data?.leagues.map((l) => (
              <option key={l.id} value={l.id}>{l.name}</option>
            ))}
          </select>
        </div>
      </section>

      <section className="panel" aria-live="polite" aria-busy={res.loading}>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 px-4 lg:px-5 py-3.5 border-b border-line">
          <h2 className="panel-title">
            {res.data ? `${res.data.length} კანდიდატი, დალაგებული სხვაობის მიხედვით` : "კანდიდატები"}
          </h2>
          <TableLegend />
        </div>
        {res.loading && !res.data && <LoadingBlock rows={8} />}
        {res.error && <ErrorState error={res.error} onRetry={res.reload} />}
        {res.data && res.data.length === 0 && !res.error && (
          <EmptyState
            title="ამ კრიტერიუმებით კანდიდატი ვერ მოიძებნა"
            action={
              <button className="btn-outline" onClick={() => setSp(new URLSearchParams(), { replace: true })}>
                ფილტრების გასუფთავება
              </button>
            }
          >
            გაზარდეთ ბიუჯეტი ან ასაკის ზღვარი, შეამცირეთ მინიმალური ღირებულება ან აირჩიეთ ყველა ლიგა.
          </EmptyState>
        )}
        {res.data && res.data.length > 0 && !res.error && (
          <div className={res.loading ? "opacity-60" : ""}>
            <PlayerTable items={res.data} caption="ნაკლებად შეფასებული ფეხბურთელები" />
          </div>
        )}
      </section>
    </>
  );
}
