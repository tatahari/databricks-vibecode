import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { getJobs, type Job } from '../api';
import { Card } from '../components/Card';
import StatusBadge from '../components/StatusBadge';
import { SkeletonTable } from '../components/Loading';
import FilterBar, { type Filters } from '../components/FilterBar';
import { useDebounce } from '../hooks/useDebounce';

function formatDuration(sec: number | null): string {
  if (!sec) return '-';
  if (sec < 60) return `${Math.round(sec)}s`;
  if (sec < 3600) return `${Math.round(sec / 60)}m`;
  return `${(sec / 3600).toFixed(1)}h`;
}

function formatTime(ts: string | null): string {
  if (!ts) return '-';
  try {
    return new Date(ts).toLocaleString(undefined, {
      month: 'short',
      day: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
    });
  } catch {
    return ts;
  }
}

const emptyFilters: Filters = { search: '', owner: '', status: '', trigger_type: '', tag: '' };

export default function Jobs() {
  const [jobs, setJobs] = useState<Job[]>([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [filters, setFilters] = useState<Filters>(emptyFilters);
  const navigate = useNavigate();

  const debouncedFilters = useDebounce(filters, 300);

  useEffect(() => {
    setLoading(true);
    const params: Record<string, string> = {};
    if (debouncedFilters.search) params.search = debouncedFilters.search;
    if (debouncedFilters.owner) params.owner = debouncedFilters.owner;
    if (debouncedFilters.status) params.status = debouncedFilters.status;
    if (debouncedFilters.trigger_type) params.trigger_type = debouncedFilters.trigger_type;
    if (debouncedFilters.tag) params.tag = debouncedFilters.tag;

    getJobs(params)
      .then((data) => {
        setJobs(data.jobs);
        setTotal(data.total);
      })
      .catch(console.error)
      .finally(() => setLoading(false));
  }, [debouncedFilters]);

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">Jobs & Workflows</h1>
        <span className="text-sm text-[var(--text-secondary)]">
          {total} total jobs
        </span>
      </div>

      <FilterBar filters={filters} onChange={setFilters} />

      {loading ? (
        <Card>
          <SkeletonTable rows={8} cols={6} />
        </Card>
      ) : (
        <Card>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-[var(--text-secondary)] border-b border-[var(--border)]">
                  <th className="text-left px-4 py-3 font-medium">Job Name</th>
                  <th className="text-left px-4 py-3 font-medium">Owner</th>
                  <th className="text-left px-4 py-3 font-medium">Last Status</th>
                  <th className="text-left px-4 py-3 font-medium">Last Run</th>
                  <th className="text-right px-4 py-3 font-medium">Duration</th>
                  <th className="text-left px-4 py-3 font-medium">Trigger</th>
                </tr>
              </thead>
              <tbody>
                {jobs.map((job) => (
                  <tr
                    key={job.job_id}
                    className="border-b border-[var(--border)] hover:bg-[var(--bg-hover)] cursor-pointer transition-colors"
                    onClick={() => navigate(`/jobs/${job.job_id}`)}
                  >
                    <td className="px-4 py-3">
                      <div className="font-medium truncate max-w-64" title={job.name}>
                        {job.name}
                      </div>
                      <div className="text-xs text-[var(--text-secondary)]">
                        ID: {job.job_id}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-[var(--text-secondary)] truncate max-w-40">
                      {job.owner || '-'}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={job.last_status} />
                    </td>
                    <td className="px-4 py-3 text-[var(--text-secondary)]">
                      {formatTime(job.last_run_time)}
                    </td>
                    <td className="px-4 py-3 text-right text-[var(--text-secondary)]">
                      {formatDuration(job.last_duration_sec)}
                    </td>
                    <td className="px-4 py-3 text-[var(--text-secondary)] text-xs truncate max-w-32">
                      {job.trigger_type || 'Manual'}
                    </td>
                  </tr>
                ))}
                {jobs.length === 0 && (
                  <tr>
                    <td colSpan={6} className="px-4 py-8 text-center text-[var(--text-secondary)]">
                      No jobs found
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </div>
  );
}
