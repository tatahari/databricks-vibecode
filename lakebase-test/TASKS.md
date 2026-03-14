# Sreebase Demo - Tasks

## Tasks

- [x] Research Lakebase Autoscaling API (branching, snapshots, scale-to-zero, replicas)
- [x] Create DEMO.md with architecture and use case
- [x] Create demo notebook with all sections
- [x] Authenticate to workspace (fe-vm-sree-lakebase profile)
- [x] Test: Create Sreebase project and seed data (PostgreSQL 17)
- [x] Test: Branching workflow (create → change → isolate → promote → delete)
- [x] Test: Point-in-time restore (source_branch_time field, 30s PITR stabilization)
- [x] Test: Scale-to-zero (ACTIVE → IDLE @ 60s → reactivation ~3s)
- [x] Test: Read replicas (ENDPOINT_TYPE_READ_ONLY, write rejection confirmed)
- [x] Fix notebook with API corrections from testing
- [x] Deploy notebook to workspace
- [x] Enhance: Replace seed data with 50 customers, 200 orders, 500 items (deterministic, generate_series)
- [x] Enhance: Add timed_operation() helper + speed benchmarks for branch/PITR creation
- [x] Enhance: Add branch connectivity proof cells (data parity check, PITR side-by-side)
- [x] Enhance: Add speed benchmarks summary section with traditional DB comparison
- [x] Enhance: Update branch lineage visualization with timing annotations
- [x] Create USAGE.md — layman-friendly guide to the notebook and Lakebase features
- [x] Deploy updated notebook to workspace

## Key Findings from Testing

- API field for PITR: `source_branch_time` (not `source_timestamp`)
- Default database: `databricks_postgres` (not `postgres`)
- Credential response: `token` field (not `password`/`username`)
- Endpoint host: `status.hosts.host` (not `status.host`)
- Scale-to-zero: set via project `default_endpoint_settings.suspend_timeout_duration`
- Read-write endpoints cannot be deleted directly — delete the branch instead
- FK constraints need `ON DELETE CASCADE` for cascade deletion demos
- PITR needs ~30s for WAL stabilization before snapshot timestamp is reliable
