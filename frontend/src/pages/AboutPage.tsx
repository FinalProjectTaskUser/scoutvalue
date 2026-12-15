import { useState } from "react";
import { PageHeader } from "../components/Layout";
import { ErrorState, LoadingBlock } from "../components/States";
import { money, num } from "../lib/format";
import { useDocumentTitle } from "../lib/hooks";
import { featureKa, MODEL_KA, VARIANT_KA } from "../lib/labels";
import { parseMetrics, useMeta, type MetricsJson } from "../lib/meta";

const STEPS: [string, string][] = [
  [
    "მონაცემები",
    "Transfermarkt-ის საჯარო მონაცემები (ფეხბურთელები, მატჩები, საბაზრო შეფასებების ისტორია) და EA SPORTS FC-ის ატრიბუტები. ორი წყარო ერთმანეთს უკავშირდება სახელის, დაბადების თარიღისა და კლუბის მიხედვით.",
  ],
  [
    "ნიშნები",
    "თითოეული ფეხბურთელისთვის ბოლო სეზონის მონაცემები: ასაკი, პოზიცია, ლიგის სიძლიერე, წუთები, გოლები და საგოლე გადაცემები 90 წუთზე, კონტრაქტის ვადა, ნაკრებში თამაშები, წინა პიკური ღირებულება და FC რეიტინგები.",
  ],
  [
    "მოდელები",
    "შედარებულია სამი მოდელი: წრფივი რეგრესია (საბაზისო), Random Forest და XGBoost. სამიზნე ცვლადი ლოგარითმულ შკალაზეა, რადგან ღირებულებები რამდენიმე რიგით განსხვავდება.",
  ],
  [
    "ვალიდაცია",
    "შემთხვევითი 80/20 დაყოფა, 5-ჯერადი ჯვარედინი ვალიდაცია და დროითი შემოწმება: მოდელი სწავლობს წინა სეზონებზე და ფასდება ბოლო სეზონზე.",
  ],
  [
    "პატიოსანი შეფასება ცხრილებში",
    "ბაზის თითოეული ფეხბურთელის შეფასება out-of-fold-ია: მას ითვლის ჯვარედინი ვალიდაციის ის მოდელი, რომელსაც ეს ფეხბურთელი სწავლებისას არ უნახავს. ამიტომ „ნაკლებად შეფასებული“ არ ნიშნავს დამახსოვრებულ ფასს. SHAP ახსნაც ზუსტად იმავე მოდელისაა, ასე რომ ზოლების ჯამი ცხრილის შეფასებას ემთხვევა. 300 წუთზე ნაკლები ფეხბურთელები სწავლებაში არ მონაწილეობენ და მათ საბოლოო მოდელი აფასებს.",
  ],
  [
    "ახსნა",
    "თითოეული შეფასება იშლება SHAP მნიშვნელობებად (TreeExplainer): რამდენით გაზარდა ან შეამცირა ფასი თითოეულმა ნიშანმა საშუალო ფეხბურთელთან შედარებით.",
  ],
  [
    "სტატუსი",
    "სხვაობა = (შეფასება − ფაქტობრივი) / ფაქტობრივი × 100. +20%-ზე მეტი: ნაკლებად შეფასებული; −20%-ზე ნაკლები: ზედმეტად შეფასებული; სხვა შემთხვევაში სამართლიანი ფასი.",
  ],
];

const MODEL_ORDER = ["linear", "random_forest", "xgboost"];
type Variant = "full" | "stats_only";

/** Top features by XGBoost gain share, e.g. "წინა საბაზრო ღირებულება 52%". */
function topFeatures(m: MetricsJson, variant: Variant, n = 4): [string, number][] {
  const gain = m.feature_importance_gain?.[variant] ?? {};
  return Object.entries(gain).sort((a, b) => b[1] - a[1]).slice(0, n);
}

