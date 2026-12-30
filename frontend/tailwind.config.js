/** Colors are CSS custom properties (see src/index.css) so light and dark are swapped in one place. */
export default {
  content: ["./index.html", "./src/**/*.{ts,tsx}"],
  theme: {
    extend: {
      colors: {
        page: "var(--surface-0)",
        surface: "var(--surface-1)",
        sunken: "var(--surface-2)",
        line: "var(--border)",
        ink: "var(--text-primary)",
        muted: "var(--text-secondary)",
        accent: "var(--series-1)",
        witness: "var(--series-3)",
        context: "var(--context)",
        good: "var(--status-good)",
        warn: "var(--status-warning)",
        bad: "var(--status-critical)",
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "-apple-system", "Segoe UI", "Roboto", "sans-serif"],
        mono: ["JetBrains Mono", "ui-monospace", "SFMono-Regular", "Consolas", "monospace"],
      },
    },
  },
  plugins: [],
};
