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
import { formatCompact, getSeverityColor } from "../utils/format";

// ---------- Types ----------

interface KycKPI {
  total_applications: number;
  applications_change_pct: number;
  verification_rate: number;
  verification_change_pct: number;
  open_alerts: number;
  alerts_change_pct: number;
  avg_resolution_days: number;
  resolution_change_pct: number;
}

interface KycFunnelStage {
  stage: string;
  count: number;
  conversion_pct: number;
}

interface AmlAlertGroup {
  alert_type: string;
  high: number;
  medium: number;
  low: number;
}

interface AmlAlert {
  id: string;
  alert_type: string;
  severity: string;
  customer_id: string;
  customer_name: string;
  amount: number;
  status: string;
  created_at: string;
  description: string;
}

// ---------- Helpers ----------

const FUNNEL_GRADIENT = ["#0066FF", "#3388FF", "#16A34A", "#22C55E", "#F59E0B"];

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

function getStatusStyle(status: string): { bg: string; text: string } {
  switch (status.toLowerCase()) {
    case "open":
    case "new":
      return { bg: "bg-blue-500/10", text: "text-blue-400" };
    case "under_review":
    case "investigating":
      return { bg: "bg-yellow-500/10", text: "text-yellow-400" };
    case "escalated":
      return { bg: "bg-red-500/10", text: "text-red-400" };
    case "resolved":
    case "closed":
      return { bg: "bg-green-500/10", text: "text-green-400" };
    default:
      return { bg: "bg-savera-surface-light", text: "text-savera-text-muted" };
  }
}

// ---------- Page ----------

