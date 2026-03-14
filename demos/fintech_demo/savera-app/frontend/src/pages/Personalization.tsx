import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from "recharts";
import PageHeader from "../components/PageHeader";
import KPICard from "../components/KPICard";
import ChartCard from "../components/ChartCard";
import { useApi } from "../hooks/useApi";
import { useChartColors } from "../hooks/useTheme";
import { formatCompact } from "../utils/format";

// ---------- Types ----------

interface PersonalizationKPI {
  eligible_users: number;
  eligible_change_pct: number;
  recommended_users: number;
  recommended_change_pct: number;
  conversion_rate: number;
  conversion_change_pct: number;
  avg_churn_prob: number;
  churn_change_pct: number;
}

interface FunnelStage {
  stage: string;
  count: number;
  percentage: number;
}

interface ChurnHeatmapRow {
  segment: string;
  conservative: number;
  moderate: number;
  aggressive: number;
  very_aggressive: number;
}

// ---------- Helpers ----------

const FUNNEL_COLORS = ["#0066FF", "#3388FF", "#16A34A", "#F59E0B", "#DC2626"];

function getHeatmapColor(value: number): string {
  if (value >= 0.7) return "bg-red-600/80";
  if (value >= 0.5) return "bg-red-500/60";
  if (value >= 0.35) return "bg-orange-500/50";
  if (value >= 0.2) return "bg-yellow-500/40";
  if (value >= 0.1) return "bg-green-500/30";
  return "bg-green-600/20";
}

function getHeatmapTextColor(value: number): string {
  if (value >= 0.5) return "text-white";
  return "text-savera-text-secondary";
}

function ChartTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-savera-surface border border-savera-border rounded-lg px-3 py-2 shadow-lg">
      <p className="text-xs font-medium text-savera-text mb-1">{label}</p>
      {payload.map((entry: any, i: number) => (
        <p key={i} className="text-xs text-savera-text-secondary">
          <span style={{ color: entry.color }}>{entry.name}: </span>
          {typeof entry.value === "number"
            ? entry.value.toLocaleString("en-IN")
            : entry.value}
        </p>
      ))}
    </div>
  );
}

// ---------- Page ----------

