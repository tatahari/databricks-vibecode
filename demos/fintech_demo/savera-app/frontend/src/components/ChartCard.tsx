import { ReactNode } from "react";

interface ChartCardProps {
  title: string;
  subtitle?: string;
  children: ReactNode;
  loading?: boolean;
  error?: string | null;
  onRetry?: () => void;
  className?: string;
  minHeight?: string;
}

function ChartCard({
  title,
  subtitle,
  children,
  loading = false,
  error = null,
  onRetry,
  className = "",
  minHeight = "h-80",
}: ChartCardProps) {
  return (
    <div className={`glass-card p-6 transition-all duration-200 ${className}`}>
      <div className="flex items-start justify-between mb-5">
        <div>
          <h3 className="text-sm font-semibold text-savera-text">{title}</h3>
          {subtitle && (
            <p className="text-xs text-savera-text-muted mt-0.5">{subtitle}</p>
          )}
        </div>
      </div>

      {loading ? (
        <div
          className={`${minHeight} flex items-center justify-center`}
        >
          <div className="text-center">
            <div className="w-8 h-8 border-2 border-savera-primary border-t-transparent rounded-full animate-spin mx-auto mb-3" />
            <p className="text-xs text-savera-text-muted">Loading data...</p>
          </div>
        </div>
      ) : error ? (
        <div
          className={`${minHeight} flex items-center justify-center`}
        >
          <div className="text-center">
            <div className="w-10 h-10 rounded-full bg-savera-danger/10 flex items-center justify-center mx-auto mb-3">
              <span className="text-savera-danger text-lg">!</span>
            </div>
            <p className="text-sm text-savera-text-secondary mb-1">
              Failed to load data
            </p>
            <p className="text-xs text-savera-text-muted mb-3">{error}</p>
            {onRetry && (
              <button
                onClick={onRetry}
                className="px-4 py-1.5 text-xs font-medium text-savera-primary bg-savera-primary/10 rounded-lg hover:bg-savera-primary/20 transition-colors"
              >
                Retry
              </button>
            )}
          </div>
        </div>
      ) : (
        <div className={minHeight}>{children}</div>
      )}
    </div>
  );
}

export default ChartCard;
