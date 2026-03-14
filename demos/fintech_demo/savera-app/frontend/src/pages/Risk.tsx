import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  Cell,
} from "recharts";
import PageHeader from "../components/PageHeader";
import KPICard from "../components/KPICard";
import ChartCard from "../components/ChartCard";
import { useApi } from "../hooks/useApi";
import { useChartColors } from "../hooks/useTheme";
import { getSeverityColor } from "../utils/format";

// ---------- Types ----------

interface RiskKPI {
  total_var_99: number;
  var_change_pct: number;
  active_breaches: number;
  breaches_change_pct: number;
  avg_volatility: number;
  volatility_change_pct: number;
  compliance_score: number;
  compliance_change_pct: number;
}

interface PortfolioRisk {
  dimension: string;
  var_95: number;
  var_99: number;
}

interface LimitBreach {
  id: string;
  metric: string;
  limit_value: number;
  current_value: number;
  breach_pct: number;
  severity: string;
  portfolio: string;
  timestamp: string;
}

interface SectorConcentration {
  sector: string;
  weight_pct: number;
  limit_pct: number;
}

// ---------- Custom tooltip ----------

function ChartTooltip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-savera-surface border border-savera-border rounded-lg px-3 py-2 shadow-lg">
      <p className="text-xs font-medium text-savera-text mb-1">{label}</p>
      {payload.map((entry: any, i: number) => (
        <p key={i} className="text-xs text-savera-text-secondary">
          <span style={{ color: entry.color }}>{entry.name}: </span>
          {typeof entry.value === "number"
            ? entry.value.toFixed(2) + "%"
            : entry.value}
        </p>
      ))}
    </div>
  );
}

// ---------- Page ----------

