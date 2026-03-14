/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        savera: {
          bg: "var(--savera-bg)",
          surface: "var(--savera-surface)",
          "surface-light": "var(--savera-surface-light)",
          border: "var(--savera-border)",
          "border-light": "var(--savera-border-light)",
          primary: "#0066FF",
          "primary-light": "#3388FF",
          success: "#16A34A",
          warning: "#F59E0B",
          danger: "#DC2626",
          text: "var(--savera-text)",
          "text-secondary": "var(--savera-text-secondary)",
          "text-muted": "var(--savera-text-muted)",
        },
      },
      fontFamily: {
        sans: ["Inter", "system-ui", "sans-serif"],
      },
      boxShadow: {
        card: "var(--savera-shadow-card)",
        "card-hover": "var(--savera-shadow-card-hover)",
      },
    },
  },
  plugins: [],
};
