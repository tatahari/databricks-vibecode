import type { ReactNode } from 'react';
import { useAnimatedCounter } from '../hooks/useAnimatedCounter';

export function Card({
  children,
  className = '',
  hoverable = false,
  accentTop = false,
}: {
  children: ReactNode;
  className?: string;
  hoverable?: boolean;
  accentTop?: boolean;
}) {
  return (
    <div
      className={`bg-[var(--bg-card)] border border-[var(--border)] rounded-[var(--radius-lg)] shadow-[var(--shadow-card)] ${
        hoverable
          ? 'transition-all duration-200 hover:shadow-[var(--shadow-card-hover)] hover:-translate-y-0.5'
          : ''
      } ${accentTop ? 'border-t-2 border-t-[var(--accent)]' : ''} ${className}`}
    >
      {children}
    </div>
  );
}

export function StatCard({
  label,
  value,
  sub,
  color,
  icon: Icon,
}: {
  label: string;
  value: string | number;
  sub?: string;
  color?: string;
  icon?: React.ComponentType<{ className?: string }>;
}) {
  const animated = useAnimatedCounter(value);

  return (
    <Card className="p-4 animate-fade-in-up" hoverable>
      <div className="flex items-start justify-between">
        <div>
          <div className="text-[10px] uppercase tracking-wider text-[var(--text-secondary)] mb-1.5 font-medium">
            {label}
          </div>
          <div className={`text-2xl font-bold ${color || ''}`}>{animated}</div>
          {sub && (
            <div className="text-xs text-[var(--text-secondary)] mt-1">{sub}</div>
          )}
        </div>
        {Icon && (
          <div className="p-2 rounded-lg bg-[var(--bg-hover)]">
            <Icon className="w-4 h-4 text-[var(--text-secondary)]" />
          </div>
        )}
      </div>
    </Card>
  );
}
