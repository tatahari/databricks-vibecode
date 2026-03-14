import { useState, useRef, useEffect, useCallback } from "react";
import AgentPipelineStepper from "./AgentPipelineStepper";
import type { PipelineStep } from "./AgentPipelineStepper";

interface ToolCallInfo {
  name: string;
  args: Record<string, unknown>;
}

interface Message {
  role: "user" | "assistant";
  content: string;
  toolCalls?: ToolCallInfo[];
  latencyMs?: number;
}

interface StreamingChatPanelProps {
  agentName: string;
  agentKey: string;
  exampleQueries: string[];
  accentColor: string;
  /** If set, auto-send this query on mount (used by KYC wizard) */
  autoQuery?: string;
  /** Render something in the empty state before the first message */
  emptyStateContent?: React.ReactNode;
}

function StreamingChatPanel({
  agentName,
  agentKey,
  exampleQueries,
  accentColor,
  autoQuery,
  emptyStateContent,
}: StreamingChatPanelProps) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [pipelineSteps, setPipelineSteps] = useState<PipelineStep[]>([]);
  const [expandedTools, setExpandedTools] = useState<Record<string, boolean>>({});
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const autoFired = useRef(false);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading, pipelineSteps]);

  // Auto-fire query once (for KYC wizard)
  useEffect(() => {
    if (autoQuery && !autoFired.current) {
      autoFired.current = true;
      sendMessage(autoQuery);
    }
  }, [autoQuery]);

  const sendMessage = useCallback(
    async (query: string) => {
      if (!query.trim() || loading) return;

      const userMsg: Message = { role: "user", content: query.trim() };
      setMessages((prev) => [...prev, userMsg]);
      setInput("");
      setLoading(true);
      setPipelineSteps([{ label: "Analyzing your query...", status: "active" }]);

      try {
        // Try SSE streaming first
        const resp = await fetch("/api/agents/chat/stream", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ agent: agentKey, query: query.trim() }),
        });

        if (!resp.ok || !resp.body) {
          throw new Error("SSE_FALLBACK");
        }

        const reader = resp.body.getReader();
        const decoder = new TextDecoder();
        let buffer = "";

        const allToolCalls: ToolCallInfo[] = [];

        while (true) {
          const { done, value } = await reader.read();
          if (done) break;

          buffer += decoder.decode(value, { stream: true });
          const lines = buffer.split("\n");
          buffer = lines.pop() || "";

          let eventType = "";
          let eventData = "";

          for (const line of lines) {
            if (line.startsWith("event: ")) {
              eventType = line.slice(7).trim();
            } else if (line.startsWith("data: ")) {
              eventData = line.slice(6);

              if (!eventType || !eventData) continue;

              try {
                const parsed = JSON.parse(eventData);

                if (eventType === "thinking") {
                  setPipelineSteps((prev) => {
                    const updated = prev.map((s) =>
                      s.status === "active" ? { ...s, status: "done" as const } : s
                    );
                    return [...updated, { label: parsed.step, status: "active" as const }];
                  });
                } else if (eventType === "tool_call") {
                  setPipelineSteps((prev) => {
                    const updated = prev.map((s) =>
                      s.status === "active" ? { ...s, status: "done" as const } : s
                    );
                    return [
                      ...updated,
                      { label: parsed.display || parsed.name, status: "active" as const },
                    ];
                  });
                } else if (eventType === "tool_result") {
                  allToolCalls.push({ name: parsed.name, args: {} });
                  setPipelineSteps((prev) =>
                    prev.map((s) =>
                      s.status === "active" ? { ...s, status: parsed.success ? ("done" as const) : ("error" as const) } : s
                    )
                  );
                } else if (eventType === "response") {
                  setPipelineSteps((prev) =>
                    prev.map((s) =>
                      s.status === "active" ? { ...s, status: "done" as const } : s
                    )
                  );
                  const assistantMsg: Message = {
                    role: "assistant",
                    content: parsed.content || "No response received.",
                    toolCalls: parsed.tool_calls || allToolCalls,
                    latencyMs: parsed.latency_ms,
                  };
                  setMessages((prev) => [...prev, assistantMsg]);
                  setPipelineSteps([]);
                } else if (eventType === "error") {
                  setPipelineSteps((prev) =>
                    prev.map((s) =>
                      s.status === "active" ? { ...s, status: "error" as const, label: parsed.message } : s
                    )
                  );
                  const errorMsg: Message = {
                    role: "assistant",
                    content: `Error: ${parsed.message}`,
                  };
                  setMessages((prev) => [...prev, errorMsg]);
                  setPipelineSteps([]);
                }
              } catch {
                // JSON parse error, skip
              }
              eventType = "";
              eventData = "";
            }
          }
        }
      } catch (err) {
        // Fallback to sync endpoint
        try {
          setPipelineSteps([{ label: "Processing (non-streaming)...", status: "active" }]);
          const response = await fetch("/api/agents/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ agent: agentKey, query: query.trim() }),
          });

          if (!response.ok) {
            throw new Error(`API error: ${response.status}`);
          }

          const data = await response.json();
          const assistantMsg: Message = {
            role: "assistant",
            content: data.response || "No response received.",
            toolCalls: data.tool_calls || [],
            latencyMs: data.latency_ms,
          };
          setMessages((prev) => [...prev, assistantMsg]);
          setPipelineSteps([]);
        } catch (fallbackErr) {
          const errorMsg: Message = {
            role: "assistant",
            content: `Error: ${fallbackErr instanceof Error ? fallbackErr.message : "Failed to reach agent"}. Please try again.`,
          };
          setMessages((prev) => [...prev, errorMsg]);
          setPipelineSteps([]);
        }
      } finally {
        setLoading(false);
        inputRef.current?.focus();
      }
    },
    [agentKey, loading]
  );

  const handleKeyDown = (e: React.KeyboardEvent) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      sendMessage(input);
    }
  };

  const toggleTool = (msgIdx: number, toolIdx: number) => {
    const key = `${msgIdx}-${toolIdx}`;
    setExpandedTools((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  return (
    <div className="flex flex-col h-full min-h-[480px]">
      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
        {messages.length === 0 && !loading && (
          emptyStateContent ? (
            <>{emptyStateContent}</>
          ) : (
            <div className="flex flex-col items-center justify-center h-full text-center">
              <div
                className="w-12 h-12 rounded-xl flex items-center justify-center text-white/80 text-xl font-bold mb-4 opacity-30"
                style={{ backgroundColor: accentColor }}
              >
                ?
              </div>
              <p className="text-sm text-savera-text-secondary mb-1">
                Ask {agentName} anything
              </p>
              <p className="text-xs text-savera-text-muted mb-5">
                Or try one of these example queries:
              </p>
              <div className="flex flex-wrap justify-center gap-2 max-w-lg">
                {exampleQueries.map((q) => (
                  <button
                    key={q}
                    onClick={() => sendMessage(q)}
                    className="text-xs px-3 py-2 rounded-lg border border-savera-border text-savera-text-secondary hover:bg-savera-surface-light hover:text-savera-text hover:border-savera-border-light transition-all duration-150"
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          )
        )}

        {messages.map((msg, msgIdx) => (
          <div
            key={msgIdx}
            className={`flex ${msg.role === "user" ? "justify-end" : "justify-start"}`}
          >
            <div
              className={`max-w-[85%] rounded-xl px-4 py-3 ${
                msg.role === "user"
                  ? "bg-savera-primary/15 border border-savera-primary/25 text-savera-text"
                  : "bg-savera-bg/80 border border-savera-border text-savera-text-secondary"
              }`}
            >
              <div className="text-sm leading-relaxed whitespace-pre-wrap">
                {msg.content}
              </div>

              {msg.toolCalls && msg.toolCalls.length > 0 && (
                <div className="mt-3 pt-3 border-t border-savera-border/40 space-y-1.5">
                  <p className="text-[10px] font-semibold text-savera-text-muted uppercase tracking-widest">
                    Tools Used ({msg.toolCalls.length})
                  </p>
                  {msg.toolCalls.map((tool, toolIdx) => {
                    const isExpanded = expandedTools[`${msgIdx}-${toolIdx}`] || false;
                    return (
                      <div
                        key={toolIdx}
                        className="rounded-lg bg-savera-surface/80 border border-savera-border/40 overflow-hidden"
                      >
                        <button
                          onClick={() => toggleTool(msgIdx, toolIdx)}
                          className="w-full flex items-center gap-2 px-3 py-1.5 text-left hover:bg-savera-surface-light/50 transition-colors"
                        >
                          <span
                            className="w-1.5 h-1.5 rounded-full flex-shrink-0"
                            style={{ backgroundColor: accentColor }}
                          />
                          <span className="text-[11px] font-mono text-savera-text-secondary flex-1 truncate">
                            {tool.name}(
                            {Object.values(tool.args || {}).join(", ")})
                          </span>
                          <span className="text-[10px] text-savera-text-muted">
                            {isExpanded ? "\u25B2" : "\u25BC"}
                          </span>
                        </button>
                        {isExpanded && (
                          <div className="px-3 py-2 border-t border-savera-border/30">
                            <pre className="text-[11px] text-savera-text-muted font-mono whitespace-pre-wrap overflow-x-auto max-h-40 overflow-y-auto">
                              {JSON.stringify(tool.args, null, 2)}
                            </pre>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              {msg.latencyMs && (
                <p className="text-[10px] text-savera-text-muted mt-2 text-right">
                  {(msg.latencyMs / 1000).toFixed(1)}s
                </p>
              )}
            </div>
          </div>
        ))}

        {/* Pipeline stepper while loading */}
        {loading && pipelineSteps.length > 0 && (
          <div className="flex justify-start">
            <div className="bg-savera-bg/80 border border-savera-border rounded-xl px-4 py-3 min-w-[260px]">
              <p className="text-[10px] font-semibold text-savera-text-muted uppercase tracking-widest mb-2">
                Agent Pipeline
              </p>
              <AgentPipelineStepper steps={pipelineSteps} accentColor={accentColor} />
            </div>
          </div>
        )}

        <div ref={messagesEndRef} />
      </div>

      {/* Input */}
      <div className="px-5 py-4 border-t border-savera-border bg-savera-surface/50">
        <div className="flex items-center gap-3">
          <input
            ref={inputRef}
            type="text"
            value={input}
            onChange={(e) => setInput(e.target.value)}
            onKeyDown={handleKeyDown}
            placeholder={`Ask the ${agentName}...`}
            disabled={loading}
            className="flex-1 bg-savera-bg border border-savera-border rounded-xl px-4 py-3 text-sm text-savera-text placeholder:text-savera-text-muted focus:outline-none focus:border-savera-primary/50 focus:ring-1 focus:ring-savera-primary/20 transition-all disabled:opacity-50"
          />
          <button
            onClick={() => sendMessage(input)}
            disabled={!input.trim() || loading}
            className="px-5 py-3 rounded-xl text-sm font-medium text-white transition-all duration-150 disabled:opacity-30 disabled:cursor-not-allowed hover:opacity-90"
            style={{ backgroundColor: accentColor }}
          >
            Send
          </button>
          {messages.length > 0 && (
            <button
              onClick={() => {
                setMessages([]);
                setExpandedTools({});
                setPipelineSteps([]);
              }}
              className="px-3 py-3 rounded-xl text-xs text-savera-text-muted hover:text-savera-text hover:bg-savera-surface-light border border-savera-border/50 transition-all"
              title="Clear chat"
            >
              Clear
            </button>
          )}
        </div>
      </div>
    </div>
  );
}

export default StreamingChatPanel;
