# Sreebase: Lakebase Capabilities Demo

## Overview

A Solutions Architect demo notebook showcasing Databricks Lakebase Autoscaling capabilities using a project named **Sreebase**. The demo walks through the core features that differentiate Lakebase from traditional managed PostgreSQL offerings.

## Architecture

```
Sreebase Project (Lakebase Autoscaling)
├── production branch (default, protected)
│   ├── Read-Write Compute Endpoint (autoscaling 0.5-4 CU)
│   ├── Read-Only Replica Endpoint
│   └── Databases
│       └── sreebase_app
│           └── Tables: customers, orders, order_items
├── feature_demo_branch (child of production)
│   ├── Read-Write Compute Endpoint (scale-to-zero enabled)
│   └── Isolated schema/data changes
└── Snapshots / Point-in-Time Restore (up to 35 days)
```

## Key Capabilities Demonstrated

1. **Project & Branch Setup** - Create Sreebase project, confirm production branch
2. **Git-like Branching** - Create feature branches, make changes, schema diff, reset
3. **Point-in-Time Snapshots** - Instant restore window, branch from any point in time
4. **Scale-to-Zero** - Auto-suspend idle computes, sub-second reactivation
5. **Read Replicas** - Instant read-only endpoints for analytics/ML workloads

## Target Audience

Solutions Architects demonstrating Lakebase to customers evaluating:
- Managed PostgreSQL for application backends
- Dev/test database provisioning
- Cost-optimized multi-environment strategies
- OLTP + analytics convergence on Databricks

## Use Case

Simulated e-commerce backend (customers, orders) to ground the demo in a relatable scenario.

## Prerequisites

- Databricks workspace with Lakebase Autoscaling enabled (FE-VM workspace)
- Databricks CLI v0.287.0+ authenticated
- psql client (optional, for interactive queries)
