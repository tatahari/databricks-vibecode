import {
  LineChart,
  Line,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import PageHeader from "../components/PageHeader";
import KPICard from "../components/KPICard";
import ChartCard from "../components/ChartCard";
import { useApi } from "../hooks/useApi";
import { useChartColors } from "../hooks/useTheme";
import { formatCurrency, formatCompact } from "../utils/format";

// ---------- Types ----------

interface AumTrendItem {
  month: string;
  aum_crore: number;
}

interface UserGrowthItem {
  month: string;
  tier_1: number;
  tier_2: number;
  tier_3: number;
}

interface ProductMixItem {
  product: string;
  aum_crore: number;
  percentage: number;
}

interface OverviewKPI {
  total_aum_crore: number;
  aum_change_pct: number;
  active_users: number;
  active_users_change_pct: number;
  monthly_sip_crore: number;
  sip_change_pct: number;
  new_users_mtd: number;
  new_users_change_pct: number;
  aum_sparkline: number[];
  user_sparkline: number[];
  sip_sparkline: number[];
}

// ---------- Chart colors ----------

const PIE_COLORS = [
  "#0066FF",
  "#16A34A",
  "#F59E0B",
  "#DC2626",
  "#8B5CF6",
  "#EC4899",
  "#06B6D4",
  "#F97316",
];

const TIER_COLORS = {
  tier_1: "#0066FF",
  tier_2: "#16A34A",
  tier_3: "#F59E0B",
};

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
            ? entry.value.toLocaleString("en-IN")
            : entry.value}
        </p>
      ))}
    </div>
  );
}

// ---------- Page ----------

