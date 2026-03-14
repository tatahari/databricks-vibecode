interface AgentConfig {
  key: string;
  name: string;
  shortName: string;
  icon: string;
  color: string;
  description: string;
}

interface AgentPickerCardProps {
  agent: AgentConfig;
  selected: boolean;
  metrics?: { invocations: number; avg_latency_ms: number; success_rate: number };
  onClick: () => void;
}

function AgentPickerCard({ agent, selected, metrics, onClick }: AgentPickerCardProps) {
  return (
    <button
      onClick={onClick}
      className={`w-full flex items-center gap-3 px-3 py-3 rounded-xl text-left transition-all duration-150 ${
        selected
          ? "bg-savera-surface-light border-2"
          : "hover:bg-savera-surface-light/50 border-2 border-transparent"
      }`}
      style={selected ? { borderColor: `${agent.color}80` } : undefined}
    >
      <div
        className="w-10 h-10 rounded-lg flex items-center justify-center text-white font-bold text-sm flex-shrink-0 shadow-sm"
        style={{ backgroundColor: agent.color }}
      >
        {agent.icon}
      </div>
      <div className="flex-1 min-w-0">
        <p className="text-xs font-semibold text-savera-text truncate">
          {agent.shortName}
        </p>
        {metrics ? (
          <p className="text-[10px] text-savera-text-muted mt-0.5">
            {metrics.invocations} calls &middot; {(metrics.avg_latency_ms / 1000).toFixed(1)}s avg
          </p>
        ) : (
          <p className="text-[10px] text-savera-text-muted mt-0.5 truncate">
            {agent.description}
          </p>
        )}
      </div>
      {selected && (
        <span
          className="w-2 h-2 rounded-full flex-shrink-0 animate-pulse"
          style={{ backgroundColor: agent.color }}
        />
      )}
    </button>
  );
}

export default AgentPickerCard;