function Personalization() {
  const cc = useChartColors();
  const {
    data: kpis,
    loading: kpiLoading,
  } = useApi<PersonalizationKPI>("/api/personalization/kpis");

  const {
    data: funnel,
    loading: funnelLoading,
    error: funnelError,
    refetch: refetchFunnel,
  } = useApi<FunnelStage[]>("/api/personalization/funnel");

  const {
    data: heatmap,
    loading: heatmapLoading,
    error: heatmapError,
    refetch: refetchHeatmap,
  } = useApi<ChurnHeatmapRow[]>("/api/personalization/churn-heatmap");

  const riskProfiles = ["conservative", "moderate", "aggressive", "very_aggressive"];
  const riskProfileLabels: Record<string, string> = {
    conservative: "Conservative",
    moderate: "Moderate",
    aggressive: "Aggressive",
    very_aggressive: "Very Aggressive",
  };

  return (
    <>
      <PageHeader
        title="Personalization & Growth"
        subtitle="AI-powered recommendation engine performance and churn analytics"
      />

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <KPICard
          title="Eligible Users"
          value={kpis ? formatCompact(kpis.eligible_users) : "--"}
          change={kpis?.eligible_change_pct}
          changeLabel="vs last month"
          loading={kpiLoading}
          sparklineColor="#0066FF"
        />
        <KPICard
          title="Recommended"
          value={kpis ? formatCompact(kpis.recommended_users) : "--"}
          change={kpis?.recommended_change_pct}
          changeLabel="received recommendations"
          loading={kpiLoading}
          sparklineColor="#16A34A"
        />
        <KPICard
          title="Conversion Rate"
          value={kpis ? `${kpis.conversion_rate.toFixed(1)}%` : "--"}
          change={kpis?.conversion_change_pct}
          changeLabel="vs last month"
          loading={kpiLoading}
          sparklineColor="#F59E0B"
        />
        <KPICard
          title="Avg Churn Probability"
          value={kpis ? `${(kpis.avg_churn_prob * 100).toFixed(1)}%` : "--"}
          change={kpis?.churn_change_pct}
          changeLabel="vs last month"
          loading={kpiLoading}
          sparklineColor="#DC2626"
        />
      </div>

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        {/* Recommendation Funnel */}
        <ChartCard
          title="Recommendation Funnel"
          subtitle="User journey from eligibility to conversion"
          loading={funnelLoading}
          error={funnelError}
          onRetry={refetchFunnel}
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={funnel || []}
              layout="vertical"
              margin={{ top: 5, right: 40, left: 20, bottom: 5 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                stroke={cc.grid}
                horizontal={false}
              />
              <XAxis
                type="number"
                tick={{ fill: cc.tickText, fontSize: 11 }}
                axisLine={{ stroke: cc.axis }}
                tickLine={false}
                tickFormatter={(v) => formatCompact(v)}
              />
              <YAxis
                type="category"
                dataKey="stage"
                tick={{ fill: cc.legendText, fontSize: 11 }}
                axisLine={false}
                tickLine={false}
                width={120}
              />
              <Tooltip content={<ChartTooltip />} />
              <Bar
                dataKey="count"
                name="Users"
                radius={[0, 4, 4, 0]}
                barSize={28}
              >
                {(funnel || []).map((_, index) => (
                  <Cell
                    key={`cell-${index}`}
                    fill={FUNNEL_COLORS[index % FUNNEL_COLORS.length]}
                  />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        {/* Churn Heatmap */}
        <ChartCard
          title="Churn Probability Heatmap"
          subtitle="Average churn probability by segment and risk profile"
          loading={heatmapLoading}
          error={heatmapError}
          onRetry={refetchHeatmap}
          minHeight="h-auto"
        >
          <div className="overflow-auto">
            <table className="w-full">
              <thead>
                <tr>
                  <th className="text-left text-xs font-semibold text-savera-text-muted uppercase tracking-wide py-3 px-3">
                    Segment
                  </th>
                  {riskProfiles.map((rp) => (
                    <th
                      key={rp}
                      className="text-center text-xs font-semibold text-savera-text-muted uppercase tracking-wide py-3 px-2"
                    >
                      {riskProfileLabels[rp]}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(heatmap || []).map((row) => (
                  <tr key={row.segment}>
                    <td className="py-2 px-3 text-sm font-medium text-savera-text">
                      {row.segment}
                    </td>
                    {riskProfiles.map((rp) => {
                      const val = (row as any)[rp] as number;
                      return (
                        <td key={rp} className="py-2 px-2">
                          <div
                            className={`rounded-lg py-2 px-3 text-center text-sm font-semibold ${getHeatmapColor(val)} ${getHeatmapTextColor(val)} transition-colors`}
                          >
                            {(val * 100).toFixed(0)}%
                          </div>
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>

            {/* Legend */}
            <div className="flex items-center gap-4 mt-4 px-3 pt-3 border-t border-savera-border/50">
              <span className="text-xs text-savera-text-muted">
                Churn Risk:
              </span>
              <div className="flex items-center gap-1">
                <div className="w-4 h-3 rounded bg-green-600/20" />
                <span className="text-[10px] text-savera-text-muted">Low</span>
              </div>
              <div className="flex items-center gap-1">
                <div className="w-4 h-3 rounded bg-yellow-500/40" />
                <span className="text-[10px] text-savera-text-muted">
                  Medium
                </span>
              </div>
              <div className="flex items-center gap-1">
                <div className="w-4 h-3 rounded bg-orange-500/50" />
                <span className="text-[10px] text-savera-text-muted">
                  High
                </span>
              </div>
              <div className="flex items-center gap-1">
                <div className="w-4 h-3 rounded bg-red-600/80" />
                <span className="text-[10px] text-savera-text-muted">
                  Critical
                </span>
              </div>
            </div>
          </div>
        </ChartCard>
      </div>
    </>
  );
}

export default Personalization;
