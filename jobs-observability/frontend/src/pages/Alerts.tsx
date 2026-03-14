import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  AlertTriangle,
  TrendingUp,
  DollarSign,
  RotateCcw,
  ChevronDown,
  ChevronRight,
  Sparkles,
} from 'lucide-react';
import { Loader2 } from 'lucide-react';
import { getAlerts, getReliability, getLLMRecommendations, type Alert, type AtRiskEntry } from '../api';
import { Card, StatCard } from '../components/Card';
import TimeRangeSelect from '../components/TimeRangeSelect';

const ALERT_ICONS: Record<string, typeof AlertTriangle> = {
  failure_spike: AlertTriangle,
  duration_increase: TrendingUp,
  cost_growth: DollarSign,
  frequent_reruns: RotateCcw,
};

const SEVERITY_COLORS: Record<string, string> = {
  high: 'border-l-red-500 bg-red-950/20',
  medium: 'border-l-yellow-500 bg-yellow-950/20',
  low: 'border-l-blue-500 bg-blue-950/20',
};

const SEVERITY_TEXT: Record<string, string> = {
  high: 'text-red-400',
  medium: 'text-yellow-400',
  low: 'text-blue-400',
};

function SectionSpinner() {
  return (
    <div className="flex items-center justify-center py-12">
      <Loader2 className="w-6 h-6 animate-spin text-[var(--text-secondary)]" />
    </div>
  );
}

