import { useMemo, useState, useEffect } from "react";
import { useSearchParams } from "react-router-dom";
import { api } from "../api/client";
import type { PlayerQuery } from "../api/types";
import { PageHeader } from "../components/Layout";
import { PlayerTable, TableLegend, type SortKey } from "../components/PlayerTable";
import { EmptyState, ErrorState, LoadingBlock } from "../components/States";
import { useApi, useDebounced, useDocumentTitle } from "../lib/hooks";
import { num } from "../lib/format";
import { POSITION_KA, STATUS_KA } from "../lib/labels";
import { useMeta } from "../lib/meta";

const PAGE_SIZE = 20;
const FILTER_KEYS = ["q", "league_id", "club_id", "position", "age_min", "age_max", "value_min", "value_max", "status"] as const;

export function HomePage() {
  useDocumentTitle("ძიება");
  const [sp, setSp] = useSearchParams();
  const meta = useMeta();
  const get = (k: string) => sp.get(k) ?? "";
  const [text, setText] = useState(get("q"));
  const dq = useDebounced(text, 300);

  const update = (patch: Record<string, string | undefined>, resetPage = true) => {
    const next = new URLSearchParams(sp);
    for (const [k, v] of Object.entries(patch)) {
      if (v === undefined || v === "") next.delete(k);
      else next.set(k, v);
    }
    if (resetPage) next.delete("page");
    setSp(next, { replace: true });
  };

  useEffect(() => {
    if (dq !== get("q")) update({ q: dq });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [dq]);

  const sort = (get("sort") || "market_value_eur") as SortKey;
  const order = (get("order") || "desc") as "asc" | "desc";
  const page = Math.max(1, Number(get("page") || 1));

  const query: PlayerQuery = useMemo(() => {
    const q: PlayerQuery = { sort, order, page, page_size: PAGE_SIZE };
    for (const k of FILTER_KEYS) if (sp.get(k)) (q as Record<string, unknown>)[k] = sp.get(k)!;
    return q;
  }, [sp, sort, order, page]);

  const res = useApi(() => api.players(query), [JSON.stringify(query)]);
  const leagueId = get("league_id");
  const clubs = useMemo(
    () => (meta.data?.clubs ?? []).filter((c) => !leagueId || c.league_id === leagueId).sort((a, b) => a.name.localeCompare(b.name)),
    [meta.data, leagueId],
  );
  const positions = meta.data?.positions?.length ? meta.data.positions : Object.keys(POSITION_KA);
  const activeFilters = FILTER_KEYS.filter((k) => k !== "q" && sp.get(k)).length;

  const onSort = (k: SortKey) => {
    if (k === sort) update({ order: order === "desc" ? "asc" : "desc" });
    else update({ sort: k, order: k === "name" ? "asc" : "desc" });
  };

  const mln = (k: string) => (sp.get(k) ? String(Number(sp.get(k)) / 1e6) : "");
  const setMln = (k: string, v: string) => update({ [k]: v === "" || Number.isNaN(Number(v)) ? undefined : String(Math.round(Number(v) * 1e6)) });

  const totalPages = res.data ? Math.max(1, Math.ceil(res.data.total / PAGE_SIZE)) : 1;

  return (
    <>
      <PageHeader
        title="ფეხბურთელების ძიება"
        lead="მოძებნეთ ფეხბურთელი და შეადარეთ მისი ფაქტობრივი საბაზრო ღირებულება მოდელის შეფასებას. ცხრილის სათაურზე დაჭერით შეცვლით დალაგებას."
      />

      <section aria-label="ფილტრები" className="panel p-4 lg:p-5 mb-5">
        <div className="relative">
          <label htmlFor="q" className="sr-only">
            ძიება სახელით ან კლუბით
          </label>
          <svg className="absolute left-4 top-1/2 -translate-y-1/2 text-ink-3" width="18" height="18" viewBox="0 0 20 20" aria-hidden="true">
            <circle cx="8.5" cy="8.5" r="6" fill="none" stroke="currentColor" strokeWidth="2" />
            <path d="m13 13 5 5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
          <input
            id="q"
            type="search"
            className="input h-12 pl-11 text-[15px]"
            placeholder="ფეხბურთელის სახელი, მაგ. Kvaratskhelia ან კვარაცხელია"
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
        </div>
        <div className="grid grid-cols-2 md:grid-cols-3 xl:grid-cols-6 gap-3 mt-4">
          <div className="col-span-2 md:col-span-1">
            <label className="field-label" htmlFor="f-league">ლიგა</label>
            <select id="f-league" className="input" value={leagueId} onChange={(e) => update({ league_id: e.target.value, club_id: undefined })}>
              <option value="">ყველა ლიგა</option>
              {meta.data?.leagues.map((l) => (
                <option key={l.id} value={l.id}>{l.name}</option>
              ))}
            </select>
          </div>
          <div className="col-span-2 md:col-span-1">
            <label className="field-label" htmlFor="f-club">კლუბი</label>
            <select id="f-club" className="input" value={get("club_id")} onChange={(e) => update({ club_id: e.target.value })}>
              <option value="">ყველა კლუბი</option>
              {clubs.map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="field-label" htmlFor="f-pos">პოზიცია</label>
            <select id="f-pos" className="input" value={get("position")} onChange={(e) => update({ position: e.target.value })}>
              <option value="">ყველა</option>
              {positions.map((p) => (
                <option key={p} value={p}>{POSITION_KA[p] ?? p}</option>
              ))}
            </select>
          </div>
          <div>
            <label className="field-label" htmlFor="f-status">სტატუსი</label>
            <select id="f-status" className="input" value={get("status")} onChange={(e) => update({ status: e.target.value })}>
              <option value="">ყველა</option>
              {Object.entries(STATUS_KA).map(([k, v]) => (
                <option key={k} value={k}>{v}</option>
              ))}
            </select>
          </div>
          <fieldset className="col-span-1">
            <legend className="field-label">ასაკი</legend>
            <div className="flex items-center gap-1">
              <input aria-label="ასაკი, მინ." className="input px-2 tnum" inputMode="numeric" type="number" min={15} max={45}
                placeholder={meta.data ? String(Math.floor(meta.data.age_range[0])) : "16"} value={get("age_min")} onChange={(e) => update({ age_min: e.target.value })} />
              <span className="text-ink-3" aria-hidden="true">–</span>
              <input aria-label="ასაკი, მაქს." className="input px-2 tnum" inputMode="numeric" type="number" min={15} max={45}
                placeholder={meta.data ? String(Math.ceil(meta.data.age_range[1])) : "40"} value={get("age_max")} onChange={(e) => update({ age_max: e.target.value })} />
            </div>
          </fieldset>
          <fieldset className="col-span-1">
            <legend className="field-label">ღირებულება (მლნ €)</legend>
            <div className="flex items-center gap-1">
              <input aria-label="ღირებულება მინ., მილიონი ევრო" className="input px-2 tnum" type="number" min={0} step={0.1} placeholder="0"
                defaultValue={mln("value_min")} key={`vmin-${get("value_min")}`} onBlur={(e) => setMln("value_min", e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && setMln("value_min", (e.target as HTMLInputElement).value)} />
              <span className="text-ink-3" aria-hidden="true">–</span>
              <input aria-label="ღირებულება მაქს., მილიონი ევრო" className="input px-2 tnum" type="number" min={0} step={0.1} placeholder="∞"
                defaultValue={mln("value_max")} key={`vmax-${get("value_max")}`} onBlur={(e) => setMln("value_max", e.target.value)}
                onKeyDown={(e) => e.key === "Enter" && setMln("value_max", (e.target as HTMLInputElement).value)} />
            </div>
          </fieldset>
        </div>
        {activeFilters > 0 && (
          <div className="mt-3 flex items-center gap-3 text-[13px] text-ink-2">
            <span>აქტიური ფილტრები: {activeFilters}</span>
            <button
              type="button"
              className="link text-[13px]"
              onClick={() => {
                setText("");
                setSp(new URLSearchParams(sort !== "market_value_eur" || order !== "desc" ? { sort, order } : {}), { replace: true });
              }}
            >
              ფილტრების გასუფთავება
            </button>
          </div>
        )}
      </section>

      <section className="panel" aria-live="polite" aria-busy={res.loading}>
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-2 px-4 lg:px-5 py-3.5 border-b border-line">
          <h2 className="panel-title">
            {res.data ? `ნაპოვნია ${num(res.data.total)} ფეხბურთელი` : "შედეგები"}
          </h2>
          <TableLegend />
        </div>
        {res.loading && !res.data && <LoadingBlock rows={8} />}
        {res.error && <ErrorState error={res.error} onRetry={res.reload} />}
        {res.data && res.data.items.length === 0 && !res.error && (
          <EmptyState title="ამ პირობებით ფეხბურთელი ვერ მოიძებნა">
            შეამცირეთ ფილტრების რაოდენობა ან შეცვალეთ საძიებო სიტყვა.
          </EmptyState>
        )}
        {res.data && res.data.items.length > 0 && !res.error && (
          <div className={res.loading ? "opacity-60 transition-opacity" : ""}>
            <PlayerTable items={res.data.items} sort={sort} order={order} onSort={onSort} caption="ფეხბურთელების სია" />
            <nav aria-label="გვერდები" className="flex items-center justify-between gap-3 px-4 lg:px-5 py-3 border-t border-line text-[13.5px]">
              <span className="text-ink-3 tnum">
                {num((page - 1) * PAGE_SIZE + 1)}–{num(Math.min(page * PAGE_SIZE, res.data.total))} / {num(res.data.total)}
              </span>
              <div className="flex items-center gap-2">
                <button className="btn-outline h-9" disabled={page <= 1} onClick={() => update({ page: String(page - 1) }, false)}>
                  წინა
                </button>
                <span className="tnum text-ink-2 px-1">
                  გვერდი {page} / {totalPages}
                </span>
                <button className="btn-outline h-9" disabled={page >= totalPages} onClick={() => update({ page: String(page + 1) }, false)}>
                  შემდეგი
                </button>
              </div>
            </nav>
          </div>
        )}
      </section>
    </>
  );
}
