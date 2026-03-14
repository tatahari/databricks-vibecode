interface PipelineStep {
  label: string;
  status: "pending" | "active" | "done" | "error";
}

interface AgentPipelineStepperProps {
  steps: PipelineStep[];
  accentColor: string;
}

function AgentPipelineStepper({ steps, accentColor }: AgentPipelineStepperProps) {
  if (steps.length === 0) return null;

  return (
    <div className="py-2 px-1">
      {steps.map((step, i) => {
        const isLast = i === steps.length - 1;
        return (
          <div key={i} className="flex items-start gap-3">
            {/* Node + connector line */}
            <div className="flex flex-col items-center">
              <div
                className={`w-4 h-4 rounded-full flex items-center justify-center flex-shrink-0 transition-all duration-300 ${
                  step.status === "done"
                    ? ""
                    : step.status === "active"
                      ? "animate-pulse ring-2 ring-offset-1 ring-offset-savera-bg"
                      : step.status === "error"
                        ? "bg-red-500/80"
                        : "bg-savera-surface-light border border-savera-border"
                }`}
                style={{
                  backgroundColor:
                    step.status === "done"
                      ? accentColor
                      : step.status === "active"
                        ? accentColor
                        : undefined,
                  boxShadow: step.status === "active" ? `0 0 0 3px ${accentColor}40` : undefined,
                }}
              >
                {step.status === "done" && (
                  <svg className="w-2.5 h-2.5 text-white" viewBox="0 0 12 12" fill="none">
                    <path d="M2.5 6L5 8.5L9.5 3.5" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
                  </svg>
                )}
                {step.status === "active" && (
                  <span className="w-1.5 h-1.5 rounded-full bg-white" />
                )}
              </div>
              {!isLast && (
                <div
                  className="w-0.5 h-6 transition-colors duration-300"
                  style={{
                    backgroundColor:
                      step.status === "done" ? `${accentColor}60` : "rgb(var(--color-savera-border) / 0.4)",
                  }}
                />
              )}
            </div>

            {/* Label */}
            <p
              className={`text-xs pt-0.5 leading-tight transition-colors duration-300 ${
                step.status === "done"
                  ? "text-savera-text-secondary"
                  : step.status === "active"
                    ? "text-savera-text font-medium"
                    : step.status === "error"
                      ? "text-red-400"
                      : "text-savera-text-muted"
              }`}
            >
              {step.label}
            </p>
          </div>
        );
      })}
    </div>
  );
}

export type { PipelineStep };
export default AgentPipelineStepper;
