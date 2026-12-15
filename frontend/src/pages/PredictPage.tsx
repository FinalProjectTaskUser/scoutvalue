import { useEffect, useRef, useState } from "react";
import { api, ApiError } from "../api/client";
import type { PredictResponse } from "../api/types";
import { PageHeader } from "../components/Layout";
import { ShapChart, shapSummary } from "../components/ShapChart";
import { IntervalRange, IntervalSignal } from "../components/IntervalRange";
import { ErrorState } from "../components/States";
import { StatusBadge } from "../components/StatusBadge";
import { ValueGauge } from "../components/ValueGauge";
import { money, pct } from "../lib/format";
import { useDocumentTitle } from "../lib/hooks";
import { POSITION_KA, SUB_POSITION_KA, VARIANT_KA } from "../lib/labels";
import { useMeta } from "../lib/meta";
import { validate, type Errors, type FormValues } from "../lib/validation";


const SUBS: Record<string, string[]> = {
  Goalkeeper: ["Goalkeeper"],
  Defender: ["Centre-Back", "Left-Back", "Right-Back"],
  Midfield: ["Defensive Midfield", "Central Midfield", "Attacking Midfield", "Left Midfield", "Right Midfield"],
  Attack: ["Centre-Forward", "Second Striker", "Left Winger", "Right Winger"],
};

const EXAMPLE: FormValues = {
  age: "21",
  position: "Attack",
  sub_position: "Left Winger",
  league_id: "", // set to the weakest training league once /meta has loaded
  league_strength: "",
  minutes: "2350",
  appearances: "30",
  goals: "11",
  assists: "6",
  height_cm: "178",
  foot: "right",
  contract_months_left: "18",
  international_caps: "3",
  market_value_eur: "0.6",
};

const FC_FIELDS: [string, string][] = [
  ["fc_overall", "საერთო რეიტინგი"],
  ["fc_potential", "პოტენციალი"],
  ["fc_pace", "სისწრაფე"],
  ["fc_shooting", "დარტყმა"],
  ["fc_passing", "პასი"],
  ["fc_dribbling", "დრიბლინგი"],
  ["fc_defending", "დაცვა"],
  ["fc_physic", "ფიზიკა"],
];

function Field({
  name,
  label,
  values,
  errors,
  onChange,
  hint,
  suffix,
  inputMode = "decimal",
}: {
  name: string;
  label: string;
  values: FormValues;
  errors: Errors;
  onChange: (k: string, v: string) => void;
  hint?: string;
  suffix?: string;
  inputMode?: "decimal" | "numeric";
}) {
  const err = errors[name];
  const id = `f-${name}`;
  return (
    <div>
      <label htmlFor={id} className="field-label">{label}</label>
      <div className="relative">
        <input
          id={id}
          name={name}
          className={`input tnum ${suffix ? "pr-12" : ""}`}
          inputMode={inputMode}
          autoComplete="off"
          value={values[name] ?? ""}
          onChange={(e) => onChange(name, e.target.value)}
          aria-invalid={!!err}
          aria-describedby={err ? `${id}-err` : hint ? `${id}-hint` : undefined}
        />
        {suffix && <span className="absolute right-3 top-1/2 -translate-y-1/2 text-[13px] text-ink-3 pointer-events-none">{suffix}</span>}
      </div>
      {err ? (
        <p id={`${id}-err`} className="mt-1 text-[12.5px] leading-4 text-over">{err}</p>
      ) : hint ? (
        <p id={`${id}-hint`} className="mt-1 text-[12px] leading-4 text-ink-3">{hint}</p>
      ) : null}
    </div>
  );
}

