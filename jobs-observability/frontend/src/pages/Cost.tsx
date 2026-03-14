import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AreaChart,
  Area,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from 'recharts';
import { getCostMetrics, type CostJob, type CostTrendPoint } from '../api';
import { StatCard, Card } from '../components/Card';
import { SkeletonStatCards, SkeletonChart, SkeletonTable } from '../components/Loading';
import TimeRangeSelect from '../components/TimeRangeSelect';

export default function Cost() {
  const [days, setDays] = useState(7);
  const [summary, setSummary] = useState<{ total_dbus: number; total_cost_usd: number } | null>(null);
  const [topJobs, setTopJobs] = useState<CostJob[] | null>(null);
  const [trend, setTrend] = useState<CostTrendPoint[] | null>(null);
  const [peaks, setPeaks] = useState<{ date: string; hour: number; dbus: number }[] | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    setSummary(null);
    setTopJobs(null);
    setTrend(null);
    setPeaks(null);

    getCostMetrics(days)
      .then((data) => {
        setSummary(data.summary);
        setTopJobs(data.top_cost_jobs);
        setTrend(data.cost_trend);
        setPeaks(data.compute_peaks);
      })
      .catch(console.error);
  }, [days]);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">Cost Analysis</h1>
        <TimeRangeSelect value={days} onChange={setDays} />
      </div>

      {summary ? (
        <div className="grid grid-cols-3 gap-4">
          <StatCard
            label="Total DBUs"
            value={summary.total_dbus.toLocaleString()}
            sub={`Last ${days} days`}
          />
          <StatCard
            label="Estimated Cost"
            value={`$${summary.total_cost_usd.toLocaleString()}`}
            color="text-[var(--accent)]"
          />
          <StatCard
            label="Top Cost Jobs"
            value={topJobs?.length ?? '-'}
            sub="With billing data"
          />
        </div>
      ) : (
        <SkeletonStatCards count={3} />
      )}

      {/* Cost Trend */}
      <Card className="p-4">
        <h3 className="text-sm font-medium mb-4">Daily Cost Trend</h3>
        {trend ? (
          <ResponsiveContainer width="100%" height={280}>
            <AreaChart data={trend}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis
                dataKey="date"
                stroke="var(--text-secondary)"
                fontSize={11}
                tickFormatter={(v: string) => v.slice(5)}
              />
              <YAxis
                stroke="var(--text-secondary)"
                fontSize={11}
                tickFormatter={(v: number) => `$${v}`}
              />
              <Tooltip
                contentStyle={{
                  background: 'var(--bg-card)',
                  border: '1px solid var(--border)',
                  borderRadius: '6px',
                  color: 'var(--text-primary)',
                }}
                formatter={(value: number | undefined) => [`$${(value ?? 0).toFixed(2)}`, 'Cost']}
              />
              <Area
                type="monotone"
                dataKey="estimated_cost_usd"
                stroke="var(--accent)"
                fill="var(--accent)"
                fillOpacity={0.15}
                strokeWidth={2}
              />
            </AreaChart>
          </ResponsiveContainer>
        ) : (
          <SkeletonChart height={280} />
        )}
      </Card>

      <div className="grid grid-cols-2 gap-4">
        {/* Top Expensive Jobs */}
        <Card className="p-4">
          <h3 className="text-sm font-medium mb-3">Top Expensive Jobs</h3>
          {topJobs ? (
            <div className="overflow-auto max-h-80">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-[var(--text-secondary)] border-b border-[var(--border)]">
                    <th className="text-left py-2 font-medium">Job</th>
                    <th className="text-right py-2 font-medium">DBUs</th>
                    <th className="text-right py-2 font-medium">Cost</th>
                  </tr>
                </thead>
                <tbody>
                  {topJobs.map((j) => (
                    <tr
                      key={j.job_id}
                      className="border-b border-[var(--border)] hover:bg-[var(--bg-hover)] cursor-pointer"
                      onClick={() => j.job_id && navigate(`/jobs/${j.job_id}`)}
                    >
                      <td className="py-2 truncate max-w-48" title={j.job_name}>
                        {j.job_name || `Job ${j.job_id}`}
                      </td>
                      <td className="py-2 text-right">
                        {Number(j.total_dbus).toLocaleString(undefined, { maximumFractionDigits: 0 })}
                      </td>
                      <td className="py-2 text-right text-[var(--accent)]">
                        ${Number(j.estimated_cost_usd).toFixed(2)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : (
            <SkeletonTable rows={6} cols={3} />
          )}
        </Card>

        {/* Compute Peaks */}
        <Card className="p-4">
          <h3 className="text-sm font-medium mb-3">Compute Usage Peaks</h3>
          {peaks ? (
            <ResponsiveContainer width="100%" height={300}>
              <BarChart data={peaks.slice(0, 10)}>
                <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
                <XAxis
                  dataKey="date"
                  stroke="var(--text-secondary)"
                  fontSize={10}
                  tickFormatter={(v: string) => v.slice(5)}
                />
                <YAxis stroke="var(--text-secondary)" fontSize={11} />
                <Tooltip
                  contentStyle={{
                    background: 'var(--bg-card)',
                    border: '1px solid var(--border)',
                    borderRadius: '6px',
                    color: 'var(--text-primary)',
                  }}
                  formatter={(value: number | undefined) => [
                    `${(value ?? 0).toFixed(0)} DBUs`,
                    'Usage',
                  ]}
                />
                <Bar dataKey="dbus" fill="var(--info)" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <SkeletonChart height={300} />
          )}
        </Card>
      </div>
    </div>
  );
}
