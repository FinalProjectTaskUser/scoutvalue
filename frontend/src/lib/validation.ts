// Client-side validation mirroring backend/app/schemas.py::PlayerInput (+ Georgian texts from app/errors.py).
import type { PlayerInput } from "../api/types";

export type FormValues = Record<string, string>;
export type Errors = Record<string, string>;

interface Rule {
  label: string;
  min?: number;
  max?: number;
  gt?: number;
  int?: boolean;
  required?: boolean;
  range?: string;
}

const FC = (label: string): Rule => ({ label, min: 1, max: 99, range: `${label} უნდა იყოს 1-დან 99-მდე` });

export const RULES: Record<string, Rule> = {
  age: { label: "ასაკი", min: 15, max: 45, required: true, range: "ასაკი უნდა იყოს 15-დან 45 წლამდე" },
  // bounds come from /meta league_strength_range (training data), see validate()
  league_strength: { label: "ლიგის სიძლიერე", gt: 0, max: 100 },
  minutes: { label: "სათამაშო წუთები", min: 0, max: 6000, required: true },
  appearances: { label: "მატჩების რაოდენობა", min: 0, max: 80, int: true, required: true },
  goals: { label: "გოლები", min: 0, max: 150, int: true, required: true },
  assists: { label: "საგოლე გადაცემები", min: 0, max: 150, int: true, required: true },
  yellow_cards: { label: "ყვითელი ბარათები", min: 0, max: 40, int: true },
  red_cards: { label: "წითელი ბარათები", min: 0, max: 10, int: true },
  height_cm: { label: "სიმაღლე", min: 140, max: 220, range: "სიმაღლე უნდა იყოს 140-დან 220 სმ-მდე" },
  contract_months_left: { label: "კონტრაქტის დარჩენილი თვეები", min: 0, max: 120 },
  international_caps: { label: "მატჩები ნაკრებში", min: 0, max: 300, int: true },
  prev_value_eur: { label: "წინა საბაზრო ღირებულება", min: 0, max: 500_000_000 },
  peak_market_value_eur: { label: "პიკური საბაზრო ღირებულება", min: 0, max: 500_000_000 },
  market_value_eur: { label: "ფაქტობრივი საბაზრო ღირებულება", gt: 0, max: 500_000_000 },
  fc_overall: FC("FC საერთო რეიტინგი"),
  fc_potential: FC("FC პოტენციალი"),
  fc_pace: FC("სისწრაფე (FC)"),
  fc_shooting: FC("დარტყმა (FC)"),
  fc_passing: FC("პასი (FC)"),
  fc_dribbling: FC("დრიბლინგი (FC)"),
  fc_defending: FC("დაცვა (FC)"),
  fc_physic: FC("ფიზიკა (FC)"),
};

/** Fields whose UI unit differs from the API unit (EUR entered in millions). */
export const MILLION_FIELDS = new Set(["market_value_eur", "peak_market_value_eur", "prev_value_eur"]);

/** Georgian message for a league strength outside the training range (same text as the backend). */
export function leagueStrengthRangeMsg([lo, hi]: [number, number]): string {
  return `ლიგის სიძლიერე უნდა იყოს ${lo}-დან ${hi}-მდე (მოდელის სასწავლო მონაცემების დიაპაზონი)`;
}

/**
 * @param leagueStrengthRange  /meta league_strength_range: the custom league strength must lie
 *                             inside the training data (the backend enforces the same rule).
 */
