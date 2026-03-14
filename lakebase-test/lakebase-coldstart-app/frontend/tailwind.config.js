/** @type {import('tailwindcss').Config} */
export default {
  content: ["./index.html", "./src/**/*.{js,ts,jsx,tsx}"],
  theme: {
    extend: {
      colors: {
        databricks: {
          orange: "#FF3621",
          "orange-light": "#FF6A4D",
          "orange-dark": "#E02E1A",
          dark: "#1B1F23",
          "dark-alt": "#21262D",
          "dark-card": "#161B22",
          "dark-border": "#30363D",
          gray: "#8B949E",
          "gray-light": "#C9D1D9",
        },
      },
      animation: {
        "pulse-slow": "pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite",
        "spin-slow": "spin 2s linear infinite",
        "fade-in": "fadeIn 0.5s ease-out",
        "slide-up": "slideUp 0.5s ease-out",
        "scale-in": "scaleIn 0.3s ease-out",
        "glow-pulse": "glowPulse 2s ease-in-out infinite",
        "flow-right": "flowRight 1.5s linear infinite",
      },
      keyframes: {
        fadeIn: {
          "0%": { opacity: "0" },
          "100%": { opacity: "1" },
        },
        slideUp: {
          "0%": { opacity: "0", transform: "translateY(20px)" },
          "100%": { opacity: "1", transform: "translateY(0)" },
        },
        scaleIn: {
          "0%": { opacity: "0", transform: "scale(0.9)" },
          "100%": { opacity: "1", transform: "scale(1)" },
        },
        glowPulse: {
          "0%, 100%": { boxShadow: "0 0 20px rgba(255,54,33,0.3)" },
          "50%": { boxShadow: "0 0 40px rgba(255,54,33,0.6)" },
        },
        flowRight: {
          "0%": { left: "-10%" },
          "100%": { left: "110%" },
        },
      },
    },
  },
  plugins: [],
};
