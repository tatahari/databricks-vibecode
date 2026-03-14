# Jobs Observability

A full-stack Databricks App that provides real-time visibility into job health, cost, reliability, and failure patterns across a Databricks workspace. Built with FastAPI and React, it queries Databricks **system tables** (`system.lakeflow.*` and `system.billing.usage`) to surface actionable insights without requiring any external data pipelines or ingestion setup.

## Purpose

Data engineering teams running hundreds of Databricks jobs and workflows often lack a single pane of glass to answer critical operational questions:

- **Which jobs are failing the most, and is it getting worse?**
- **How much are jobs costing, and where are the biggest spenders?**
- **Are any jobs degrading week-over-week before they become outages?**
- **When do failures concentrate -- certain hours or days?**
- **Who owns the jobs that need attention?**

This app answers all of these by reading directly from Databricks system tables, which are automatically populated for every workspace with Unity Catalog enabled. There is nothing to configure, no agents to install, and no data to export -- just deploy the app and point it at a SQL warehouse.

## Use Cases

### 1. Daily Operations Review

The **Overview** dashboard gives an at-a-glance health check: total jobs, run counts, success rate, and failure counts over a configurable time window (1-90 days). A daily trend chart shows whether things are improving or degrading. The top-10 failing jobs table and hour-of-day/day-of-week failure heatmap help teams spot patterns (e.g., "ETL jobs fail every Monday morning due to upstream data delays").

### 2. Cost Governance

The **Cost** page pulls from `system.billing.usage` to show total DBU consumption and estimated dollar cost. It ranks the top 20 most expensive jobs, shows a daily cost trend, and highlights compute usage peaks. This is useful for FinOps reviews, identifying runaway jobs, and right-sizing clusters.

### 3. Proactive Alerting

The **Alerts** page generates four categories of recommendations by comparing the current period against the prior period:

- **Failure spikes** (high severity) -- jobs whose failure count jumped 50%+ over the previous period
- **Duration increases** (medium) -- jobs whose average runtime grew 40%+
- **Cost growth** (medium) -- jobs whose DBU consumption grew 50%+
- **Frequent manual reruns** (low) -- jobs with >30% manual submit runs, suggesting instability

Each alert includes the job owner and a specific recommendation. Alongside alerts, an **At-Risk Jobs** sidebar shows week-over-week success rate degradation to catch reliability regressions early.

### 4. Job Inventory and Search

The **Jobs** page is a searchable, filterable inventory of all active jobs in the workspace. It shows each job's owner, last run status, last run time, and duration. Clicking a job navigates to a detail page with:

- Success rate, P50/P90/P99 duration metrics
- A color-coded duration bar chart for the last 30 runs
- Full run history with status, timing, and run type
- Task-level drill-down for multi-task workflows (click any run to expand)

### 5. SLO Tracking

The **SLOs** API allows defining success rate and P90 duration targets per job. The system evaluates current metrics against these targets and reports compliance status, enabling teams to formalize reliability expectations.

## Architecture

```
jobs-observability/
├── app.py                          # FastAPI app, route registration, static file serving
├── app.yaml                        # Databricks Apps deployment config
├── server/
│   ├── config.py                   # Dual-mode auth (local CLI profile / deployed service principal)
│   ├── db.py                       # SQL executor with TTL cache, connection pooling, thread pool
│   └── routes/
│       ├── metrics.py              # Overview, cost, reliability endpoints
│       ├── alerts.py               # Alert generation (4 parallel queries)
│       ├── jobs.py                 # Job list, detail, runs, task drill-down
│       └── slos.py                 # SLO definition and compliance
├── frontend/
│   ├── src/
│   │   ├── api.ts                  # Typed API client with all endpoint functions
│   │   ├── App.tsx                 # Router + sidebar navigation
│   │   ├── hooks/useDebounce.ts    # Generic debounce hook
│   │   ├── pages/
│   │   │   ├── Overview.tsx        # Dashboard with progressive loading
│   │   │   ├── Jobs.tsx            # Searchable job inventory (debounced)
│   │   │   ├── JobDetail.tsx       # Per-job metrics + run history + task drill-down
│   │   │   ├── Cost.tsx            # Cost analysis with trend and top spenders
│   │   │   └── Alerts.tsx          # Alerts list + at-risk sidebar (progressive)
│   │   └── components/             # Card, StatCard, StatusBadge, Loading, TimeRangeSelect
│   └── dist/                       # Production build (served by FastAPI)
├── pyproject.toml                  # Python dependencies (uv)
└── requirements.txt                # Deployment dependencies
```

### Data Sources

| System Table | Used For |
|---|---|
| `system.lakeflow.jobs` | Job metadata (name, owner, schedule, tags) |
| `system.lakeflow.job_run_timeline` | Run history, durations, result states |
| `system.lakeflow.job_task_run_timeline` | Task-level breakdown within multi-task workflows |
| `system.billing.usage` | DBU consumption and cost estimation |

### Performance Optimizations

