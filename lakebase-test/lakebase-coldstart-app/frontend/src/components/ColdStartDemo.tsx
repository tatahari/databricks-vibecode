import { useState, useEffect, useRef } from "react";
import {
  Zap,
  CirclePause,
  CheckCircle2,
  Timer,
  Loader2,
  Database,
  Server,
  Globe,
  ArrowRight,
  RotateCcw,
  Code2,
  Table2,
} from "lucide-react";
import type { WakeTestResponse, ReplicaStatusResponse } from "../types";

type DemoPhase = "idle" | "checking" | "sending" | "complete";

export default function ColdStartDemo() {
  const [phase, setPhase] = useState<DemoPhase>("idle");
  const [replicaStatus, setReplicaStatus] =
    useState<ReplicaStatusResponse | null>(null);
  const [result, setResult] = useState<WakeTestResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [elapsedMs, setElapsedMs] = useState(0);
  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const startTimeRef = useRef<number>(0);

  // Fetch read replica status on mount
  useEffect(() => {
    fetchReplicaStatus();
  }, []);

  const fetchReplicaStatus = async () => {
    try {
      const res = await fetch("/api/replica-status");
      if (res.ok) {
        const data: ReplicaStatusResponse = await res.json();
        setReplicaStatus(data);
      }
    } catch {
      // ignore
    }
  };

  // Stopwatch timer
  useEffect(() => {
    if (phase === "sending") {
      startTimeRef.current = Date.now();
      timerRef.current = setInterval(() => {
        setElapsedMs(Date.now() - startTimeRef.current);
      }, 16);
    } else {
      if (timerRef.current) {
        clearInterval(timerRef.current);
        timerRef.current = null;
      }
    }
    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [phase]);

  const runWakeTest = async () => {
    setPhase("checking");
    setResult(null);
    setError(null);
    setElapsedMs(0);

    // Brief pause to show "checking status"
    await fetchReplicaStatus();
    await new Promise((r) => setTimeout(r, 600));

    setPhase("sending");

    try {
      const res = await fetch("/api/wake-test", { method: "POST" });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail || `HTTP ${res.status}`);
      }
      const data: WakeTestResponse = await res.json();
      setResult(data);
      setPhase("complete");
      // Refresh replica status after test
      fetchReplicaStatus();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Wake test failed");
      setPhase("idle");
    }
  };

  const reset = () => {
    setPhase("idle");
    setResult(null);
    setError(null);
    setElapsedMs(0);
    fetchReplicaStatus();
  };

  const formatLatency = (ms: number) => {
    if (ms >= 1000) return `${(ms / 1000).toFixed(2)}s`;
    return `${Math.round(ms)}ms`;
  };

  const replicaState = replicaStatus?.state || "UNKNOWN";

  return (
    <div className="card animate-fade-in">
      {/* Header */}
      <div className="flex items-center justify-between mb-6">
        <div>
          <h2 className="text-2xl font-bold text-databricks-gray-light flex items-center gap-2">
            <Zap size={24} className="text-databricks-orange" />
            Scale-to-Zero Cold Start Demo
          </h2>
          <p className="text-sm text-databricks-gray mt-1">
            Read Replica endpoint wakes from zero and serves a complex JOIN
            query instantly
          </p>
        </div>
        <div className="text-right">
          <div className="text-xs text-databricks-gray">Target Endpoint</div>
          <div className="text-sm font-mono text-databricks-gray-light">
            read-replica-1
          </div>
          <div
            className={`text-xs font-semibold mt-0.5 ${
              replicaState === "IDLE"
                ? "text-zinc-400"
                : replicaState === "ACTIVE"
                ? "text-emerald-400"
                : "text-amber-400"
            }`}
          >
            {replicaState}
            {replicaStatus?.suspend_timeout &&
              ` (${replicaStatus.suspend_timeout} timeout)`}
          </div>
        </div>
      </div>

      {/* Infrastructure Diagram */}
      <div className="bg-databricks-dark rounded-xl border border-databricks-dark-border p-6 mb-6">
        <InfrastructureDiagram phase={phase} result={result} />
      </div>

      {/* SQL Query Display */}
      <div className="mb-6">
        <div className="flex items-center gap-2 mb-2">
          <Code2 size={16} className="text-databricks-orange" />
          <span className="text-xs font-semibold text-databricks-gray uppercase tracking-wider">
            Demo Query (fired on read replica)
          </span>
        </div>
        <div
          className={`relative rounded-lg border overflow-hidden transition-all duration-500 ${
            phase === "sending"
              ? "border-amber-400/40 shadow-[0_0_15px_rgba(251,191,36,0.15)]"
              : phase === "complete"
              ? "border-emerald-400/30"
              : "border-databricks-dark-border"
          }`}
        >
          <pre className="bg-[#0d1117] text-sm font-mono p-4 overflow-x-auto text-databricks-gray-light leading-relaxed">
            <code>
              <span className="text-blue-400">SELECT</span> c.tier,{"\n"}
              {"       "}
              <span className="text-yellow-300">COUNT</span>(
              <span className="text-blue-400">DISTINCT</span> c.id){" "}
              <span className="text-blue-400">AS</span> customers,{"\n"}
              {"       "}
              <span className="text-yellow-300">COUNT</span>(o.id)
              {"          "}
              <span className="text-blue-400">AS</span> orders,{"\n"}
              {"       "}
              <span className="text-yellow-300">SUM</span>(o.total)
              {"         "}
              <span className="text-blue-400">AS</span> total_revenue,{"\n"}
              {"       "}
              <span className="text-yellow-300">ROUND</span>(
              <span className="text-yellow-300">AVG</span>(o.total)::numeric, 2){" "}
              <span className="text-blue-400">AS</span> avg_order_value{"\n"}
              {"  "}
              <span className="text-blue-400">FROM</span>{" "}
              <span className="text-green-400">customers</span> c{"\n"}
              {"  "}
              <span className="text-blue-400">JOIN</span>{" "}
              <span className="text-green-400">orders</span> o{" "}
              <span className="text-blue-400">ON</span> c.id = o.customer_id
              {"\n"}
              {" "}
              <span className="text-blue-400">GROUP BY</span> c.tier{"\n"}
              {" "}
              <span className="text-blue-400">ORDER BY</span> total_revenue{" "}
              <span className="text-blue-400">DESC</span>
            </code>
          </pre>
          {phase === "sending" && (
            <div className="absolute inset-0 bg-gradient-to-r from-amber-400/5 via-transparent to-amber-400/5 animate-pulse pointer-events-none" />
          )}
        </div>
      </div>

      {/* Timer + Results */}
      <div className="text-center mb-6">
        {phase === "idle" && (
          <div className="animate-fade-in">
            <div className="text-5xl font-mono font-bold text-zinc-600 mb-2">
              0.00s
            </div>
            <div className="text-sm text-databricks-gray">
              {replicaState === "IDLE"
                ? "Read replica is scaled to zero -- ready for cold start test"
                : replicaState === "ACTIVE"
                ? "Read replica is active -- query will be fast (wait for idle)"
                : `Read replica is ${replicaState.toLowerCase()}`}
            </div>
          </div>
        )}

        {phase === "checking" && (
          <div className="animate-fade-in">
            <div className="text-5xl font-mono font-bold text-zinc-500 mb-2">
              ...
            </div>
            <div className="flex items-center justify-center gap-2 text-zinc-400">
              <Loader2 size={16} className="animate-spin" />
              <span className="text-sm">Checking replica status...</span>
            </div>
          </div>
        )}

        {phase === "sending" && (
          <div className="animate-fade-in">
            <div className="text-6xl font-mono font-bold text-amber-400 mb-2 tabular-nums">
              {(elapsedMs / 1000).toFixed(2)}s
            </div>
            <div className="flex items-center justify-center gap-2 text-amber-300">
              <Timer size={16} className="animate-pulse" />
              <span className="text-sm">
                Waking read replica and executing JOIN query...
              </span>
            </div>
          </div>
        )}

        {phase === "complete" && result && (
          <div className="animate-scale-in">
            <div className="text-7xl font-mono font-bold text-emerald-400 mb-4 animate-count-up">
              {formatLatency(result.latency_ms)}
            </div>
            <div className="flex items-center justify-center gap-8 text-sm mb-4">
              <div className="flex flex-col items-center">
                <span className="text-databricks-gray text-xs">Before</span>
                <span
                  className={`font-bold text-lg ${
                    result.initial_status === "IDLE"
                      ? "text-zinc-400"
                      : "text-emerald-400"
                  }`}
                >
                  {result.initial_status}
                </span>
              </div>
              <ArrowRight size={20} className="text-databricks-gray" />
              <div className="flex flex-col items-center">
                <span className="text-databricks-gray text-xs">After</span>
                <span className="font-bold text-lg text-emerald-400">
                  {result.final_status}
                </span>
              </div>
              <div className="w-px h-10 bg-databricks-dark-border" />
              <div className="flex flex-col items-center">
                <span className="text-databricks-gray text-xs">Rows</span>
                <span className="font-bold text-lg text-databricks-gray-light">
                  {result.row_count}
                </span>
              </div>
              <div className="flex flex-col items-center">
                <span className="text-databricks-gray text-xs">DB Latency</span>
                <span className="font-bold text-lg text-databricks-gray-light">
                  {formatLatency(result.data_api_latency_ms)}
                </span>
              </div>
            </div>

            {/* Query Results Table */}
            {result.rows && result.rows.length > 0 && (
              <div className="mt-4">
                <div className="flex items-center justify-center gap-2 mb-2">
                  <Table2 size={14} className="text-emerald-400" />
                  <span className="text-xs font-semibold text-emerald-400 uppercase tracking-wider">
                    Query Results
                  </span>
                </div>
                <div className="table-container max-w-2xl mx-auto">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="table-header">
                        <th className="px-4 py-2 text-left">Tier</th>
                        <th className="px-4 py-2 text-right">Customers</th>
                        <th className="px-4 py-2 text-right">Orders</th>
                        <th className="px-4 py-2 text-right">Revenue</th>
                        <th className="px-4 py-2 text-right">Avg Order</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.rows.map((row, i) => (
                        <tr key={i} className="table-row">
                          <td className="px-4 py-2 font-medium text-databricks-gray-light">
                            {String(row.tier)}
                          </td>
                          <td className="px-4 py-2 text-right font-mono text-databricks-gray">
                            {String(row.customers)}
                          </td>
                          <td className="px-4 py-2 text-right font-mono text-databricks-gray">
                            {String(row.orders)}
                          </td>
                          <td className="px-4 py-2 text-right font-mono text-emerald-400">
                            $
                            {Number(row.total_revenue).toLocaleString(
                              undefined,
                              {
                                minimumFractionDigits: 2,
                                maximumFractionDigits: 2,
                              }
                            )}
                          </td>
                          <td className="px-4 py-2 text-right font-mono text-databricks-gray">
                            ${String(row.avg_order_value)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Action buttons */}
      <div className="flex justify-center gap-4">
        {(phase === "idle" || phase === "checking") && (
          <button
            onClick={runWakeTest}
            disabled={phase === "checking"}
            className="btn-primary flex items-center gap-2 text-lg !px-8 !py-4 animate-glow-pulse"
          >
            <Zap size={22} />
            Wake Up & Query Read Replica
          </button>
        )}
        {phase === "complete" && (
          <button
            onClick={reset}
            className="btn-secondary flex items-center gap-2"
          >
            <RotateCcw size={16} />
            Reset Demo
          </button>
        )}
      </div>

      {error && (
        <div className="mt-4 text-sm text-red-400 bg-red-400/10 border border-red-400/20 rounded-lg px-4 py-3 text-center">
          {error}
        </div>
      )}
    </div>
  );
}

/* ========== Infrastructure Diagram ========== */

function InfrastructureDiagram({
  phase,
  result,
}: {
  phase: DemoPhase;
  result: WakeTestResponse | null;
}) {
  const isIdle = phase === "idle" || phase === "checking";
  const isSending = phase === "sending";
  const isComplete = phase === "complete";

  return (
    <div className="flex items-center justify-between gap-2 select-none">
      {/* App / Client */}
      <div className="flex flex-col items-center gap-2 flex-shrink-0">
        <div
          className={`w-20 h-20 rounded-2xl flex items-center justify-center border-2 transition-all duration-500 ${
            isSending
              ? "border-amber-400/50 bg-amber-400/10 shadow-[0_0_20px_rgba(251,191,36,0.2)]"
              : isComplete
              ? "border-emerald-400/40 bg-emerald-400/10"
              : "border-databricks-dark-border bg-databricks-dark-alt"
          }`}
        >
          <Globe
            size={32}
            className={`transition-colors duration-500 ${
              isSending
                ? "text-amber-400"
                : isComplete
                ? "text-emerald-400"
                : "text-databricks-gray"
            }`}
          />
        </div>
        <span className="text-xs font-medium text-databricks-gray">
          This App
        </span>
      </div>

      {/* Arrow 1: App → Lakebase */}
      <div className="flex-1 flex items-center justify-center relative min-w-[60px]">
        <div className="w-full h-px bg-databricks-dark-border relative">
          {isSending && (
            <div className="absolute inset-0 overflow-hidden">
              <div className="h-0.5 w-8 bg-gradient-to-r from-transparent via-amber-400 to-transparent absolute animate-flow-right" />
            </div>
          )}
          {isComplete && <div className="absolute inset-0 h-px bg-emerald-400/40" />}
        </div>
        <div className="absolute text-[10px] -top-4 text-databricks-gray whitespace-nowrap">
          {isSending ? "SQL Query" : isComplete ? "Query Sent" : "PostgreSQL Wire"}
        </div>
        <ArrowRight
          size={14}
          className={`absolute -right-1 transition-colors duration-500 ${
            isSending
              ? "text-amber-400"
              : isComplete
              ? "text-emerald-400"
              : "text-databricks-dark-border"
          }`}
        />
      </div>

      {/* Lakebase Read Replica */}
      <div className="flex flex-col items-center gap-2 flex-shrink-0">
        <div
          className={`relative w-24 h-20 rounded-2xl flex flex-col items-center justify-center border-2 transition-all duration-700 ${
            isIdle
              ? "border-zinc-600/40 bg-zinc-800/30"
              : isSending
              ? "border-amber-400/50 bg-amber-400/5 shadow-[0_0_30px_rgba(251,191,36,0.2)] animate-pulse"
              : isComplete
              ? "border-emerald-400/50 bg-emerald-400/10 shadow-[0_0_25px_rgba(52,211,153,0.25)]"
              : "border-databricks-dark-border bg-databricks-dark-alt"
          }`}
        >
          {isIdle && (
            <div className="absolute -top-1 -right-1">
              <div className="flex items-center gap-0.5 bg-zinc-700 rounded-full px-1.5 py-0.5">
                <div className="w-1.5 h-1.5 rounded-full bg-zinc-400" />
                <span className="text-[8px] text-zinc-400 font-bold">ZZZ</span>
              </div>
            </div>
          )}
          {isSending && (
            <div className="absolute -top-1 -right-1">
              <div className="flex items-center gap-0.5 bg-amber-400/20 border border-amber-400/30 rounded-full px-1.5 py-0.5">
                <Loader2 size={8} className="text-amber-400 animate-spin" />
                <span className="text-[8px] text-amber-400 font-bold">
                  WAKING
                </span>
              </div>
            </div>
          )}
          {isComplete && (
            <div className="absolute -top-1 -right-1">
              <div className="flex items-center gap-0.5 bg-emerald-400/20 border border-emerald-400/30 rounded-full px-1.5 py-0.5">
                <div className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                <span className="text-[8px] text-emerald-400 font-bold">
                  ACTIVE
                </span>
              </div>
            </div>
          )}
          <Database
            size={28}
            className={`transition-all duration-700 ${
              isIdle
                ? "text-zinc-600"
                : isSending
                ? "text-amber-400"
                : isComplete
                ? "text-emerald-400"
                : "text-databricks-gray"
            }`}
          />
          <span
            className={`text-[9px] font-bold mt-0.5 transition-colors duration-500 ${
              isIdle
                ? "text-zinc-500"
                : isSending
                ? "text-amber-300"
                : isComplete
                ? "text-emerald-300"
                : "text-databricks-gray"
            }`}
          >
            {isIdle ? "0 CU" : "2-12 CU"}
          </span>
        </div>
        <div className="text-center">
          <span className="text-xs font-medium text-databricks-gray block">
            Read Replica
          </span>
          <span className="text-[10px] text-databricks-gray/60 font-mono">
            ep-dark-sky
          </span>
        </div>
      </div>

      {/* Arrow 2: Replica ← Primary (replication) */}
      <div className="flex-1 flex items-center justify-center relative min-w-[50px]">
        <div className="w-full border-t border-dashed border-databricks-dark-border relative" />
        <div className="absolute text-[10px] -top-4 text-databricks-gray/50 whitespace-nowrap">
          replication
        </div>
      </div>

      {/* Primary Endpoint */}
      <div className="flex flex-col items-center gap-2 flex-shrink-0">
        <div className="w-20 h-20 rounded-2xl flex flex-col items-center justify-center border-2 border-emerald-400/20 bg-emerald-400/5">
          <div className="absolute -top-0 -right-0" />
          <Server size={28} className="text-emerald-400/60" />
          <span className="text-[9px] font-bold text-emerald-400/60 mt-0.5">
            4-16 CU
          </span>
        </div>
        <div className="text-center">
          <span className="text-xs font-medium text-databricks-gray/50 block">
            Primary (RW)
          </span>
          <span className="text-[10px] text-databricks-gray/40 font-mono">
            ep-gentle-fog
          </span>
        </div>
      </div>
    </div>
  );
}
