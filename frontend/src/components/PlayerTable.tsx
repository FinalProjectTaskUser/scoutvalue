import { Link, useNavigate } from "react-router-dom";
import type { PlayerSummary } from "../api/types";
import { age, levelPct, money, moneyRange, pctCapped } from "../lib/format";
import { positionKa } from "../lib/labels";
import { Avatar } from "./Avatar";
import { StatusBadge } from "./StatusBadge";
import { ValueGauge } from "./ValueGauge";

export type SortKey = "name" | "age" | "market_value_eur" | "predicted_value_eur" | "diff_pct";

interface Props {
  items: PlayerSummary[];
  sort?: SortKey;
  order?: "asc" | "desc";
  onSort?: (k: SortKey) => void;
  caption: string;
}

function SortHeader({
  k,
  label,
  sort,
  order,
  onSort,
  align = "left",
  className = "",
}: {
  k: SortKey;
  label: string;
  sort?: SortKey;
  order?: "asc" | "desc";
  onSort?: (k: SortKey) => void;
  align?: "left" | "right";
  className?: string;
}) {
  const active = sort === k;
  const ariaSort = active ? (order === "asc" ? "ascending" : "descending") : "none";
  if (!onSort)
    return (
      <th scope="col" className={`px-2.5 py-2.5 font-medium ${align === "right" ? "text-right" : "text-left"} ${className}`}>
        {label}
      </th>
    );
  return (
    <th scope="col" aria-sort={ariaSort} className={`px-2.5 py-2.5 font-medium ${align === "right" ? "text-right" : "text-left"} ${className}`}>
      <button
        type="button"
        onClick={() => onSort(k)}
        className={`inline-flex items-center gap-1 hover:text-ink ${active ? "text-ink font-semibold" : ""} ${align === "right" ? "flex-row-reverse" : ""}`}
      >
        {label}
        <svg width="9" height="12" viewBox="0 0 9 12" aria-hidden="true" className="shrink-0">
          <path d="M4.5 1 8 5H1z" className={active && order === "asc" ? "fill-current" : "fill-line-strong"} />
          <path d="M4.5 11 8 7H1z" className={active && order === "desc" ? "fill-current" : "fill-line-strong"} />
        </svg>
      </button>
    </th>
  );
}

export function PlayerTable({ items, sort, order, onSort, caption }: Props) {
  const nav = useNavigate();
  const h = { sort, order, onSort };
  return (
    <div className="overflow-x-auto">
      {/* phones (< 640 px): only name (+ values inline) and difference; full table from sm up */}
      <table className="w-full text-[14px] border-collapse sm:min-w-[820px]">
        <caption className="sr-only">{caption}</caption>
        <thead>
          <tr className="text-[12.5px] text-ink-3 border-b border-line">
            <SortHeader k="name" label="ფეხბურთელი" {...h} />
            <th scope="col" className="px-2.5 py-2.5 text-left font-medium hidden sm:table-cell">პოზიცია</th>
            <SortHeader k="age" label="ასაკი" align="right" className="hidden sm:table-cell" {...h} />
            <SortHeader k="market_value_eur" label="ფაქტობრივი" align="right" className="hidden sm:table-cell" {...h} />
            <SortHeader k="predicted_value_eur" label="შეფასება" align="right" className="hidden sm:table-cell" {...h} />
            <th scope="col" className="px-2.5 py-2.5 text-left font-medium hidden 2xl:table-cell">
              <span className="sr-only">სხვაობის ვიზუალიზაცია</span>
            </th>
            <SortHeader k="diff_pct" label="სხვაობა" align="right" {...h} />
            <th scope="col" className="px-2.5 py-2.5 text-left font-medium whitespace-nowrap hidden sm:table-cell">სტატუსი</th>
          </tr>
        </thead>
        <tbody>
          {items.map((p) => (
            <tr
              key={p.player_id}
              onClick={(e) => {
                if ((e.target as HTMLElement).closest("a,button")) return;
                nav(`/player/${p.player_id}`);
              }}
              className="border-b border-line last:border-b-0 hover:bg-paper/70 dark:hover:bg-fair-soft/60 cursor-pointer"
            >
              <td className="px-2.5 py-2.5">
                <div className="flex items-center gap-3 min-w-0">
                  <Avatar name={p.name} src={p.image_url} size={34} />
                  <div className="min-w-0">
                    <Link to={`/player/${p.player_id}`} title={p.name} className="block max-w-[230px] truncate font-semibold text-ink hover:underline underline-offset-4 decoration-model">
                      {p.name}
                    </Link>
                    <div className="text-[12.5px] text-ink-3 truncate max-w-[210px]">
                      {[p.club_name, p.league_name].filter(Boolean).join(", ")}
                    </div>
                    <div className="sm:hidden text-[12.5px] tnum text-ink-2 whitespace-nowrap">
                      {money(p.market_value_eur)} → <span className="text-model font-medium">{money(p.predicted_value_eur)}</span>
                    </div>
                    {p.low_minutes && (
                      <span className="inline-block mt-0.5 rounded bg-caution-soft px-1.5 text-[11px] leading-4 text-caution" title="< 300 წუთი: შეფასება ნაკლებად სანდოა">
                        ცოტა წუთი
                      </span>
                    )}
                  </div>
                </div>
              </td>
              <td className="px-2.5 py-2.5 text-ink-2 hidden sm:table-cell">{positionKa(p.position)}</td>
              <td className="px-2.5 py-2.5 text-right tnum hidden sm:table-cell">{age(p.age)}</td>
              <td className="px-2.5 py-2.5 text-right tnum font-medium whitespace-nowrap hidden sm:table-cell">{money(p.market_value_eur)}</td>
              <td className="px-2.5 py-2.5 text-right tnum font-medium text-model whitespace-nowrap hidden sm:table-cell">
                {money(p.predicted_value_eur)}
                {p.predicted_low_eur != null && p.predicted_high_eur != null && (
                  <div
                    data-testid="table-interval"
                    className="text-[11.5px] leading-4 font-normal text-ink-3"
                    title={`სანდოობის დიაპაზონი (${levelPct(p.interval_level)})`}
                  >
                    {moneyRange(p.predicted_low_eur, p.predicted_high_eur)}
                  </div>
                )}
              </td>
              <td className="px-2.5 py-2.5 hidden 2xl:table-cell">
                {p.market_value_eur && p.predicted_value_eur ? (
                  <ValueGauge actual={p.market_value_eur} predicted={p.predicted_value_eur} domain={[p.market_value_eur / 3, p.market_value_eur * 3]} />
                ) : null}
              </td>
              <td className={`px-2.5 py-2.5 text-right tnum font-semibold whitespace-nowrap ${p.status === "undervalued" ? "text-under" : p.status === "overvalued" ? "text-over" : "text-ink-2"}`}>
                {pctCapped(p.diff_pct)}
              </td>
              <td className="px-2.5 py-2.5 hidden sm:table-cell">
                <StatusBadge status={p.status} size="sm" />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function TableLegend() {
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-1 text-[12.5px] text-ink-3">
      <span className="inline-flex items-center gap-1.5">
        <span className="w-[10px] h-[10px] rounded-full border-2 border-ink bg-surface" aria-hidden="true" /> ფაქტობრივი ღირებულება
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="w-[10px] h-[10px] rounded-full bg-model" aria-hidden="true" /> მოდელის შეფასება
      </span>
      <span className="inline-flex items-center gap-1.5">
        <span className="w-4 h-[10px] rounded-sm bg-fair-soft border border-line" aria-hidden="true" /> ±20% სამართლიანი დიაპაზონი
      </span>
    </div>
  );
}
