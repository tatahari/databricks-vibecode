import { useState, useRef, useEffect } from "react";

interface ToolCall {
  name: string;
  arguments: Record<string, unknown>;
  result?: string;
}

interface Message {
  role: "user" | "assistant";
  content: string;
  toolCalls?: ToolCall[];
  latencyMs?: number;
}

interface ChatPanelProps {
  agentName: string;
  agentDescription: string;
  agentKey: string;
  exampleQueries: string[];
  accentColor: string;
}

function ChatPanel({
  agentName,
  agentKey,
  exampleQueries,
  accentColor,
}: ChatPanelProps) {
  const [messages, setMessages] = useState<Message[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);
  const [expandedTools, setExpandedTools] = useState<Record<string, boolean>>(
    {}
  );
  const messagesEndRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    messagesEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages, loading]);

  const sendMessage = async (query: string) => {
    if (!query.trim() || loading) return;

    const userMsg: Message = { role: "user", content: query.trim() };
    setMessages((prev) => [...prev, userMsg]);
    setInput("");
    setLoading(true);

    try {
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
    } catch (err) {
      const errorMsg: Message = {
        role: "assistant",
        content: `Error: ${err instanceof Error ? err.message : "Failed to reach agent"}. Please try again.`,
      };
      setMessages((prev) => [...prev, errorMsg]);
    } finally {
      setLoading(false);
      inputRef.current?.focus();
    }
  };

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
    <div className="flex flex-col h-[480px]">
      {/* Messages */}
      <div className="flex-1 overflow-y-auto px-5 py-4 space-y-4">
        {messages.length === 0 && !loading && (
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
              {/* Message content */}
              <div className="text-sm leading-relaxed whitespace-pre-wrap">
                {msg.content}
              </div>

              {/* Tool calls */}
              {msg.toolCalls && msg.toolCalls.length > 0 && (
                <div className="mt-3 pt-3 border-t border-savera-border/40 space-y-1.5">
                  <p className="text-[10px] font-semibold text-savera-text-muted uppercase tracking-widest">
                    Tools Used ({msg.toolCalls.length})
                  </p>
                  {msg.toolCalls.map((tool, toolIdx) => {
                    const isExpanded =
                      expandedTools[`${msgIdx}-${toolIdx}`] || false;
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
                            {Object.values(tool.arguments || {}).join(", ")})
                          </span>
                          <span className="text-[10px] text-savera-text-muted">
                            {isExpanded ? "▲" : "▼"}
                          </span>
                        </button>
                        {isExpanded && tool.result && (
                          <div className="px-3 py-2 border-t border-savera-border/30">
                            <pre className="text-[11px] text-savera-text-muted font-mono whitespace-pre-wrap overflow-x-auto max-h-40 overflow-y-auto">
                              {tool.result}
                            </pre>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Latency */}
              {msg.latencyMs && (
                <p className="text-[10px] text-savera-text-muted mt-2 text-right">
                  {(msg.latencyMs / 1000).toFixed(1)}s
                </p>
              )}
            </div>
          </div>
        ))}

        {/* Loading indicator */}
        {loading && (
          <div className="flex justify-start">
            <div className="bg-savera-bg/80 border border-savera-border rounded-xl px-4 py-3">
              <div className="flex items-center gap-3">
                <div className="flex gap-1">
                  <span
                    className="w-2 h-2 rounded-full animate-bounce"
                    style={{
                      backgroundColor: accentColor,
                      animationDelay: "0ms",
                    }}
                  />
                  <span
                    className="w-2 h-2 rounded-full animate-bounce"
                    style={{
                      backgroundColor: accentColor,
                      animationDelay: "150ms",
                    }}
                  />
                  <span
                    className="w-2 h-2 rounded-full animate-bounce"
                    style={{
                      backgroundColor: accentColor,
                      animationDelay: "300ms",
                    }}
                  />
                </div>
                <span className="text-xs text-savera-text-muted">
                  Querying Lakehouse data and reasoning...
                </span>
              </div>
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

export default ChatPanel;