function MetricsTable({ m, variant }: { m: MetricsJson; variant: Variant }) {
  const res = m.results?.[variant] ?? {};
  const models = MODEL_ORDER.filter((k) => res[k]);
  const maxMae = Math.max(1, ...models.map((k) => res[k].cv5.mae_eur.mean));
  const best = m.best_model;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-[14px] min-w-[760px]">
        <caption className="sr-only">მოდელების მეტრიკები: {VARIANT_KA[variant].title}</caption>
        <thead>
          <tr className="border-y border-line text-[12.5px] text-ink-3">
            <th scope="col" className="px-5 lg:px-6 py-2.5 text-left font-medium">მოდელი</th>
            <th scope="col" className="px-3 py-2.5 text-right font-medium">R² ლოგ. (CV)</th>
            <th scope="col" className="px-3 py-2.5 text-left font-medium w-[30%]">MAE, € (CV)</th>
            <th scope="col" className="px-3 py-2.5 text-right font-medium">მედიანური % შეცდომა (CV)</th>
            <th scope="col" className="px-3 py-2.5 text-right font-medium">R² ლოგ. (დროითი)</th>
            <th scope="col" className="px-5 lg:px-6 py-2.5 text-right font-medium">MAE (დროითი)</th>
          </tr>
        </thead>
        <tbody>
          {models.map((k) => {
            const r = res[k];
            const isBest = k === best;
            return (
              <tr key={k} className={`border-b border-line last:border-0 ${isBest ? "bg-model-soft/50" : ""}`}>
                <th scope="row" className="px-5 lg:px-6 py-3 text-left font-semibold whitespace-nowrap">
                  {MODEL_KA[k] ?? k}
                  {isBest && <span className="ml-2 text-[12px] font-medium text-model bg-surface border border-model/30 rounded-full px-2 py-0.5">გამოყენებული</span>}
                </th>
                <td className="px-3 py-3 text-right tnum whitespace-nowrap">
                  {r.cv5.r2_log.mean.toFixed(3)} <span className="text-ink-3 text-[12.5px]">± {r.cv5.r2_log.std.toFixed(3)}</span>
                </td>
                <td className="px-3 py-3">
                  <div className="flex items-center gap-3">
                    <div className="flex-1 h-2 rounded-full bg-fair-soft overflow-hidden" aria-hidden="true">
                      <div className={`h-full rounded-full ${isBest ? "bg-model" : "bg-ink-3"}`} style={{ width: `${(r.cv5.mae_eur.mean / maxMae) * 100}%` }} />
                    </div>
                    <span className="tnum w-[84px] text-right">{money(r.cv5.mae_eur.mean)}</span>
                  </div>
                </td>
                <td className="px-3 py-3 text-right tnum">{num(r.cv5.median_ape_pct.mean, 1)}%</td>
                <td className="px-3 py-3 text-right tnum">{r.temporal.r2_log.toFixed(3)}</td>
                <td className="px-5 lg:px-6 py-3 text-right tnum">{money(r.temporal.mae_eur)}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function VariantCard({ m, variant }: { m: MetricsJson; variant: Variant }) {
  const best = m.best_model ?? "xgboost";
  const r = m.results?.[variant]?.[best];
  const naive = m.results?.naive_prev_value?.random_split;
  const feats = topFeatures(m, variant);
  return (
    <article className="panel p-5 lg:p-6" data-testid={`variant-${variant}`}>
      <h3 className="text-[16px] font-semibold">{VARIANT_KA[variant].title}</h3>
      <p className="text-[12.5px] text-ink-3 mt-0.5">
        {variant === "full" ? "გამოიყენება ბაზის ყველა ფეხბურთელისთვის" : "გამოიყენება კალკულატორში ახალი ფეხბურთელისთვის"}
      </p>
      {r && (
        <dl className="grid grid-cols-2 gap-3 mt-4">
          <div>
            <dt className="text-[12.5px] text-ink-3">R² (ლოგ. შკალა, CV)</dt>
            <dd className="figure text-[26px]">{r.cv5.r2_log.mean.toFixed(3)}</dd>
          </div>
          <div>
            <dt className="text-[12.5px] text-ink-3">ტიპური ცდომილება (მედიანა)</dt>
            <dd className="figure text-[26px]">±{num(r.cv5.median_ape_pct.mean, 0)}%</dd>
          </div>
        </dl>
      )}
      <p className="text-[14px] leading-6 text-ink-2 mt-3">
        {variant === "full"
          ? "იყენებს ფასის ისტორიას: წინა ღირებულებას (≥ 6 თვით ადრე) და ისტორიულ მაქსიმუმს. საბაზრო ფასი ძლიერ არის დამოკიდებული წინა ფასზე, ამიტომ ეს ნიშნები დომინირებს."
          : "ფასის ისტორიას არ იყენებს: მხოლოდ ასაკი, პოზიცია, ლიგის სიძლიერე, სეზონის სტატისტიკა, კონტრაქტი და EA FC ატრიბუტები. ნაკლებად ზუსტია, მაგრამ მუშაობს ფეხბურთელზე, რომლის ფასიც არავის შეუფასებია."}
      </p>
      {feats.length > 0 && (
        <div className="mt-3">
          <div className="text-[12.5px] text-ink-3 mb-1.5">ყველაზე მნიშვნელოვანი ნიშნები (XGBoost gain-ის წილი)</div>
          <ul className="space-y-1.5">
            {feats.map(([f, share]) => (
              <li key={f} className="grid grid-cols-[1fr_110px_44px] items-center gap-3 text-[13px]">
                <span className="truncate">{featureKa(f)}</span>
                <span className="h-2 rounded-full bg-model-soft overflow-hidden" aria-hidden="true">
                  <span className="block h-full rounded-full bg-model" style={{ width: `${Math.min(100, share * 100 / 0.6)}%` }} />
                </span>
                <span className="tnum text-right font-medium">{Math.round(share * 100)}%</span>
              </li>
            ))}
          </ul>
        </div>
      )}
      {variant === "full" && r && naive && (
        <p className="text-[13px] leading-5 text-ink-3 mt-3">
          ისტორიაზე დამოკიდებულების მიუხედავად, მოდელი აჯობებს მარტივ წესს „ფასი არ შეიცვლება“: R² ლოგ. {r.random_split.r2_log.toFixed(3)} vs {naive.r2_log.toFixed(3)},
          მედიანური შეცდომა {num(r.random_split.median_ape_pct, 0)}% vs {num(naive.median_ape_pct, 0)}%. შეზღუდვა: მოულოდნელ „აფეთქებას“ ისტორია ვერ ეწევა,
          ამიტომ ასეთი ფეხბურთელი შეიძლება ზედმეტად შეფასებულად გამოჩნდეს.
        </p>
      )}
    </article>
  );
}

export function AboutPage() {
  useDocumentTitle("მოდელის შესახებ");
  const meta = useMeta();
  const m = parseMetrics(meta.data?.metrics);
  const [variant, setVariant] = useState<Variant>("full");

  return (
    <>
      <PageHeader
        title="მოდელის შესახებ"
        lead="როგორ ითვლის ScoutValue ფეხბურთელის ღირებულებას და რამდენად ზუსტია შეფასება."
      />

      <aside role="note" className="rounded-lg border border-turf-700/30 dark:border-turf-600/40 bg-turf-900 text-chalk p-5 lg:p-6 mb-6 max-w-4xl">
        <p className="text-[16px] font-semibold">შეფასება სტატისტიკური ორიენტირია, არა ოფიციალური ფასი</p>
        <p className="text-[14px] leading-6 text-chalk/80 mt-1.5">
          მოდელი სწავლობს ისტორიულ მონაცემებზე და ვერ ითვალისწინებს ტრავმებს, აგენტის მოლაპარაკებებს, კლუბის ფინანსურ მდგომარეობას თუ
          ფეხბურთელის პირად გარემოებებს. გამოიყენეთ შეფასება სკაუტინგის პირველად ფილტრად და გადაწყვეტილება მიიღეთ ვიდეო ანალიზისა და
          დაკვირვების შემდეგ.
        </p>
      </aside>

      {meta.loading && <LoadingBlock rows={3} />}
      {meta.error && <div className="panel mb-6"><ErrorState error={meta.error} onRetry={meta.reload} /></div>}
      {meta.data && !m && <p className="panel p-6 mb-6 hint">მეტრიკები ჯერ არ არის ხელმისაწვდომი (metrics.json ცარიელია).</p>}

      {m && (
        <>
          <section aria-labelledby="variants-title" className="mb-6">
            <h2 id="variants-title" className="display text-[28px] mb-1">მოდელის ორი ვარიანტი</h2>
            <p className="hint mb-4 max-w-3xl">
              ორივე ვარიანტი XGBoost-ია და ერთნაირად არის დამუშავებული; განსხვავდება მხოლოდ ის, ჩანს თუ არა მოდელისთვის ფეხბურთელის ფასის ისტორია.
              {m.dataset && ` სასწავლო ნაკრები: ${num(m.dataset.n_train)} ფეხბურთელი (≥ ${m.dataset.min_minutes} წუთი), აპლიკაციაში სულ ${num(m.dataset.n_players_app)}, სეზონი ${m.dataset.latest_season}/${String(m.dataset.latest_season + 1).slice(-2)}.`}
            </p>
            <div className="grid lg:grid-cols-2 gap-5">
              <VariantCard m={m} variant="full" />
              <VariantCard m={m} variant="stats_only" />
            </div>
          </section>

          <section className="panel mb-6" aria-labelledby="metrics-title">
            <div className="px-5 lg:px-6 pt-5 pb-3 flex flex-col md:flex-row md:items-end justify-between gap-3">
              <div>
                <h2 id="metrics-title" className="panel-title">სამი მოდელის შედარება</h2>
                <p className="hint">
                  CV = 5-ჯერადი ჯვარედინი ვალიდაცია (საშუალო ± სტ. გადახრა); დროითი = სწავლა წინა სეზონებზე, ტესტი ბოლო სეზონზე.
                  MAE ევროშია (რაც ნაკლებია, მით უკეთესი); R² ახლოს 1-თან ნიშნავს უკეთეს ახსნას.
                </p>
              </div>
              <div role="radiogroup" aria-label="მოდელის ვარიანტი" className="inline-flex shrink-0 rounded-md border border-line-strong p-0.5 bg-paper">
                {(["full", "stats_only"] as const).map((v) => (
                  <button key={v} type="button" role="radio" aria-checked={variant === v} onClick={() => setVariant(v)}
                    className={`h-8 px-3 rounded text-[13px] whitespace-nowrap ${variant === v ? "bg-surface dark:bg-fair-soft shadow-sm font-semibold text-ink" : "text-ink-2"}`}>
                    {v === "full" ? "სრული მოდელი" : "მხოლოდ სტატისტიკა"}
                  </button>
                ))}
              </div>
            </div>
            <MetricsTable m={m} variant={variant} />
            {m.selection_rule && (
              <p className="border-t border-line px-5 lg:px-6 py-3 text-[12.5px] text-ink-3">
                შერჩევის წესი: ყველაზე მაღალი საშუალო R² (ლოგ. შკალა) 5-ჯერად ჯვარედინ ვალიდაციაზე, სრული ვარიანტი.
              </p>
            )}
          </section>
        </>
      )}

      <section aria-labelledby="method-title" className="max-w-4xl">
        <h2 id="method-title" className="display text-[28px] mb-4">მეთოდი</h2>
        <ol className="space-y-0 border-l-2 border-line ml-3">
          {STEPS.map(([t, d], i) => (
            <li key={t} className="relative pl-7 pb-6 last:pb-0">
              <span className="absolute -left-[13px] top-0 w-6 h-6 rounded-full bg-surface border-2 border-turf-700 text-[12px] font-bold text-turf-800 dark:border-[#3E9A6C] dark:text-[#7FD49B] flex items-center justify-center tnum" aria-hidden="true">
                {i + 1}
              </span>
              <h3 className="text-[15.5px] font-semibold leading-6">{t}</h3>
              <p className="text-[14.5px] leading-6 text-ink-2 mt-0.5 max-w-[68ch]">{d}</p>
            </li>
          ))}
        </ol>
      </section>
    </>
  );
}
