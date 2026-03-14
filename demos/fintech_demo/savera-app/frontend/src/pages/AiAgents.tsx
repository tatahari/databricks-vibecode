import { useState } from "react";
import PageHeader from "../components/PageHeader";
import KPICard from "../components/KPICard";
import ChatPanel from "../components/ChatPanel";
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
    description:
      "Recommends next-best-actions, analyzes churn risk, and reviews customer portfolios",
    icon: "P",
    color: "#0066FF",
    gradient: "from-blue-500/20 to-blue-600/5",
    borderColor: "border-blue-500/30",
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
    description:
      "Explains VaR, monitors limit breaches, and analyzes sector concentration risk",
    icon: "R",
    color: "#F59E0B",
    gradient: "from-amber-500/20 to-amber-600/5",
    borderColor: "border-amber-500/30",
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
    description:
      "Investigates AML alerts, reviews customer KYC status, and analyzes suspicious transactions",
    icon: "K",
    color: "#DC2626",
    gradient: "from-red-500/20 to-red-600/5",
    borderColor: "border-red-500/30",
    capabilities: [
      "AML alert investigation",
      "KYC verification status",
      "Transaction pattern analysis",
      "Similar alert lookup",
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

function AiAgents() {
  const [selectedAgent, setSelectedAgent] = useState<number | null>(null);

  const { data: metrics, loading: metricsLoading } =
    useApi<AgentMetrics>("/api/agents/metrics");

  const { data: recentLogs } =
    useApi<LogEntry[]>("/api/agents/recent-logs");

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

  const getAgentByName = (name: string) =>
    AGENTS.find(
      (a) =>
        a.key === name ||
        a.name.toLowerCase().includes(name.toLowerCase()) ||
        name.toLowerCase().includes(a.shortName.toLowerCase())
    );

  return (
    <>
      <PageHeader
        title="AI Agents & Genie"
        subtitle="Intelligent agents powered by Databricks Foundation Model API (Meta Llama 3.3 70B)"
      />

      {/* Agent Metrics KPIs */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 mb-8">
        <KPICard
          title="Total Invocations"
          value={metrics ? formatCompact(metrics.total_invocations) : "--"}
          subtitle="all agents"
          loading={metricsLoading}
          sparklineColor="#0066FF"
        />
        <KPICard
          title="Avg Latency"
          value={
            metrics
              ? `${(metrics.avg_latency_ms / 1000).toFixed(1)}s`
              : "--"
          }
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

      {/* Agent Cards Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 mb-8">
        {AGENTS.map((agent, idx) => {
          const agentMetric = metrics?.by_agent?.find(
            (a) =>
              a.agent_name.toLowerCase().includes(agent.shortName.toLowerCase())
          );

          return (
            <div
              key={agent.key}
              className={`glass-card overflow-hidden cursor-pointer transition-all duration-200 hover:scale-[1.01] ${
                selectedAgent === idx
                  ? `ring-2 ${agent.borderColor}`
                  : "hover:border-savera-border-light"
              }`}
              style={
                selectedAgent === idx
                  ? { borderColor: `${agent.color}60` }
                  : {}
              }
              onClick={() =>
                setSelectedAgent(selectedAgent === idx ? null : idx)
              }
            >
              {/* Gradient header */}
              <div
                className={`bg-gradient-to-br ${agent.gradient} px-5 py-4 border-b border-savera-border/50`}
              >
                <div className="flex items-center gap-3">
                  <div
                    className="w-10 h-10 rounded-xl flex items-center justify-center text-white font-bold text-lg shadow-lg"
                    style={{ backgroundColor: agent.color }}
                  >
                    {agent.icon}
                  </div>
                  <div className="flex-1 min-w-0">
                    <h3 className="text-sm font-bold text-savera-text">
                      {agent.name}
                    </h3>
                    <p className="text-xs text-savera-text-muted mt-0.5 truncate">
                      {agent.description}
                    </p>
                  </div>
                </div>
              </div>

              {/* Capabilities */}
              <div className="px-5 py-4">
                <p className="text-[10px] font-semibold text-savera-text-muted uppercase tracking-widest mb-3">
                  Capabilities
                </p>
                <div className="space-y-2">
                  {agent.capabilities.map((cap) => (
                    <div key={cap} className="flex items-center gap-2">
                      <span
                        className="w-1.5 h-1.5 rounded-full flex-shrink-0"
                        style={{ backgroundColor: agent.color }}
                      />
                      <span className="text-xs text-savera-text-secondary">
                        {cap}
                      </span>
                    </div>
                  ))}
                </div>

                {/* Per-agent metrics */}
                <div className="mt-4 pt-4 border-t border-savera-border/50 grid grid-cols-2 gap-3">
                  <div>
                    <p className="text-[10px] text-savera-text-muted uppercase">
                      Invocations
                    </p>
                    <p className="text-sm font-semibold text-savera-text">
                      {agentMetric
                        ? formatCompact(agentMetric.invocations)
                        : "0"}
                    </p>
                  </div>
                  <div>
                    <p className="text-[10px] text-savera-text-muted uppercase">
                      Avg Latency
                    </p>
                    <p className="text-sm font-semibold text-savera-text">
                      {agentMetric
                        ? `${(agentMetric.avg_latency_ms / 1000).toFixed(1)}s`
                        : "--"}
                    </p>
                  </div>
                </div>

                {/* Launch button */}
                <button
                  className="mt-4 w-full py-2.5 rounded-lg text-sm font-medium text-white transition-all duration-150 hover:opacity-90"
                  style={{ backgroundColor: agent.color }}
                  onClick={(e) => {
                    e.stopPropagation();
                    setSelectedAgent(idx);
                  }}
                >
                  {selectedAgent === idx ? "Agent Active" : "Launch Agent"}
                </button>
              </div>
            </div>
          );
        })}
      </div>

      {/* Chat Panel - slides in when agent is selected */}
      {selectedAgent !== null && (
        <div className="glass-card overflow-hidden mb-8 animate-in">
          <div className="flex items-center justify-between px-5 py-3 border-b border-savera-border">
            <div className="flex items-center gap-3">
              <div
                className="w-8 h-8 rounded-lg flex items-center justify-center text-white text-sm font-bold"
                style={{ backgroundColor: AGENTS[selectedAgent].color }}
              >
                {AGENTS[selectedAgent].icon}
              </div>
              <div>
                <h3 className="text-sm font-semibold text-savera-text">
                  {AGENTS[selectedAgent].name}
                </h3>
                <p className="text-[10px] text-savera-text-muted">
                  Powered by Meta Llama 3.3 70B via Databricks Foundation Model
                  API
                </p>
              </div>
            </div>
            <button
              onClick={() => setSelectedAgent(null)}
              className="text-xs text-savera-text-muted hover:text-savera-text transition-colors px-3 py-1.5 rounded-lg hover:bg-savera-surface-light border border-savera-border/50"
            >
              Close
            </button>
          </div>
          <ChatPanel
            key={AGENTS[selectedAgent].key}
            agentName={AGENTS[selectedAgent].name}
            agentDescription={AGENTS[selectedAgent].description}
            agentKey={AGENTS[selectedAgent].key}
            exampleQueries={AGENTS[selectedAgent].examples}
            accentColor={AGENTS[selectedAgent].color}
          />
        </div>
      )}

      {/* Recent Activity Log */}
      <div className="glass-card overflow-hidden">
        <div className="px-5 py-4 border-b border-savera-border">
          <h3 className="text-sm font-semibold text-savera-text">
            Recent Agent Activity
          </h3>
          <p className="text-xs text-savera-text-muted mt-0.5">
            Latest invocations across all agents
          </p>
        </div>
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
                            style={{
                              backgroundColor: agent?.color || "#64748B",
                            }}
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
                Select an agent above and ask a question to get started
              </p>
            </div>
          )}
        </div>
      </div>
    </>
  );
}

export default AiAgents;
