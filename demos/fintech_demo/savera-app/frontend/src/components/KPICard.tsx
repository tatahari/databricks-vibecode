import {
  LineChart,
  Line,
  ResponsiveContainer,
  YAxis,
} from "recharts";

interface KPICardProps {
  title: string;
  value: string;
  subtitle?: string;
  change?: number;
  changeLabel?: string;
  sparklineData?: number[];
  sparklineColor?: string;
  loading?: boolean;
}

function KPICard({
  title,
  value,
  subtitle,
  change,
  changeLabel,
  sparklineData,
  sparklineColor = "#0066FF",
  loading = false,
}: KPICardProps) {
  if (loading) {
    return (
      <div className="glass-card p-5 transition-all duration-200">
        <div className="skeleton h-3 w-24 mb-3 rounded" />
        <div className="skeleton h-8 w-32 mb-2 rounded" />
        <div className="skeleton h-3 w-20 rounded" />
      </div>
    );
  }

  const isPositive = change !== undefined && change >= 0;
  const changeColor = isPositive ? "text-savera-success" : "text-savera-danger";
  const arrow = isPositive ? "\u2191" : "\u2193";

  const chartData = sparklineData?.map((v) => ({ value: v })) ?? [];

  return (
    <div className="glass-card p-5 transition-all duration-200 hover:shadow-card-hover group relative overflow-hidden">
      {/* Subtle colored top accent bar — visible in light mode */}
      <div
        className="absolute top-0 left-0 right-0 h-[3px] rounded-t-xl"
        style={{
          backgroundColor: sparklineColor,
          opacity: "var(--savera-kpi-accent-opacity, 0)",
        }}
      />

      <div className="flex items-start justify-between">
        <div className="flex-1 min-w-0">
          <p className="text-xs font-medium text-savera-text-muted uppercase tracking-wide mb-1">
            {title}
          </p>
          <p className="text-2xl font-bold text-savera-text tracking-tight mb-1">
            {value}
          </p>
          <div className="flex items-center gap-2">
            {change !== undefined && (
              <span className={`text-xs font-semibold ${changeColor}`}>
                {arrow} {Math.abs(change).toFixed(1)}%
              </span>
            )}
            {(changeLabel || subtitle) && (
              <span className="text-xs text-savera-text-muted">
                {changeLabel || subtitle}
              </span>
            )}
          </div>
        </div>

        {chartData.length > 1 && (
          <div className="w-20 h-10 ml-3 opacity-70 group-hover:opacity-100 transition-opacity">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={chartData}>
                <YAxis domain={["dataMin", "dataMax"]} hide />
                <Line
                  type="monotone"
                  dataKey="value"
                  stroke={sparklineColor}
                  strokeWidth={2}
                  dot={false}
                  isAnimationActive={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
      </div>
    </div>
  );
}

export default KPICard;
