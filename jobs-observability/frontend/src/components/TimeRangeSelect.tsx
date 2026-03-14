import { Calendar } from 'lucide-react';

export default function TimeRangeSelect({
  value,
  onChange,
}: {
  value: number;
  onChange: (days: number) => void;
}) {
  return (
    <div className="relative inline-flex items-center">
      <Calendar className="absolute left-2.5 w-3.5 h-3.5 text-[var(--text-secondary)] pointer-events-none" />
      <select
        value={value}
        onChange={(e) => onChange(Number(e.target.value))}
        className="bg-[var(--bg-card)] border border-[var(--border)] rounded-[var(--radius-md)] pl-8 pr-3 py-1.5 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--accent)] focus:shadow-[var(--shadow-glow-accent)] transition-shadow appearance-none cursor-pointer"
        style={{
          backgroundImage: `url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='12' height='12' viewBox='0 0 24 24' fill='none' stroke='%238b90a5' stroke-width='2'%3E%3Cpath d='M6 9l6 6 6-6'/%3E%3C/svg%3E")`,
          backgroundRepeat: 'no-repeat',
          backgroundPosition: 'right 8px center',
          paddingRight: '28px',
        }}
      >
        <option value={1}>Last 24 hours</option>
        <option value={7}>Last 7 days</option>
        <option value={14}>Last 14 days</option>
        <option value={30}>Last 30 days</option>
        <option value={60}>Last 60 days</option>
        <option value={90}>Last 90 days</option>
      </select>
    </div>
  );
}
