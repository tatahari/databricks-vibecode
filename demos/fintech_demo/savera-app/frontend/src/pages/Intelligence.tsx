import { useState, useCallback } from "react";
import PageHeader from "../components/PageHeader";
import KPICard from "../components/KPICard";
import AgentPickerCard from "../components/AgentPickerCard";
import StreamingChatPanel from "../components/StreamingChatPanel";
import KycOnboardingWizard from "../components/KycOnboardingWizard";
import { useApi } from "../hooks/useApi";
import { formatCompact } from "../utils/format";

// ---------- Types ----------

interface AgentMetrics {
  total_invocations: number;
  avg_latency_ms: number;
  success_rate: number;
  active_agents: number;
  by_agent: {
    agent_name: string;
    invocations: number;
    avg_latency_ms: number;
    success_rate: number;
  }[];
}

interface LogEntry {
  agent_name: string;
  user_query: string;
  status: string;
  latency_ms: number;
  invoked_ts: string;
}

// ---------- Agent configs ----------

const AGENTS = [
  {
    key: "personalization",
    name: "Personalization Advisor",
    shortName: "Personalization",
    description: "Recommends next-best-actions, analyzes churn risk, and reviews customer portfolios",
    icon: "P",
    color: "#0066FF",
    capabilities: [
      "Customer profile lookup",
      "Churn risk scoring",
      "Portfolio analysis",
      "Next-best-action",
    ],
    examples: [
      "Review customer C-100042",
      "What is the churn risk for C-100015?",
      "Show recommendations for C-100001",
      "Summarize portfolio for C-100100",
    ],
  },
  {
    key: "risk",
    name: "Risk Copilot",
    shortName: "Risk",
    description: "Explains VaR, monitors limit breaches, and analyzes sector concentration risk",
    icon: "R",
    color: "#F59E0B",
    capabilities: [
      "VaR analysis (95%/99%)",
      "Limit breach detection",
      "Sector concentration",
      "Risk mitigation advice",
    ],
    examples: [
      "Show current risk metrics",
      "Are there any limit breaches?",
      "What is our sector concentration?",
      "Explain our Value at Risk",
    ],
  },
  {
    key: "kyc_aml",
    name: "KYC/AML Investigator",
    shortName: "KYC/AML",
    description: "Investigates AML alerts, reviews customer KYC status, and analyzes suspicious transactions",
    icon: "K",
    color: "#DC2626",
    capabilities: [
      "AML alert investigation",
      "KYC verification status",
      "Transaction pattern analysis",
      "New customer onboarding",
    ],
    examples: [
      "Investigate alert AML-100050",
      "Show KYC status for C-100020",
      "Pull transaction history for C-100033",
      "Find alerts similar to AML-100100",
    ],
  },
];

// ---------- Page ----------

