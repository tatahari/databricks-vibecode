import { useState, useEffect, useCallback } from "react";

type Theme = "dark" | "light";

const STORAGE_KEY = "savera-theme";

function getInitialTheme(): Theme {
  if (typeof window !== "undefined") {
    const stored = localStorage.getItem(STORAGE_KEY);
    if (stored === "light" || stored === "dark") return stored;
  }
  return "dark";
}

export function useTheme() {
  const [theme, setThemeState] = useState<Theme>(getInitialTheme);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    localStorage.setItem(STORAGE_KEY, theme);
  }, [theme]);

  const toggleTheme = useCallback(() => {
    setThemeState((prev) => (prev === "dark" ? "light" : "dark"));
  }, []);

  return { theme, toggleTheme };
}

/**
 * Returns Recharts-compatible color values that adapt to the current theme.
 * Must be called inside a component (reads CSS variables from the DOM).
 */
export function useChartColors() {
  const [colors, setColors] = useState(getChartColors);

  useEffect(() => {
    // Re-read after theme changes
    const observer = new MutationObserver(() => {
      setColors(getChartColors());
    });
    observer.observe(document.documentElement, {
      attributes: true,
      attributeFilter: ["data-theme"],
    });
    return () => observer.disconnect();
  }, []);

  return colors;
}

function getChartColors() {
  const style = getComputedStyle(document.documentElement);
  return {
    grid: style.getPropertyValue("--savera-border").trim() || "#2A2A45",
    axis: style.getPropertyValue("--savera-border").trim() || "#2A2A45",
    tickText: style.getPropertyValue("--savera-text-muted").trim() || "#64748B",
    legendText: style.getPropertyValue("--savera-text-secondary").trim() || "#94A3B8",
    refLine: style.getPropertyValue("--savera-border-light").trim() || "#3A3A55",
  };
}