function KycAml() {
  const cc = useChartColors();
  const {
    data: kpis,
    loading: kpiLoading,
  } = useApi<KycKPI>("/api/kyc/kpis");

  const {
    data: funnel,
    loading: funnelLoading,
    error: funnelError,
    refetch: refetchFunnel,
  } = useApi<KycFunnelStage[]>("/api/kyc/funnel");

  const {
    data: alertGroups,
    loading: agLoading,
    error: agError,
    refetch: refetchAg,
  } = useApi<AmlAlertGroup[]>("/api/kyc/aml-alert-groups");

  const {
    data: recentAlerts,
    loading: raLoading,
    error: raError,
    refetch: refetchRa,
  } = useApi<AmlAlert[]>("/api/kyc/aml-alerts");

  return (
    <>
      <PageHeader
        title="KYC / AML & Audit"
        subtitle="Customer verification pipeline, anti-money laundering alerts, and compliance audit trail"
      />

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <KPICard
          title="Total Applications"
          value={kpis ? formatCompact(kpis.total_applications) : "--"}
          change={kpis?.applications_change_pct}
          changeLabel="vs last month"
          loading={kpiLoading}
          sparklineColor="#0066FF"
        />
        <KPICard
          title="Verification Rate"
          value={kpis ? `${kpis.verification_rate.toFixed(1)}%` : "--"}
          change={kpis?.verification_change_pct}
          changeLabel="vs last month"
          loading={kpiLoading}
          sparklineColor="#16A34A"
        />
        <KPICard
          title="Open Alerts"
          value={kpis ? `${kpis.open_alerts}` : "--"}
          change={kpis?.alerts_change_pct}
          changeLabel="vs last month"
          loading={kpiLoading}
          sparklineColor="#F59E0B"
        />
        <KPICard
          title="Avg Resolution (Days)"
          value={kpis ? `${kpis.avg_resolution_days.toFixed(1)}` : "--"}
          change={kpis?.resolution_change_pct}
          changeLabel="vs last month"
          loading={kpiLoading}
          sparklineColor="#DC2626"
        />
      </div>

      {/* Charts Row */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        {/* KYC Funnel */}
        <ChartCard
          title="KYC Verification Funnel"
          subtitle="Application stages with drop-off rates"
          loading={funnelLoading}
          error={funnelError}
          onRetry={refetchFunnel}
        >
          <div className="h-full flex flex-col justify-center">
            {(funnel || []).map((stage, index) => {
              const maxCount = funnel?.[0]?.count || 1;
              const widthPct = Math.max(
                (stage.count / maxCount) * 100,
                15
              );
              const color =
                FUNNEL_GRADIENT[index % FUNNEL_GRADIENT.length];

              return (
                <div key={stage.stage} className="mb-3 last:mb-0">
                  <div className="flex items-center justify-between mb-1">
                    <span className="text-xs font-medium text-savera-text-secondary">
                      {stage.stage}
                    </span>
                    <div className="flex items-center gap-3">
                      <span className="text-xs font-semibold text-savera-text">
                        {stage.count.toLocaleString("en-IN")}
                      </span>
                      {index > 0 && (
                        <span className="text-[10px] text-savera-text-muted">
                          ({stage.conversion_pct.toFixed(1)}% from prev)
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="w-full bg-savera-surface-light rounded-full h-7 overflow-hidden">
                    <div
                      className="h-full rounded-full flex items-center px-3 transition-all duration-700 ease-out"
                      style={{
                        width: `${widthPct}%`,
                        backgroundColor: color,
                        opacity: 0.85,
                      }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
        </ChartCard>

        {/* AML Alerts by Type and Severity */}
        <ChartCard
          title="AML Alerts by Type & Severity"
          subtitle="Distribution of alerts across categories"
          loading={agLoading}
          error={agError}
          onRetry={refetchAg}
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={alertGroups || []}
              margin={{ top: 5, right: 20, left: 10, bottom: 5 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                stroke={cc.grid}
                vertical={false}
              />
              <XAxis
                dataKey="alert_type"
                tick={{ fill: cc.tickText, fontSize: 10 }}
                axisLine={{ stroke: cc.axis }}
                tickLine={false}
                interval={0}
                angle={-20}
                textAnchor="end"
                height={50}
              />
              <YAxis
                tick={{ fill: cc.tickText, fontSize: 11 }}
                axisLine={false}
                tickLine={false}
              />
              <Tooltip content={<ChartTooltip />} />
              <Legend
                wrapperStyle={{ fontSize: 11, color: cc.legendText }}
              />
              <Bar
                dataKey="high"
                name="High"
                fill="#DC2626"
                stackId="a"
                radius={[0, 0, 0, 0]}
              />
              <Bar
                dataKey="medium"
                name="Medium"
                fill="#F59E0B"
                stackId="a"
              />
              <Bar
                dataKey="low"
                name="Low"
                fill="#16A34A"
                stackId="a"
                radius={[3, 3, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      {/* Recent Alerts Table */}
      <ChartCard
        title="Recent AML Alerts"
        subtitle="Latest suspicious activity alerts requiring review"
        loading={raLoading}
        error={raError}
        onRetry={refetchRa}
        minHeight="h-auto"
      >
        <div className="overflow-x-auto">
          <table className="w-full">
            <thead>
              <tr className="border-b border-savera-border">
                {[
                  "Severity",
                  "Type",
                  "Customer",
                  "Amount",
                  "Status",
                  "Description",
                  "Date",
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
              {(recentAlerts || []).length === 0 ? (
                <tr>
                  <td
                    colSpan={7}
                    className="py-8 text-center text-sm text-savera-text-muted"
                  >
                    No recent alerts found
                  </td>
                </tr>
              ) : (
                (recentAlerts || []).slice(0, 15).map((alert) => {
                  const severity = getSeverityColor(alert.severity);
                  const status = getStatusStyle(alert.status);

                  return (
                    <tr
                      key={alert.id}
                      className="border-b border-savera-border/50 hover:bg-savera-surface-light/50 transition-colors"
                    >
                      <td className="py-3 px-3">
                        <span
                          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-medium ${severity.bg} ${severity.text}`}
                        >
                          <span
                            className={`w-1.5 h-1.5 rounded-full ${severity.dot}`}
                          />
                          {alert.severity}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-sm text-savera-text font-medium whitespace-nowrap">
                        {alert.alert_type}
                      </td>
                      <td className="py-3 px-3">
                        <div>
                          <p className="text-sm text-savera-text">
                            {alert.customer_name}
                          </p>
                          <p className="text-[10px] text-savera-text-muted font-mono">
                            {alert.customer_id}
                          </p>
                        </div>
                      </td>
                      <td className="py-3 px-3 text-sm text-savera-text font-mono font-medium whitespace-nowrap">
                        {"\u20B9"}
                        {alert.amount.toLocaleString("en-IN")}
                      </td>
                      <td className="py-3 px-3">
                        <span
                          className={`inline-flex px-2.5 py-1 rounded-full text-xs font-medium ${status.bg} ${status.text}`}
                        >
                          {alert.status.replace(/_/g, " ")}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-xs text-savera-text-secondary max-w-[200px] truncate">
                        {alert.description}
                      </td>
                      <td className="py-3 px-3 text-xs text-savera-text-muted whitespace-nowrap">
                        {new Date(alert.created_at).toLocaleString("en-IN", {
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

export default KycAml;
