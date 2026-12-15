import { levelPct, moneyRange } from "../lib/format";

/** Plain-language meaning of the range (tooltip / screen readers). */
export function intervalMeaning(level?: number | null): string {
  const n = Math.round((level ?? 0.8) * 10);
  return `${levelPct(level)}-იანი დიაპაზონი: 10-დან დაახლოებით ${n} შემთხვევაში რეალური ღირებულება ამ ფარგლებში ხვდება (შემოწმებულია ჯვარედინი ვალიდაციით).`;
}

/** "სანდოობის დიაპაზონი (80%)  €8.1–12.9 მლნ" under a model estimate. */
export function IntervalRange({
  low,
  high,
  level,
  layout = "stacked",
  className = "",
}: {
  low?: number | null;
  high?: number | null;
  level?: number | null;
  layout?: "stacked" | "inline";
  className?: string;
}) {
  if (low == null || high == null) return null;
  const meaning = intervalMeaning(level);
  return (
    <div data-testid="interval-range" className={`text-[12.5px] leading-5 ${className}`} title={meaning}>
      <span className={`text-ink-3 ${layout === "stacked" ? "block whitespace-nowrap" : ""}`}>
        სანდოობის დიაპაზონი ({levelPct(level)}){layout === "inline" ? ": " : ""}
      </span>
      <span className="whitespace-nowrap">
        <span className="tnum font-semibold text-ink-2">{moneyRange(low, high)}</span>
        <span
          className="inline-flex items-center justify-center w-[14px] h-[14px] ml-1.5 align-[-2px] rounded-full border border-line-strong text-[10px] leading-none text-ink-3 cursor-help"
          aria-hidden="true"
        >
          i
        </span>
      </span>
      <span className="sr-only">. {meaning}</span>
    </div>
  );
}

/**
 * How the actual value relates to the range.  Outside it = the model disagrees by more than
 * its usual error (strong signal); inside it = the difference is within the usual error,
 * even if the ±20 % rule already labels the player under- or overvalued.
 */
export function IntervalSignal({
  actual,
  low,
  high,
  status,
}: {
  actual?: number | null;
  low?: number | null;
  high?: number | null;
  status?: string | null;
}) {
  if (actual == null || low == null || high == null) return null;
  const below = actual < low, above = actual > high;
  if (!below && !above && status === "fair") return null;
  const cls = below ? "text-under" : above ? "text-over" : "text-ink-3";
  return (
    <p data-testid="interval-signal" className={`text-[12.5px] leading-5 mt-1.5 ${cls}`}>
      {below || above ? (
        <>
          <b className="font-semibold">ძლიერი სიგნალი:</b> ფაქტობრივი ღირებულება სანდოობის დიაპაზონზე{" "}
          {below ? "დაბალია." : "მაღალია."}
        </>
      ) : (
        "ფაქტობრივი ღირებულება სანდოობის დიაპაზონშია: სხვაობა მოდელის ჩვეულებრივი ცდომილების ფარგლებშია (სუსტი სიგნალი)."
      )}
    </p>
  );
}
