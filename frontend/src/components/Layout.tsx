import { NavLink, Outlet, useLocation } from "react-router-dom";
import { useEffect, useState } from "react";
import { api, USE_MOCKS } from "../api/client";
import type { Health } from "../api/types";
import { num } from "../lib/format";
import { useTheme } from "../lib/theme";

const NAV = [
  { to: "/", label: "ძიება", end: true },
  { to: "/undervalued", label: "ნაკლებად შეფასებულები" },
  { to: "/compare", label: "შედარება" },
  { to: "/predict", label: "კალკულატორი" },
  { to: "/about", label: "მოდელის შესახებ" },
];

function useHealth() {
  const [h, setH] = useState<Health | null | "down">(null);
  useEffect(() => {
    let alive = true;
    const ping = () =>
      api
        .health()
        .then((r) => alive && setH(r))
        .catch(() => alive && setH("down"));
    ping();
    const t = setInterval(ping, 30000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);
  return h;
}

/** Chalk pitch markings — the one decorative element, drawn like a scout's sketch of half a pitch. */
function PitchMark() {
  return (
    <svg viewBox="0 0 200 150" className="w-full" aria-hidden="true">
      <g fill="none" stroke="#E8EFE9" strokeOpacity="0.16" strokeWidth="1.5">
        <rect x="10" y="10" width="180" height="170" />
        <path d="M10 10 h180" />
        <circle cx="100" cy="10" r="34" />
        <rect x="55" y="110" width="90" height="70" />
        <rect x="78" y="150" width="44" height="30" />
        <path d="M74 110 a30 30 0 0 1 52 0" />
        <circle cx="100" cy="135" r="1.8" fill="#E8EFE9" fillOpacity="0.3" />
      </g>
    </svg>
  );
}

function ServerStatus({ compact = false }: { compact?: boolean }) {
  const h = useHealth();
  let dot = "bg-chalk/40", text = "სერვერის შემოწმება…";
  if (h === "down") {
    dot = "bg-over-fill";
    text = "სერვერი მიუწვდომელია";
  } else if (h) {
    dot = "bg-[#7FD49B]";
    text = USE_MOCKS ? `სადემო მონაცემები, ${num(h.players)} ფეხბურთელი` : `ონლაინ, ${num(h.players)} ფეხბურთელი`;
  }
  if (compact) {
    return (
      <div className="flex items-center gap-1.5 text-[12px] text-chalk/75" aria-live="polite" title={text}>
        <span className={`inline-block w-2 h-2 rounded-full ${dot}`} />
        <span>{h === "down" ? "ოფლაინ" : USE_MOCKS ? "დემო" : h ? "ონლაინ" : "…"}</span>
        <span className="sr-only">{text}</span>
      </div>
    );
  }
  return (
    <div className="flex items-start gap-2 text-[12px] leading-4 text-chalk/75" aria-live="polite">
      <span className={`mt-1 inline-block w-2 h-2 rounded-full shrink-0 ${dot}`} />
      <span>
        {text}
        {h && h !== "down" && <span className="block text-chalk/50">მოდელი: {h.model}</span>}
      </span>
    </div>
  );
}

function SunIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
      <circle cx="8" cy="8" r="3" />
      <path d="M8 1.2v1.6M8 13.2v1.6M1.2 8h1.6M13.2 8h1.6M3.2 3.2l1.1 1.1M11.7 11.7l1.1 1.1M3.2 12.8l1.1-1.1M11.7 4.3l1.1-1.1" />
    </svg>
  );
}

function MoonIcon() {
  return (
    <svg width="16" height="16" viewBox="0 0 16 16" aria-hidden="true" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round">
      <path d="M13.5 9.6A5.8 5.8 0 0 1 6.4 2.5a5.8 5.8 0 1 0 7.1 7.1Z" />
    </svg>
  );
}

/** Light ↔ dark switch. The label names the theme the button switches TO. */
function ThemeToggle({ compact = false }: { compact?: boolean }) {
  const { theme, toggle } = useTheme();
  const toDark = theme !== "dark";
  const label = toDark ? "მუქი თემა" : "ღია თემა";
  return (
    <button
      type="button"
      onClick={toggle}
      title={label}
      aria-label={label}
      data-testid="theme-toggle"
      data-theme={theme}
      className={
        compact
          ? "inline-flex items-center justify-center w-9 h-9 rounded-md text-chalk/85 hover:text-white hover:bg-turf-800 focus-visible:outline-chalk"
          : "inline-flex items-center gap-2 h-8 px-2.5 -ml-2.5 rounded-md text-[12.5px] text-chalk/80 hover:text-white hover:bg-turf-800/70 transition-colors focus-visible:outline-chalk"
      }
    >
      {toDark ? <MoonIcon /> : <SunIcon />}
      {!compact && <span aria-hidden="true">{label}</span>}
    </button>
  );
}

