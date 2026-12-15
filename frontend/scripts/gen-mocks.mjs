// Generates deterministic mock fixtures matching PLAN.md shapes (players are synthetic).
// League strengths are the real ones (ml/artifacts/league_strength.json, EUR million) and the
// model metrics are copied from ml/artifacts/metrics.json when it exists.
// Usage: node scripts/gen-mocks.mjs   (writes src/mocks/fixtures/*.json)
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const out = join(dirname(fileURLToPath(import.meta.url)), "..", "src", "mocks", "fixtures");
let seed = 20261215;
const rnd = () => ((seed = (seed * 1664525 + 1013904223) % 4294967296) / 4294967296);
const pick = (a) => a[Math.floor(rnd() * a.length)];
const gauss = () => { let u = 0, v = 0; while (!u) u = rnd(); while (!v) v = rnd(); return Math.sqrt(-2 * Math.log(u)) * Math.cos(2 * Math.PI * v); };
const round = (x, d = 0) => Math.round(x * 10 ** d) / 10 ** d;

// strength = real league_strength (median player value, EUR million, season 2025/26)
const leagues = [
  { id: "GB1", name: "Premier League", strength: 18.0, clubs: ["Arsenal FC", "Brighton & Hove Albion", "Brentford FC", "Fulham FC"] },
  { id: "ES1", name: "LaLiga", strength: 3.5, clubs: ["Real Sociedad", "Villarreal CF", "Girona FC"] },
  { id: "IT1", name: "Serie A", strength: 5.0, clubs: ["Atalanta BC", "Bologna FC 1909", "Udinese Calcio"] },
  { id: "L1", name: "Bundesliga", strength: 4.0, clubs: ["SC Freiburg", "1.FSV Mainz 05", "VfB Stuttgart"] },
  { id: "FR1", name: "Ligue 1", strength: 4.5, clubs: ["Stade Rennais FC", "LOSC Lille", "RC Lens"] },
  { id: "PO1", name: "Liga Portugal", strength: 1.0, clubs: ["SC Braga", "Vitória Guimarães", "Boavista FC"] },
  { id: "NL1", name: "Eredivisie", strength: 0.9, clubs: ["AZ Alkmaar", "FC Twente", "FC Utrecht"] },
  { id: "TR1", name: "Süper Lig", strength: 1.0, clubs: ["Trabzonspor", "Kasımpaşa", "Samsunspor"] },
  { id: "SC1", name: "Scottish Premiership", strength: 0.4, clubs: ["Heart of Midlothian", "Aberdeen FC", "Hibernian FC", "Motherwell FC", "Kilmarnock FC"] },
];
// 0..1 position of a strength on the log scale between the weakest and strongest league
const quality = (s) => Math.log(s / 0.4) / Math.log(18 / 0.4);
const geFirst = ["Giorgi", "Luka", "Nika", "Saba", "Levan", "Davit", "Irakli", "Lasha", "Otar", "Zurab", "Tornike", "Beka", "Gabriel", "Sandro"];
const geLast = ["Beridze", "Kapanadze", "Lomidze", "Tsiklauri", "Gelashvili", "Chkheidze", "Maisuradze", "Abuladze", "Kiknadze", "Japaridze", "Gogichaishvili", "Nozadze", "Kvaratsava", "Mgeladze"];
const euFirst = ["Lucas", "Mateo", "Jonas", "Elias", "Tomás", "Rafael", "Kevin", "Noah", "Hugo", "Marco", "Emil", "Adrien", "Bruno", "Ivan", "Sami", "Yusuf", "Leon", "Diego"];
const euLast = ["Moreau", "Silva", "Hartmann", "Ferreira", "Rossi", "Jansen", "Okafor", "Lindqvist", "Navarro", "Kowalski", "Dubois", "Yılmaz", "Costa", "Bergmann", "Marchetti", "De Vries", "Petrović", "Almeida"];
const nations = ["Georgia", "France", "Spain", "Portugal", "Germany", "Brazil", "Netherlands", "Italy", "Nigeria", "Sweden", "Croatia", "Türkiye", "Poland"];
const posSub = {
  Goalkeeper: ["Goalkeeper"],
  Defender: ["Centre-Back", "Left-Back", "Right-Back"],
  Midfield: ["Central Midfield", "Defensive Midfield", "Attacking Midfield"],
  Attack: ["Centre-Forward", "Left Winger", "Right Winger"],
};
const positions = Object.keys(posSub);

const players = [];
let pid = 100001;
let clubId = 1;
const clubs = [];
for (const lg of leagues) for (const c of lg.clubs) clubs.push({ id: clubId++, name: c, league_id: lg.id });

