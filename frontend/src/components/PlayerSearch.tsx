import { useEffect, useId, useRef, useState } from "react";
import { api } from "../api/client";
import type { PlayerSummary } from "../api/types";
import { useDebounced } from "../lib/hooks";
import { age, money } from "../lib/format";
import { positionKa } from "../lib/labels";
import { Avatar } from "./Avatar";

interface Props {
  label: string;
  value: PlayerSummary | null;
  onChange: (p: PlayerSummary | null) => void;
  excludeId?: number;
  accent?: string;
}

/** Accessible combobox that searches /players?q= */
export function PlayerSearch({ label, value, onChange, excludeId, accent = "#2F5BD3" }: Props) {
  const id = useId();
  const [text, setText] = useState("");
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<PlayerSummary[]>([]);
  const [loading, setLoading] = useState(false);
  const [failed, setFailed] = useState(false);
  const [active, setActive] = useState(0);
  const q = useDebounced(text, 220);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (q.trim().length < 2) {
      setItems([]);
      return;
    }
    let alive = true;
    setLoading(true);
    setFailed(false);
    api
      .players({ q: q.trim(), page_size: 8, sort: "market_value_eur", order: "desc" })
      .then((r) => alive && setItems(r.items.filter((p) => p.player_id !== excludeId)))
      .catch(() => alive && (setItems([]), setFailed(true)))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [q, excludeId]);

  useEffect(() => {
    const h = (e: MouseEvent) => {
      if (!boxRef.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", h);
    return () => document.removeEventListener("mousedown", h);
  }, []);

  const choose = (p: PlayerSummary) => {
    onChange(p);
    setText("");
    setOpen(false);
  };

  if (value) {
    return (
      <div>
        <span className="field-label">{label}</span>
        <div className="flex items-center gap-3 h-14 px-3 rounded-md border border-line-strong bg-surface" style={{ boxShadow: `inset 4px 0 0 ${accent}` }}>
          <Avatar name={value.name} src={value.image_url} size={34} />
          <div className="min-w-0 flex-1">
            <div className="font-semibold truncate">{value.name}</div>
            <div className="text-[12.5px] text-ink-3 truncate">
              {positionKa(value.position)}, {age(value.age)} წლის, {value.club_name}
            </div>
          </div>
          <button type="button" className="btn-ghost h-8 px-2 text-[13px]" onClick={() => onChange(null)} aria-label={`${value.name} — შეცვლა`}>
            შეცვლა
          </button>
        </div>
      </div>
    );
  }

  const listId = `${id}-list`;
  const showList = open && text.trim().length >= 2;
  return (
    <div ref={boxRef} className="relative">
      <label htmlFor={`${id}-input`} className="field-label">
        {label}
      </label>
      <input
        id={`${id}-input`}
        className="input h-14"
        style={{ boxShadow: `inset 4px 0 0 ${accent}` }}
        placeholder="ჩაწერეთ სახელი, მინ. 2 სიმბოლო"
        role="combobox"
        aria-expanded={showList}
        aria-controls={listId}
        aria-autocomplete="list"
        aria-activedescendant={showList && items[active] ? `${id}-opt-${active}` : undefined}
        value={text}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
          setActive(0);
        }}
        onFocus={() => setOpen(true)}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setActive((a) => Math.min(items.length - 1, a + 1));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((a) => Math.max(0, a - 1));
          } else if (e.key === "Enter" && items[active]) {
            e.preventDefault();
            choose(items[active]);
          } else if (e.key === "Escape") setOpen(false);
        }}
      />
      {showList && (
        <ul id={listId} role="listbox" className="absolute z-20 mt-1 w-full bg-surface border border-line rounded-md shadow-lg dark:shadow-black/40 max-h-80 overflow-auto py-1">
          {loading && <li className="px-3 py-2 text-[13px] text-ink-3">იძებნება…</li>}
          {!loading && failed && <li className="px-3 py-2 text-[13px] text-over">ძიება ვერ შესრულდა — სერვერი მიუწვდომელია</li>}
          {!loading && !failed && items.length === 0 && <li className="px-3 py-2 text-[13px] text-ink-3">ვერაფერი მოიძებნა „{text}“</li>}
          {!loading &&
            items.map((p, i) => (
              <li
                key={p.player_id}
                id={`${id}-opt-${i}`}
                role="option"
                aria-selected={i === active}
                onMouseDown={(e) => {
                  e.preventDefault();
                  choose(p);
                }}
                onMouseEnter={() => setActive(i)}
                className={`flex items-center gap-3 px-3 py-2 cursor-pointer ${i === active ? "bg-paper dark:bg-fair-soft" : ""}`}
              >
                <Avatar name={p.name} src={p.image_url} size={28} />
                <div className="min-w-0 flex-1">
                  <div className="text-[14px] font-medium truncate">{p.name}</div>
                  <div className="text-[12px] text-ink-3 truncate">
                    {positionKa(p.position)}, {p.club_name}
                  </div>
                </div>
                <span className="text-[12.5px] tnum text-ink-2">{money(p.market_value_eur)}</span>
              </li>
            ))}
        </ul>
      )}
    </div>
  );
}
