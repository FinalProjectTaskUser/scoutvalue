// Types mirror the REST contract in PLAN.md (prefix /api/v1).

export type Position = "Goalkeeper" | "Defender" | "Midfield" | "Attack";
export type Status = "undervalued" | "fair" | "overvalued";

export interface PlayerSummary {
  player_id: number;
  name: string;
  age: number | null;
  position: Position | string;
  club_name: string | null;
  league_name: string | null;
  market_value_eur: number | null;
  predicted_value_eur: number | null;
  diff_pct: number | null;
  status: Status | null;
  image_url: string | null;
  /** < 300 minutes this season: not used for training, the estimate is less reliable */
  low_minutes?: boolean | null;
  /** conformal prediction interval of the estimate (null if not built) */
  predicted_low_eur?: number | null;
  predicted_high_eur?: number | null;
  /** nominal coverage, 0.8 = the actual value falls inside in ~8 of 10 cases */
  interval_level?: number | null;
  /** actual value outside the interval: a stronger signal than the ±20 % status */
  outside_interval?: boolean | null;
}

export interface ValuationPoint {
  date: string;
  value_eur: number;
}

export interface PlayerDetail extends PlayerSummary {
  sub_position?: string | null;
  foot?: string | null;
  height_cm?: number | null;
  nationality?: string | null;
  club_id?: number;
  league_id?: string;
  league_strength?: number;
  season?: number;
  prediction_type?: string | null;
  prev_value_eur?: number | null;
  minutes?: number;
  appearances?: number;
  goals?: number;
  assists?: number;
  yellow_cards?: number;
  red_cards?: number;
  goals_per90?: number;
  assists_per90?: number;
  ga_per90?: number;
  minutes_share?: number;
  contract_months_left?: number | null;
  international_caps?: number;
  peak_market_value_eur?: number | null;
  fc_overall?: number | null;
  fc_potential?: number | null;
  fc_pace?: number | null;
  fc_shooting?: number | null;
  fc_passing?: number | null;
  fc_dribbling?: number | null;
  fc_defending?: number | null;
  fc_physic?: number | null;
  valuation_history: ValuationPoint[];
}

export interface Contribution {
  feature: string;
  label_ka?: string | null;
  value: number | string | boolean | null;
  shap_log: number;
  impact_eur: number;
  /** true when the value was missing and imputed by the model (position median) */
  imputed?: boolean;
  /** only for the "_other" remainder: how many features it sums up */
  n_features?: number;
}

export interface Explanation {
  base_value_eur: number;
  predicted_value_eur: number;
  contributions: Contribution[];
  /** full (with value history) | stats_only */
  variant?: string | null;
  /** out_of_fold: CV fold model that did not see the player | full_model */
  model_scope?: string | null;
}

export interface SimilarPlayer extends PlayerSummary {
  similarity: number;
}

export interface RadarRow {
  metric: string;
  label_ka: string;
  p1: number | null;
  p2: number | null;
}

export interface CompareResponse {
  players: [PlayerDetail, PlayerDetail];
  radar: RadarRow[];
}

export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}

export interface League {
  id: string;
  name: string;
}
export interface Club {
  id: number;
  name: string;
  league_id: string;
}

export interface LeagueStrength {
  id: string;
  name: string;
  /** median market value of the league's players, EUR million */
  league_strength: number;
}

export interface Meta {
  leagues: League[];
  positions: string[];
  clubs: Club[];
  age_range: [number, number];
  /** [min, max] league_strength of the training data = calculator bounds */
  league_strength_range?: [number, number] | null;
  league_strengths?: LeagueStrength[];
  metrics: Record<string, unknown>;
  position_labels?: Record<string, string>;
  status_labels?: Record<string, string>;
  /** prediction-interval method + measured coverage (ml/intervals.py) */
  intervals?: IntervalSummary | null;
}

export interface IntervalVariantSummary {
  coverage_80?: number | null;
  coverage_90?: number | null;
  coverage_80_train?: number | null;
  median_relative_width_80?: number | null;
  median_relative_width_80_train?: number | null;
  median_low_ratio_80?: number | null;
  median_high_ratio_80?: number | null;
  temporal_coverage_80?: number | null;
  n_residuals?: number | null;
}

export interface IntervalSummary {
  method: string;
  level: number;
  taxonomy?: string | null;
  variants: Partial<Record<"full" | "stats_only", IntervalVariantSummary>>;
}

export interface Health {
  status: string;
  players: number;
  model: string;
}

export interface PlayerInput {
  age: number;
  position: string;
  league_id?: string;
  league_strength?: number;
  minutes: number;
  appearances: number;
  goals: number;
  assists: number;
  sub_position?: string;
  yellow_cards?: number;
  prev_value_eur?: number;
  red_cards?: number;
  peak_market_value_eur?: number;
  height_cm?: number;
  foot?: string;
  contract_months_left?: number;
  international_caps?: number;
  fc_overall?: number;
  fc_potential?: number;
  fc_pace?: number;
  fc_shooting?: number;
  fc_passing?: number;
  fc_dribbling?: number;
  fc_defending?: number;
  fc_physic?: number;
  market_value_eur?: number;
}

export interface PredictResponse {
  predicted_value_eur: number;
  /** full (value history given) | stats_only */
  model_variant?: "full" | "stats_only" | string;
  /** league strength the model used (EUR million) */
  league_strength?: number | null;
  market_value_eur?: number | null;
  diff_pct?: number | null;
  status?: Status | null;
  predicted_low_eur?: number | null;
  predicted_high_eur?: number | null;
  interval_level?: number | null;
  outside_interval?: boolean | null;
  explanation: Explanation | null;
}

export interface PlayerQuery {
  q?: string;
  league_id?: string;
  club_id?: string;
  position?: string;
  age_min?: string;
  age_max?: string;
  value_min?: string;
  value_max?: string;
  status?: string;
  sort?: string;
  order?: "asc" | "desc";
  page?: number;
  page_size?: number;
}

export interface UndervaluedQuery {
  position?: string;
  age_max?: string;
  budget_max?: string;
  value_min?: string;
  include_low_minutes?: string;
  /** "true": only players whose actual value is below the 80 % range */
  strong_only?: string;
  league_id?: string;
  limit?: number;
}
