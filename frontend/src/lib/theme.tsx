import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

/**
 * Light / dark theme.
 *
 * - Default: follow the OS (prefers-color-scheme), live.
 * - The sidebar toggle stores an explicit choice in localStorage ("sv-theme") which then wins over the OS.
 * - index.html sets the `dark` class on <html> before React mounts (same key, same logic), so there is
 *   no flash of the wrong theme; this provider only keeps it in sync afterwards.
 */
export type Theme = "light" | "dark";

export const THEME_KEY = "sv-theme";
const MQ = "(prefers-color-scheme: dark)";

function readStored(): Theme | null {
  try {
    const v = window.localStorage.getItem(THEME_KEY);
    return v === "light" || v === "dark" ? v : null;
  } catch {
    return null;
  }
}

function writeStored(t: Theme) {
  try {
    window.localStorage.setItem(THEME_KEY, t);
  } catch {
    /* private mode / storage disabled: the choice just is not remembered */
  }
}

function systemTheme(): Theme {
  try {
    return window.matchMedia(MQ).matches ? "dark" : "light";
  } catch {
    return "light";
  }
}

interface ThemeCtx {
  theme: Theme;
  toggle: () => void;
}

const Ctx = createContext<ThemeCtx>({ theme: "light", toggle: () => {} });

export function ThemeProvider({ children }: { children: ReactNode }) {
  const [pref, setPref] = useState<Theme | null>(readStored);
  const [system, setSystem] = useState<Theme>(systemTheme);
  const theme = pref ?? system;

  // follow OS changes (only matters while there is no explicit choice)
  useEffect(() => {
    let mq: MediaQueryList;
    try {
      mq = window.matchMedia(MQ);
    } catch {
      return;
    }
    const on = (e: MediaQueryListEvent) => setSystem(e.matches ? "dark" : "light");
    mq.addEventListener?.("change", on);
    return () => mq.removeEventListener?.("change", on);
  }, []);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
  }, [theme]);

  const toggle = useCallback(() => {
    const next: Theme = theme === "dark" ? "light" : "dark";
    writeStored(next);
    setPref(next);
  }, [theme]);

  const value = useMemo(() => ({ theme, toggle }), [theme, toggle]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export const useTheme = () => useContext(Ctx);

/**
 * Colours for Recharts / SVG (attributes there cannot read CSS variables reliably).
 * The light set is exactly the original design.
 */
const CHART = {
  light: {
    text: "#14201B", // ink
    text2: "#45524C", // ink-2
    muted: "#5F6B66", // ink-3: axis ticks
    grid: "#E7ECE9",
    polarGrid: "#DCE3DF",
    axis: "#C3CCC7",
    ref: "#9AA6A0", // zero line, hover cursor line
    refLine: "#5F6B66", // "model estimate" dashed line
    cursorFill: "#F1F4F2",
    surface: "#FFFFFF", // dot outlines
    line: "#14201B", // value-history line
    up: "#2F5BD3", // SHAP: raises value
    down: "#DC3C3D", // SHAP: lowers value
    c1: "#257DE0", // compare: player 1
    c2: "#F47230", // compare: player 2
    band: "#2F5BD3", // prediction-interval band (value history)
    bandOpacity: 0.09,
  },
  dark: {
    text: "#E4ECE7",
    text2: "#B6C3BC",
    muted: "#96A49D",
    grid: "#24312B",
    polarGrid: "#34443D",
    axis: "#3E4F48",
    ref: "#6E7D76",
    refLine: "#96A49D",
    cursorFill: "#1F2B26",
    surface: "#151F1B",
    line: "#E4ECE7",
    up: "#6F93F5",
    down: "#F2696A",
    c1: "#4DA0F5",
    c2: "#F98A52",
    band: "#85A5FA",
    bandOpacity: 0.13,
  },
} as const;

export type ChartColors = (typeof CHART)["light"] | (typeof CHART)["dark"];

export function useChartColors(): ChartColors {
  return CHART[useTheme().theme];
}