export function validate(
  v: FormValues,
  leagueMode: "list" | "custom",
  leagueStrengthRange?: [number, number] | null,
): { errors: Errors; input: PlayerInput | null } {
  const errors: Errors = {};
  const nums: Record<string, number | undefined> = {};
  const rules: Record<string, Rule> = { ...RULES };
  if (leagueStrengthRange) {
    const range = leagueStrengthRangeMsg(leagueStrengthRange);
    rules.league_strength = { label: RULES.league_strength.label, min: leagueStrengthRange[0], max: leagueStrengthRange[1], range };
  }

  for (const [k, r] of Object.entries(rules)) {
    if (k === "league_strength" && leagueMode !== "custom") continue;
    const raw = (v[k] ?? "").trim().replace(",", ".");
    if (raw === "") {
      if (r.required || (k === "league_strength" && leagueMode === "custom")) errors[k] = `სავალდებულო ველი „${r.label}“ არ არის მითითებული`;
      continue;
    }
    let n = Number(raw);
    if (!Number.isFinite(n)) {
      errors[k] = `${r.label} უნდა იყოს რიცხვი`;
      continue;
    }
    if (MILLION_FIELDS.has(k)) n = Math.round(n * 1_000_000);
    if (r.int && !Number.isInteger(n)) {
      errors[k] = `${r.label} უნდა იყოს მთელი რიცხვი`;
      continue;
    }
    if (r.min !== undefined && n < r.min) {
      errors[k] = r.range ?? `${r.label} უნდა იყოს მინიმუმ ${r.min}`;
      continue;
    }
    if (r.gt !== undefined && n <= r.gt) {
      errors[k] = r.range ?? `${r.label} უნდა იყოს ${r.gt}-ზე მეტი`;
      continue;
    }
    if (r.max !== undefined && n > r.max) {
      errors[k] = r.range ?? `${r.label} არ უნდა აღემატებოდეს ${MILLION_FIELDS.has(k) ? `${r.max / 1e6} მლნ €` : r.max}-ს`;
      continue;
    }
    nums[k] = n;
  }
  if (!v.position) errors.position = "სავალდებულო ველი „პოზიცია“ არ არის მითითებული";
  if (leagueMode === "list" && !v.league_id) errors.league_id = "მიუთითეთ ლიგა ან ლიგის სიძლიერე";

  // cross-field rules (same order/messages as backend)
  const { appearances: apps, minutes, goals, assists, yellow_cards: yc = 0, red_cards: rc = 0, fc_overall, fc_potential } = nums;
  if (apps !== undefined && minutes !== undefined && goals !== undefined && assists !== undefined) {
    if (apps === 0 && (minutes > 0 || goals > 0 || assists > 0)) errors.appearances ??= "თუ მატჩების რაოდენობა 0-ია, წუთები, გოლები და საგოლე გადაცემებიც 0 უნდა იყოს";
    else if (minutes > apps * 120) errors.minutes ??= "სათამაშო წუთები ვერ აღემატება მატჩების რაოდენობას × 120 წუთს";
    if (goals > apps * 10 && apps > 0) errors.goals ??= "გოლების რაოდენობა არარეალურია: მაქსიმუმ 10 გოლი ერთ მატჩზე";
    if (assists > apps * 10 && apps > 0) errors.assists ??= "საგოლე გადაცემების რაოდენობა არარეალურია: მაქსიმუმ 10 ერთ მატჩზე";
    if (rc > apps || yc > apps * 2) errors[rc > apps ? "red_cards" : "yellow_cards"] ??= "ბარათების რაოდენობა ვერ აღემატება მატჩების რაოდენობას";
  }
  if (fc_overall !== undefined && fc_potential !== undefined && fc_potential < fc_overall)
    errors.fc_potential ??= "FC პოტენციალი ვერ იქნება საერთო რეიტინგზე ნაკლები";
  const { prev_value_eur: prev, peak_market_value_eur: peak } = nums;
  if (prev !== undefined && peak !== undefined && peak < prev)
    errors.peak_market_value_eur ??= "პიკური ღირებულება ვერ იქნება წინა ღირებულებაზე ნაკლები";

  if (Object.keys(errors).length) return { errors, input: null };

  const input: PlayerInput = {
    age: nums.age!,
    position: v.position,
    minutes: nums.minutes!,
    appearances: nums.appearances!,
    goals: nums.goals!,
    assists: nums.assists!,
  };
  if (leagueMode === "custom") input.league_strength = nums.league_strength;
  else input.league_id = v.league_id;
  if (v.foot) input.foot = v.foot;
  if (v.sub_position) input.sub_position = v.sub_position;
  for (const k of Object.keys(RULES)) {
    if (["age", "minutes", "appearances", "goals", "assists", "league_strength"].includes(k)) continue;
    if (nums[k] !== undefined) (input as unknown as Record<string, number>)[k] = nums[k]!;
  }
  return { errors: {}, input };
}
