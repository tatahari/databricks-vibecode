# Lakebase: The Missing Piece of the Lakehouse

**Duration:** ~8 minutes (~1,250 words)

---
Hi Arsalan, too excisted on the events that unfolded in the TKO and more blown away with announcements for lakebase.


Let me ask you a question. How many of us have built a data pipeline that looks something like this: your application writes to Postgres, you set up CDC to capture those changes, you land them in S3, you run a Spark job to transform them into Delta tables, and then -- finally -- your analysts can query the data. Maybe that pipeline breaks at 2 AM. Maybe the CDC lag means your dashboards are six hours stale. Maybe you have a team of three people whose entire job is keeping that pipeline alive.

Now let me ask you a different question. What if none of that was necessary?

That is the premise behind Lakebase.

---

For decades, we have lived with a fundamental divide in the data world. On one side, you have your operational databases -- your Postgres, your MySQL, your Aurora -- the systems where data is born. Every time a customer places an order, every time a user updates their profile, every time an IoT sensor fires a reading -- that write goes to an OLTP database. These systems are optimized for fast, small, transactional reads and writes. Sub-ten-millisecond latency. Tens of thousands of queries per second.

On the other side, you have your analytical systems -- your data warehouses, your lakehouses -- where data is understood. This is where you run your dashboards, train your models, build your features. These systems are optimized for scanning massive volumes, complex joins, aggregations across billions of rows.

And between these two worlds? A chasm. Bridged by an ever-growing pile of ETL pipelines, CDC connectors, Kafka topics, Airflow DAGs, and late-night pages. We have accepted this complexity as a law of nature. It is not. It is an architectural accident. And Lakebase is the correction.

---

So what is Lakebase? At its core, it is a fully managed, serverless PostgreSQL database that lives natively inside the Databricks platform. Built on technology from Neon -- which Databricks acquired for a billion dollars in 2025 -- and enhanced with Mooncake's Iceberg integration, it is much more than a managed Postgres offering. It is a new architectural category. Let me walk you through the features that make it fundamentally different from anything else on the market.

---

First: **separated compute and storage**. Lakebase decouples these completely. Your compute scales independently from your storage, and your data lives in open formats -- Delta, Iceberg -- on low-cost cloud object storage. The same storage layer your lakehouse already uses. Which means data your application writes through Lakebase is immediately available to your Spark jobs, your SQL analytics, your ML pipelines. No ETL. No CDC. No pipeline to maintain.

And the sync works in both directions. You can configure Lakebase to sync operational data out to Unity Catalog managed tables -- on a one-off basis, on a trigger, or continuously. And you can run reverse ETL to sync curated lakehouse data back into Lakebase for your applications to serve. Your ML pipeline computes a feature. That feature is servable through Lakebase at sub-ten-millisecond latency. Operations feed analytics. Analytics feed operations. The boundary is gone.

---

Second: **scale to zero**. This is not a database you babysit. Lakebase automatically suspends compute after a configurable period of inactivity -- the default is five minutes, and you can set it as low as sixty seconds. During suspension, you pay nothing for compute. When a query arrives, compute reactivates in hundreds of milliseconds. You barely notice.

And during active periods, autoscaling takes over. Compute dynamically adjusts based on workload demand within a range you configure. When traffic spikes, it scales up. When load drops, it scales down. When nothing is happening, it goes to zero. Then when it wakes up, it starts at the minimum size and scales from there. This is especially powerful for development and staging environments. A branch you use twice a week does not cost you anything the other five days.

By default, your production branch keeps compute running to ensure availability. But even that is configurable if your production workload has predictable idle periods.

---

Third: **branching**. This is the feature that changes how you think about databases entirely. Lakebase gives you Git-style branching for your database. When you create a project, you get a main branch -- your production data. From there, you can create child branches for development, staging, testing, or per-developer isolation.

Here is how it works. A branch is an instant, zero-copy clone of its parent. It uses copy-on-write semantics -- the child shares the underlying storage through pointers. No data is duplicated. Only when you modify data does Lakebase write new pages. Even a petabyte-scale database can be branched in seconds.

Each branch gets its own compute, which scales independently and can scale to zero. So a development branch you spin up for an hour of testing costs you an hour of compute and essentially zero additional storage. Changes on a child branch do not affect the parent. Changes on the parent do not propagate to children. When you need fresh data, you reset the child.

Why does this matter? Because every developer who has ever needed to test a migration against production data knows the pain. You either test against a toy dataset and pray, or you spend hours hydrating a staging environment. With branching, you clone production in seconds, run your migration, verify it, and throw the branch away.

And here is the part that excites me most. Before the acquisition, Neon noticed that thirty percent of databases on their platform were created by AI agents, not humans. That number recently crossed eighty percent. Branching is not just a developer convenience. It is infrastructure for the agentic era. An AI agent can spin up an isolated branch, experiment, validate, and discard -- exactly like a developer with a Git branch.

---

Fourth: **point-in-time recovery and snapshotting**. Lakebase retains a full history of changes for your root branches within a configurable restore window -- up to thirty days. If someone drops a critical table at 10:23 AM, you can restore to 10:22 AM. Recovery happens in seconds, using the same copy-on-write technology as branching. Your current state is preserved in a backup branch before the restore, so nothing is lost.

But it goes further. You can create point-in-time branches -- read-only snapshots of your database at any moment within that window. Need to run a financial reconciliation against last month's data? Create a branch at that timestamp and query it. Need to investigate a data anomaly from three days ago? Branch from that exact moment. This is time travel for your operational database -- forensic analysis, regulatory audits, debugging production issues -- all without affecting your live system.

---

And then there is the ecosystem. Lakebase runs Postgres 17. It supports dozens of extensions -- pgvector for AI-driven similarity search so you can build RAG workflows directly against operational data, PostGIS for geospatial analysis. You can connect with psql, SQLAlchemy, Django, pgAdmin -- every tool in the Postgres ecosystem works. Read replicas share the same storage layer, so they spin up instantly with no additional storage cost and support autoscaling and scale-to-zero independently. And everything is governed under Unity Catalog -- one set of access controls, lineage tracking, and audit logging across your operational and analytical data.

---

Let me close with this. For twenty years, we told ourselves a story: operational data lives here, analytical data lives there, and we build bridges between them. Lakebase says that story is over. A serverless Postgres that scales to zero when idle, branches in seconds like Git, recovers to any millisecond within a thirty-day window, syncs bidirectionally with your lakehouse, and is governed by a single catalog. The operational database and the lakehouse are not two systems connected by pipelines. They are one system, one governance model, one platform.

The lakehouse gave us a unified foundation for analytics and AI. Lakebase completes the picture by bringing operational data into that foundation. It is not an evolution of the database. It is the convergence of two worlds that should never have been apart.

Thank you.