function Overview() {
  const cc = useChartColors();
  const {
    data: kpis,
    loading: kpiLoading,
    error: kpiError,
    refetch: refetchKpis,
  } = useApi<OverviewKPI>("/api/overview/kpis");

  const {
    data: aumTrend,
    loading: aumLoading,
    error: aumError,
    refetch: refetchAum,
  } = useApi<AumTrendItem[]>("/api/overview/aum-trend");

  const {
    data: userGrowth,
    loading: ugLoading,
    error: ugError,
    refetch: refetchUg,
  } = useApi<UserGrowthItem[]>("/api/overview/user-growth");

  const {
    data: productMix,
    loading: pmLoading,
    error: pmError,
    refetch: refetchPm,
  } = useApi<ProductMixItem[]>("/api/overview/product-mix");

  return (
    <>
      <PageHeader
        title="Executive Overview"
        subtitle="Consolidated business metrics across Savera Wealth platform"
      />

      {/* KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <KPICard
          title="Total AUM"
          value={
            kpis
              ? `\u20B9${kpis.total_aum_crore.toLocaleString("en-IN")} Cr`
              : "--"
          }
          change={kpis?.aum_change_pct}
          changeLabel="vs last month"
          sparklineData={kpis?.aum_sparkline}
          sparklineColor="#0066FF"
          loading={kpiLoading}
        />
        <KPICard
          title="Active Users"
          value={kpis ? formatCompact(kpis.active_users) : "--"}
          change={kpis?.active_users_change_pct}
          changeLabel="vs last month"
          sparklineData={kpis?.user_sparkline}
          sparklineColor="#16A34A"
          loading={kpiLoading}
        />
        <KPICard
          title="Monthly SIP"
          value={
            kpis
              ? `\u20B9${kpis.monthly_sip_crore.toLocaleString("en-IN")} Cr`
              : "--"
          }
          change={kpis?.sip_change_pct}
          changeLabel="vs last month"
          sparklineData={kpis?.sip_sparkline}
          sparklineColor="#F59E0B"
          loading={kpiLoading}
        />
        <KPICard
          title="New Users (MTD)"
          value={kpis ? formatCompact(kpis.new_users_mtd) : "--"}
          change={kpis?.new_users_change_pct}
          changeLabel="vs same period last month"
          loading={kpiLoading}
        />
      </div>

      {/* Charts Row 1 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 mb-6">
        {/* AUM Trend */}
        <ChartCard
          title="AUM Trend"
          subtitle="Monthly Assets Under Management (in Crore)"
          loading={aumLoading}
          error={aumError}
          onRetry={refetchAum}
        >
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={aumTrend || []}
              margin={{ top: 5, right: 20, left: 10, bottom: 5 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                stroke={cc.grid}
                vertical={false}
              />
              <XAxis
                dataKey="month"
                tick={{ fill: cc.tickText, fontSize: 11 }}
                axisLine={{ stroke: cc.axis }}
                tickLine={false}
              />
              <YAxis
                tick={{ fill: cc.tickText, fontSize: 11 }}
                axisLine={false}
                tickLine={false}
                tickFormatter={(v) => `${v}`}
              />
              <Tooltip content={<ChartTooltip />} />
              <Line
                type="monotone"
                dataKey="aum_crore"
                name="AUM (Cr)"
                stroke="#0066FF"
                strokeWidth={2.5}
                dot={{ fill: "#0066FF", r: 3, strokeWidth: 0 }}
                activeDot={{ r: 5, strokeWidth: 0, fill: "#3388FF" }}
              />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>

        {/* User Growth by City Tier */}
        <ChartCard
          title="User Growth by City Tier"
          subtitle="Monthly active users segmented by city tier"
          loading={ugLoading}
          error={ugError}
          onRetry={refetchUg}
        >
          <ResponsiveContainer width="100%" height="100%">
            <BarChart
              data={userGrowth || []}
              margin={{ top: 5, right: 20, left: 10, bottom: 5 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                stroke={cc.grid}
                vertical={false}
              />
              <XAxis
                dataKey="month"
                tick={{ fill: cc.tickText, fontSize: 11 }}
                axisLine={{ stroke: cc.axis }}
                tickLine={false}
              />
              <YAxis
                tick={{ fill: cc.tickText, fontSize: 11 }}
                axisLine={false}
                tickLine={false}
                tickFormatter={(v) => formatCompact(v)}
              />
              <Tooltip content={<ChartTooltip />} />
              <Legend
                wrapperStyle={{ fontSize: 11, color: cc.legendText }}
              />
              <Bar
                dataKey="tier_1"
                name="Tier 1"
                stackId="a"
                fill={TIER_COLORS.tier_1}
                radius={[0, 0, 0, 0]}
              />
              <Bar
                dataKey="tier_2"
                name="Tier 2"
                stackId="a"
                fill={TIER_COLORS.tier_2}
              />
              <Bar
                dataKey="tier_3"
                name="Tier 3"
                stackId="a"
                fill={TIER_COLORS.tier_3}
                radius={[3, 3, 0, 0]}
              />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
      </div>

      {/* Charts Row 2 */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Product Mix */}
        <ChartCard
          title="Product Mix"
          subtitle="AUM distribution across product categories"
          loading={pmLoading}
          error={pmError}
          onRetry={refetchPm}
        >
          <ResponsiveContainer width="100%" height="100%">
            <PieChart>
              <Pie
                data={productMix || []}
                dataKey="aum_crore"
                nameKey="product"
                cx="50%"
                cy="50%"
                innerRadius={65}
                outerRadius={110}
                paddingAngle={2}
                stroke="none"
              >
                {(productMix || []).map((_, index) => (
                  <Cell
                    key={`cell-${index}`}
                    fill={PIE_COLORS[index % PIE_COLORS.length]}
                  />
                ))}
              </Pie>
              <Tooltip
                content={({ active, payload }: any) => {
                  if (!active || !payload?.length) return null;
                  const d = payload[0].payload;
                  return (
                    <div className="bg-savera-surface border border-savera-border rounded-lg px-3 py-2 shadow-lg">
                      <p className="text-xs font-medium text-savera-text">
                        {d.product}
                      </p>
                      <p className="text-xs text-savera-text-secondary">
                        {formatCurrency(d.aum_crore * 10000000)} (
                        {d.percentage?.toFixed(1)}%)
                      </p>
                    </div>
                  );
                }}
              />
              <Legend
                layout="vertical"
                verticalAlign="middle"
                align="right"
                wrapperStyle={{ fontSize: 11, color: cc.legendText }}
                formatter={(value: string) => (
                  <span className="text-savera-text-secondary">{value}</span>
                )}
              />
            </PieChart>
          </ResponsiveContainer>
        </ChartCard>

        {/* Product Table */}
        <ChartCard
          title="Product Breakdown"
          subtitle="Detailed AUM by product category"
          loading={pmLoading}
          error={pmError}
          onRetry={refetchPm}
        >
          <div className="overflow-auto h-full">
            <table className="w-full">
              <thead>
                <tr className="border-b border-savera-border">
                  <th className="text-left text-xs font-semibold text-savera-text-muted uppercase tracking-wide py-3 px-2">
                    Product
                  </th>
                  <th className="text-right text-xs font-semibold text-savera-text-muted uppercase tracking-wide py-3 px-2">
                    AUM (Cr)
                  </th>
                  <th className="text-right text-xs font-semibold text-savera-text-muted uppercase tracking-wide py-3 px-2">
                    Share
                  </th>
                  <th className="text-left text-xs font-semibold text-savera-text-muted uppercase tracking-wide py-3 px-2 w-32">
                    Distribution
                  </th>
                </tr>
              </thead>
              <tbody>
                {(productMix || []).map((item, index) => (
                  <tr
                    key={item.product}
                    className="border-b border-savera-border/50 hover:bg-savera-surface-light/50 transition-colors"
                  >
                    <td className="py-3 px-2">
                      <div className="flex items-center gap-2">
                        <div
                          className="w-2.5 h-2.5 rounded-full"
                          style={{
                            backgroundColor:
                              PIE_COLORS[index % PIE_COLORS.length],
                          }}
                        />
                        <span className="text-sm text-savera-text">
                          {item.product}
                        </span>
                      </div>
                    </td>
                    <td className="text-right text-sm font-medium text-savera-text py-3 px-2">
                      {item.aum_crore.toLocaleString("en-IN")}
                    </td>
                    <td className="text-right text-sm text-savera-text-secondary py-3 px-2">
                      {item.percentage?.toFixed(1)}%
                    </td>
                    <td className="py-3 px-2">
                      <div className="w-full bg-savera-surface-light rounded-full h-2">
                        <div
                          className="h-2 rounded-full transition-all duration-500"
                          style={{
                            width: `${item.percentage || 0}%`,
                            backgroundColor:
                              PIE_COLORS[index % PIE_COLORS.length],
                          }}
                        />
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </ChartCard>
      </div>
    </>
  );
}

export default Overview;
