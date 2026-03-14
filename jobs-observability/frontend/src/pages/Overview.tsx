import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Legend,
} from 'recharts';
import { Loader2, Briefcase, Activity, CheckCircle, XCircle } from 'lucide-react';
import {
  getOverviewSummary,
  getOverviewTrend,
  getOverviewTopFailures,
  getOverviewHeatmap,
  type OverviewSummary,
  type TrendPoint,
  type FailureEntry,
  type HeatmapEntry,
} from '../api';
import { StatCard, Card } from '../components/Card';
import { SkeletonStatCards, SkeletonChart, SkeletonTable } from '../components/Loading';
import TimeRangeSelect from '../components/TimeRangeSelect';

const DAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];

function SectionSpinner() {
  return (
    <div className="flex items-center justify-center py-12">
      <Loader2 className="w-6 h-6 animate-spin text-[var(--text-secondary)]" />
    </div>
  );
}

function Heatmap({ data }: { data: HeatmapEntry[] }) {
  const maxFailures = Math.max(...data.map((d) => d.failures), 1);

  const grid: number[][] = Array.from({ length: 7 }, () =>
    Array(24).fill(0)
  );
  data.forEach((d) => {
    const dayIdx = (d.day_of_week - 1 + 7) % 7; // SQL DAYOFWEEK is 1=Sun
    grid[dayIdx][d.hour_of_day] = d.failures;
  });

  return (
    <div className="overflow-x-auto">
      <div className="flex gap-0.5">
        <div className="flex flex-col gap-0.5 mr-1">
          <div className="h-5" />
          {DAYS.map((d) => (
            <div key={d} className="h-5 text-[10px] text-[var(--text-secondary)] flex items-center">
              {d}
            </div>
          ))}
        </div>
        <div>
          <div className="flex gap-0.5 mb-0.5">
            {Array.from({ length: 24 }, (_, i) => (
              <div key={i} className="w-5 text-center text-[10px] text-[var(--text-secondary)]">
                {i}
              </div>
            ))}
          </div>
          {grid.map((row, dayIdx) => (
            <div key={dayIdx} className="flex gap-0.5">
              {row.map((val, hourIdx) => {
                const intensity = val / maxFailures;
                const bg =
                  val === 0
                    ? 'var(--bg-hover)'
                    : `rgba(244, 67, 54, ${0.15 + intensity * 0.85})`;
                return (
                  <div
                    key={hourIdx}
                    className="w-5 h-5 rounded-sm"
                    style={{ background: bg }}
                    title={`${DAYS[dayIdx]} ${hourIdx}:00 - ${val} failures`}
                  />
                );
              })}
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

export default function Overview() {
  const [days, setDays] = useState(7);
  const [summary, setSummary] = useState<OverviewSummary | null>(null);
  const [trend, setTrend] = useState<TrendPoint[] | null>(null);
  const [topFailures, setTopFailures] = useState<FailureEntry[] | null>(null);
  const [heatmap, setHeatmap] = useState<HeatmapEntry[] | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    // Reset all sections
    setSummary(null);
    setTrend(null);
    setTopFailures(null);
    setHeatmap(null);

    // Fire all 4 sub-endpoint calls independently
    getOverviewSummary(days).then(setSummary).catch(console.error);
    getOverviewTrend(days).then(setTrend).catch(console.error);
    getOverviewTopFailures(days).then(setTopFailures).catch(console.error);
    getOverviewHeatmap(days).then(setHeatmap).catch(console.error);
  }, [days]);

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">Overview Dashboard</h1>
        <TimeRangeSelect value={days} onChange={setDays} />
      </div>

      {/* Summary Cards */}
      {summary ? (
        <div className="grid grid-cols-4 gap-4">
          <StatCard label="Total Jobs" value={summary.total_jobs} icon={Briefcase} />
          <StatCard label="Total Runs" value={summary.total_runs} sub={`Last ${days} days`} icon={Activity} />
          <StatCard
            label="Success Rate"
            value={`${summary.success_rate}%`}
            color={summary.success_rate >= 95 ? 'text-green-400' : summary.success_rate >= 80 ? 'text-yellow-400' : 'text-red-400'}
            icon={CheckCircle}
          />
          <StatCard
            label="Failures"
            value={summary.failures}
            color="text-red-400"
            sub={`${summary.canceled} canceled`}
            icon={XCircle}
          />
        </div>
      ) : (
        <SkeletonStatCards count={4} />
      )}

      {/* Trend Chart */}
      <Card className="p-4">
        <h3 className="text-sm font-medium mb-4">Run Status Trend</h3>
        {trend ? (
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={trend}>
              <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
              <XAxis
                dataKey="date"
                stroke="var(--text-secondary)"
                fontSize={11}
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
              />
              <Legend />
              <Line type="monotone" dataKey="successes" stroke="#4caf50" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="failures" stroke="#f44336" strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <SkeletonChart height={280} />
        )}
      </Card>

      <div className="grid grid-cols-2 gap-4">
        {/* Top Failures Table */}
        <Card className="p-4">
          <h3 className="text-sm font-medium mb-3">Top Failing Jobs</h3>
          {topFailures ? (
            <div className="overflow-auto max-h-64">
              <table className="w-full text-sm">
                <thead>
                  <tr className="text-[var(--text-secondary)] border-b border-[var(--border)]">
                    <th className="text-left py-2 font-medium">Job</th>
                    <th className="text-right py-2 font-medium">Failures</th>
                    <th className="text-right py-2 font-medium">Rate</th>
                  </tr>
                </thead>
                <tbody>
                  {topFailures.map((f) => (
                    <tr
                      key={f.job_id}
                      className="border-b border-[var(--border)] hover:bg-[var(--bg-hover)] cursor-pointer"
                      onClick={() => navigate(`/jobs/${f.job_id}`)}
                    >
                      <td className="py-2 truncate max-w-48" title={f.name}>
                        {f.name}
                      </td>
                      <td className="py-2 text-right text-red-400">{f.failure_count}</td>
                      <td className="py-2 text-right text-[var(--text-secondary)]">
                        {f.failure_pct ? `${Math.round(f.failure_pct)}%` : '-'}
                      </td>
                    </tr>
                  ))}
                  {topFailures.length === 0 && (
                    <tr>
                      <td colSpan={3} className="py-4 text-center text-[var(--text-secondary)]">
                        No failures in this period
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          ) : (
            <SkeletonTable rows={5} cols={3} />
          )}
        </Card>

        {/* Failure Heatmap */}
        <Card className="p-4">
          <h3 className="text-sm font-medium mb-3">Failure Heatmap (Hour x Day)</h3>
          {heatmap ? (
            heatmap.length > 0 ? (
              <Heatmap data={heatmap} />
            ) : (
              <div className="text-sm text-[var(--text-secondary)] py-8 text-center">
                No data available
              </div>
            )
          ) : (
            <SectionSpinner />
          )}
        </Card>
      </div>
    </div>
  );
}
