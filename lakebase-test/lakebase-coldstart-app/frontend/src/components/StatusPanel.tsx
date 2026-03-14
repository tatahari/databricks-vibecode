import { useEffect, useState, useCallback } from "react";
import {
  Activity,
  CirclePause,
  Zap,
  Loader2,
  RefreshCw,
  ToggleLeft,
  ToggleRight,
} from "lucide-react";
import type { StatusResponse, EndpointState } from "../types";

interface StatusPanelProps {
  onStatusChange?: (state: EndpointState) => void;
}

const STATE_CONFIG: Record<
  string,
  {
    color: string;
    bg: string;
    border: string;
    icon: typeof Activity;
    label: string;
    glow: string;
  }
> = {
  ACTIVE: {
    color: "text-emerald-400",
    bg: "bg-emerald-400/10",
    border: "border-emerald-400/30",
    icon: Zap,
    label: "Active",
    glow: "shadow-[0_0_20px_rgba(52,211,153,0.3)]",
  },
  IDLE: {
    color: "text-zinc-400",
    bg: "bg-zinc-400/10",
    border: "border-zinc-400/30",
    icon: CirclePause,
    label: "Idle (Scaled to Zero)",
    glow: "",
  },
  STARTING: {
    color: "text-amber-400",
    bg: "bg-amber-400/10",
    border: "border-amber-400/30",
    icon: Loader2,
    label: "Starting...",
    glow: "shadow-[0_0_20px_rgba(251,191,36,0.3)]",
  },
  STOPPING: {
    color: "text-orange-400",
    bg: "bg-orange-400/10",
    border: "border-orange-400/30",
    icon: Loader2,
    label: "Stopping...",
    glow: "",
  },
  UNKNOWN: {
    color: "text-zinc-500",
    bg: "bg-zinc-500/10",
    border: "border-zinc-500/30",
    icon: Activity,
    label: "Unknown",
    glow: "",
  },
};

export default function StatusPanel({ onStatusChange }: StatusPanelProps) {
  const [status, setStatus] = useState<StatusResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [autoRefresh, setAutoRefresh] = useState(false);

  const checkStatus = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/status");
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail || `HTTP ${res.status}`);
      }
      const data: StatusResponse = await res.json();
      setStatus(data);
      onStatusChange?.(data.state as EndpointState);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to check status");
    } finally {
      setLoading(false);
    }
  }, [onStatusChange]);

  // Initial check
  useEffect(() => {
    checkStatus();
  }, [checkStatus]);

  // Auto-refresh
  useEffect(() => {
    if (!autoRefresh) return;
    const interval = setInterval(checkStatus, 5000);
    return () => clearInterval(interval);
  }, [autoRefresh, checkStatus]);

  const state = status?.state || "UNKNOWN";
  const config = STATE_CONFIG[state] || STATE_CONFIG.UNKNOWN;
  const Icon = config.icon;

  return (
    <div
      className={`card ${config.glow} transition-shadow duration-700`}
    >
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-lg font-semibold text-databricks-gray-light flex items-center gap-2">
          <Activity size={20} className="text-databricks-orange" />
          Endpoint Status
        </h2>
        <div className="flex items-center gap-3">
          <button
            onClick={() => setAutoRefresh(!autoRefresh)}
            className="flex items-center gap-1.5 text-xs text-databricks-gray hover:text-databricks-gray-light transition-colors"
            title={autoRefresh ? "Disable auto-refresh" : "Enable auto-refresh (5s)"}
          >
            {autoRefresh ? (
              <ToggleRight size={20} className="text-databricks-orange" />
            ) : (
              <ToggleLeft size={20} />
            )}
            <span>Auto</span>
          </button>
          <button
            onClick={checkStatus}
            disabled={loading}
            className="btn-secondary flex items-center gap-1.5 text-sm !px-3 !py-1.5"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
            Check
          </button>
        </div>
      </div>

      <div className="flex items-center gap-4">
        {/* Status indicator */}
        <div
          className={`flex items-center justify-center w-16 h-16 rounded-full ${config.bg} ${config.border} border-2 transition-all duration-500`}
        >
          <Icon
            size={28}
            className={`${config.color} ${
              state === "STARTING" || state === "STOPPING"
                ? "animate-spin"
                : state === "ACTIVE"
                ? "animate-pulse"
                : ""
            }`}
          />
        </div>

        {/* Status text */}
        <div>
          <div className={`text-2xl font-bold ${config.color} transition-colors duration-500`}>
            {config.label}
          </div>
          <div className="text-sm text-databricks-gray mt-0.5">
            {status
              ? `Checked in ${status.latency_ms}ms`
              : "Checking..."}
          </div>
        </div>
      </div>

      {error && (
        <div className="mt-3 text-sm text-red-400 bg-red-400/10 border border-red-400/20 rounded-lg px-3 py-2">
          {error}
        </div>
      )}
    </div>
  );
}