The app queries system tables via a SQL warehouse, which typically takes 5-15 seconds per query. Several optimizations reduce perceived latency:

- **TTL cache (120s)**: All SQL results are cached in memory by query hash. Repeat page loads return in <100ms. A `POST /api/cache/clear` endpoint allows manual invalidation.
- **Parallel queries**: Independent queries within each endpoint run concurrently via a `ThreadPoolExecutor(max_workers=4)`. For example, the overview endpoint runs 4 queries in parallel instead of sequentially.
- **Query consolidation**: The cost endpoint derives totals and peaks from the trend query results in Python, reducing 4 SQL queries to 2.
- **Split overview endpoints**: The overview data is available as 4 independent sub-endpoints (`/summary`, `/trend`, `/top-failures`, `/heatmap`) so the frontend can load sections progressively.
- **Progressive frontend loading**: Overview and Alerts pages fire all API calls independently and render each section as its data arrives, with per-section spinners. Summary cards appear first.
- **Debounced search**: The Jobs page debounces search and owner filter inputs by 300ms, preventing a network request on every keystroke.

## API Endpoints

| Method | Path | Description |
|---|---|---|
| GET | `/api/metrics/overview?days=7` | Full overview (summary + trend + failures + heatmap) |
| GET | `/api/metrics/overview/summary?days=7` | Summary stat cards only |
| GET | `/api/metrics/overview/trend?days=7` | Daily success/failure trend |
| GET | `/api/metrics/overview/top-failures?days=7` | Top 10 failing jobs |
| GET | `/api/metrics/overview/heatmap?days=7` | Hour/day failure heatmap |
| GET | `/api/metrics/cost?days=7` | Cost analysis (top jobs, trend, peaks) |
| GET | `/api/metrics/reliability?days=30` | Reliability metrics + week-over-week at-risk |
| GET | `/api/alerts?days=7` | Generated alerts and recommendations |
| GET | `/api/jobs?search=&owner=&limit=100&offset=0` | Job inventory with filters |
| GET | `/api/jobs/owners/list` | Distinct job owners |
| GET | `/api/jobs/{job_id}` | Single job detail |
| GET | `/api/jobs/{job_id}/runs?days=7` | Run history + aggregate metrics |
| GET | `/api/jobs/{job_id}/runs/{run_id}/tasks` | Task-level breakdown |
| POST | `/api/slos` | Create an SLO definition |
| GET | `/api/slos` | List SLOs with compliance status |
| DELETE | `/api/slos/{job_id}` | Delete an SLO |
| POST | `/api/cache/clear` | Invalidate all cached query results |

## Local Development

### Prerequisites

- Python 3.11+
- [uv](https://docs.astral.sh/uv/) (Python package manager)
- Node.js 18+
- Databricks CLI configured with a profile that has access to system tables
- A running SQL warehouse

### Backend

```bash
cd jobs-observability

# Install Python dependencies
uv sync

# Start the backend (uses DEFAULT CLI profile)
DATABRICKS_PROFILE=DEFAULT uv run uvicorn app:app --reload --port 8000
```

The warehouse ID is auto-discovered, or set `DATABRICKS_WAREHOUSE_ID` to target a specific one.

### Frontend

```bash
cd frontend

# Install dependencies
npm install

# Development mode (with hot reload, proxied to backend on :8000)
npm run dev

# Production build (outputs to dist/, served by FastAPI)
npm run build
```

### Testing the full stack locally

1. Build the frontend: `cd frontend && npm run build && cd ..`
2. Start the backend: `DATABRICKS_PROFILE=DEFAULT uv run uvicorn app:app --port 8000`
3. Open http://localhost:8000

## Deployment to Databricks Apps

```bash
# Authenticate
databricks auth login --host <workspace-url> --profile <profile-name>

# Build frontend
cd frontend && npm run build && cd ..

# Sync files to workspace (excludes node_modules, .venv, source files)
databricks sync . /Workspace/Users/<you>@databricks.com/jobs-observability \
  --exclude node_modules --exclude .venv --exclude __pycache__ \
  --exclude .git --exclude "frontend/src" --exclude "frontend/public" \
  -p <profile-name> --full

# Upload built frontend
databricks workspace import-dir frontend/dist \
  /Workspace/Users/<you>@databricks.com/jobs-observability/frontend/dist \
  -p <profile-name> --overwrite

# Deploy (or redeploy)
databricks apps deploy jobs-observability \
  --source-code-path /Workspace/Users/<you>@databricks.com/jobs-observability \
  -p <profile-name>
```

The `app.yaml` configures the app to run `uvicorn app:app` on port 8000 and sets the `DATABRICKS_WAREHOUSE_ID` environment variable.

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Python 3.11, FastAPI, Databricks SQL Connector, Databricks SDK |
| Frontend | React 18, TypeScript, Vite, TailwindCSS, Recharts, Lucide Icons |
| Deployment | Databricks Apps (serverless container hosting) |
| Data | Databricks system tables (Unity Catalog) |