for (let i = 0; i < 96; i++) {
  const lg = i < 22 ? leagues[8] : pick(leagues.slice(0, 8));
  const q = quality(lg.strength);
  const club = pick(clubs.filter((c) => c.league_id === lg.id));
  const isGe = rnd() < 0.2;
  const name = isGe ? `${pick(geFirst)} ${pick(geLast)}` : `${pick(euFirst)} ${pick(euLast)}`;
  const position = pick(positions);
  const age = round(17 + rnd() * 17, 1);
  const appearances = Math.floor(6 + rnd() * 32);
  const minutes = Math.floor(appearances * (35 + rnd() * 55));
  const attackK = position === "Attack" ? 0.45 : position === "Midfield" ? 0.2 : position === "Defender" ? 0.06 : 0;
  const goals = Math.max(0, Math.round((minutes / 90) * attackK * (0.5 + rnd())));
  const assists = Math.max(0, Math.round((minutes / 90) * attackK * 0.6 * (0.4 + rnd())));
  const g90 = minutes ? (goals / minutes) * 90 : 0;
  const a90 = minutes ? (assists / minutes) * 90 : 0;
  const hasFc = lg.id !== "SC1" || rnd() < 0.35;
  const ovr = Math.round(55 + q * 22 + gauss() * 4);
  const fc = (base) => (hasFc ? Math.max(30, Math.min(95, Math.round(base + gauss() * 6))) : null);
  // "true" log-value model
  const ageCurve = -0.012 * (age - 25) ** 2;
  const logTrue = 12.6 + 3.2 * q + 1.1 * (g90 + a90) + ageCurve + 0.00012 * minutes + (hasFc ? 0.06 * (ovr - 65) : 0);
  const market = Math.max(25000, Math.round(Math.exp(logTrue + gauss() * 0.35) / 25000) * 25000);
  const predicted = Math.round(Math.exp(logTrue + gauss() * 0.18) / 1000) * 1000;
  const diff = ((predicted - market) / market) * 100;
  const status = diff > 20 ? "undervalued" : diff < -20 ? "overvalued" : "fair";
  // valuation history: 6–10 points twice a year
  const hist = [];
  const n = 5 + Math.floor(rnd() * 6);
  let v = market * (0.25 + rnd() * 0.6);
  for (let k = n - 1; k >= 0; k--) {
    const d = new Date(Date.UTC(2026, 5 - k * 6, 1 + Math.floor(rnd() * 20)));
    hist.push({ date: d.toISOString().slice(0, 10), value_eur: Math.round(v / 25000) * 25000 || 25000 });
    v = v * (0.85 + rnd() * 0.45);
  }
  hist[hist.length - 1].value_eur = market;
  const peak = Math.max(...hist.slice(0, -1).map((h) => h.value_eur), 0) || null;
  players.push({
    player_id: pid++,
    name,
    age,
    position,
    sub_position: pick(posSub[position]),
    foot: pick(["right", "right", "left", "both"]),
    height_cm: Math.round(170 + rnd() * 24),
    nationality: isGe ? "Georgia" : pick(nations),
    club_id: club.id,
    club_name: club.name,
    league_id: lg.id,
    league_name: lg.name,
    league_strength: lg.strength,
    season: 2025,
    minutes,
    appearances,
    goals,
    assists,
    yellow_cards: Math.floor(rnd() * 9),
    red_cards: rnd() < 0.1 ? 1 : 0,
    goals_per90: round(g90, 2),
    assists_per90: round(a90, 2),
    ga_per90: round(g90 + a90, 2),
    minutes_share: round(Math.min(1, minutes / 3060), 2),
    contract_months_left: rnd() < 0.1 ? null : Math.floor(3 + rnd() * 48),
    international_caps: isGe && rnd() < 0.5 ? Math.floor(rnd() * 40) : Math.floor(rnd() * 20),
    peak_market_value_eur: peak,
    fc_overall: hasFc ? ovr : null,
    fc_potential: hasFc ? Math.max(ovr, Math.round(ovr + Math.max(0, 27 - age) * 1.2)) : null,
    fc_pace: fc(position === "Attack" ? 78 : 68),
    fc_shooting: fc(position === "Attack" ? 74 : position === "Midfield" ? 62 : 45),
    fc_passing: fc(position === "Midfield" ? 74 : 60),
    fc_dribbling: fc(position === "Goalkeeper" ? 35 : 68),
    fc_defending: fc(position === "Defender" ? 74 : position === "Midfield" ? 62 : 35),
    fc_physic: fc(70),
    market_value_eur: market,
    predicted_value_eur: predicted,
    diff_pct: round(diff, 1),
    status,
    image_url: null,
    low_minutes: minutes < 300,
    valuation_history: hist,
  });
}

const metricsPath = join(dirname(fileURLToPath(import.meta.url)), "..", "..", "ml", "artifacts", "metrics.json");
const meta = {
  leagues: leagues.map(({ id, name }) => ({ id, name })),
  positions,
  clubs,
  age_range: [Math.floor(Math.min(...players.map((p) => p.age))), Math.ceil(Math.max(...players.map((p) => p.age)))],
  league_strengths: [...leagues].sort((a, b) => b.strength - a.strength).map(({ id, name, strength }) => ({ id, name, league_strength: strength })),
  league_strength_range: [0.4, 18.0],
  metrics: existsSync(metricsPath) ? JSON.parse(readFileSync(metricsPath, "utf8")) : {},
};
writeFileSync(join(out, "players.json"), JSON.stringify(players));
writeFileSync(join(out, "meta.json"), JSON.stringify(meta, null, 2));
console.log(`wrote ${players.length} players`);