function Risk() {
  const cc = useChartColors();
  const {
    data: kpis,
    loading: kpiLoading,
  } = useApi<RiskKPI>("/api/risk/kpis");

  const {
    data: portfolioRisk,
    loading: prLoading,
    error: prError,
    refetch: refetchPr,
  } = useApi<PortfolioRisk[]>("/api/risk/portfolio-risk");

  const {
    data: breaches,
    loading: brLoading,
    error: brError,
    refetch: refetchBr,
  } = useApi<LimitBreach[]>("/api/risk/limit-breaches");

  const {
    data: sectors,
    loading: scLoading,
    error: scError,
    refetch: refetchSc,
  } = useApi<SectorConcentration[]>("/api/risk/sector-concentration");

  return (
    <>
      <PageHeader
        title="Risk & Compliance"
        subtitle="Portfolio risk metrics, limit monitoring, and regulatory compliance"
      />

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <KPICard
          title="Total VaR (99%)"
          value={kpis ? `${kpis.total_var_99.toFixed(2)}%` : "--"}
          change={kpis?.var_change_pct}
          changeLabel="vs last week"
          loading={kpiLoading}
          sparklineColor="#DC2626"
        />
        <KPICard
          title="Active Breaches"
          value={kpis ? `${kpis.active_breaches}` : "--"}
          change={kpis?.breaches_change_pct}
          changeLabel="vs last week"
          loading={kpiLoading}
          sparklineColor="#F59E0B"
        />
        <KPICard
          title="Avg Volatility"
          value={kpis ? `${kpis.avg_volatility.toFixed(2)}%` : "--"}
          change={kpis?.volatility_change_pct}
          changeLabel="vs last week"
          loading={kpiLoading}
          sparklineColor="#0066FF"
        />
        <KPICard
          title="Compliance Score"
          value={kpis ? `${kpis.compliance_score.toFixed(0)}/100` : "--"}
          change={kpis?.compliance_change_pct}
          changeLabel="vs last month"
          loading={kpiLoading}
          sparklineColor="#16A34A"
        />
      </div>

      {/* Charts Row 1 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        {/* Portfolio VaR */}
        <ChartCard
          title="Portfolio Value at Risk"
          subtitle="VaR at 95% and 99% confidence by dimension"
          loading={prLoading}
          error={prError}
          onRetry={refetchPr}
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={portfolioRisk || []}
              margin={{ top: 5, right: 20, left: 10, bottom: 5 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                stroke={cc.grid}
                vertical={false}
              />
              <XAxis
                dataKey="dimension"
                tick={{ fill: cc.tickText, fontSize: 11 }}
                axisLine={{ stroke: cc.axis }}
                tickLine={false}
              />
              <YAxis
                tick={{ fill: cc.tickText, fontSize: 11 }}
                axisLine={false}
                tickLine={false}
                tickFormatter={(v) => `${v}%`}
              />
              <Tooltip content={<ChartTooltip />} />
              <Legend
                wrapperStyle={{ fontSize: 11, color: cc.legendText }}
              />
              <Bar
                dataKey="var_95"
                name="VaR 95%"
                fill="#F59E0B"
                radius={[3, 3, 0, 0]}
                barSize={20}
              />
              <Bar
                dataKey="var_99"
                name="VaR 99%"
                fill="#DC2626"
                radius={[3, 3, 0, 0]}
                barSize={20}
              />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>

        {/* Sector Concentration */}
        <ChartCard
          title="Sector Concentration"
          subtitle="Portfolio weight vs regulatory limits by sector"
          loading={scLoading}
          error={scError}
          onRetry={refetchSc}
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={sectors || []}
              layout="vertical"
              margin={{ top: 5, right: 30, left: 20, bottom: 5 }}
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
                tickFormatter={(v) => `${v}%`}
                domain={[0, "auto"]}
              />
              <YAxis
                type="category"
                dataKey="sector"
                tick={{ fill: cc.legendText, fontSize: 11 }}
                axisLine={false}
                tickLine={false}
                width={100}
              />
              <Tooltip
                content={({ active, payload, label }: any) => {
                  if (!active || !payload?.length) return null;
                  return (
                    <div className="bg-savera-surface border border-savera-border rounded-lg px-3 py-2 shadow-lg">
                      <p className="text-xs font-medium text-savera-text mb-1">
                        {label}
                      </p>
                      {payload.map((entry: any, i: number) => (
                        <p
                          key={i}
                          className="text-xs text-savera-text-secondary"
                        >
                          <span style={{ color: entry.color }}>
                            {entry.name}:{" "}
                          </span>
                          {entry.value.toFixed(1)}%
                        </p>
                      ))}
                    </div>
                  );
                }}
              />
              <Legend
                wrapperStyle={{ fontSize: 11, color: cc.legendText }}
              />
              <Bar
                dataKey="weight_pct"
                name="Current Weight"
                fill="#0066FF"
                radius={[0, 3, 3, 0]}
                barSize={14}
              />
              <Bar
                dataKey="limit_pct"
                name="Limit"
                fill={cc.refLine}
                radius={[0, 3, 3, 0]}
                barSize={14}
              />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      {/* Limit Breaches Table */}
      <ChartCard
        title="Limit Breaches"
        subtitle="Active regulatory and internal limit violations"
        loading={brLoading}
        error={brError}
        onRetry={refetchBr}
        minHeight="h-auto"
      >
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="border-b border-savera-border">
                {[
                  "Severity",
                  "Metric",
                  "Portfolio",
                  "Limit",
                  "Current",
                  "Breach %",
                  "Timestamp",
                ].map((header) => (
                  <th
                    key={header}
                    className="text-left text-xs font-semibold text-savera-text-muted uppercase tracking-wide py-3 px-3"
                  >
                    {header}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(breaches || []).length === 0 ? (
                <tr>
                  <td
                    colSpan={7}
                    className="py-8 text-center text-sm text-savera-text-muted"
                  >
                    No active breaches found
                  </td>
                </tr>
              ) : (
                (breaches || []).map((breach) => {
                  const severity = getSeverityColor(breach.severity);
                  return (
                    <tr
                      key={breach.id}
                      className="border-b border-savera-border/50 hover:bg-savera-surface-light/50 transition-colors"
                    >
                      <td className="py-3 px-3">
                        <span
                          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ${severity.bg} ${severity.text}`}
                        >
                          <span
                            className={`w-1.5 h-1.5 rounded-full ${severity.dot}`}
                          />
                          {breach.severity}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-sm text-savera-text font-medium">
                        {breach.metric}
                      </td>
                      <td className="py-3 px-3 text-sm text-savera-text-secondary">
                        {breach.portfolio}
                      </td>
                      <td className="py-3 px-3 text-sm text-savera-text-secondary font-mono">
                        {breach.limit_value.toFixed(2)}
                      </td>
                      <td className="py-3 px-3 text-sm text-savera-text font-mono font-medium">
                        {breach.current_value.toFixed(2)}
                      </td>
                      <td className="py-3 px-3">
                        <span
                          className={`text-sm font-semibold ${
                            breach.breach_pct > 20
                              ? "text-savera-danger"
                              : breach.breach_pct > 10
                                ? "text-savera-warning"
                                : "text-savera-text-secondary"
                          }`}
                        >
                          +{breach.breach_pct.toFixed(1)}%
                        </span>
                      </td>
                      <td className="py-3 px-3 text-xs text-savera-text-muted">
                        {new Date(breach.timestamp).toLocaleString("en-IN", {
                          day: "numeric",
                          month: "short",
                          hour: "2-digit",
                          minute: "2-digit",
                        })}
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </ChartCard>
    </>
  );
}

export default Risk;