function Brand() {
  return (
    <NavLink to="/" className="flex items-center gap-2.5 text-chalk focus-visible:outline-chalk">
      <svg width="30" height="30" viewBox="0 0 32 32" aria-hidden="true">
        <rect width="32" height="32" rx="7" fill="#114636" />
        <path d="M8 22 L16 8 L24 22" fill="none" stroke="#E8EFE9" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="16" cy="22" r="3" fill="#7FD49B" />
      </svg>
      <span className="display text-[22px] leading-none tracking-tight">ScoutValue</span>
    </NavLink>
  );
}

export function Layout() {
  const loc = useLocation();
  useEffect(() => {
    window.scrollTo(0, 0);
  }, [loc.pathname]);

  return (
    <div className="min-h-screen lg:grid lg:grid-cols-[264px_1fr]">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:p-2 focus:bg-surface">
        მთავარ შინაარსზე გადასვლა
      </a>
      {/* Sidebar (desktop) */}
      <div className="hidden lg:block bg-turf-900">
      <aside className="flex flex-col text-chalk sticky top-0 h-screen">
        <div className="px-6 pt-7 pb-6">
          <div className="flex items-center justify-between -mr-2">
            <Brand />
            <ThemeToggle compact />
          </div>
          <p className="mt-2 text-[12.5px] leading-5 text-chalk/65">
            ფეხბურთელის საბაზრო ღირებულების შეფასება სკაუტებისა და კლუბებისთვის
          </p>
        </div>
        <nav aria-label="მთავარი ნავიგაცია" className="px-3 flex-1">
          <ul className="space-y-0.5">
            {NAV.map((n) => (
              <li key={n.to}>
                <NavLink
                  to={n.to}
                  end={n.end}
                  className={({ isActive }) =>
                    `relative flex items-center h-10 px-3 rounded-md text-[14.5px] transition-colors ${
                      isActive ? "bg-turf-800 text-white font-semibold" : "text-chalk/80 hover:text-white hover:bg-turf-800/60"
                    }`
                  }
                >
                  {({ isActive }) => (
                    <>
                      {isActive && <span className="absolute left-0 top-2 bottom-2 w-[3px] rounded-r bg-[#7FD49B]" aria-hidden="true" />}
                      {n.label}
                    </>
                  )}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
        <div className="px-6 space-y-2">
          <ServerStatus />
        </div>
        <div className="px-4 pt-3 -mb-1 overflow-hidden h-[120px]">
          <PitchMark />
        </div>
      </aside>
      </div>

      {/* Top bar (mobile/tablet) */}
      <header className="lg:hidden bg-turf-900 text-chalk sticky top-0 z-30">
        <div className="flex items-center justify-between px-4 h-14">
          <Brand />
          <div className="flex items-center gap-2">
            <ServerStatus compact />
            <ThemeToggle compact />
          </div>
        </div>
        <nav aria-label="მთავარი ნავიგაცია" className="overflow-x-auto">
          <ul className="flex gap-1 px-3 pb-2 whitespace-nowrap">
            {NAV.map((n) => (
              <li key={n.to}>
                <NavLink
                  to={n.to}
                  end={n.end}
                  className={({ isActive }) =>
                    `block px-3 py-1.5 rounded-md text-[13.5px] ${isActive ? "bg-turf-800 text-white font-semibold" : "text-chalk/80"}`
                  }
                >
                  {n.label}
                </NavLink>
              </li>
            ))}
          </ul>
        </nav>
      </header>

      <main id="main" className="min-w-0 px-4 sm:px-6 lg:px-10 py-6 lg:py-9">
        <div className="max-w-[1180px] mx-auto">
          <Outlet />
        </div>
        <footer className="max-w-[1180px] mx-auto mt-16 pt-5 border-t border-line text-[12.5px] text-ink-3 leading-5">
          ScoutValue — სასწავლო პროტოტიპი. მოდელის შეფასება სტატისტიკური ორიენტირია და არ წარმოადგენს ოფიციალურ ფასს ან ტრანსფერის
          რეკომენდაციას. წყაროები: Transfermarkt, EA SPORTS FC (Kaggle).
        </footer>
      </main>
    </div>
  );
}

export function PageHeader({ title, lead, children }: { title: string; lead?: React.ReactNode; children?: React.ReactNode }) {
  return (
    <div className="mb-6 lg:mb-8 flex flex-col md:flex-row md:items-end md:justify-between gap-4">
      <div className="max-w-2xl">
        <h1 className="display text-[34px] lg:text-[42px] leading-[1.05] text-ink">{title}</h1>
        {lead && <p className="mt-2 text-[15px] leading-6 text-ink-2">{lead}</p>}
      </div>
      {children}
    </div>
  );
}
