/** @type {import('tailwindcss').Config} */

// Palette colours are CSS variables (RGB channels) defined in src/index.css:
// light values on :root, dark values on html.dark. `<alpha-value>` keeps opacity
// modifiers such as bg-paper/70 or ring-model/25 working.
const v = (name) => `rgb(var(--${name}) / <alpha-value>)`;

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  darkMode: "class",
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Noto Sans Georgian Variable"', "system-ui", "sans-serif"],
      },
      colors: {
        // sidebar / brand greens: identical in both themes
        turf: { 950: "#072219", 900: "#0B3326", 800: "#114636", 700: "#1A5A46", 600: "#2B7259" },
        chalk: "#E8EFE9",
        paper: v("paper"),
        surface: v("surface"),
        ink: { DEFAULT: v("ink"), 2: v("ink-2"), 3: v("ink-3") },
        line: { DEFAULT: v("line"), strong: v("line-strong") },
        model: { DEFAULT: v("model"), soft: v("model-soft") },
        under: { DEFAULT: v("under"), fill: "#0AAC23", soft: v("under-soft") },
        over: { DEFAULT: v("over"), fill: "#F18A59", soft: v("over-soft") },
        fair: { DEFAULT: v("fair"), soft: v("fair-soft") },
        caution: { DEFAULT: v("caution"), soft: v("caution-soft"), line: v("caution-line") },
      },
      fontSize: {
        "2xs": ["0.6875rem", { lineHeight: "1rem" }],
      },
    },
  },
  plugins: [],
};
