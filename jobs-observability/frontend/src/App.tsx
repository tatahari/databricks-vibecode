import { BrowserRouter, Routes, Route, NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  ListChecks,
  DollarSign,
  AlertTriangle,
  Activity,
  Settings as SettingsIcon,
} from 'lucide-react';
import Overview from './pages/Overview';
import Jobs from './pages/Jobs';
import JobDetail from './pages/JobDetail';
import Cost from './pages/Cost';
import Alerts from './pages/Alerts';
import Settings from './pages/Settings';

const navItems = [
  { to: '/', icon: LayoutDashboard, label: 'Overview' },
  { to: '/jobs', icon: ListChecks, label: 'Jobs' },
  { to: '/cost', icon: DollarSign, label: 'Cost' },
  { to: '/alerts', icon: AlertTriangle, label: 'Alerts' },
  { to: '/settings', icon: SettingsIcon, label: 'Settings' },
];

export default function App() {
  return (
    <BrowserRouter>
      <div className="flex h-screen">
        {/* Sidebar */}
        <nav
          className="w-56 border-r flex flex-col shrink-0"
          style={{
            background: 'var(--glass-bg)',
            borderColor: 'var(--glass-border)',
            backdropFilter: 'blur(12px)',
            WebkitBackdropFilter: 'blur(12px)',
          }}
        >
          <div className="p-4 border-b border-[var(--border)] flex items-center gap-2.5">
            <div className="p-1.5 rounded-lg" style={{ background: 'var(--accent-gradient)' }}>
              <Activity className="w-4 h-4 text-white" />
            </div>
            <span className="font-semibold text-sm">Jobs Observability</span>
          </div>
          <div className="flex-1 py-2">
            {navItems.map(({ to, icon: Icon, label }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) =>
                  `flex items-center gap-3 px-4 py-2.5 text-sm transition-all mx-2 rounded-lg ${
                    isActive
                      ? 'text-[var(--accent)] font-medium'
                      : 'text-[var(--text-secondary)] hover:bg-[var(--bg-hover)] hover:text-[var(--text-primary)]'
                  }`
                }
                style={({ isActive }) =>
                  isActive
                    ? { background: 'linear-gradient(90deg, rgba(255, 111, 0, 0.1), transparent)' }
                    : {}
                }
              >
                <Icon className="w-4 h-4" />
                {label}
              </NavLink>
            ))}
          </div>
          <div className="p-3 border-t border-[var(--border)] text-xs text-[var(--text-secondary)]">
            Databricks Workspace
          </div>
        </nav>

        {/* Main Content */}
        <main className="flex-1 overflow-auto p-6">
          <Routes>
            <Route path="/" element={<Overview />} />
            <Route path="/jobs" element={<Jobs />} />
            <Route path="/jobs/:jobId" element={<JobDetail />} />
            <Route path="/cost" element={<Cost />} />
            <Route path="/alerts" element={<Alerts />} />
            <Route path="/settings" element={<Settings />} />
          </Routes>
        </main>
      </div>
    </BrowserRouter>
  );
}
