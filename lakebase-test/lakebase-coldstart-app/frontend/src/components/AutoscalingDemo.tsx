import { useState, useEffect, useRef, useCallback } from "react";
import {
  TrendingUp,
  RefreshCw,
  Server,
  Database,
  ArrowUpRight,
  ArrowDownRight,
  Pause,
  Activity,
  Zap,
  Moon,
  BarChart3,
  Clock,
  Square,
  AlertTriangle,
  CheckCircle2,
  Timer,
} from "lucide-react";
import type {
  EndpointInfo,
  AllEndpointsResponse,
  LoadTestStatus,
  LoadTestHistoryPoint,
  ReplicaStatusResponse,
} from "../types";

type Phase =
  | "idle"
  | "starting"
  | "connecting"
  | "ramp"
  | "peak"
  | "cooldown"
  | "done"
  | "stopped"
  | "error";

export default function AutoscalingDemo() {
  const [endpoints, setEndpoints] = useState<EndpointInfo[]>([]);
  const [loading, setLoading] = useState(false);
  const [status, setStatus] = useState<LoadTestStatus | null>(null);
  const [polling, setPolling] = useState(false);
  const pollRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const endpointRefreshRef = useRef<ReturnType<typeof setInterval> | null>(
    null
  );
  const [startError, setStartError] = useState<string | null>(null);

  // Scale-down watch state
  const [scaleDownWatching, setScaleDownWatching] = useState(false);
  const [scaleDownElapsed, setScaleDownElapsed] = useState(0);
  const [replicaState, setReplicaState] = useState<string>("UNKNOWN");
  const [replicaMinCU, setReplicaMinCU] = useState(0);
  const [replicaMaxCU, setReplicaMaxCU] = useState(0);
  const [scaledToZero, setScaledToZero] = useState(false);
  const scaleDownRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const scaleDownTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const transitionedRef = useRef(false);

  const fetchEndpoints = useCallback(async () => {
    setLoading(true);
    try {
      const res = await fetch("/api/all-endpoints");
      if (res.ok) {
        const data: AllEndpointsResponse = await res.json();
        setEndpoints(data.endpoints);
      }
    } catch {
      // ignore
    } finally {
      setLoading(false);
    }
  }, []);

  // Auto-refresh endpoint cards every 5s
  useEffect(() => {
    fetchEndpoints();
    endpointRefreshRef.current = setInterval(fetchEndpoints, 5000);
    return () => {
      if (endpointRefreshRef.current) clearInterval(endpointRefreshRef.current);
    };
  }, [fetchEndpoints]);

  const pollStatus = useCallback(async () => {
    try {
      const res = await fetch("/api/loadtest/status");
      if (res.ok) {
        const data: LoadTestStatus = await res.json();
        setStatus(data);
      }
    } catch {
      // ignore
    }
  }, []);

  const startPolling = useCallback(() => {
    if (pollRef.current) clearInterval(pollRef.current);
    setPolling(true);
    pollStatus();
    pollRef.current = setInterval(pollStatus, 500);
  }, [pollStatus]);

  const stopPolling = useCallback(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current);
      pollRef.current = null;
    }
    setPolling(false);
  }, []);

  // When test finishes, stop load test polling and start scale-down watch (once)
  useEffect(() => {
    if (!status || !polling || transitionedRef.current) return;

    const isFinished =
      !status.alive &&
      (status.phase === "done" ||
        status.phase === "stopped" ||
        status.phase === "error");

    if (isFinished) {
      transitionedRef.current = true;
      stopPolling();
      if (status.phase === "done") {
        setTimeout(() => startScaleDownWatch(), 16000);
      }
    }
  }, [status, polling, stopPolling]);

  // Scale-down watch: poll replica status every 3s
  const startScaleDownWatch = useCallback(() => {
    setScaleDownWatching(true);
    setScaleDownElapsed(0);
    setScaledToZero(false);

    // Poll replica status immediately and every 3s
    const pollReplica = async () => {
      try {
        const res = await fetch("/api/replica-status");
        if (res.ok) {
          const data: ReplicaStatusResponse = await res.json();
          setReplicaState(data.state);
          setReplicaMinCU(data.min_cu);
          setReplicaMaxCU(data.max_cu);

          if (data.state === "IDLE") {
            setScaledToZero(true);
          }
        }
      } catch {
        // ignore
      }
    };

    pollReplica();
    scaleDownRef.current = setInterval(pollReplica, 3000);

    // Elapsed timer every second
    scaleDownTimerRef.current = setInterval(() => {
      setScaleDownElapsed((prev) => prev + 1);
    }, 1000);
  }, []);

  const stopScaleDownWatch = useCallback(() => {
    setScaleDownWatching(false);
    if (scaleDownRef.current) {
      clearInterval(scaleDownRef.current);
      scaleDownRef.current = null;
    }
    if (scaleDownTimerRef.current) {
      clearInterval(scaleDownTimerRef.current);
      scaleDownTimerRef.current = null;
    }
  }, []);

  // Auto-stop scale-down watch after IDLE confirmed + 5s, or after 120s timeout
  useEffect(() => {
    if (!scaleDownWatching) return;

    if (scaledToZero) {
      const timer = setTimeout(() => {
        stopScaleDownWatch();
        fetchEndpoints();
      }, 5000);
      return () => clearTimeout(timer);
    }

    if (scaleDownElapsed > 120) {
      stopScaleDownWatch();
    }
  }, [
    scaleDownWatching,
    scaledToZero,
    scaleDownElapsed,
    stopScaleDownWatch,
    fetchEndpoints,
  ]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (pollRef.current) clearInterval(pollRef.current);
      if (scaleDownRef.current) clearInterval(scaleDownRef.current);
      if (scaleDownTimerRef.current) clearInterval(scaleDownTimerRef.current);
    };
  }, []);

  const startTest = async () => {
    setStartError(null);
    setScaledToZero(false);
    setScaleDownWatching(false);
    transitionedRef.current = false;
    stopScaleDownWatch();
    try {
      const res = await fetch("/api/loadtest/start", { method: "POST" });
      const data = await res.json();
      if (data.status === "started" || data.status === "already_running") {
        startPolling();
      } else {
        setStartError(`Unexpected: ${JSON.stringify(data)}`);
      }
    } catch (err) {
      setStartError(err instanceof Error ? err.message : "Failed to start");
    }
  };

  const stopTest = async () => {
    try {
      await fetch("/api/loadtest/stop", { method: "POST" });
    } catch {
      // ignore
    }
  };

  const phase: Phase = (status?.phase as Phase) || "idle";
  const isAlive = status?.alive ?? false;

  // Derive the live replica state: scaledToZero wins, then scale-down watch, then load test status
  const liveReplicaState = scaledToZero
    ? "IDLE"
    : scaleDownWatching
    ? replicaState
    : status?.endpoint_state ?? "UNKNOWN";
  const liveMinCU = scaledToZero || scaleDownWatching
    ? replicaMinCU
    : status?.min_cu ?? 0;
  const liveMaxCU = scaledToZero || scaleDownWatching
    ? replicaMaxCU
    : status?.max_cu ?? 0;

  // Active CU: zero if scaled down, drain gradually during scale-down watch
  const effectiveMinCU = Math.max(replicaMinCU || 0.5, 0.5);
  const liveActiveCU = scaledToZero
    ? 0
    : scaleDownWatching
    ? replicaState === "IDLE"
      ? 0
      : replicaState === "ACTIVE"
      ? Math.max(0.1, effectiveMinCU * (1 - scaleDownElapsed / 60))
      : effectiveMinCU * 0.3
    : status?.active_cu ?? 0;

  const history = status?.history ?? [];
  const maxQps = Math.max(20, ...history.map((h) => h.queries_per_sec));

  return (
    <div className="card animate-fade-in">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl font-bold text-databricks-gray-light flex items-center gap-2">
            <TrendingUp size={24} className="text-databricks-orange" />
            Autoscaling Demo
          </h2>
          <p className="text-sm text-databricks-gray mt-1">
            Real load test against the read replica -- fires actual queries to
            demonstrate Lakebase autoscaling
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={fetchEndpoints}
            disabled={loading}
            className="btn-secondary flex items-center gap-1.5 text-sm"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
            Refresh
          </button>
        </div>
      </div>

      {/* Endpoint Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mb-8">
        {endpoints.map((ep) => (
          <EndpointCard
            key={ep.name}
            endpoint={ep}
            liveState={
              ep.label.includes("Replica") ? liveReplicaState : undefined
            }
          />
        ))}
        {endpoints.length === 0 && !loading && (
          <div className="col-span-2 text-center text-databricks-gray py-4">
            Loading endpoint data...
          </div>
        )}
      </div>

      {/* Autoscaling Visualization */}
      <div className="bg-databricks-dark rounded-xl border border-databricks-dark-border p-6">
        <div className="flex items-center justify-between mb-5">
          <h3 className="text-lg font-semibold text-databricks-gray-light">
            Real Autoscaling Load Test
          </h3>
          <div className="flex items-center gap-3">
            {status && status.phase !== "idle" && (
              <span className="text-xs text-databricks-gray font-mono">
                {status.elapsed_s}s elapsed
              </span>
            )}
            {isAlive ? (
              <button
                onClick={stopTest}
                className="btn-secondary flex items-center gap-2 text-sm !px-4 !py-2 !border-red-400/30 hover:!bg-red-400/10"
              >
                <Square size={14} className="text-red-400" />
                <span className="text-red-400">Stop Test</span>
              </button>
            ) : (
              <button
                onClick={startTest}
                disabled={scaleDownWatching}
                className="btn-primary flex items-center gap-2 text-sm !px-4 !py-2"
              >
                <TrendingUp size={16} />
                Run Real Load Test
              </button>
            )}
          </div>
        </div>

        {startError && (
          <div className="mb-4 text-sm text-red-400 bg-red-400/10 border border-red-400/20 rounded-lg px-3 py-2 flex items-center gap-2">
            <AlertTriangle size={14} />
            {startError}
          </div>
        )}

        {/* Live Metrics */}
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4 mb-6">
          {/* Queries/sec */}
          <MetricCard
            icon={<BarChart3 size={14} className="text-blue-400" />}
            label="Queries / sec"
            value={status?.queries_per_sec ?? 0}
            format="number"
            colorClass={
              !status?.queries_per_sec
                ? "text-zinc-600"
                : status.queries_per_sec >= 20
                ? "text-databricks-orange"
                : status.queries_per_sec >= 10
                ? "text-amber-400"
                : "text-blue-400"
            }
            subtext={
              scaleDownWatching
                ? "Queries complete"
                : phase === "idle"
                ? "Waiting"
                : phase === "ramp"
                ? "Load increasing"
                : phase === "peak"
                ? "Sustained load"
                : phase === "cooldown"
                ? "Load decreasing"
                : phase === "done"
                ? "Complete"
                : phase === "connecting"
                ? "Connecting..."
                : ""
            }
          />

          {/* Active CU — featured with scale-down highlighting */}
          <ActiveCUCard
            activeCU={liveActiveCU}
            minCU={liveMinCU}
            maxCU={liveMaxCU}
            endpointState={liveReplicaState}
            scaleDownWatching={scaleDownWatching}
            scaleDownElapsed={scaleDownElapsed}
            scaledToZero={scaledToZero}
          />

          {/* Endpoint State */}
          <MetricCard
            icon={<Zap size={14} className="text-emerald-400" />}
            label="Endpoint State"
            value={liveReplicaState}
            format="text"
            colorClass={
              liveReplicaState === "ACTIVE"
                ? "text-emerald-400"
                : liveReplicaState === "IDLE"
                ? "text-zinc-400"
                : "text-amber-400"
            }
            subtext={
              liveMinCU && liveMaxCU
                ? `${liveMinCU} - ${liveMaxCU} CU range`
                : ""
            }
          />

          {/* Total Queries */}
          <MetricCard
            icon={<Activity size={14} className="text-purple-400" />}
            label="Total Processed"
            value={status?.total_queries ?? 0}
            format="number"
            colorClass="text-purple-400"
            subtext={
              status?.total_errors
                ? `${status.total_errors} errors`
                : "Queries handled"
            }
          />

          {/* Latency */}
          <MetricCard
            icon={<Clock size={14} className="text-cyan-400" />}
            label="Avg Latency"
            value={status?.avg_latency_ms ?? 0}
            format="ms"
            colorClass={
              !status?.avg_latency_ms
                ? "text-zinc-600"
                : status.avg_latency_ms > 500
                ? "text-red-400"
                : status.avg_latency_ms > 100
                ? "text-amber-400"
                : "text-cyan-400"
            }
            subtext={
              status?.p50_latency_ms
                ? `p50: ${Math.round(status.p50_latency_ms)}ms  p99: ${Math.round(status.p99_latency_ms)}ms`
                : ""
            }
          />
        </div>

        {/* Countdown Timer Widget */}
        {(scaleDownWatching || scaledToZero) && (
          <CountdownTimerWidget
            elapsed={scaleDownElapsed}
            scaledToZero={scaledToZero}
            replicaState={replicaState}
          />
        )}

        {/* CU Gauge */}
        <div className="mb-6">
          <div className="flex items-center justify-between mb-2">
            <span className="text-xs text-databricks-gray uppercase tracking-wider font-semibold">
              Read Replica Status
            </span>
            <PhaseLabel
              phase={
                scaleDownWatching
                  ? scaledToZero
                    ? "scaled_to_zero"
                    : "scaling_down"
                  : phase
              }
            />
          </div>

          <div className="relative h-10 bg-databricks-dark-alt rounded-lg border border-databricks-dark-border overflow-hidden">
            <div
              className={`absolute inset-y-0 left-0 rounded-lg transition-all duration-500 ${
                liveReplicaState === "ACTIVE"
                  ? "bg-emerald-400/20"
                  : liveReplicaState === "IDLE"
                  ? "bg-zinc-600/10"
                  : "bg-amber-400/15"
              }`}
              style={{
                width:
                  liveReplicaState === "ACTIVE"
                    ? "100%"
                    : liveReplicaState === "IDLE"
                    ? "0%"
                    : "50%",
              }}
            />
            <div className="absolute inset-0 flex items-center justify-center gap-3">
              {liveReplicaState === "ACTIVE" ? (
                <Zap size={16} className="text-emerald-400" />
              ) : liveReplicaState === "IDLE" ? (
                <Moon size={16} className="text-zinc-500" />
              ) : (
                <Activity
                  size={16}
                  className="text-amber-400 animate-pulse"
                />
              )}
              <span
                className={`text-sm font-bold ${
                  liveReplicaState === "ACTIVE"
                    ? "text-emerald-400"
                    : liveReplicaState === "IDLE"
                    ? "text-zinc-500"
                    : "text-amber-400"
                }`}
              >
                {liveReplicaState}
              </span>
              {liveMaxCU > 0 && (
                <span className="text-xs text-databricks-gray font-mono">
                  ({liveMinCU}-{liveMaxCU} CU)
                </span>
              )}
            </div>
          </div>
        </div>

        {/* Chart: Queries/sec + Active CU over time */}
        <div className="mb-4">
          <div className="flex items-center justify-between mb-2">
            <div className="flex items-center gap-4">
              <div className="flex items-center gap-1.5">
                <div className="w-2.5 h-2.5 rounded-sm bg-blue-400/70" />
                <span className="text-[10px] text-databricks-gray font-medium">
                  Queries/sec
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <div className="w-2.5 h-2.5 rounded-sm bg-emerald-400/70" />
                <span className="text-[10px] text-databricks-gray font-medium">
                  Active CU
                </span>
              </div>
              <div className="flex items-center gap-1.5">
                <div className="w-2.5 h-2.5 rounded-sm bg-cyan-400/50" />
                <span className="text-[10px] text-databricks-gray font-medium">
                  Latency
                </span>
              </div>
            </div>
            <span className="text-[10px] text-databricks-gray">
              {"Time -->"}
            </span>
          </div>

          <div className="relative h-44 bg-databricks-dark-alt rounded-lg border border-databricks-dark-border p-2">
            {history.length === 0 ? (
              <div className="flex items-center justify-center h-full text-sm text-databricks-gray">
                Start the load test to see real metrics
              </div>
            ) : (
              <>
                {/* Endpoint state background bands */}
                <div className="absolute inset-2 flex items-end gap-px">
                  {history.slice(-80).map((h, i) => (
                    <div
                      key={`state-${i}`}
                      className={`flex-1 min-w-[2px] ${
                        h.endpoint_state === "ACTIVE"
                          ? "bg-emerald-400/5"
                          : "bg-transparent"
                      }`}
                      style={{ height: "100%" }}
                    />
                  ))}
                </div>

                {/* Query bars (blue) */}
                <div className="absolute inset-2 flex items-end gap-px">
                  {history.slice(-80).map((h, i) => (
                    <div
                      key={`q-${i}`}
                      className={`flex-1 rounded-t transition-all duration-75 min-w-[2px] ${
                        h.queries_per_sec === 0
                          ? "bg-zinc-700/10"
                          : h.queries_per_sec >= maxQps * 0.7
                          ? "bg-blue-500/40"
                          : h.queries_per_sec >= maxQps * 0.3
                          ? "bg-blue-400/30"
                          : "bg-blue-400/20"
                      }`}
                      style={{
                        height: `${Math.max(
                          h.queries_per_sec > 0 ? 2 : 0,
                          (h.queries_per_sec / maxQps) * 100
                        )}%`,
                      }}
                    />
                  ))}
                </div>

                {/* Active CU bars (green, overlaid) */}
                <div className="absolute inset-2 flex items-end gap-px">
                  {history.slice(-80).map((h, i) => {
                    const chartMaxCU = Math.max(
                      liveMaxCU || 12,
                      ...history.slice(-80).map((x) => x.active_cu)
                    );
                    return (
                      <div
                        key={`cu-${i}`}
                        className="flex-1 flex items-end justify-center min-w-[2px]"
                      >
                        <div
                          className={`w-[55%] rounded-t transition-all duration-100 ${
                            h.active_cu === 0
                              ? "bg-transparent"
                              : h.active_cu >= (liveMaxCU || 12) * 0.85
                              ? "bg-databricks-orange/80 shadow-[0_0_4px_rgba(255,54,33,0.3)]"
                              : h.active_cu >= (liveMaxCU || 12) * 0.5
                              ? "bg-amber-400/70"
                              : "bg-emerald-400/70"
                          }`}
                          style={{
                            height: `${Math.max(
                              h.active_cu > 0 ? 3 : 0,
                              (h.active_cu / chartMaxCU) * 100
                            )}%`,
                          }}
                        />
                      </div>
                    );
                  })}
                </div>

                {/* Y-axis labels */}
                <div className="absolute left-0 top-2 bottom-2 flex flex-col justify-between pointer-events-none pl-1">
                  <span className="text-[8px] text-zinc-600">
                    {Math.round(maxQps)} qps
                  </span>
                  <span className="text-[8px] text-zinc-600">0</span>
                </div>
                <div className="absolute right-0 top-2 bottom-2 flex flex-col justify-between pointer-events-none pr-1">
                  <span className="text-[8px] text-emerald-600">
                    {liveMaxCU || 12} CU
                  </span>
                  <span className="text-[8px] text-emerald-600">0</span>
                </div>
              </>
            )}
          </div>
        </div>

        {/* Legend */}
        <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-databricks-gray">
          <div className="flex items-center gap-1.5">
            <Moon size={12} className="text-zinc-500" />
            <span>
              <strong className="text-zinc-400">Scale to Zero</strong> -- No
              cost when idle
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <ArrowUpRight size={12} className="text-emerald-400" />
            <span>
              <strong className="text-emerald-400">Wake Up</strong> -- First
              query triggers instant start
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <Zap size={12} className="text-databricks-orange" />
            <span>
              <strong className="text-databricks-orange">Sustained Load</strong>{" "}
              -- Real queries hitting the endpoint
            </span>
          </div>
          <div className="flex items-center gap-1.5">
            <ArrowDownRight size={12} className="text-amber-400" />
            <span>
              <strong className="text-amber-400">Scale Down</strong> -- 60s
              timeout back to zero
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ========== Metric Card ========== */

function MetricCard({
  icon,
  label,
  value,
  format,
  colorClass,
  subtext,
}: {
  icon: React.ReactNode;
  label: string;
  value: number | string;
  format: "number" | "ms" | "text";
  colorClass: string;
  subtext: string;
}) {
  const displayValue =
    format === "ms"
      ? `${Math.round(value as number)}`
      : format === "number"
      ? (value as number).toLocaleString()
      : value;

  return (
    <div className="rounded-xl border border-databricks-dark-border bg-databricks-dark-alt p-4 text-center">
      <div className="flex items-center justify-center gap-1.5 mb-2">
        {icon}
        <span className="text-[10px] font-semibold text-databricks-gray uppercase tracking-wider">
          {label}
        </span>
      </div>
      <div
        className={`text-2xl font-mono font-bold tabular-nums transition-colors duration-200 ${colorClass}`}
      >
        {displayValue}
        {format === "ms" && (
          <span className="text-sm text-databricks-gray font-normal"> ms</span>
        )}
      </div>
      {subtext && (
        <div className="text-[10px] text-databricks-gray mt-1">{subtext}</div>
      )}
    </div>
  );
}

/* ========== Active CU Card (featured with scale-down highlight) ========== */

function ActiveCUCard({
  activeCU,
  minCU,
  maxCU,
  endpointState,
  scaleDownWatching,
  scaleDownElapsed,
  scaledToZero,
}: {
  activeCU: number;
  minCU: number;
  maxCU: number;
  endpointState: string;
  scaleDownWatching: boolean;
  scaleDownElapsed: number;
  scaledToZero: boolean;
}) {
  const effectiveMax = Math.max(maxCU, 1);
  const fillPct = Math.min(100, (activeCU / effectiveMax) * 100);
  const isZero = activeCU === 0;
  const isHigh = activeCU >= effectiveMax * 0.8;
  const isMid = activeCU >= effectiveMax * 0.4;

  // Determine card styling based on state
  let borderClass: string;
  let bgClass: string;

  if (scaledToZero) {
    borderClass = "border-emerald-400/50 shadow-[0_0_15px_rgba(52,211,153,0.15)]";
    bgClass = "bg-emerald-400/5";
  } else if (scaleDownWatching) {
    borderClass =
      "border-amber-400/50 shadow-[0_0_15px_rgba(251,191,36,0.15)] animate-pulse";
    bgClass = "bg-amber-400/5";
  } else if (isZero) {
    borderClass = "border-zinc-600/30";
    bgClass = "bg-databricks-dark-alt";
  } else if (isHigh) {
    borderClass = "border-databricks-orange/40";
    bgClass = "bg-databricks-orange/5";
  } else {
    borderClass = "border-emerald-400/30";
    bgClass = "bg-emerald-400/5";
  }

  return (
    <div
      className={`rounded-xl border p-4 text-center transition-all duration-500 ${borderClass} ${bgClass}`}
    >
      <div className="flex items-center justify-center gap-1.5 mb-2">
        {scaledToZero ? (
          <CheckCircle2 size={14} className="text-emerald-400" />
        ) : scaleDownWatching ? (
          <Timer size={14} className="text-amber-400 animate-spin" />
        ) : (
          <Zap
            size={14}
            className={
              isZero
                ? "text-zinc-500"
                : isHigh
                ? "text-databricks-orange"
                : "text-emerald-400"
            }
          />
        )}
        <span className="text-[10px] font-semibold text-databricks-gray uppercase tracking-wider">
          Active CU
        </span>
      </div>

      <div
        className={`text-3xl font-mono font-bold tabular-nums transition-all duration-500 ${
          scaledToZero
            ? "text-emerald-400"
            : scaleDownWatching
            ? "text-amber-400"
            : isZero
            ? "text-zinc-600"
            : isHigh
            ? "text-databricks-orange"
            : isMid
            ? "text-amber-400"
            : "text-emerald-400"
        }`}
      >
        {activeCU.toFixed(1)}
        <span className="text-sm text-databricks-gray font-normal">
          {" "}
          / {maxCU}
        </span>
      </div>

      {/* Gauge bar */}
      <div className="mt-2 h-2 bg-zinc-800 rounded-full overflow-hidden">
        <div
          className={`h-full rounded-full transition-all duration-500 ${
            scaledToZero
              ? "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.5)]"
              : scaleDownWatching
              ? "bg-gradient-to-r from-amber-400 to-databricks-orange shadow-[0_0_6px_rgba(251,191,36,0.4)]"
              : isZero
              ? "bg-zinc-700"
              : isHigh
              ? "bg-gradient-to-r from-amber-400 to-databricks-orange shadow-[0_0_6px_rgba(255,54,33,0.4)]"
              : isMid
              ? "bg-gradient-to-r from-emerald-400 to-amber-400"
              : "bg-emerald-400"
          }`}
          style={{ width: `${scaledToZero ? 100 : fillPct}%` }}
        />
      </div>

      <div className="text-[10px] mt-1.5">
        {scaledToZero ? (
          <span className="text-emerald-400 font-semibold">
            Scaled to zero!
          </span>
        ) : scaleDownWatching ? (
          <span className="text-amber-400 font-semibold">
            Draining... {scaleDownElapsed}s / 60s
          </span>
        ) : isZero ? (
          <span className="text-databricks-gray">
            {endpointState === "IDLE" ? "Scaled to zero" : "Warming up..."}
          </span>
        ) : isHigh ? (
          <span className="text-databricks-gray">Near max capacity</span>
        ) : (
          <span className="text-databricks-gray">
            {Math.round(fillPct)}% utilized
          </span>
        )}
      </div>
    </div>
  );
}

/* ========== Countdown Timer Widget ========== */

function CountdownTimerWidget({
  elapsed,
  scaledToZero,
  replicaState,
}: {
  elapsed: number;
  scaledToZero: boolean;
  replicaState: string;
}) {
  const TIMEOUT = 60;
  const remaining = Math.max(0, TIMEOUT - elapsed);
  const progress = Math.min(1, elapsed / TIMEOUT);

  // SVG circle params
  const size = 120;
  const strokeWidth = 6;
  const radius = (size - strokeWidth) / 2;
  const circumference = 2 * Math.PI * radius;
  const strokeDashoffset = circumference * (1 - progress);

  // Color transitions: amber when waiting, orange when close, emerald when done
  const isUrgent = remaining <= 15 && remaining > 0;
  const ringColor = scaledToZero
    ? "stroke-emerald-400"
    : isUrgent
    ? "stroke-databricks-orange"
    : "stroke-amber-400";
  const textColor = scaledToZero
    ? "text-emerald-400"
    : isUrgent
    ? "text-databricks-orange"
    : "text-amber-400";
  const glowColor = scaledToZero
    ? "rgba(52,211,153,0.25)"
    : isUrgent
    ? "rgba(255,54,33,0.2)"
    : "rgba(251,191,36,0.15)";
  const borderColor = scaledToZero
    ? "border-emerald-400/40"
    : isUrgent
    ? "border-databricks-orange/40"
    : "border-amber-400/30";
  const bgColor = scaledToZero
    ? "bg-emerald-400/5"
    : isUrgent
    ? "bg-databricks-orange/5"
    : "bg-amber-400/5";

  return (
    <div
      className={`mb-6 rounded-xl border ${borderColor} ${bgColor} p-5 transition-all duration-500`}
      style={{ boxShadow: `0 0 20px ${glowColor}` }}
    >
      <div className="flex items-center gap-6">
        {/* Circular countdown */}
        <div className="relative flex-shrink-0" style={{ width: size, height: size }}>
          <svg width={size} height={size} className="transform -rotate-90">
            {/* Background ring */}
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              stroke="currentColor"
              strokeWidth={strokeWidth}
              className="text-zinc-800"
            />
            {/* Progress ring */}
            <circle
              cx={size / 2}
              cy={size / 2}
              r={radius}
              fill="none"
              strokeWidth={strokeWidth}
              strokeLinecap="round"
              className={`${ringColor} transition-all duration-1000`}
              style={{
                strokeDasharray: circumference,
                strokeDashoffset,
                filter: scaledToZero
                  ? "drop-shadow(0 0 6px rgba(52,211,153,0.6))"
                  : isUrgent
                  ? "drop-shadow(0 0 6px rgba(255,54,33,0.4))"
                  : "drop-shadow(0 0 4px rgba(251,191,36,0.3))",
              }}
            />
          </svg>
          {/* Center text */}
          <div className="absolute inset-0 flex flex-col items-center justify-center">
            {scaledToZero ? (
              <>
                <CheckCircle2 size={28} className="text-emerald-400 mb-0.5" />
                <span className="text-[10px] text-emerald-400 font-semibold">ZERO</span>
              </>
            ) : (
              <>
                <span className={`text-3xl font-mono font-black tabular-nums leading-none ${textColor}`}>
                  {remaining}
                </span>
                <span className="text-[9px] text-databricks-gray mt-0.5">seconds</span>
              </>
            )}
          </div>
        </div>

        {/* Info */}
        <div className="flex-1 min-w-0">
          {scaledToZero ? (
            <>
              <div className="text-lg font-bold text-emerald-400 flex items-center gap-2">
                <CheckCircle2 size={18} />
                Scaled to Zero!
              </div>
              <div className="text-sm text-databricks-gray mt-1">
                Endpoint is now <strong className="text-zinc-300">IDLE</strong> -- zero compute, zero cost.
                Took <strong className="text-emerald-400 font-mono">{elapsed}s</strong> after last query.
              </div>
            </>
          ) : (
            <>
              <div className={`text-lg font-bold ${textColor} flex items-center gap-2`}>
                <Timer size={18} className={isUrgent ? "animate-pulse" : "animate-spin"} style={{ animationDuration: isUrgent ? "0.5s" : "3s" }} />
                Scale-to-Zero Countdown
              </div>
              <div className="text-sm text-databricks-gray mt-1">
                Endpoint suspends after{" "}
                <strong className="text-zinc-300 font-mono">60s</strong> idle timeout.{" "}
                {remaining <= 10 && remaining > 0 ? (
                  <span className="text-databricks-orange font-semibold">Almost there!</span>
                ) : (
                  <>
                    Currently{" "}
                    <strong className={replicaState === "ACTIVE" ? "text-emerald-400" : "text-amber-400"}>
                      {replicaState}
                    </strong>
                  </>
                )}
              </div>
              <div className="mt-2.5 flex items-center gap-3">
                <div className="flex-1 h-1.5 bg-zinc-800 rounded-full overflow-hidden">
                  <div
                    className={`h-full rounded-full transition-all duration-1000 ${
                      isUrgent
                        ? "bg-gradient-to-r from-databricks-orange to-red-400"
                        : "bg-gradient-to-r from-amber-400 to-databricks-orange"
                    }`}
                    style={{ width: `${progress * 100}%` }}
                  />
                </div>
                <span className={`text-xs font-mono font-bold tabular-nums ${textColor}`}>
                  {elapsed}s / 60s
                </span>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}

/* ========== Endpoint Card ========== */

function EndpointCard({
  endpoint,
  liveState,
}: {
  endpoint: EndpointInfo;
  liveState?: string;
}) {
  const state = liveState ?? endpoint.state;
  const isActive = state === "ACTIVE";
  const isIdle = state === "IDLE";

  const cuPct = isIdle
    ? 0
    : isActive
    ? (endpoint.min_cu / endpoint.max_cu) * 100
    : 50;

  return (
    <div
      className={`rounded-xl border p-4 transition-all duration-300 ${
        isActive
          ? "border-emerald-400/30 bg-emerald-400/5"
          : isIdle
          ? "border-zinc-600/30 bg-zinc-800/20"
          : "border-amber-400/30 bg-amber-400/5"
      }`}
    >
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          {endpoint.label.includes("Primary") ? (
            <Server
              size={18}
              className={isActive ? "text-emerald-400" : "text-zinc-500"}
            />
          ) : (
            <Database
              size={18}
              className={isActive ? "text-emerald-400" : "text-zinc-500"}
            />
          )}
          <span className="text-sm font-semibold text-databricks-gray-light">
            {endpoint.label}
          </span>
        </div>
        <div className="flex items-center gap-1">
          {state === "ACTIVE" ? (
            <Zap size={14} className="text-emerald-400" />
          ) : state === "IDLE" ? (
            <Moon size={14} className="text-zinc-400" />
          ) : (
            <Activity size={14} className="text-amber-400 animate-pulse" />
          )}
          <span
            className={`text-xs font-bold ${
              isActive
                ? "text-emerald-400"
                : isIdle
                ? "text-zinc-400"
                : "text-amber-400"
            }`}
          >
            {state}
          </span>
        </div>
      </div>

      <div className="mb-2">
        <div className="flex items-center justify-between text-[10px] text-databricks-gray mb-1">
          <span>Compute Units</span>
          <span className="font-mono">
            {endpoint.min_cu} -- {endpoint.max_cu} CU
          </span>
        </div>
        <div className="h-3 bg-databricks-dark rounded-full overflow-hidden border border-databricks-dark-border">
          <div className="relative h-full">
            <div
              className={`absolute inset-y-0 left-0 rounded-full transition-all duration-500 ${
                isIdle
                  ? "bg-zinc-600/30"
                  : isActive
                  ? "bg-emerald-400/60"
                  : "bg-amber-400/40"
              }`}
              style={{ width: `${cuPct}%` }}
            />
            <div
              className={`absolute inset-y-0 rounded-full border-r-2 ${
                isActive ? "border-emerald-400/30" : "border-zinc-600/20"
              }`}
              style={{ width: "100%" }}
            />
          </div>
        </div>
      </div>

      <div className="flex items-center gap-3 text-[10px] text-databricks-gray">
        <span className="font-mono">{endpoint.host.split(".")[0]}</span>
        {endpoint.suspend_timeout && (
          <span className="text-zinc-500">
            Suspend: {endpoint.suspend_timeout}
          </span>
        )}
      </div>
    </div>
  );
}

/* ========== Phase Label ========== */

type PhaseLabelPhase = Phase | "scaling_down" | "scaled_to_zero";

function PhaseLabel({ phase }: { phase: PhaseLabelPhase }) {
  const config: Record<
    PhaseLabelPhase,
    { label: string; color: string; icon: React.ReactNode }
  > = {
    idle: {
      label: "Ready",
      color: "text-zinc-500",
      icon: <Pause size={10} />,
    },
    starting: {
      label: "Starting...",
      color: "text-amber-400",
      icon: <Activity size={10} className="animate-pulse" />,
    },
    connecting: {
      label: "Connecting to DB",
      color: "text-amber-400",
      icon: <Activity size={10} className="animate-pulse" />,
    },
    ramp: {
      label: "Ramping Up",
      color: "text-emerald-400",
      icon: <ArrowUpRight size={10} />,
    },
    peak: {
      label: "Peak Load",
      color: "text-databricks-orange",
      icon: <Zap size={10} />,
    },
    cooldown: {
      label: "Cooling Down",
      color: "text-amber-400",
      icon: <ArrowDownRight size={10} />,
    },
    done: {
      label: "Queries Complete",
      color: "text-emerald-400",
      icon: <CheckCircle2 size={10} />,
    },
    stopped: {
      label: "Stopped",
      color: "text-zinc-400",
      icon: <Pause size={10} />,
    },
    error: {
      label: "Error",
      color: "text-red-400",
      icon: <AlertTriangle size={10} />,
    },
    scaling_down: {
      label: "Scaling to Zero...",
      color: "text-amber-400",
      icon: <Timer size={10} className="animate-spin" />,
    },
    scaled_to_zero: {
      label: "Scaled to Zero!",
      color: "text-emerald-400",
      icon: <CheckCircle2 size={10} />,
    },
  };

  const c = config[phase] ?? config.idle;
  return (
    <div className={`flex items-center gap-1 text-xs font-medium ${c.color}`}>
      {c.icon}
      {c.label}
    </div>
  );
}
