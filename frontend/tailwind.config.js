/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      fontFamily: {
        sans: ['"Noto Sans Georgian Variable"', "system-ui", "sans-serif"],
      },
      colors: {
        turf: { 950: "#072219", 900: "#0B3326", 800: "#114636", 700: "#1A5A46", 600: "#2B7259" },
        chalk: "#E8EFE9",
        paper: "#F1F4F2",
        ink: { DEFAULT: "#14201B", 2: "#45524C", 3: "#5F6B66" },
        line: { DEFAULT: "#DCE3DF", strong: "#C3CCC7" },
        model: { DEFAULT: "#2F5BD3", soft: "#E6ECFB" },
        under: { DEFAULT: "#0B7A2A", fill: "#0AAC23", soft: "#E3F4E6" },
        over: { DEFAULT: "#B4400E", fill: "#F18A59", soft: "#FCEDE4" },
        fair: { DEFAULT: "#4E5A55", soft: "#ECEFED" },
        caution: { DEFAULT: "#7A5200", soft: "#FFF4D6", line: "#EBD08F" },
      },
      fontSize: {
        "2xs": ["0.6875rem", { lineHeight: "1rem" }],
      },
    },
  },
  plugins: [],
};
