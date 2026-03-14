import { NavLink, useLocation } from "react-router-dom";

interface NavItem {
  path: string;
  label: string;
  icon: string;
  section: string;
}

const navItems: NavItem[] = [
  {
    path: "/overview",
    label: "Executive Overview",
    icon: "\u25A0",
    section: "DASHBOARDS",
  },
  {
    path: "/personalization",
    label: "Personalization",
    icon: "\u25C6",
    section: "DASHBOARDS",
  },
  {
    path: "/risk",
    label: "Risk & Compliance",
    icon: "\u25B2",
    section: "MONITORING",
  },
  {
    path: "/kyc-aml",
    label: "KYC / AML & Audit",
    icon: "\u25CF",
    section: "MONITORING",
  },
  {
    path: "/ai-agents",
    label: "Intelligence Center",
    icon: "\u2726",
    section: "INTELLIGENCE",
  },
];

interface SidebarProps {
  theme: "dark" | "light";
  onToggleTheme: () => void;
}

function Sidebar({ theme, onToggleTheme }: SidebarProps) {
  const location = useLocation();

  const groupedItems = navItems.reduce(
    (acc, item) => {
      if (!acc[item.section]) acc[item.section] = [];
      acc[item.section].push(item);
      return acc;
    },
    {} as Record<string, NavItem[]>
  );

  return (
    <aside
      className="fixed left-0 top-0 h-screen w-60 border-r flex flex-col z-50"
      style={{
        backgroundColor: "var(--savera-sidebar-bg)",
        borderColor: "var(--savera-sidebar-border)",
      }}
    >
      {/* Logo / Branding */}
      <div className="px-6 py-6" style={{ borderBottom: "1px solid var(--savera-sidebar-border)" }}>
        <div className="flex items-center gap-3">
          <div className="w-9 h-9 rounded-lg bg-savera-primary flex items-center justify-center shadow-sm">
            <span className="text-white font-bold text-lg">S</span>
          </div>
          <div>
            <h1 className="text-lg font-bold text-savera-text tracking-tight">
              Savera
            </h1>
            <p className="text-[10px] font-medium text-savera-text-muted uppercase tracking-widest">
              Wealth Intelligence
            </p>
          </div>
        </div>
      </div>

      {/* Navigation */}
      <nav className="flex-1 py-4 px-3 overflow-y-auto">
        {Object.entries(groupedItems).map(([section, items]) => (
          <div key={section} className="mb-6">
            <p className="px-3 mb-2 text-[10px] font-semibold text-savera-text-muted uppercase tracking-widest">
              {section}
            </p>
            <ul className="space-y-1">
              {items.map((item) => {
                const isActive = location.pathname === item.path;
                return (
                  <li key={item.path}>
                    <NavLink
                      to={item.path}
                      className={`flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-all duration-150 ${
                        isActive
                          ? "bg-savera-primary/12 text-savera-primary border border-savera-primary/20 shadow-sm"
                          : "text-savera-text-secondary hover:bg-savera-surface-light hover:text-savera-text border border-transparent"
                      }`}
                    >
                      <span
                        className={`text-xs ${isActive ? "text-savera-primary" : "text-savera-text-muted"}`}
                      >
                        {item.icon}
                      </span>
                      {item.label}
                    </NavLink>
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>

      {/* Footer: theme toggle + user */}
      <div className="px-4 py-3 space-y-3" style={{ borderTop: "1px solid var(--savera-sidebar-border)" }}>
        {/* Theme toggle */}
        <button
          onClick={onToggleTheme}
          className="w-full flex items-center gap-3 px-2 py-2 rounded-lg text-xs font-medium text-savera-text-secondary hover:bg-savera-surface-light hover:text-savera-text transition-all"
          title={`Switch to ${theme === "dark" ? "light" : "dark"} mode`}
        >
          <span className="w-8 h-8 rounded-full bg-savera-surface-light flex items-center justify-center text-sm">
            {theme === "dark" ? "\u2600" : "\u263E"}
          </span>
          <span>{theme === "dark" ? "Light Mode" : "Dark Mode"}</span>
        </button>

        {/* User */}
        <div className="flex items-center gap-3 px-2">
          <div className="w-8 h-8 rounded-full bg-savera-surface-light flex items-center justify-center">
            <span className="text-xs font-semibold text-savera-text-secondary">
              SN
            </span>
          </div>
          <div className="flex-1 min-w-0">
            <p className="text-xs font-medium text-savera-text truncate">
              Savera Admin
            </p>
            <p className="text-[10px] text-savera-text-muted">C-Suite View</p>
          </div>
        </div>
      </div>
    </aside>
  );
}

export default Sidebar;
