const BASE = '/api';

async function fetchJson<T>(url: string): Promise<T> {
  const res = await fetch(url);
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

async function postJson<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
  });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

async function deleteJson<T>(url: string): Promise<T> {
  const res = await fetch(url, { method: 'DELETE' });
  if (!res.ok) throw new Error(`API error: ${res.status}`);
  return res.json();
}

export interface Job {
  job_id: number;
  name: string;
  owner: string;
  description: string | null;
  schedule: string | null;
  trigger_type: string | null;
  tags: Record<string, string> | null;
  created_time: string;
  run_as_user_name: string | null;
  last_status: string | null;
  last_run_time: string | null;
  last_duration_sec: number | null;
}

export interface RunMetrics {
  total_runs: number;
  successes: number;
  failures: number;
  canceled: number;
  success_rate: number;
  avg_duration_sec: number;
  p50_duration_sec: number;
  p90_duration_sec: number;
  p99_duration_sec: number;
}

export interface Run {
  run_id: number;
  result_state: string;
  start_time: string;
  end_time: string;
  duration_sec: number;
  run_type: string;
  error_message: string | null;
}

export interface TaskItem {
  task_key: string;
  result_state: string;
  start_time: string;
  end_time: string;
  duration_sec: number;
  attempt_number: number;
  error_message: string | null;
}

export interface OverviewSummary {
  total_jobs: number;
  total_runs: number;
  successes: number;
  failures: number;
  canceled: number;
  success_rate: number;
}

export interface TrendPoint {
  date: string;
  successes: number;
  failures: number;
  total: number;
}

export interface FailureEntry {
  job_id: number;
  name: string;
  owner: string;
  failure_count: number;
  failure_pct: number;
}

export interface HeatmapEntry {
  day_of_week: number;
  hour_of_day: number;
  failures: number;
  total_runs: number;
}

export interface CostJob {
  job_id: number;
  job_name: string;
  owner: string;
  total_dbus: number;
  estimated_cost_usd: number;
  active_days: number;
}

export interface CostTrendPoint {
  date: string;
  total_dbus: number;
  estimated_cost_usd: number;
}

export interface Alert {
  type: string;
  severity: string;
  job_id: number;
  job_name: string;
  owner: string;
  message: string;
  recommendation: string;
  error_snippet: string | null;
}

export interface ReliabilityEntry {
  job_id: number;
  name: string;
  owner: string;
  total_runs: number;
  successes: number;
  success_rate: number;
  avg_duration_sec: number;
  p90_duration_sec: number;
}

export interface AtRiskEntry {
  job_id: number;
  name: string;
  this_week_rate: number;
  last_week_rate: number;
  degradation: number;
}

export interface Recommendation {
  type: string;
  priority: string;
  title: string;
  detail: string;
  action: string;
}

export interface FailurePattern {
  error_message: string;
  occurrences: number;
  last_seen: string;
}

export interface NotificationConfig {
  smtp_host: string;
  smtp_port: number;
  smtp_username: string;
  smtp_password: string;
  from_address: string;
  recipients: string[];
  enabled: boolean;
}

// Jobs
export const getJobs = (params?: Record<string, string>) => {
  const qs = params ? '?' + new URLSearchParams(params).toString() : '';
  return fetchJson<{ jobs: Job[]; total: number }>(`${BASE}/jobs${qs}`);
};

export const getJobDetail = (id: number) =>
  fetchJson<Job>(`${BASE}/jobs/${id}`);

export const getJobRuns = (id: number, days = 7) =>
  fetchJson<{ runs: Run[]; metrics: RunMetrics; days: number }>(
    `${BASE}/jobs/${id}/runs?days=${days}`
  );

export const getRunTasks = (jobId: number, runId: number) =>
  fetchJson<{ tasks: TaskItem[] }>(`${BASE}/jobs/${jobId}/runs/${runId}/tasks`);

export const getOwners = () =>
  fetchJson<{ owner: string }[]>(`${BASE}/jobs/owners/list`);

export const getTriggerTypes = () =>
  fetchJson<string[]>(`${BASE}/jobs/trigger-types/list`);

export const getJobRecommendations = (jobId: number, days = 30) =>
  fetchJson<{ recommendations: Recommendation[]; failure_patterns: FailurePattern[] }>(
    `${BASE}/jobs/${jobId}/recommendations?days=${days}`
  );

// Metrics
export const getOverview = (days = 7) =>
  fetchJson<{
    summary: OverviewSummary;
    trend: TrendPoint[];
    top_failures: FailureEntry[];
    heatmap: HeatmapEntry[];
  }>(`${BASE}/metrics/overview?days=${days}`);

// Split overview sub-endpoints for progressive loading
export const getOverviewSummary = (days = 7) =>
  fetchJson<OverviewSummary>(`${BASE}/metrics/overview/summary?days=${days}`);

export const getOverviewTrend = (days = 7) =>
  fetchJson<TrendPoint[]>(`${BASE}/metrics/overview/trend?days=${days}`);

export const getOverviewTopFailures = (days = 7) =>
  fetchJson<FailureEntry[]>(`${BASE}/metrics/overview/top-failures?days=${days}`);

export const getOverviewHeatmap = (days = 7) =>
  fetchJson<HeatmapEntry[]>(`${BASE}/metrics/overview/heatmap?days=${days}`);

export const getCostMetrics = (days = 7) =>
  fetchJson<{
    summary: { total_dbus: number; total_cost_usd: number };
    top_cost_jobs: CostJob[];
    cost_trend: CostTrendPoint[];
    compute_peaks: { date: string; hour: number; dbus: number }[];
  }>(`${BASE}/metrics/cost?days=${days}`);

export const getReliability = (days = 30) =>
  fetchJson<{
    reliability: ReliabilityEntry[];
    at_risk: AtRiskEntry[];
  }>(`${BASE}/metrics/reliability?days=${days}`);

// Alerts
export const getAlerts = (days = 7) =>
  fetchJson<{ alerts: Alert[]; total: number }>(`${BASE}/alerts?days=${days}`);

export const getLLMRecommendations = (
  alerts: { job_name: string; type: string; severity: string; message: string; error_snippet: string | null }[]
) =>
  postJson<{ recommendations: Record<string, string> }>(`${BASE}/alerts/recommendations`, { alerts });

// SLOs
export const getSLOs = () =>
  fetchJson<{ slos: unknown[] }>(`${BASE}/slos`);

export const createSLO = (slo: {
  job_id: number;
  success_rate_target?: number;
  p90_duration_target_sec?: number;
  window_days?: number;
}) => postJson(`${BASE}/slos`, slo);

export const deleteSLO = (jobId: number) =>
  deleteJson(`${BASE}/slos/${jobId}`);

// Notifications
export const getNotificationConfig = () =>
  fetchJson<NotificationConfig>(`${BASE}/notifications/config`);

export const saveNotificationConfig = (config: Partial<NotificationConfig>) =>
  postJson<{ status: string }>(`${BASE}/notifications/configure`, config);

export const sendTestEmail = () =>
  postJson<{ status: string }>(`${BASE}/notifications/test`, {});

export const sendAlertReport = (days = 7) =>
  postJson<{ status: string; recipients: number }>(`${BASE}/notifications/send-report`, { days });
