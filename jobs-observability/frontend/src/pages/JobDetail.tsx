import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Cell,
} from 'recharts';
import { ArrowLeft, Tag, Clock, User, Zap } from 'lucide-react';
import {
  getJobDetail,
  getJobRuns,
  getRunTasks,
  getJobRecommendations,
  type Job,
  type Run,
  type RunMetrics,
  type TaskItem,
  type Recommendation,
  type FailurePattern,
} from '../api';
import { StatCard, Card } from '../components/Card';
import StatusBadge from '../components/StatusBadge';
import TimeRangeSelect from '../components/TimeRangeSelect';
import Loading from '../components/Loading';

function formatDuration(sec: number | null): string {
  if (!sec) return '-';
  if (sec < 60) return `${Math.round(sec)}s`;
  if (sec < 3600) return `${Math.round(sec / 60)}m`;
  return `${(sec / 3600).toFixed(1)}h`;
}

const STATUS_COLORS: Record<string, string> = {
  SUCCEEDED: '#4caf50',
  FAILED: '#f44336',
  ERROR: '#f44336',
  TIMED_OUT: '#f44336',
  CANCELLED: '#ffc107',
  SKIPPED: '#8b90a5',
};

const PRIORITY_COLORS: Record<string, string> = {
  high: 'bg-red-500',
  medium: 'bg-yellow-500',
  low: 'bg-blue-500',
};

