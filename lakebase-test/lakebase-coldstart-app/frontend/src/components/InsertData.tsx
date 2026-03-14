import { useState } from "react";
import {
  UserPlus,
  ShoppingCart,
  CheckCircle2,
  Clock,
  Loader2,
  Code2,
} from "lucide-react";
import type { InsertResponse } from "../types";

interface InsertDataProps {
  onInsertComplete?: () => void;
}

export default function InsertData({ onInsertComplete }: InsertDataProps) {
  return (
    <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
      <CustomerForm onInsertComplete={onInsertComplete} />
      <OrderForm onInsertComplete={onInsertComplete} />
    </div>
  );
}

function QueryDisplay({ query }: { query: string }) {
  return (
    <div className="mt-3 rounded-lg border border-databricks-dark-border overflow-hidden">
      <div className="flex items-center gap-1.5 px-3 py-1.5 bg-databricks-dark-alt border-b border-databricks-dark-border">
        <Code2 size={12} className="text-databricks-orange" />
        <span className="text-[10px] font-semibold text-databricks-gray uppercase tracking-wider">
          Executed Query
        </span>
      </div>
      <pre className="bg-[#0d1117] text-xs font-mono p-3 overflow-x-auto text-emerald-300/80 leading-relaxed whitespace-pre-wrap">
        {query}
      </pre>
    </div>
  );
}

function CustomerForm({
  onInsertComplete,
}: {
  onInsertComplete?: () => void;
}) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [tier, setTier] = useState("free");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<InsertResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const res = await fetch("/api/insert-customer", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ name, email, tier }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail || `HTTP ${res.status}`);
      }
      const data: InsertResponse = await res.json();
      setResult(data);
      setName("");
      setEmail("");
      setTier("free");
      onInsertComplete?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Insert failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="card">
      <h3 className="text-lg font-semibold text-databricks-gray-light flex items-center gap-2 mb-5">
        <UserPlus size={20} className="text-databricks-orange" />
        Add Customer
      </h3>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-xs font-medium text-databricks-gray mb-1.5 uppercase tracking-wider">
            Name
          </label>
          <input
            type="text"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="John Doe"
            required
            className="input-field"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-databricks-gray mb-1.5 uppercase tracking-wider">
            Email
          </label>
          <input
            type="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="john@example.com"
            required
            className="input-field"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-databricks-gray mb-1.5 uppercase tracking-wider">
            Tier
          </label>
          <select
            value={tier}
            onChange={(e) => setTier(e.target.value)}
            className="select-field"
          >
            <option value="free">Free</option>
            <option value="starter">Starter</option>
            <option value="pro">Pro</option>
            <option value="enterprise">Enterprise</option>
          </select>
        </div>

        <button
          type="submit"
          disabled={loading || !name || !email}
          className="btn-primary w-full flex items-center justify-center gap-2"
        >
          {loading ? (
            <>
              <Loader2 size={18} className="animate-spin" />
              Inserting...
            </>
          ) : (
            <>
              <UserPlus size={18} />
              Insert Customer
            </>
          )}
        </button>
      </form>

      {result && (
        <div className="mt-4 animate-slide-up">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-emerald-400">
              <CheckCircle2 size={16} />
              <span className="text-sm font-medium">Inserted successfully</span>
            </div>
            <div className="flex items-center gap-2 text-databricks-gray text-sm">
              <Clock size={14} />
              <span className="font-mono">{result.latency_ms}ms</span>
            </div>
          </div>
          {result.query && <QueryDisplay query={result.query} />}
        </div>
      )}

      {error && (
        <div className="mt-4 text-sm text-red-400 bg-red-400/10 border border-red-400/20 rounded-lg px-3 py-2">
          {error}
        </div>
      )}
    </div>
  );
}

function OrderForm({ onInsertComplete }: { onInsertComplete?: () => void }) {
  const [customerId, setCustomerId] = useState("");
  const [total, setTotal] = useState("");
  const [status, setStatus] = useState("pending");
  const [loading, setLoading] = useState(false);
  const [result, setResult] = useState<InsertResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    setResult(null);

    try {
      const res = await fetch("/api/insert-order", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          customer_id: parseInt(customerId),
          total: parseFloat(total),
          status,
        }),
      });
      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.detail || `HTTP ${res.status}`);
      }
      const data: InsertResponse = await res.json();
      setResult(data);
      setCustomerId("");
      setTotal("");
      setStatus("pending");
      onInsertComplete?.();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Insert failed");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="card">
      <h3 className="text-lg font-semibold text-databricks-gray-light flex items-center gap-2 mb-5">
        <ShoppingCart size={20} className="text-databricks-orange" />
        Add Order
      </h3>

      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-xs font-medium text-databricks-gray mb-1.5 uppercase tracking-wider">
            Customer ID
          </label>
          <input
            type="number"
            value={customerId}
            onChange={(e) => setCustomerId(e.target.value)}
            placeholder="1"
            required
            min="1"
            className="input-field"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-databricks-gray mb-1.5 uppercase tracking-wider">
            Total Amount
          </label>
          <input
            type="number"
            value={total}
            onChange={(e) => setTotal(e.target.value)}
            placeholder="99.99"
            required
            min="0"
            step="0.01"
            className="input-field"
          />
        </div>

        <div>
          <label className="block text-xs font-medium text-databricks-gray mb-1.5 uppercase tracking-wider">
            Status
          </label>
          <select
            value={status}
            onChange={(e) => setStatus(e.target.value)}
            className="select-field"
          >
            <option value="pending">Pending</option>
            <option value="shipped">Shipped</option>
            <option value="delivered">Delivered</option>
          </select>
        </div>

        <button
          type="submit"
          disabled={loading || !customerId || !total}
          className="btn-primary w-full flex items-center justify-center gap-2"
        >
          {loading ? (
            <>
              <Loader2 size={18} className="animate-spin" />
              Inserting...
            </>
          ) : (
            <>
              <ShoppingCart size={18} />
              Insert Order
            </>
          )}
        </button>
      </form>

      {result && (
        <div className="mt-4 animate-slide-up">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-emerald-400">
              <CheckCircle2 size={16} />
              <span className="text-sm font-medium">Inserted successfully</span>
            </div>
            <div className="flex items-center gap-2 text-databricks-gray text-sm">
              <Clock size={14} />
              <span className="font-mono">{result.latency_ms}ms</span>
            </div>
          </div>
          {result.query && <QueryDisplay query={result.query} />}
        </div>
      )}

      {error && (
        <div className="mt-4 text-sm text-red-400 bg-red-400/10 border border-red-400/20 rounded-lg px-3 py-2">
          {error}
        </div>
      )}
    </div>
  );
}
