/** @type {import('tailwindcss').Config} */

// slate wird über CSS-Variablen (--s-XXX) gesteuert -> Theme-Umschaltung (Dark/Light)
// ohne Änderungen an den Komponenten. Dark = exakte Tailwind-slate-Werte (Live unverändert),
// Light = invertierte Rampe (siehe src/index.css).
const slate = {};
for (const k of [50, 100, 200, 300, 400, 500, 600, 700, 800, 900, 950]) {
  slate[k] = `rgb(var(--s-${k}) / <alpha-value>)`;
}

export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  // Dark ist der Default (kein Klassenname); Light = html.theme-light. Damit greift
  // `dark:` überall dort, wo NICHT theme-light gesetzt ist -> Akzentfarben können
  // „hell-lesbar als Basis + dark:dunkle-Variante" geschrieben werden.
  darkMode: ["selector", "html:not(.theme-light)"],
  theme: {
    extend: {
      colors: {
        slate,
        // "Wasser"-Akzent (Cyan/Teal) — in beiden Themes gleich.
        brand: {
          50: "rgb(var(--b-50, 236 254 255) / <alpha-value>)",   // Instanz-Auftritt (privat)
          100: "rgb(var(--b-100, 207 250 254) / <alpha-value>)",   // Instanz-Auftritt (privat)
          200: "rgb(var(--b-200, 165 243 252) / <alpha-value>)",   // Instanz-Auftritt (privat)
          300: "rgb(var(--b-300, 103 232 249) / <alpha-value>)",   // Instanz-Auftritt (privat)
          400: "rgb(var(--b-400, 34 211 238) / <alpha-value>)",   // Instanz-Auftritt (privat)
          500: "rgb(var(--b-500, 6 182 212) / <alpha-value>)",   // Instanz-Auftritt (privat)
          600: "rgb(var(--b-600, 8 145 178) / <alpha-value>)",   // Instanz-Auftritt (privat)
          700: "rgb(var(--b-700, 14 116 144) / <alpha-value>)",   // Instanz-Auftritt (privat)
        },
      },
      // Instanz-Auftritt: Radien und Linien ueber Variablen, Standard = Tailwind-Werte.
      borderRadius: { lg: "var(--r-lg, 0.5rem)", xl: "var(--r-xl, 0.75rem)", "2xl": "var(--r-2xl, 1rem)" },
      borderWidth: { DEFAULT: "var(--line, 1px)" },
      fontFamily: {
        sans: [
          "var(--font-inst, Inter)",
          "system-ui",
          "-apple-system",
          "Segoe UI",
          "Roboto",
          "sans-serif",
        ],
      },
    },
  },
  plugins: [],
};
