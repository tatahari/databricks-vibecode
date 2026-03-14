import { useState, useEffect } from 'react';
import { Search, X } from 'lucide-react';
import { getOwners, getTriggerTypes } from '../api';

export interface Filters {
  search: string;
  owner: string;
  status: string;
  trigger_type: string;
  tag: string;
}

const STATUSES = ['SUCCEEDED', 'FAILED', 'ERROR', 'TIMED_OUT', 'CANCELLED', 'RUNNING'];

const inputClass =
  'bg-[var(--bg-card)] border border-[var(--border)] rounded-[var(--radius-md)] px-3 py-2 text-sm text-[var(--text-primary)] outline-none focus:border-[var(--accent)] focus:shadow-[var(--shadow-glow-accent)] transition-shadow placeholder:text-[var(--text-secondary)]';

export default function FilterBar({
  filters,
  onChange,
}: {
  filters: Filters;
  onChange: (f: Filters) => void;
}) {
  const [owners, setOwners] = useState<string[]>([]);
  const [triggerTypes, setTriggerTypes] = useState<string[]>([]);

  useEffect(() => {
    getOwners()
      .then((data) => setOwners(data.map((o) => o.owner).filter(Boolean)))
      .catch(console.error);
    getTriggerTypes()
      .then(setTriggerTypes)
      .catch(console.error);
  }, []);

  const set = (key: keyof Filters, value: string) =>
    onChange({ ...filters, [key]: value });

  const activeFilters = Object.entries(filters).filter(
    ([k, v]) => v && k !== 'search'
  );

  const clearAll = () =>
    onChange({ search: '', owner: '', status: '', trigger_type: '', tag: '' });

  return (
    <div className="space-y-2">
      <div className="flex gap-3 flex-wrap">
        {/* Search */}
        <div className="relative flex-1 min-w-48 max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-[var(--text-secondary)]" />
          <input
            type="text"
            placeholder="Search jobs..."
            value={filters.search}
            onChange={(e) => set('search', e.target.value)}
            className={`${inputClass} w-full pl-9`}
          />
        </div>

        {/* Status */}
        <select
          value={filters.status}
          onChange={(e) => set('status', e.target.value)}
          className={`${inputClass} min-w-32`}
        >
          <option value="">All Statuses</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {s}
            </option>
          ))}
        </select>

        {/* Owner */}
        <select
          value={filters.owner}
          onChange={(e) => set('owner', e.target.value)}
          className={`${inputClass} min-w-40 max-w-56`}
        >
          <option value="">All Owners</option>
          {owners.map((o) => (
            <option key={o} value={o}>
              {o}
            </option>
          ))}
        </select>

        {/* Trigger Type */}
        <select
          value={filters.trigger_type}
          onChange={(e) => set('trigger_type', e.target.value)}
          className={`${inputClass} min-w-36`}
        >
          <option value="">All Triggers</option>
          {triggerTypes.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>

        {/* Tag */}
        <input
          type="text"
          placeholder="Filter by tag..."
          value={filters.tag}
          onChange={(e) => set('tag', e.target.value)}
          className={`${inputClass} max-w-40`}
        />
      </div>

      {/* Active filter chips */}
      {activeFilters.length > 0 && (
        <div className="flex gap-2 items-center flex-wrap">
          {activeFilters.map(([key, value]) => (
            <span
              key={key}
              className="inline-flex items-center gap-1 px-2 py-1 rounded-full text-xs bg-[var(--accent)]/15 text-[var(--accent)] border border-[var(--accent)]/30"
            >
              <span className="text-[var(--text-secondary)]">{key}:</span> {value}
              <button
                onClick={() => set(key as keyof Filters, '')}
                className="hover:text-[var(--text-primary)] transition-colors"
              >
                <X className="w-3 h-3" />
              </button>
            </span>
          ))}
          <button
            onClick={clearAll}
            className="text-xs text-[var(--text-secondary)] hover:text-[var(--text-primary)] transition-colors"
          >
            Clear all
          </button>
        </div>
      )}
    </div>
  );
}
