import { createContext, useContext, type ReactNode } from "react";
import { api } from "../api/client";
import type { Meta } from "../api/types";
import { useApi, type AsyncState } from "./hooks";

const MetaCtx = createContext<AsyncState<Meta> | null>(null);

export function MetaProvider({ children }: { children: ReactNode }) {
  const state = useApi(() => api.meta(), []);
  return <MetaCtx.Provider value={state}>{children}</MetaCtx.Provider>;
}

export function useMeta(): AsyncState<Meta> {
  const v = useContext(MetaCtx);
  if (!v) throw new Error("MetaProvider missing");
  return v;
}

// ---------------------------------------------------------------------------
// ml/artifacts/metrics.json (written by ml/train.py, served under /meta "metrics")
// ---------------------------------------------------------------------------
export interface SplitMetrics {
  r2_log: number;
  r2_eur: number;
  mae_eur: number;
  rmse_eur: number;
  median_ape_pct: number;
  n?: number;
}
export type CvMetrics = Record<"r2_log" | "r2_eur" | "mae_eur" | "rmse_eur" | "median_ape_pct", { mean: number; std: number }>;
export interface ModelResult {
  random_split: SplitMetrics;
  cv5: CvMetrics;
  temporal: SplitMetrics & { train_seasons?: [number, number]; test_season?: number };
  oof_all_train?: SplitMetrics;
}
export interface MetricsJson {
  best_model?: string;
  selection_rule?: string;
  dataset?: { n_train: number; n_players_app: number; min_minutes: number; latest_season: number };
  results?: {
    full?: Record<string, ModelResult>;
    stats_only?: Record<string, ModelResult>;
    naive_prev_value?: { random_split: SplitMetrics; note?: string };
  };
  feature_importance_gain?: Record<string, Record<string, number>>;
}

/** Typed view of /meta "metrics"; null when the model has not been trained yet. */
export function parseMetrics(metrics: Record<string, unknown> | undefined): MetricsJson | null {
  const m = metrics as MetricsJson | undefined;
  return m?.results?.full ? m : null;
}
