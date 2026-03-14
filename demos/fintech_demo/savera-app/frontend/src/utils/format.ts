/**
 * Format a number in the Indian numbering system (12,34,567)
 */
export function formatIndianNumber(num: number): string {
  const str = Math.abs(num).toFixed(0);
  if (str.length <= 3) return (num < 0 ? "-" : "") + str;

  const lastThree = str.slice(-3);
  const remaining = str.slice(0, -3);
  const formatted =
    remaining.replace(/\B(?=(\d{2})+(?!\d))/g, ",") + "," + lastThree;
  return (num < 0 ? "-" : "") + formatted;
}

/**
 * Format currency in Indian format with Crore/Lakh notation
 */
export function formatCurrency(
  value: number,
  options: {
    showSymbol?: boolean;
    compact?: boolean;
    decimals?: number;
  } = {}
): string {
  const { showSymbol = true, compact = true, decimals = 2 } = options;
  const symbol = showSymbol ? "\u20B9" : "";

  if (compact) {
    if (Math.abs(value) >= 10000000) {
      // 1 Crore = 10,000,000
      const crore = value / 10000000;
      return `${symbol}${crore.toFixed(decimals)} Cr`;
    }
    if (Math.abs(value) >= 100000) {
      // 1 Lakh = 100,000
      const lakh = value / 100000;
      return `${symbol}${lakh.toFixed(decimals)} L`;
    }
    if (Math.abs(value) >= 1000) {
      return `${symbol}${(value / 1000).toFixed(1)}K`;
    }
  }

  return `${symbol}${formatIndianNumber(value)}`;
}

/**
 * Format a percentage value
 */
export function formatPercent(value: number, decimals = 1): string {
  return `${value >= 0 ? "+" : ""}${value.toFixed(decimals)}%`;
}

/**
 * Format large numbers compactly (e.g., 12.5K, 3.2L, 1.8Cr)
 */
export function formatCompact(value: number): string {
  if (Math.abs(value) >= 10000000) {
    return `${(value / 10000000).toFixed(1)} Cr`;
  }
  if (Math.abs(value) >= 100000) {
    return `${(value / 100000).toFixed(1)} L`;
  }
  if (Math.abs(value) >= 1000) {
    return `${(value / 1000).toFixed(1)}K`;
  }
  return value.toFixed(0);
}

/**
 * Get color class based on change direction
 */
export function getChangeColor(value: number): string {
  if (value > 0) return "text-savera-success";
  if (value < 0) return "text-savera-danger";
  return "text-savera-text-muted";
}

/**
 * Get severity color
 */
export function getSeverityColor(
  severity: string
): { bg: string; text: string; dot: string } {
  switch (severity.toLowerCase()) {
    case "critical":
    case "high":
      return {
        bg: "bg-red-500/10",
        text: "text-red-400",
        dot: "bg-red-500",
      };
    case "medium":
    case "warning":
      return {
        bg: "bg-yellow-500/10",
        text: "text-yellow-400",
        dot: "bg-yellow-500",
      };
    case "low":
      return {
        bg: "bg-green-500/10",
        text: "text-green-400",
        dot: "bg-green-500",
      };
    default:
      return {
        bg: "bg-blue-500/10",
        text: "text-blue-400",
        dot: "bg-blue-500",
      };
  }
}
