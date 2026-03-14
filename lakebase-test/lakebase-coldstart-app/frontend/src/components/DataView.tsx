import { useEffect, useState, useCallback } from "react";
import {
  Users,
  ShoppingBag,
  RefreshCw,
  Clock,
  Code2,
  ChevronDown,
  ChevronUp,
} from "lucide-react";
import type { Customer, Order, ListResponse } from "../types";

interface DataViewProps {
  refreshTrigger: number;
}

export default function DataView({ refreshTrigger }: DataViewProps) {
  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
      <CustomersTable refreshTrigger={refreshTrigger} />
      <OrdersTable refreshTrigger={refreshTrigger} />
    </div>
  );
}

function QueryToggle({ query }: { query: string }) {
  const [open, setOpen] = useState(false);

  return (
    <div>
      <button
        onClick={() => setOpen(!open)}
        className="flex items-center gap-1 text-[10px] text-databricks-gray hover:text-databricks-gray-light transition-colors"
      >
        <Code2 size={10} className="text-databricks-orange" />
        <span className="uppercase tracking-wider font-semibold">Query</span>
        {open ? <ChevronUp size={10} /> : <ChevronDown size={10} />}
      </button>
      {open && (
        <div className="mt-2 rounded-lg border border-databricks-dark-border overflow-hidden animate-slide-up">
          <pre className="bg-[#0d1117] text-[11px] font-mono p-2.5 overflow-x-auto text-blue-300/80 leading-relaxed">
            {query}
          </pre>
        </div>
      )}
    </div>
  );
}