function Intelligence() {
  const [selectedAgentIdx, setSelectedAgentIdx] = useState<number>(0);
  const [showKycWizard, setShowKycWizard] = useState(false);
  const [kycAutoQuery, setKycAutoQuery] = useState<string | undefined>();
  const [showLogs, setShowLogs] = useState(false);
  // Key to force-remount the chat panel when we switch agents or trigger KYC
  const [chatKey, setChatKey] = useState(0);

  const { data: metrics, loading: metricsLoading } =
    useApi<AgentMetrics>("/api/agents/metrics");
  const { data: recentLogs } = useApi<LogEntry[]>("/api/agents/recent-logs");

  const selectedAgent = AGENTS[selectedAgentIdx];

  const getAgentMetric = (shortName: string) =>
    metrics?.by_agent?.find((a) =>
      a.agent_name.toLowerCase().includes(shortName.toLowerCase())
    );

  const getAgentByName = (name: string) =>
    AGENTS.find(
      (a) =>
        a.key === name ||
        a.name.toLowerCase().includes(name.toLowerCase()) ||
        name.toLowerCase().includes(a.shortName.toLowerCase())
    );

  const selectAgent = useCallback((idx: number) => {
    setSelectedAgentIdx(idx);
    setShowKycWizard(false);
    setKycAutoQuery(undefined);
    setChatKey((k) => k + 1);
  }, []);

  const launchKycDemo = useCallback(() => {
    // Select KYC/AML agent (index 2)
    setSelectedAgentIdx(2);
    setShowKycWizard(true);
    setKycAutoQuery(undefined);
    setChatKey((k) => k + 1);
  }, []);

  const handleKycSubmit = useCallback((query: string) => {
    setShowKycWizard(false);
    setKycAutoQuery(query);
    setChatKey((k) => k + 1);
  }, []);

  const getStatusColor = (status: string) => {
    if (status === "SUCCESS") return "text-savera-success";
    if (status === "ERROR") return "text-savera-danger";
    return "text-savera-warning";
  };

  const getStatusDot = (status: string) => {
    if (status === "SUCCESS") return "bg-savera-success";
    if (status === "ERROR") return "bg-savera-danger";
    return "bg-savera-warning";
  };

  return (
    <>
      <PageHeader
        title="Intelligence Command Center"
        subtitle="AI agents powered by Databricks Foundation Model API (Meta Llama 3.3 70B)"
      />

      {/* KPI Row */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-6">
        <KPICard
          title="Total Invocations"
          value={metrics ? formatCompact(metrics.total_invocations) : "--"}
          subtitle="all agents"
          loading={metricsLoading}
          sparklineColor="#0066FF"
        />
        <KPICard
          title="Avg Latency"
          value={metrics ? `${(metrics.avg_latency_ms / 1000).toFixed(1)}s` : "--"}
          subtitle="per request"
          loading={metricsLoading}
          sparklineColor="#F59E0B"
        />
        <KPICard
          title="Success Rate"
          value={metrics ? `${metrics.success_rate.toFixed(1)}%` : "--"}
          subtitle="completed without error"
          loading={metricsLoading}
          sparklineColor="#16A34A"
        />
        <KPICard
          title="Active Agents"
          value={metrics ? `${metrics.active_agents}` : "--"}
          subtitle="deployed on platform"
          loading={metricsLoading}
          sparklineColor="#8B5CF6"
        />
      </div>

      {/* Main layout: Sidebar + Chat */}
      <div className="flex gap-4 mb-6" style={{ minHeight: "560px" }}>
        {/* Agent Picker Sidebar */}
        <div className="w-[260px] flex-shrink-0 glass-card flex flex-col overflow-hidden">
          <div className="px-4 py-3 border-b border-savera-border">
            <p className="text-[10px] font-semibold text-savera-text-muted uppercase tracking-widest">
              Agents
            </p>
          </div>
          <div className="flex-1 p-2 space-y-1 overflow-y-auto">
            {AGENTS.map((agent, idx) => (
              <AgentPickerCard
                key={agent.key}
                agent={agent}
                selected={selectedAgentIdx === idx && !showKycWizard}
                metrics={getAgentMetric(agent.shortName)}
                onClick={() => selectAgent(idx)}
              />
            ))}
          </div>

          {/* KYC Demo Button */}
          <div className="p-3 border-t border-savera-border">
            <button
              onClick={launchKycDemo}
              className={`w-full flex items-center gap-3 px-3 py-3 rounded-xl text-left transition-all duration-150 ${
                showKycWizard
                  ? "bg-red-500/15 border-2 border-red-500/40"
                  : "hover:bg-savera-surface-light border-2 border-dashed border-savera-border hover:border-red-500/30"
              }`}
            >
              <div className="w-10 h-10 rounded-lg bg-gradient-to-br from-red-500 to-orange-500 flex items-center justify-center text-white font-bold text-sm flex-shrink-0">
                +
              </div>
              <div className="flex-1 min-w-0">
                <p className="text-xs font-semibold text-savera-text">
                  New Customer
                </p>
                <p className="text-[10px] text-savera-text-muted">
                  KYC Onboarding Demo
                </p>
              </div>
            </button>
          </div>
        </div>

        {/* Main Chat Area */}
        <div className="flex-1 glass-card overflow-hidden flex flex-col">
          {/* Chat Header */}
          <div className="flex items-center gap-3 px-5 py-3 border-b border-savera-border">
            <div
              className="w-8 h-8 rounded-lg flex items-center justify-center text-white text-sm font-bold"
              style={{ backgroundColor: selectedAgent.color }}
            >
              {selectedAgent.icon}
            </div>
            <div className="flex-1">
              <h3 className="text-sm font-semibold text-savera-text">
                {showKycWizard ? "KYC New Customer Onboarding" : selectedAgent.name}
              </h3>
              <p className="text-[10px] text-savera-text-muted">
                Powered by Meta Llama 3.3 70B via Databricks Foundation Model API
              </p>
            </div>
          </div>

          {/* Chat / Wizard Content */}
          <div className="flex-1 overflow-hidden">
            {showKycWizard ? (
              <KycOnboardingWizard
                onSubmit={handleKycSubmit}
                accentColor={selectedAgent.color}
              />
            ) : (
              <StreamingChatPanel
                key={chatKey}
                agentName={selectedAgent.name}
                agentKey={selectedAgent.key}
                exampleQueries={selectedAgent.examples}
                accentColor={selectedAgent.color}
                autoQuery={kycAutoQuery}
              />
            )}
          </div>
        </div>
      </div>

      {/* Recent Activity (collapsible) */}
      <div className="glass-card overflow-hidden">
        <button
          onClick={() => setShowLogs(!showLogs)}
          className="w-full px-5 py-4 flex items-center justify-between border-b border-savera-border hover:bg-savera-surface-light/30 transition-colors"
        >
          <div>
            <h3 className="text-sm font-semibold text-savera-text text-left">
              Recent Agent Activity
            </h3>
            <p className="text-xs text-savera-text-muted mt-0.5 text-left">
              Latest invocations across all agents
            </p>
          </div>
          <span className="text-xs text-savera-text-muted">
            {showLogs ? "\u25B2 Hide" : "\u25BC Show"}
          </span>
        </button>
        {showLogs && (
          <div className="overflow-auto max-h-[360px]">
            {recentLogs && recentLogs.length > 0 ? (
              <table className="w-full">
                <thead className="sticky top-0 bg-savera-surface">
                  <tr className="border-b border-savera-border">
                    <th className="text-left text-[10px] font-semibold text-savera-text-muted uppercase tracking-wide py-3 px-5">
                      Agent
                    </th>
                    <th className="text-left text-[10px] font-semibold text-savera-text-muted uppercase tracking-wide py-3 px-3">
                      Query
                    </th>
                    <th className="text-center text-[10px] font-semibold text-savera-text-muted uppercase tracking-wide py-3 px-3">
                      Status
                    </th>
                    <th className="text-right text-[10px] font-semibold text-savera-text-muted uppercase tracking-wide py-3 px-3">
                      Latency
                    </th>
                    <th className="text-right text-[10px] font-semibold text-savera-text-muted uppercase tracking-wide py-3 px-5">
                      Time
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {recentLogs.map((log, i) => {
                    const agent = getAgentByName(log.agent_name);
                    return (
                      <tr
                        key={i}
                        className="border-b border-savera-border/30 hover:bg-savera-surface-light/50 transition-colors"
                      >
                        <td className="py-3 px-5">
                          <div className="flex items-center gap-2">
                            <span
                              className="w-2 h-2 rounded-full flex-shrink-0"
                              style={{ backgroundColor: agent?.color || "#64748B" }}
                            />
                            <span className="text-xs font-medium text-savera-text">
                              {agent?.shortName || log.agent_name}
                            </span>
                          </div>
                        </td>
                        <td className="py-3 px-3">
                          <span className="text-xs text-savera-text-secondary truncate block max-w-[300px]">
                            {log.user_query}
                          </span>
                        </td>
                        <td className="py-3 px-3 text-center">
                          <span
                            className={`inline-flex items-center gap-1.5 text-[10px] font-semibold uppercase ${getStatusColor(log.status)}`}
                          >
                            <span
                              className={`w-1.5 h-1.5 rounded-full ${getStatusDot(log.status)}`}
                            />
                            {log.status}
                          </span>
                        </td>
                        <td className="py-3 px-3 text-right">
                          <span className="text-xs text-savera-text-secondary">
                            {(log.latency_ms / 1000).toFixed(1)}s
                          </span>
                        </td>
                        <td className="py-3 px-5 text-right">
                          <span className="text-xs text-savera-text-muted">
                            {log.invoked_ts}
                          </span>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            ) : (
              <div className="flex flex-col items-center justify-center py-12">
                <p className="text-sm text-savera-text-muted">
                  No agent activity yet
                </p>
                <p className="text-xs text-savera-text-muted mt-1">
                  Select an agent and ask a question to get started
                </p>
              </div>
            )}
          </div>
        )}
      </div>
    </>
  );
}

export default Intelligence;
