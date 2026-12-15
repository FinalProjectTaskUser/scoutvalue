import { levelPct, money, moneyRange, pct } from "../lib/format";

/**
 * Signature mark: actual value (ink ring) and model estimate (blue dot) on a log scale,
 * with the ±20% "fair price" band drawn around the actual value and (full variant, when
 * known) the model's prediction interval as a blue capsule around the estimate.
 */
interface Props {
  actual: number;
  predicted: number;
  /** domain on log scale; defaults to a window around the two values */
  domain?: [number, number];
  variant?: "mini" | "full";
  /** prediction interval [low, high] of the estimate (full variant only) */
  range?: [number, number] | null;
  /** nominal level of the interval, e.g. 0.8 */
  level?: number | null;
}

export function ValueGauge({ actual, predicted, domain, variant = "mini", range, level }: Props) {
  const band = variant === "full" && range && range[0] > 0 && range[1] > range[0] ? range : null;
  const pad = band ? 1.35 : 1.6;
  const lo = Math.max(1, Math.min(actual * 0.8, predicted, band?.[0] ?? Infinity) / pad);
  const hi = Math.max(actual * 1.2, predicted, band?.[1] ?? 0) * pad;
  const [d0, d1] = domain ?? [lo, hi];
  const L0 = Math.log(d0), L1 = Math.log(d1);
  const x = (v: number) => Math.min(100, Math.max(0, ((Math.log(Math.max(v, 1)) - L0) / (L1 - L0)) * 100));
  const xa = x(actual), xp = x(predicted), b0 = x(actual * 0.8), b1 = x(actual * 1.2);
  const diff = ((predicted - actual) / actual) * 100;
  const up = predicted >= actual;
  const label =
    `ფაქტობრივი ${money(actual)}, მოდელის შეფასება ${money(predicted)} (${pct(diff)})` +
    (band ? `, სანდოობის დიაპაზონი (${levelPct(level)}) ${moneyRange(band[0], band[1])}` : "");
  const r0 = band ? x(band[0]) : 0, r1 = band ? x(band[1]) : 0;

  if (variant === "mini") {
    return (
      <div className="relative w-[112px] h-4 shrink-0" role="img" aria-label={label}>
        <div className="absolute left-0 right-0 top-[7.5px] h-px bg-line" />
        <div className="absolute top-[3px] h-[10px] rounded-sm bg-fair-soft" style={{ left: `${b0}%`, width: `${b1 - b0}%` }} />
        <div className="absolute top-[7px] h-[2px]" style={{ left: `${Math.min(xa, xp)}%`, width: `${Math.abs(xp - xa)}%`, background: up ? "rgb(var(--model))" : "rgb(var(--over))" }} />
        <div className="absolute top-[3px] -ml-[5px] w-[10px] h-[10px] rounded-full bg-surface border-2 border-ink" style={{ left: `${xa}%` }} />
        <div className="absolute top-[3px] -ml-[5px] w-[10px] h-[10px] rounded-full bg-model ring-2 ring-surface" style={{ left: `${xp}%` }} />
      </div>
    );
  }

  return (
    <figure className="w-full" aria-label={label}>
      <div className="relative h-16">
        {/* track */}
        <div className="absolute left-0 right-0 top-8 h-px bg-line-strong" />
        {/* fair band */}
        <div className="absolute top-[22px] h-5 rounded bg-fair-soft border border-line" style={{ left: `${b0}%`, width: `${b1 - b0}%` }} title="±20% — სამართლიანი ფასის დიაპაზონი" />
        {/* prediction interval of the model estimate */}
        {band && (
          <div
            data-testid="gauge-interval"
            className="absolute top-[27px] h-[10px] rounded-full bg-model/20 border border-model/60"
            style={{ left: `${r0}%`, width: `${r1 - r0}%` }}
            title={`სანდოობის დიაპაზონი (${levelPct(level)}): ${moneyRange(band[0], band[1])}`}
          />
        )}
        {/* connector */}
        <div className="absolute top-[31px] h-[2px]" style={{ left: `${Math.min(xa, xp)}%`, width: `${Math.abs(xp - xa)}%`, background: up ? "rgb(var(--model))" : "rgb(var(--over))" }} />
        {/* actual marker */}
        <div className="absolute top-[24px] -ml-2 w-4 h-4 rounded-full bg-surface border-[3px] border-ink" style={{ left: `${xa}%` }} />
        {/* predicted marker */}
        <div className="absolute top-[24px] -ml-2 w-4 h-4 rounded-full bg-model ring-2 ring-surface" style={{ left: `${xp}%` }} />
        {/* labels */}
        <div className="absolute top-0 text-[12px] text-ink-2 whitespace-nowrap -translate-x-1/2" style={{ left: `${xa}%` }}>
          ფაქტობრივი
        </div>
        <div className="absolute top-[46px] text-[12px] text-model whitespace-nowrap -translate-x-1/2 font-medium" style={{ left: `${xp}%` }}>
          მოდელი
        </div>
      </div>
      <figcaption className="flex justify-between gap-3 text-[12px] text-ink-3 tnum mt-1">
        <span className="whitespace-nowrap">{money(d0)}</span>
        {band ? (
          <span className="flex flex-wrap justify-center gap-x-4 gap-y-0.5 text-center">
            <span className="inline-flex items-center gap-1.5">
              <span className="w-4 h-[10px] rounded-sm bg-fair-soft border border-line-strong" aria-hidden="true" />
              ±20%: სამართლიანი ფასი
            </span>
            <span className="inline-flex items-center gap-1.5">
              <span className="w-4 h-[8px] rounded-full bg-model/20 border border-model/60" aria-hidden="true" />
              {levelPct(level)}: სანდოობის დიაპაზონი
            </span>
          </span>
        ) : (
          <span className="text-center">ზოლი ±20%: სამართლიანი ფასი</span>
        )}
        <span className="whitespace-nowrap">{money(d1)}</span>
      </figcaption>
    </figure>
  );
}
