import { useState, useCallback } from "react";
import { Database, Snowflake } from "lucide-react";
import StatusPanel from "./components/StatusPanel";
import ColdStartDemo from "./components/ColdStartDemo";
import AutoscalingDemo from "./components/AutoscalingDemo";
import InsertData from "./components/InsertData";
import DataView from "./components/DataView";
import type { EndpointState } from "./types";

export default function App() {
  const [currentStatus, setCurrentStatus] = useState<EndpointState>("UNKNOWN");
  const [refreshTrigger, setRefreshTrigger] = useState(0);

  const handleInsertComplete = useCallback(() => {
    setRefreshTrigger((prev) => prev + 1);
  }, []);

  return (
    <div className="min-h-screen bg-databricks-dark">
      {/* Header */}
      <header className="border-b border-databricks-dark-border bg-databricks-dark-card/80 backdrop-blur-sm sticky top-0 z-50">
        <div className="max-w-7xl mx-auto px-6 py-4 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="flex items-center justify-center w-10 h-10 rounded-lg bg-databricks-orange/10 border border-databricks-orange/20">
              <Database size={22} className="text-databricks-orange" />
            </div>
            <div>
              <h1 className="text-xl font-bold text-databricks-gray-light">
                Lakebase Scale-to-Zero & Autoscaling Demo
              </h1>
              <p className="text-xs text-databricks-gray">
                Instant Wake-up | Dynamic Scaling | Zero Cost at Idle
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2 text-databricks-gray text-sm">
            <Snowflake size={16} />
            <span>
              Project: <span className="text-databricks-gray-light font-medium">sreebase</span>
            </span>
            <span className="text-databricks-dark-border mx-2">|</span>
            <span>
              DB: <span className="text-databricks-gray-light font-medium">sreebase_app</span>
            </span>
          </div>
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-7xl mx-auto px-6 py-8 space-y-8">
        {/* Status Panel */}
        <StatusPanel onStatusChange={setCurrentStatus} />

        {/* Cold Start Demo (hero) */}
        <ColdStartDemo />

        {/* Autoscaling Demo */}
        <AutoscalingDemo />

        {/* Insert Data */}
        <div>
          <h2 className="text-xl font-bold text-databricks-gray-light mb-4 flex items-center gap-2">
            Insert Data via Lakebase
          </h2>
          <InsertData onInsertComplete={handleInsertComplete} />
        </div>

        {/* Data View */}
        <div>
          <h2 className="text-xl font-bold text-databricks-gray-light mb-4">
            Data Explorer
          </h2>
          <DataView refreshTrigger={refreshTrigger} />
        </div>
      </main>

      {/* Footer */}
      <footer className="border-t border-databricks-dark-border mt-12 py-6">
        <div className="max-w-7xl mx-auto px-6 text-center text-xs text-databricks-gray">
          Lakebase Scale-to-Zero & Autoscaling Demo -- Powered by Databricks Lakebase (PostgreSQL 17)
        </div>
      </footer>
    </div>
  );
}
