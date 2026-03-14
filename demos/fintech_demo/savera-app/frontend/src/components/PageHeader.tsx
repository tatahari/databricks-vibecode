interface PageHeaderProps {
  title: string;
  subtitle: string;
  timestamp?: string;
}

function PageHeader({ title, subtitle, timestamp }: PageHeaderProps) {
  const now = timestamp || new Date().toLocaleDateString("en-IN", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });

  return (
    <div className="mb-8">
      <div className="flex items-end justify-between">
        <div>
          <h1 className="text-2xl font-bold text-savera-text tracking-tight">
            {title}
          </h1>
          <p className="text-sm text-savera-text-muted mt-1">{subtitle}</p>
        </div>
        <p className="text-xs text-savera-text-muted">
          Last updated: {now}
        </p>
      </div>
    </div>
  );
}

export default PageHeader;
