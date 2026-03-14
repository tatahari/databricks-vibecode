const STATUS_STYLES: Record<string, { bg: string; text: string; glow: string }> = {
  SUCCEEDED: { bg: 'rgba(76, 175, 80, 0.15)', text: '#4caf50', glow: 'inset 0 0 6px rgba(76, 175, 80, 0.2)' },
  FAILED: { bg: 'rgba(244, 67, 54, 0.15)', text: '#f44336', glow: 'inset 0 0 6px rgba(244, 67, 54, 0.2)' },
  ERROR: { bg: 'rgba(244, 67, 54, 0.15)', text: '#f44336', glow: 'inset 0 0 6px rgba(244, 67, 54, 0.2)' },
  TIMED_OUT: { bg: 'rgba(244, 67, 54, 0.15)', text: '#f44336', glow: 'inset 0 0 6px rgba(244, 67, 54, 0.2)' },
  CANCELLED: { bg: 'rgba(255, 193, 7, 0.15)', text: '#ffc107', glow: 'inset 0 0 6px rgba(255, 193, 7, 0.2)' },
  SKIPPED: { bg: 'rgba(139, 144, 165, 0.15)', text: '#8b90a5', glow: 'inset 0 0 6px rgba(139, 144, 165, 0.15)' },
  RUNNING: { bg: 'rgba(33, 150, 243, 0.15)', text: '#2196f3', glow: 'inset 0 0 6px rgba(33, 150, 243, 0.2)' },
};

const DEFAULT_STYLE = { bg: 'rgba(139, 144, 165, 0.15)', text: '#8b90a5', glow: 'inset 0 0 6px rgba(139, 144, 165, 0.15)' };

export default function StatusBadge({ status }: { status: string | null }) {
  if (!status) return <span className="text-[var(--text-secondary)]">-</span>;

  const style = STATUS_STYLES[status] || DEFAULT_STYLE;
  const isRunning = status === 'RUNNING';

  return (
    <span
      className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-medium"
      style={{
        backgroundColor: style.bg,
        color: style.text,
        boxShadow: style.glow,
      }}
    >
      {isRunning && (
        <span
          className="w-1.5 h-1.5 rounded-full animate-pulse"
          style={{ backgroundColor: style.text }}
        />
      )}
      {status}
    </span>
  );
}