function CustomersTable({ refreshTrigger }: { refreshTrigger: number }) {
  const [data, setData] = useState<Customer[]>([]);
  const [latency, setLatency] = useState<number | null>(null);
  const [query, setQuery] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchCustomers = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/customers");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const result: ListResponse<Customer> = await res.json();
      setData(result.data || []);
      setLatency(result.latency_ms);
      setQuery(result.query || "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchCustomers();
  }, [fetchCustomers, refreshTrigger]);

  const tierColor = (tier: string) => {
    switch (tier) {
      case "enterprise":
        return "text-purple-400 bg-purple-400/10";
      case "pro":
        return "text-databricks-orange bg-databricks-orange/10";
      case "starter":
        return "text-blue-400 bg-blue-400/10";
      default:
        return "text-zinc-400 bg-zinc-400/10";
    }
  };

  return (
    <div className="card">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-lg font-semibold text-databricks-gray-light flex items-center gap-2">
          <Users size={20} className="text-databricks-orange" />
          Recent Customers
        </h3>
        <div className="flex items-center gap-3">
          {latency !== null && (
            <span className="text-xs text-databricks-gray flex items-center gap-1">
              <Clock size={12} />
              {latency}ms
            </span>
          )}
          <button
            onClick={fetchCustomers}
            disabled={loading}
            className="btn-secondary !px-2 !py-1.5"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          </button>
        </div>
      </div>

      {query && (
        <div className="mb-3">
          <QueryToggle query={query} />
        </div>
      )}

      {error ? (
        <div className="text-sm text-red-400 bg-red-400/10 border border-red-400/20 rounded-lg px-3 py-2">
          {error}
        </div>
      ) : data.length === 0 ? (
        <div className="text-center text-databricks-gray py-8 text-sm">
          {loading ? "Loading..." : "No customers yet"}
        </div>
      ) : (
        <div className="table-container">
          <table className="w-full text-sm">
            <thead>
              <tr className="table-header">
                <th className="px-4 py-3 text-left">ID</th>
                <th className="px-4 py-3 text-left">Name</th>
                <th className="px-4 py-3 text-left">Email</th>
                <th className="px-4 py-3 text-left">Tier</th>
                <th className="px-4 py-3 text-right">Points</th>
              </tr>
            </thead>
            <tbody>
              {data.map((c) => (
                <tr key={c.id} className="table-row">
                  <td className="px-4 py-3 font-mono text-databricks-gray">
                    {c.id}
                  </td>
                  <td className="px-4 py-3 font-medium text-databricks-gray-light">
                    {c.name}
                  </td>
                  <td className="px-4 py-3 text-databricks-gray">{c.email}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${tierColor(
                        c.tier
                      )}`}
                    >
                      {c.tier}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-databricks-gray">
                    {c.loyalty_points ?? 0}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function OrdersTable({ refreshTrigger }: { refreshTrigger: number }) {
  const [data, setData] = useState<Order[]>([]);
  const [latency, setLatency] = useState<number | null>(null);
  const [query, setQuery] = useState<string>("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchOrders = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/orders");
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const result: ListResponse<Order> = await res.json();
      setData(result.data || []);
      setLatency(result.latency_ms);
      setQuery(result.query || "");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    fetchOrders();
  }, [fetchOrders, refreshTrigger]);

  const statusColor = (status: string) => {
    switch (status) {
      case "delivered":
        return "text-emerald-400 bg-emerald-400/10";
      case "shipped":
        return "text-blue-400 bg-blue-400/10";
      case "pending":
        return "text-amber-400 bg-amber-400/10";
      default:
        return "text-zinc-400 bg-zinc-400/10";
    }
  };

  const formatDate = (dateStr: string) => {
    if (!dateStr) return "--";
    try {
      return new Date(dateStr).toLocaleDateString("en-US", {
        month: "short",
        day: "numeric",
        hour: "2-digit",
        minute: "2-digit",
      });
    } catch {
      return dateStr;
    }
  };

  return (
    <div className="card">
      <div className="flex items-center justify-between mb-3">
        <h3 className="text-lg font-semibold text-databricks-gray-light flex items-center gap-2">
          <ShoppingBag size={20} className="text-databricks-orange" />
          Recent Orders
        </h3>
        <div className="flex items-center gap-3">
          {latency !== null && (
            <span className="text-xs text-databricks-gray flex items-center gap-1">
              <Clock size={12} />
              {latency}ms
            </span>
          )}
          <button
            onClick={fetchOrders}
            disabled={loading}
            className="btn-secondary !px-2 !py-1.5"
          >
            <RefreshCw size={14} className={loading ? "animate-spin" : ""} />
          </button>
        </div>
      </div>

      {query && (
        <div className="mb-3">
          <QueryToggle query={query} />
        </div>
      )}

      {error ? (
        <div className="text-sm text-red-400 bg-red-400/10 border border-red-400/20 rounded-lg px-3 py-2">
          {error}
        </div>
      ) : data.length === 0 ? (
        <div className="text-center text-databricks-gray py-8 text-sm">
          {loading ? "Loading..." : "No orders yet"}
        </div>
      ) : (
        <div className="table-container">
          <table className="w-full text-sm">
            <thead>
              <tr className="table-header">
                <th className="px-4 py-3 text-left">ID</th>
                <th className="px-4 py-3 text-left">Customer</th>
                <th className="px-4 py-3 text-right">Total</th>
                <th className="px-4 py-3 text-left">Status</th>
                <th className="px-4 py-3 text-left">Date</th>
              </tr>
            </thead>
            <tbody>
              {data.map((o) => (
                <tr key={o.id} className="table-row">
                  <td className="px-4 py-3 font-mono text-databricks-gray">
                    {o.id}
                  </td>
                  <td className="px-4 py-3 font-mono text-databricks-gray">
                    #{o.customer_id}
                  </td>
                  <td className="px-4 py-3 text-right font-mono text-databricks-gray-light">
                    ${typeof o.total === "number" ? o.total.toFixed(2) : o.total}
                  </td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex items-center px-2 py-0.5 rounded-full text-xs font-medium ${statusColor(
                        o.status
                      )}`}
                    >
                      {o.status}
                    </span>
                  </td>
                  <td className="px-4 py-3 text-databricks-gray text-xs">
                    {formatDate(o.created_at)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