export default function JobDetail() {
  const { jobId } = useParams<{ jobId: string }>();
  const navigate = useNavigate();
  const [days, setDays] = useState(7);
  const [job, setJob] = useState<Job | null>(null);
  const [runs, setRuns] = useState<Run[]>([]);
  const [metrics, setMetrics] = useState<RunMetrics | null>(null);
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [selectedRunId, setSelectedRunId] = useState<number | null>(null);
  const [loading, setLoading] = useState(true);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [failurePatterns, setFailurePatterns] = useState<FailurePattern[]>([]);

  const id = Number(jobId);

  useEffect(() => {
    setLoading(true);
    Promise.all([getJobDetail(id), getJobRuns(id, days)])
      .then(([jobData, runData]) => {
        setJob(jobData);
        setRuns(runData.runs);
        setMetrics(runData.metrics);
      })
      .catch(console.error)
      .finally(() => setLoading(false));

    // Load recommendations independently
    getJobRecommendations(id, 30)
      .then((data) => {
        setRecommendations(data.recommendations);
        setFailurePatterns(data.failure_patterns);
      })
      .catch(console.error);
  }, [id, days]);

  useEffect(() => {
    if (selectedRunId) {
      getRunTasks(id, selectedRunId)
        .then((data) => setTasks(data.tasks))
        .catch(console.error);
    } else {
      setTasks([]);
    }
  }, [id, selectedRunId]);

  if (loading) return <Loading />;

  const durationData = runs
    .filter((r) => r.duration_sec)
    .slice(0, 30)
    .reverse()
    .map((r) => ({
      run_id: r.run_id,
      duration: r.duration_sec,
      status: r.result_state,
    }));

  const tags = job?.tags ? Object.entries(job.tags) : [];

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-3">
        <button
          onClick={() => navigate('/jobs')}
          className="p-1 hover:bg-[var(--bg-hover)] rounded"
        >
          <ArrowLeft className="w-5 h-5" />
        </button>
        <div className="flex-1">
          <h1 className="text-xl font-semibold">{job?.name || `Job ${id}`}</h1>
          <div className="text-sm text-[var(--text-secondary)]">
            Owner: {job?.owner || '-'} | ID: {id}
          </div>
        </div>
        <TimeRangeSelect value={days} onChange={setDays} />
      </div>

      {/* Job Metadata Card */}
      {job && (
        <Card className="p-4">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
            {job.description && (
              <div className="col-span-2 md:col-span-4">
                <span className="text-[var(--text-secondary)] text-xs">Description</span>
                <p className="mt-0.5">{job.description}</p>
              </div>
            )}
            <div className="flex items-center gap-2">
              <Zap className="w-3.5 h-3.5 text-[var(--text-secondary)]" />
              <div>
                <div className="text-[var(--text-secondary)] text-xs">Trigger</div>
                <div>{job.trigger_type || 'Manual'}</div>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <User className="w-3.5 h-3.5 text-[var(--text-secondary)]" />
              <div>
                <div className="text-[var(--text-secondary)] text-xs">Run As</div>
                <div className="truncate max-w-40">{job.run_as_user_name || '-'}</div>
              </div>
            </div>
            <div className="flex items-center gap-2">
              <Clock className="w-3.5 h-3.5 text-[var(--text-secondary)]" />
              <div>
                <div className="text-[var(--text-secondary)] text-xs">Created</div>
                <div>{job.created_time ? new Date(job.created_time).toLocaleDateString() : '-'}</div>
              </div>
            </div>
            {tags.length > 0 && (
              <div className="flex items-start gap-2">
                <Tag className="w-3.5 h-3.5 text-[var(--text-secondary)] mt-1" />
                <div>
                  <div className="text-[var(--text-secondary)] text-xs mb-1">Tags</div>
                  <div className="flex gap-1 flex-wrap">
                    {tags.map(([k, v]) => (
                      <span
                        key={k}
                        className="px-2 py-0.5 rounded-full text-xs bg-[var(--bg-hover)] border border-[var(--border)]"
                      >
                        {k}: {v}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            )}
          </div>
        </Card>
      )}

      {/* Metrics Cards */}
      {metrics && (
        <div className="grid grid-cols-5 gap-4">
          <StatCard label="Total Runs" value={metrics.total_runs} />
          <StatCard
            label="Success Rate"
            value={`${metrics.success_rate}%`}
            color={
              metrics.success_rate >= 95
                ? 'text-green-400'
                : metrics.success_rate >= 80
                ? 'text-yellow-400'
                : 'text-red-400'
            }
          />
          <StatCard label="P50 Duration" value={formatDuration(metrics.p50_duration_sec)} />
          <StatCard label="P90 Duration" value={formatDuration(metrics.p90_duration_sec)} />
          <StatCard label="P99 Duration" value={formatDuration(metrics.p99_duration_sec)} />
        </div>
      )}

      {/* Duration Chart */}
      <Card className="p-4">
        <h3 className="text-sm font-medium mb-4">Run Duration (Recent 30)</h3>
        <ResponsiveContainer width="100%" height={220}>
          <BarChart data={durationData}>
            <CartesianGrid strokeDasharray="3 3" stroke="var(--border)" />
            <XAxis dataKey="run_id" hide />
            <YAxis
              stroke="var(--text-secondary)"
              fontSize={11}
              tickFormatter={(v: number) => formatDuration(v)}
            />
            <Tooltip
              contentStyle={{
                background: 'var(--bg-card)',
                border: '1px solid var(--border)',
                borderRadius: '6px',
                color: 'var(--text-primary)',
              }}
              formatter={(value: number | undefined) => [formatDuration(value ?? 0), 'Duration']}
            />
            <Bar dataKey="duration" radius={[2, 2, 0, 0]}>
              {durationData.map((entry, i) => (
                <Cell
                  key={i}
                  fill={STATUS_COLORS[entry.status] || '#8b90a5'}
                />
              ))}
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </Card>

      {/* Recommendations */}
      {(recommendations.length > 0 || failurePatterns.length > 0) && (
        <Card className="p-4" accentTop>
          <h3 className="text-sm font-medium mb-3">Recommendations</h3>
          <div className="space-y-3">
            {recommendations.map((rec, i) => (
              <div key={i} className="flex items-start gap-3 p-3 rounded-[var(--radius-md)] bg-[var(--bg-primary)]">
                <span className={`w-2 h-2 rounded-full mt-1.5 shrink-0 ${PRIORITY_COLORS[rec.priority] || 'bg-gray-500'}`} />
                <div>
                  <div className="text-sm font-medium">{rec.title}</div>
                  <div className="text-xs text-[var(--text-secondary)] mt-0.5">{rec.detail}</div>
                  <div className="text-xs text-[var(--accent)] mt-1">{rec.action}</div>
                </div>
              </div>
            ))}
            {failurePatterns.length > 0 && (
              <div className="mt-2">
                <div className="text-xs text-[var(--text-secondary)] mb-2">Top Failure Patterns</div>
                {failurePatterns.map((fp, i) => (
                  <div key={i} className="flex items-start gap-2 py-1.5 border-b border-[var(--border)] last:border-0">
                    <span className="text-xs text-red-400 shrink-0 font-medium">x{fp.occurrences}</span>
                    <span className="text-xs text-[var(--text-secondary)] font-mono break-all">
                      {fp.error_message.slice(0, 200)}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </Card>
      )}

      {/* Run History */}
      <Card className="p-4">
        <h3 className="text-sm font-medium mb-3">Run History</h3>
        <div className="overflow-auto max-h-80">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-[var(--text-secondary)] border-b border-[var(--border)]">
                <th className="text-left py-2 font-medium">Run ID</th>
                <th className="text-left py-2 font-medium">Status</th>
                <th className="text-left py-2 font-medium">Start Time</th>
                <th className="text-right py-2 font-medium">Duration</th>
                <th className="text-left py-2 font-medium">Type</th>
                <th className="text-left py-2 font-medium">Error</th>
              </tr>
            </thead>
            <tbody>
              {runs.map((r) => (
                <tr
                  key={r.run_id}
                  className={`border-b border-[var(--border)] cursor-pointer transition-colors ${
                    selectedRunId === r.run_id
                      ? 'bg-[var(--bg-hover)]'
                      : 'hover:bg-[var(--bg-hover)]'
                  }`}
                  onClick={() =>
                    setSelectedRunId(selectedRunId === r.run_id ? null : r.run_id)
                  }
                >
                  <td className="py-2">{r.run_id}</td>
                  <td className="py-2">
                    <StatusBadge status={r.result_state} />
                  </td>
                  <td className="py-2 text-[var(--text-secondary)]">
                    {new Date(r.start_time).toLocaleString()}
                  </td>
                  <td className="py-2 text-right">{formatDuration(r.duration_sec)}</td>
                  <td className="py-2 text-[var(--text-secondary)]">{r.run_type}</td>
                  <td className="py-2 text-xs text-red-300/80 max-w-48 truncate" title={r.error_message || ''}>
                    {r.error_message ? r.error_message.slice(0, 60) + (r.error_message.length > 60 ? '...' : '') : '-'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      {/* Task Drill-Down */}
      {tasks.length > 0 && (
        <Card className="p-4">
          <h3 className="text-sm font-medium mb-3">
            Task Breakdown - Run {selectedRunId}
          </h3>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-[var(--text-secondary)] border-b border-[var(--border)]">
                <th className="text-left py-2 font-medium">Task Key</th>
                <th className="text-left py-2 font-medium">Status</th>
                <th className="text-right py-2 font-medium">Duration</th>
                <th className="text-left py-2 font-medium">Error</th>
              </tr>
            </thead>
            <tbody>
              {tasks.map((t, i) => (
                <tr key={i} className="border-b border-[var(--border)]">
                  <td className="py-2">{t.task_key}</td>
                  <td className="py-2">
                    <StatusBadge status={t.result_state} />
                  </td>
                  <td className="py-2 text-right">{formatDuration(t.duration_sec)}</td>
                  <td className="py-2 text-xs text-red-300/80 max-w-48 truncate" title={t.error_message || ''}>
                    {t.error_message ? t.error_message.slice(0, 60) + (t.error_message.length > 60 ? '...' : '') : '-'}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </Card>
      )}
    </div>
  );
}
