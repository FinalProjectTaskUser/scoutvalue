import type { Status } from "../api/types";

export const POSITION_KA: Record<string, string> = {
  Goalkeeper: "მეკარე",
  Defender: "მცველი",
  Midfield: "ნახევარმცველი",
  Attack: "თავდამსხმელი",
};
export const POSITION_SHORT: Record<string, string> = {
  Goalkeeper: "მკ",
  Defender: "მც",
  Midfield: "ნმ",
  Attack: "თდ",
};
export const positionKa = (p?: string | null) => (p ? POSITION_KA[p] ?? p : "—");

export const SUB_POSITION_KA: Record<string, string> = {
  Goalkeeper: "მეკარე",
  "Centre-Back": "ცენტრალური მცველი",
  "Left-Back": "მარცხენა მცველი",
  "Right-Back": "მარჯვენა მცველი",
  "Defensive Midfield": "საყრდენი ნახევარმცველი",
  "Central Midfield": "ცენტრალური ნახევარმცველი",
  "Attacking Midfield": "შემტევი ნახევარმცველი",
  "Left Midfield": "მარცხენა ნახევარმცველი",
  "Right Midfield": "მარჯვენა ნახევარმცველი",
  "Left Winger": "მარცხენა ფლანგი",
  "Right Winger": "მარჯვენა ფლანგი",
  "Second Striker": "მეორე თავდამსხმელი",
  "Centre-Forward": "ცენტრფორვარდი",
};

export const FOOT_KA: Record<string, string> = { right: "მარჯვენა", left: "მარცხენა", both: "ორივე" };

export const STATUS_KA: Record<Status, string> = {
  undervalued: "ნაკლებად შეფასებული",
  fair: "სამართლიანი ფასი",
  overvalued: "ზედმეტად შეფასებული",
};

/** Georgian labels for model features (used when backend doesn't send label_ka, and in the calculator). */
export const FEATURE_LABELS: Record<string, string> = {
  age: "ასაკი",
  position: "პოზიცია",
  sub_position: "ზუსტი პოზიცია",
  foot: "წამყვანი ფეხი",
  height_cm: "სიმაღლე",
  league_strength: "ლიგის სიძლიერე",
  league_id: "ლიგა",
  minutes: "ნათამაშები წუთები",
  appearances: "მატჩები",
  goals: "გოლები",
  assists: "საგოლე გადაცემები",
  yellow_cards: "ყვითელი ბარათები",
  red_cards: "წითელი ბარათები",
  goals_per90: "გოლები 90 წუთზე",
  assists_per90: "საგოლე გადაცემები 90 წუთზე",
  ga_per90: "გოლი + საგოლე 90 წუთზე",
  minutes_share: "წუთების წილი სეზონში",
  contract_months_left: "კონტრაქტის დარჩენილი თვეები",
  international_caps: "მატჩები ნაკრებში",
  peak_market_value_eur: "წინა პიკური ღირებულება",
  fc_overall: "EA FC საერთო რეიტინგი",
  fc_potential: "EA FC პოტენციალი",
  fc_pace: "EA FC სისწრაფე",
  fc_shooting: "EA FC დარტყმა",
  fc_passing: "EA FC პასი",
  fc_dribbling: "EA FC დრიბლინგი",
  fc_defending: "EA FC დაცვა",
  fc_physic: "EA FC ფიზიკა",
  market_value_eur: "საბაზრო ღირებულება",
  // engineered features of the ML pipeline (ml/features.py)
  age_sq: "ასაკი (კვადრატი)",
  minutes_per_app: "წუთები მატჩზე",
  fc_matched: "EA FC მონაცემები ხელმისაწვდომია",
  log_prev_value: "წინა საბაზრო ღირებულება",
  log_peak_value: "პიკური საბაზრო ღირებულება",
  has_prev_value: "წინა ღირებულება ცნობილია",
};
export const featureKa = (f: string) => FEATURE_LABELS[f] ?? f;

export const MODEL_KA: Record<string, string> = {
  linear_regression: "წრფივი რეგრესია",
  linear: "წრფივი რეგრესია",
  lr: "წრფივი რეგრესია",
  random_forest: "Random Forest",
  rf: "Random Forest",
  xgboost: "XGBoost",
  xgb: "XGBoost",
};

/** Georgian names of the two model variants (see ml/config.py VARIANTS and the /about page). */
export const VARIANT_KA: Record<string, { title: string; note: string }> = {
  stats_only: {
    title: "მხოლოდ სტატისტიკის მოდელი",
    note: "ღირებულების ისტორია არ არის მითითებული, ამიტომ გამოყენებულია მოდელი, რომელიც მხოლოდ სეზონის სტატისტიკას, ასაკს, ლიგასა და ატრიბუტებს ეყრდნობა (ტიპური ცდომილება ≈ ±37%).",
  },
  full: {
    title: "სრული მოდელი (ღირებულების ისტორიით)",
    note: "მითითებულია წინა ან პიკური ფასი, ამიტომ გამოყენებულია სრული მოდელი, რომელიც ფასის ისტორიასაც ითვალისწინებს (ტიპური ცდომილება ≈ ±18%).",
  },
};