export function PredictPage() {
  useDocumentTitle("კალკულატორი");
  const meta = useMeta();
  // leagues the model was trained on, strongest first, with their strength (EUR million)
  const strengths = meta.data?.league_strengths?.length
    ? meta.data.league_strengths
    : (meta.data?.leagues ?? []).map((l) => ({ ...l, league_strength: NaN }));
  const lsRange = meta.data?.league_strength_range ?? null;
  const weakest = strengths.length ? strengths[strengths.length - 1] : undefined;
  const [values, setValues] = useState<FormValues>(() => ({ ...EXAMPLE }));
  const [leagueMode, setLeagueMode] = useState<"list" | "custom">("list");
  const [errors, setErrors] = useState<Errors>({});
  const [formError, setFormError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [result, setResult] = useState<PredictResponse | null>(null);
  const [netError, setNetError] = useState<ApiError | null>(null);
  const [fcOpen, setFcOpen] = useState(false);
  const resultRef = useRef<HTMLDivElement>(null);

  // Georgia's Erovnuli Liga is not in the training data: the example player defaults to the
  // weakest league the model knows, which is the closest honest stand-in.
  const defaultLeague = weakest?.id;
  useEffect(() => {
    if (defaultLeague) setValues((s) => (s.league_id ? s : { ...s, league_id: defaultLeague }));
  }, [defaultLeague]);
  const leagueValue = values.league_id;

  const onChange = (k: string, v: string) => {
    setValues((s) => {
      const n = { ...s, [k]: v };
      if (k === "position" && !SUBS[v]?.includes(s.sub_position)) n.sub_position = "";
      return n;
    });
    if (errors[k]) setErrors((e) => ({ ...e, [k]: "" }));
  };

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);
    setNetError(null);
    const { errors: errs, input } = validate({ ...values, league_id: leagueValue }, leagueMode, lsRange);
    setErrors(errs);
    if (Object.keys(errs).some((k) => k.startsWith("fc_"))) setFcOpen(true);
    if (!input) {
      setFormError("შეასწორეთ მონიშნული ველები.");
      const first = Object.keys(errs)[0];
      setTimeout(() => document.getElementById(`f-${first}`)?.focus(), 0);
      return;
    }
    setSubmitting(true);
    try {
      const r = await api.predict(input);
      setResult(r);
      requestAnimationFrame(() => resultRef.current?.scrollIntoView({ behavior: "smooth", block: "start" }));
    } catch (err) {
      const ae = err as ApiError;
      if (ae.kind === "network") setNetError(ae);
      else if (ae.status === 422) {
        const fe = { ...ae.fieldErrors };
        const general = fe._form;
        delete fe._form;
        setErrors(fe);
        if (Object.keys(fe).some((k) => k.startsWith("fc_"))) setFcOpen(true);
        setFormError(general ?? ae.message ?? "შეყვანილი მონაცემები არასწორია.");
      } else setNetError(ae);
    } finally {
      setSubmitting(false);
    }
  };

  const f = { values, errors, onChange };
  const positions = meta.data?.positions?.length ? meta.data.positions : Object.keys(POSITION_KA);

  return (
    <>
      <PageHeader
        title="ღირებულების კალკულატორი"
        lead="შეიყვანეთ ფეხბურთელის მონაცემები, მაგალითად მოთამაშის, რომელიც ბაზაში არ არის. მოდელი დაითვლის სავარაუდო საბაზრო ღირებულებას და აგიხსნით, რა განაპირობებს მას."
      />
      <form noValidate onSubmit={submit} className="grid xl:grid-cols-[1fr_380px] gap-5 items-start">
        <div className="space-y-5">
          <fieldset className="panel p-5 lg:p-6">
            <legend className="sr-only">ძირითადი მონაცემები</legend>
            <h2 className="panel-title mb-4">სეზონის მონაცემები</h2>
            <div className="grid sm:grid-cols-[120px_1fr_1fr] gap-4 mb-4">
              <Field name="age" label="ასაკი *" suffix="წელი" hint="15–45" {...f} />
              <div>
                <label htmlFor="f-position" className="field-label">პოზიცია *</label>
                <select id="f-position" className="input" value={values.position} onChange={(e) => onChange("position", e.target.value)} aria-invalid={!!errors.position}>
                  <option value="">აირჩიეთ</option>
                  {positions.map((p) => <option key={p} value={p}>{POSITION_KA[p] ?? p}</option>)}
                </select>
                {errors.position && <p className="mt-1 text-[12.5px] text-over">{errors.position}</p>}
              </div>
              <div>
                <label htmlFor="f-sub_position" className="field-label">ზუსტი პოზიცია</label>
                <select id="f-sub_position" className="input" value={values.sub_position} onChange={(e) => onChange("sub_position", e.target.value)} disabled={!values.position}>
                  <option value="">არ არის მითითებული</option>
                  {(SUBS[values.position] ?? []).map((s) => <option key={s} value={s}>{SUB_POSITION_KA[s] ?? s}</option>)}
                </select>
              </div>
            </div>
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">

              <div className="sm:col-span-2 lg:col-span-4">
                <span className="field-label">ლიგა *</span>
                <div role="radiogroup" aria-label="ლიგის მითითების ხერხი" className="inline-flex rounded-md border border-line-strong p-0.5 mb-2 bg-paper">
                  {(["list", "custom"] as const).map((m) => (
                    <button key={m} type="button" role="radio" aria-checked={leagueMode === m} onClick={() => setLeagueMode(m)}
                      className={`h-8 px-3 rounded text-[13px] ${leagueMode === m ? "bg-surface dark:bg-fair-soft shadow-sm font-semibold text-ink" : "text-ink-2"}`}>
                      {m === "list" ? "სიიდან" : "სიძლიერის მითითება"}
                    </button>
                  ))}
                </div>
                {leagueMode === "list" ? (
                  <div className="max-w-md">
                    <select id="f-league_id" className="input" value={leagueValue} onChange={(e) => onChange("league_id", e.target.value)} aria-invalid={!!errors.league_id}>
                      <option value="">აირჩიეთ ლიგა</option>
                      {strengths.map((l) => (
                        <option key={l.id} value={l.id}>
                          {l.name}{Number.isFinite(l.league_strength) ? ` (სიძლიერე ${l.league_strength})` : ""}
                        </option>
                      ))}
                    </select>
                    {errors.league_id && <p className="mt-1 text-[12.5px] text-over">{errors.league_id}</p>}
                  </div>
                ) : (
                  <div className="max-w-md">
                    <Field
                      name="league_strength"
                      label="ლიგის სიძლიერე (მლნ €)"
                      hint={lsRange ? `${lsRange[0]}–${lsRange[1]}: ლიგის მოთამაშეების მედიანური ფასი, მლნ €` : "ლიგის მოთამაშეების მედიანური ფასი, მლნ €"}
                      {...f}
                    />
                  </div>
                )}
                <p className="mt-2 max-w-2xl rounded-md bg-paper border border-line px-3 py-2 text-[12.5px] leading-5 text-ink-2" data-testid="league-note">
                  მოდელი გაწვრთნილია 14 ევროპული ლიგის მონაცემებზე; საქართველოს ეროვნული ლიგა მათ შორის არ არის.
                  ლიგის სიძლიერე = ლიგის ფეხბურთელების მედიანური საბაზრო ფასი
                  {lsRange ? ` (სასწავლო დიაპაზონი ${lsRange[0]}–${lsRange[1]} მლნ €)` : ""}.
                  {weakest ? ` ყველაზე სუსტზე (${weakest.name}, ${weakest.league_strength}) სუსტი ლიგა ექსტრაპოლაციაა: ` : " ყველაზე სუსტ სასწავლო ლიგაზე სუსტი ლიგა ექსტრაპოლაციაა: "}
                  ხის მოდელი ასეთ ლიგას ყველაზე სუსტი ლიგის ტოლად აფასებს, ამიტომ ეროვნული ლიგის მოთამაშისთვის შედეგი წაიკითხეთ როგორც ზედა ზღვარი.
                </p>
              </div>

              <Field name="appearances" label="მატჩები *" inputMode="numeric" hint="0–80" {...f} />
              <Field name="minutes" label="წუთები *" inputMode="numeric" hint="მატჩები × 120-მდე" {...f} />
              <Field name="goals" label="გოლები *" inputMode="numeric" {...f} />
              <Field name="assists" label="საგოლე პასები *" inputMode="numeric" {...f} />
            </div>
          </fieldset>

          <fieldset className="panel p-5 lg:p-6">
            <legend className="sr-only">დამატებითი მონაცემები</legend>
            <h2 className="panel-title">დამატებითი მონაცემები</h2>
            <p className="hint mb-4">არასავალდებულოა, მაგრამ აზუსტებს შეფასებას.</p>
            <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
              <Field name="height_cm" label="სიმაღლე" suffix="სმ" inputMode="numeric" {...f} />
              <div>
                <label htmlFor="f-foot" className="field-label">წამყვანი ფეხი</label>
                <select id="f-foot" className="input" value={values.foot} onChange={(e) => onChange("foot", e.target.value)}>
                  <option value="">არ არის მითითებული</option>
                  <option value="right">მარჯვენა</option>
                  <option value="left">მარცხენა</option>
                  <option value="both">ორივე</option>
                </select>
              </div>
              <Field name="contract_months_left" label="კონტრაქტი" suffix="თვე" inputMode="numeric" {...f} />
              <Field name="international_caps" label="მატჩები ნაკრებში" inputMode="numeric" {...f} />
              <Field name="yellow_cards" label="ყვითელი ბარათები" inputMode="numeric" {...f} />
              <Field name="red_cards" label="წითელი ბარათები" inputMode="numeric" {...f} />
              <Field name="prev_value_eur" label="წინა ფასი" suffix="მლნ €" hint="≥ 6 თვის წინ; ჩართავს სრულ მოდელს" {...f} />
              <Field name="peak_market_value_eur" label="პიკური ფასი" suffix="მლნ €" hint="ჩართავს სრულ მოდელს" {...f} />
              <Field name="market_value_eur" label="ფაქტობრივი ფასი" suffix="მლნ €" hint="შედარებისთვის, მაგ. 0.6" {...f} />
            </div>

            <div className="mt-5 border-t border-line pt-4">
              <button type="button" className="flex items-center gap-2 text-[14px] font-semibold text-ink" aria-expanded={fcOpen} aria-controls="fc-block" onClick={() => setFcOpen((o) => !o)}>
                <svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true" className={`transition-transform ${fcOpen ? "rotate-90" : ""}`}>
                  <path d="M4 2l4 4-4 4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
                </svg>
                EA FC ატრიბუტები
                <span className="font-normal text-ink-3 text-[13px]">არასავალდებულო, 1–99</span>
              </button>
              {fcOpen && <div id="fc-block" className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4 mt-4">
                {FC_FIELDS.map(([k, l]) => <Field key={k} name={k} label={l} inputMode="numeric" {...f} />)}
              </div>}
            </div>
          </fieldset>
        </div>

        <div className="xl:sticky xl:top-6 space-y-4">
          <div className="panel p-5">
            <h2 className="panel-title">შეფასება</h2>
            <p className="hint mb-4">ველები * სავალდებულოა. მონაცემები მოწმდება სერვერზე გაგზავნამდე.</p>
            {formError && (
              <div role="alert" className="mb-3 rounded-md bg-over-soft text-over px-3 py-2 text-[13.5px] leading-5">{formError}</div>
            )}
            <button type="submit" className="btn-primary w-full h-11" disabled={submitting}>
              {submitting ? "ითვლება…" : "ღირებულების შეფასება"}
            </button>
            <button type="button" className="btn-ghost w-full mt-2 h-9 text-[13px]" onClick={() => { setValues({ ...EXAMPLE, league_id: defaultLeague ?? "" }); setErrors({}); setFormError(null); }}>
              მაგალითის აღდგენა
            </button>
          </div>
          {netError && <div className="panel"><ErrorState error={netError} /></div>}
          {result && (
            <div className="panel p-5" aria-live="polite">
              <div className="text-[12.5px] text-ink-3">მოდელის შეფასება</div>
              <div className="figure text-[44px] leading-[1.1] text-model">{money(result.predicted_value_eur)}</div>
              <IntervalRange
                low={result.predicted_low_eur}
                high={result.predicted_high_eur}
                level={result.interval_level}
                layout="inline"
                className="mt-1 text-[13.5px]"
              />
              {result.model_variant && VARIANT_KA[result.model_variant] && (
                <div className="mt-2 text-[12.5px] leading-5 text-ink-2" data-testid="model-variant">
                  <span className="font-semibold text-ink">{VARIANT_KA[result.model_variant].title}</span>
                  {result.league_strength != null && <span className="text-ink-3"> · ლიგის სიძლიერე {result.league_strength}</span>}
                  <p className="text-ink-3 mt-0.5">{VARIANT_KA[result.model_variant].note}</p>
                </div>
              )}
              {result.market_value_eur != null && result.diff_pct != null && (
                <>
                  <div className="flex items-center gap-2 mt-2 flex-wrap">
                    <StatusBadge status={result.status} />
                    <span className="text-[13.5px] text-ink-2 tnum">
                      {pct(result.diff_pct, 1)} ფაქტობრივთან ({money(result.market_value_eur)})
                    </span>
                  </div>
                  <IntervalSignal
                    actual={result.market_value_eur}
                    low={result.predicted_low_eur}
                    high={result.predicted_high_eur}
                    status={result.status}
                  />
                  <div className="mt-3">
                    <ValueGauge
                      variant="full"
                      actual={result.market_value_eur}
                      predicted={result.predicted_value_eur}
                      range={result.predicted_low_eur != null && result.predicted_high_eur != null ? [result.predicted_low_eur, result.predicted_high_eur] : null}
                      level={result.interval_level}
                    />
                  </div>
                </>
              )}
            </div>
          )}
        </div>
      </form>

      {result?.explanation && (
        <section ref={resultRef} className="panel p-5 lg:p-6 mt-5 scroll-mt-6" aria-labelledby="calc-shap">
          <h2 id="calc-shap" className="panel-title">რა განაპირობებს შეფასებას</h2>
          <p className="mt-1.5 text-[15px] leading-6 max-w-3xl">{shapSummary(result.explanation)}</p>
          <div className="mt-4">
            <ShapChart exp={result.explanation} />
          </div>
        </section>
      )}
    </>
  );
}