function AlertCard({
  alert,
  onClick,
  llmRec,
  llmLoading,
}: {
  alert: Alert;
  onClick: () => void;
  llmRec: string | null;
  llmLoading: boolean;
}) {
  const [ruleExpanded, setRuleExpanded] = useState(false);
  const Icon = ALERT_ICONS[alert.type] || AlertTriangle;

  return (
    <div
      className={`border-l-4 rounded-r-lg p-4 ${SEVERITY_COLORS[alert.severity]} border border-[var(--border)] shadow-[var(--shadow-card)]`}
    >
      <div className="flex items-start gap-3">
        <Icon className={`w-5 h-5 mt-0.5 shrink-0 ${SEVERITY_TEXT[alert.severity]}`} />
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 mb-1">
            <span
              className="font-medium text-sm cursor-pointer hover:text-[var(--accent)]"
              onClick={onClick}
            >
              {alert.job_name}
            </span>
            <span className={`text-xs px-1.5 py-0.5 rounded ${SEVERITY_TEXT[alert.severity]}`}>
              {alert.severity.toUpperCase()}
            </span>
          </div>
          <p className="text-sm text-[var(--text-secondary)] mb-1">
            {alert.message}
          </p>

          {/* Error snippet */}
          {alert.error_snippet && (
            <div className="mt-2 mb-2 px-3 py-2 rounded-[var(--radius-md)] bg-[var(--bg-primary)] border border-[var(--border)] text-xs font-mono text-red-300/80 whitespace-pre-wrap break-all max-h-20 overflow-auto">
              {alert.error_snippet}
            </div>
          )}

          {/* AI Recommendation */}
          {llmLoading ? (
            <div className="mt-2 flex items-center gap-2 text-xs text-[var(--text-secondary)]">
              <Sparkles className="w-3.5 h-3.5 text-[var(--accent)] animate-pulse" />
              <div className="skeleton h-4 flex-1 rounded" />
            </div>
          ) : llmRec ? (
            <div className="mt-2 p-3 rounded-[var(--radius-md)] bg-[var(--accent)]/5 border border-[var(--accent)]/20">
              <div className="flex items-center gap-1.5 mb-1.5">
                <Sparkles className="w-3.5 h-3.5 text-[var(--accent)]" />
                <span className="text-xs font-medium text-[var(--accent)]">AI Recommendation</span>
              </div>
              <p className="text-xs text-[var(--text-primary)] leading-relaxed">
                {llmRec}
              </p>
            </div>
          ) : null}

          {/* Rule-based fallback */}
          <button
            className="text-xs text-[var(--text-secondary)] flex items-center gap-1 mt-2 hover:text-[var(--text-primary)]"
            onClick={() => setRuleExpanded(!ruleExpanded)}
          >
            {ruleExpanded ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
            Rule-based suggestion
          </button>
          {ruleExpanded && (
            <p className="text-xs text-[var(--text-secondary)] mt-2 pl-4 border-l-2 border-[var(--border)]">
              {alert.recommendation}
            </p>
          )}
        </div>
        <span className="text-xs text-[var(--text-secondary)] shrink-0">
          {alert.owner}
        </span>
      </div>
    </div>
  );
}

export default function Alerts() {
  const [days, setDays] = useState(7);
  const [alerts, setAlerts] = useState<Alert[] | null>(null);
  const [atRisk, setAtRisk] = useState<AtRiskEntry[] | null>(null);
  const [llmRecs, setLlmRecs] = useState<Record<string, string> | null>(null);
  const navigate = useNavigate();

  useEffect(() => {
    // Reset all sections
    setAlerts(null);
    setAtRisk(null);
    setLlmRecs(null);

    // Load alerts and reliability independently
    getAlerts(days)
      .then((data) => {
        setAlerts(data.alerts);
        // Auto-fire LLM recommendations after alerts load
        if (data.alerts.length > 0) {
          getLLMRecommendations(
            data.alerts.map((a) => ({
              job_name: a.job_name,
              type: a.type,
              severity: a.severity,
              message: a.message,
              error_snippet: a.error_snippet,
            }))
          )
            .then((res) => setLlmRecs(res.recommendations))
            .catch(() => setLlmRecs({}));
        } else {
          setLlmRecs({});
        }
      })
      .catch(console.error);

    getReliability(30)
      .then((data) => setAtRisk(data.at_risk))
      .catch(console.error);
  }, [days]);

  const highCount = alerts?.filter((a) => a.severity === 'high').length ?? 0;
  const medCount = alerts?.filter((a) => a.severity === 'medium').length ?? 0;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <h1 className="text-xl font-semibold">Alerts & Recommendations</h1>
        <TimeRangeSelect value={days} onChange={setDays} />
      </div>

      {/* Stat cards update progressively */}
      <div className="grid grid-cols-4 gap-4">
        <StatCard label="Total Alerts" value={alerts?.length ?? '-'} />
        <StatCard label="High Severity" value={alerts ? highCount : '-'} color="text-red-400" />
        <StatCard label="Medium Severity" value={alerts ? medCount : '-'} color="text-yellow-400" />
        <StatCard label="At-Risk Jobs" value={atRisk?.length ?? '-'} color="text-orange-400" />
      </div>

      <div className="grid grid-cols-3 gap-6">
        {/* Alerts List */}
        <div className="col-span-2 space-y-3">
          <h3 className="text-sm font-medium">Active Alerts</h3>
          {alerts === null ? (
            <SectionSpinner />
          ) : alerts.length === 0 ? (
            <Card className="p-8 text-center text-[var(--text-secondary)]">
              No alerts in this period. All systems healthy.
            </Card>
          ) : (
            alerts.map((alert, i) => (
              <AlertCard
                key={i}
                alert={alert}
                onClick={() => navigate(`/jobs/${alert.job_id}`)}
                llmRec={llmRecs?.[String(i)] ?? null}
                llmLoading={llmRecs === null}
              />
            ))
          )}
        </div>

        {/* At-Risk SLOs */}
        <div className="space-y-3">
          <h3 className="text-sm font-medium">At-Risk Jobs (WoW Degradation)</h3>
          {atRisk === null ? (
            <SectionSpinner />
          ) : atRisk.length === 0 ? (
            <Card className="p-6 text-center text-[var(--text-secondary)] text-sm">
              No degrading jobs detected
            </Card>
          ) : (
            atRisk.map((r) => (
              <Card
                key={r.job_id}
                className="p-3 cursor-pointer hover:border-[var(--accent)] transition-colors"
                hoverable
              >
                <div
                  onClick={() => navigate(`/jobs/${r.job_id}`)}
                >
                  <div className="text-sm font-medium truncate" title={r.name}>
                    {r.name}
                  </div>
                  <div className="flex items-center gap-2 mt-1">
                    <span className="text-xs text-green-400">
                      {r.last_week_rate}%
                    </span>
                    <span className="text-xs text-[var(--text-secondary)]">
                      {'\u2192'}
                    </span>
                    <span className="text-xs text-red-400">
                      {r.this_week_rate}%
                    </span>
                    <span className="text-xs text-red-400 ml-auto">
                      -{r.degradation}%
                    </span>
                  </div>
                </div>
              </Card>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
