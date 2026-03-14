# Governance at Scale: Permissions, ABAC & RBAC, Databricks on the Hyperscalers, Apps, Managed Tables & Disaster Recovery

**Duration:** ~15-16 minutes (~2,500 words)

---
Hi Arsalan, too excisted on the events that unfolded in the TKO and more blown away with announcements

I want to start with a number. Ninety-seven percent. That is the percentage of Databricks customers now running Unity Catalog. Four years ago, when we launched it, the data governance landscape was a mess. Separate catalogs for every platform. Siloed security tools across clouds. No unified way to secure your tables, your models, your dashboards, your AI agents -- all in one place. Unity Catalog was built to solve that. And today it is not just a governance tool. It is the central nervous system of the entire Databricks Data Intelligence Platform. IDC recognized Databricks as a Leader in their 2025-2026 Unified AI Governance Platforms MarketScape -- with the highest Strategies placement of any vendor evaluated.

But being a leader four years in does not mean the job is done. Because the world has changed. We are not just governing tables anymore. We are governing AI agents. We are governing compound AI systems that chain together models, tools, data sources, and actions -- autonomously. Governance is no longer about who can read a column. It is about who can deploy an agent, what data that agent can access, and what actions it is allowed to take. Companies that actively practice AI governance put twelve times more AI projects into production than those that do not. That is not a marginal advantage. That is the difference between experimenting with AI and actually shipping it.

So today I want to walk you through six things: the foundational permission model, the evolution from RBAC to ABAC, how all of this integrates across the hyperscalers, what Databricks Apps means for the last mile, why managed tables are the future of data management, and how you protect all of it with disaster recovery.

---

## Permissions

Let us start with the **permission model** in Unity Catalog. The foundation is straightforward: access is governed by privileges and ownership. When a user is created, they have no access to anything by default. You must explicitly grant privileges -- SELECT, MODIFY, CREATE, USE SCHEMA, BROWSE -- on securable objects like catalogs, schemas, tables, views, volumes, models, and functions.

The model is hierarchical. A grant on a catalog cascades down to every schema and table inside it. A grant on a schema cascades to every table and view inside it. This inheritance is what makes the system manageable at scale. You do not grant SELECT on ten thousand tables individually. You grant it on a catalog, and it flows down.

Every object has an owner -- a user, a service principal, or a group. Owners can manage their objects and delegate access. Ownership does not inherit downward, but owners of a container can manage all child objects. So if you own a catalog, you do not automatically own the schemas inside it, but you can grant and revoke access to all of them.

And then there is BROWSE -- a privilege I think is underappreciated. It lets users discover and view metadata about objects without getting access to the underlying data. No USE CATALOG, no USE SCHEMA required. This is how you enable data discovery at scale without opening the doors to everything.

Workspace bindings add another layer. You can restrict a catalog to specific workspaces, make it read-only from certain environments, or isolate production data from development workspaces entirely. This is how you enforce environment separation without duplicating your governance rules.

---

## RBAC and Its Limits

Now, this privilege model is what the industry calls **Role-Based Access Control -- RBAC**. And RBAC works. It works well for simple scenarios. But here is the problem: it does not scale.

Imagine you have a sales organization spanning three regions -- US, EU, and APAC. Each region has managers and analysts. Each needs different access to different tables. With RBAC, you create a role for US Sales Manager, EU Sales Manager, APAC Sales Manager, US Sales Analyst, EU Sales Analyst, APAC Sales Analyst. Six roles. Now add a compliance dimension -- PII versus non-PII access. Twelve roles. Now add a product line dimension. Thirty-six roles. You see where this is going. Every new dimension multiplies the number of roles. This is role explosion, and it is the number one pain point I hear from customers trying to govern data across large organizations. Hundreds of roles. Thousands of tables. Every org change triggers a wave of role updates. It becomes a full-time job -- or worse, it becomes the thing nobody wants to touch, so access policies drift and you end up with privilege creep.

---

## ABAC -- The Solution at Scale

**ABAC -- Attribute-Based Access Control** -- is how we solve this. Instead of defining access through static role assignments, ABAC makes authorization decisions based on attributes. Attributes of the user -- their department, their region, their clearance level. Attributes of the data -- its sensitivity classification, its business domain, its regulatory status. And attributes of the environment -- the workspace, the time of access.

In Unity Catalog, ABAC is built on three components. First, **governed tags** -- defined at the account level, representing attributes like data sensitivity or business domain. You tag your tables, schemas, or catalogs. Governed tags are going generally available in mid-March 2026, giving administrators a controlled vocabulary for consistent metadata tagging across the entire organization. Second, **policies** -- rules that reference those tags to enforce row filters and column masks. A single policy can say: if a table is tagged "pii-sensitive," mask the email column for anyone not in the compliance group. Third, **user-defined functions** -- custom SQL logic that policies can invoke for complex masking or filtering behavior. These UDFs are reusable across different column types, so you write the masking logic once and apply it everywhere.

The key insight is inheritance. You define a policy at the catalog level, and it automatically applies to every schema and table within that catalog. One policy governs thousands of tables. When you add a new table, it inherits the policy from its parent. When you onboard a new user, their attributes determine their access -- no role assignment needed. That sales example I gave you? With ABAC, it is one policy: filter rows based on the user's region attribute and the table's domain tag. Three regions, five product lines, PII or not -- one policy handles it all.

ABAC is now in public preview across AWS, Azure, and GCP for row filter and column mask policies. It supports Delta Sharing, materialized views, streaming tables, foreign tables, and is compatible with shallow clone and time travel -- so your policies persist across clones and historical table versions. It works on serverless compute out of the box and on dedicated compute running Runtime 16.4 or above. And every operation on tagged data assets is captured in the audit log system tables, giving you comprehensive compliance tracking.

---

## Databricks on the Hyperscalers

Now let me connect all of this to where Databricks sits on the **hyperscalers** -- because governance does not exist in a vacuum. It has to integrate with the cloud you are running on.

Databricks runs on all three major clouds -- AWS, Azure, and GCP -- with a consistent architecture: a managed control plane for orchestration, authentication, and scheduling, and a compute plane that runs inside your cloud account, in your VPC, on your infrastructure.

On **AWS**, Databricks integrates with IAM roles for fine-grained resource access, KMS for encryption, VPC with PrivateLink for network isolation without public internet exposure. On **Azure**, Databricks is a first-party service -- deeply embedded in the Microsoft ecosystem. It uses Entra ID for authentication, ADLS Gen2 for storage, Key Vault for secrets management, and VNet injection for network security. On **GCP**, Databricks runs on GKE -- the first Kubernetes-based Databricks runtime -- with Google IAM for access controls, VPC Service Controls for perimeter security, and native billing integration.

But here is what matters for governance: regardless of which cloud you are on, Unity Catalog provides the same abstraction layer. The same catalogs, schemas, and tables. The same privilege model. The same ABAC policies. The same lineage, audit logs, and data quality monitoring. One governance framework across all three hyperscalers. And because data is stored in open formats -- Delta and Iceberg -- on the cloud's native object storage, you are not locked into any single provider. You can federate identity through SCIM and SSO from your organization's identity provider, enforce multi-factor authentication, and manage users once at the account level across all workspaces through identity federation.

This cloud-agnostic posture is not theoretical. If you run Databricks on Azure today and decide to move to AWS tomorrow, the migration is straightforward: configure a new workspace, move your Delta tables to new storage, and resume operations. Unity Catalog creates the abstraction layer that makes your governance portable. Your catalogs, schemas, access policies, and lineage metadata travel with you.

---

## Databricks Apps

Now, governance and permissions are critical -- but they only matter if people are actually building on the platform. And that brings me to **Databricks Apps**.

Here is the problem Apps solves. Every data and AI team I talk to has the same story. They build an amazing model, or a powerful dashboard, or a RAG-based chatbot. And then they hit the last mile. Getting that thing into production as a real application that real users can access -- with authentication, SSO, audit logging, network security, container management, dependency isolation -- that last mile can take weeks or months. I have seen teams spend more time on deployment infrastructure than on the actual application logic.

Databricks Apps eliminates that entirely. It is the fastest way to build and deploy secure internal applications directly on the Databricks platform. You write your application in Python or Node.js, using whatever framework you prefer -- Streamlit, Dash, Gradio, Flask, FastAPI for Python; React, Angular, Svelte, Express for JavaScript. You define an app.yaml that declares your resources and configuration. You deploy it to your workspace. Done. No containers to manage. No infrastructure to provision. No authentication to wire up.

Apps run on automatically provisioned serverless compute. Each app gets its own isolated runtime environment, so dependencies never conflict across applications. Authentication is built in -- SSO and OAuth 2.0 out of the box. Access is enforced through Unity Catalog permissions, so the same governance rules that protect your tables also protect your applications. And since January 2026, you can deploy apps directly from Git repositories, enabling proper CI/CD workflows.

The adoption numbers tell the story. Since going generally available, customers have created over twenty thousand apps across more than twenty-five hundred organizations. And the use cases span the entire platform: data quality dashboards, LLM-powered copilots, self-service analytics tools, data entry forms, operational interfaces. Since January 2026, Apps even support Lakebase as a resource -- so you can build full-stack transactional applications entirely within Databricks.

The real insight is this: Apps turns Databricks from a platform where you analyze data into a platform where you serve data. The last mile is gone. Your data team is now your application team.

---

## Managed Tables

Let me shift to something that sounds mundane but is quietly one of the most impactful things happening on the platform: **managed tables**.

Two out of every three Unity Catalog tables today are managed tables. And there is a very good reason for that. A managed table is a table where Databricks controls the storage location, the lifecycle, and -- critically -- the optimization. When you drop a managed table, the underlying data is cleaned up automatically after seven days. When you create one, you do not specify a storage path. Databricks handles it.

But the real story is not about lifecycle management. It is about what happens to your data after you write it.

Unity Catalog managed tables come with **predictive optimization** enabled by default. This is an AI-driven system that monitors your tables and automatically runs OPTIMIZE for file compaction, VACUUM for cleanup of old files, and ANALYZE for statistics collection -- all in the background, all without you scheduling anything. You write your data. Databricks keeps it healthy. No cron jobs. No maintenance windows. No one forgetting to run VACUUM and watching storage costs balloon.

And then there is **automatic liquid clustering**. This is the feature I get most excited about. Traditional partitioning requires you to choose your partition keys upfront -- and if your query patterns change, you are stuck with a bad layout or facing a costly re-partition. Liquid clustering removes that problem. You set `CLUSTER BY AUTO` on your table, and Databricks analyzes your actual query patterns -- what columns are you filtering on, what joins are you running -- and dynamically selects and adjusts the clustering keys. As your workload evolves, the clustering evolves with it. No manual tuning. No guessing. The result: up to fifty percent cost savings and twenty times faster queries, without you doing anything.

Managed tables now support both Delta and Iceberg formats. Iceberg managed tables are in public preview, with full support for the Iceberg REST Catalog API -- which means external engines like Trino, Snowflake, Dremio, and DuckDB can read and write to your Unity Catalog managed tables. You are not locked into Databricks-only access. You get the optimization benefits of managed tables with the interoperability of open formats.

And for organizations still on external tables, there is now a migration path. `ALTER TABLE ... SET MANAGED` is in public preview, enabling seamless conversion of external tables to managed tables without data movement. You get predictive optimization, automatic clustering, and full lifecycle management -- on your existing tables, with a single command.

Compare this to external tables, where you manage the storage path, you schedule your own OPTIMIZE and VACUUM, you manually define clustering keys, and dropping the table does not clean up the data. External tables still have their place -- when you need full control over the storage location or integration with non-Databricks write pipelines. But for the vast majority of workloads, managed tables are simply better. Less work, less cost, faster queries.

---

## Disaster Recovery

Now, you have built your governance model. You have deployed your applications. Your managed tables are humming along with automatic optimization. The question is: what happens when a region goes down?

**Disaster recovery** is the topic that nobody wants to think about until it is too late. But in the enterprise, it is non-negotiable. And on Databricks, it requires deliberate architectural planning.

Let me start by distinguishing two things. **High availability** protects you against failures within a region -- zone redundancy, cluster autoscaling, resilient storage. Databricks provides this out of the box. **Disaster recovery** protects you against an entire region going offline -- and that requires you to build the secondary infrastructure.

The recommended architecture is a **two-workspace model**: a primary workspace running your production workloads and a secondary workspace in a different region, provisioned ahead of time using Infrastructure as Code -- Terraform or the Databricks Asset Bundles. The secondary workspace mirrors the primary: same configuration, same permissions, same networking. In an active-passive model, the secondary workspace incurs no DBU charges because it is not running pipelines. You pay for storage replication and infrastructure, but not for idle compute.

Databricks supports four DR strategy tiers. **Active-Passive** is the most common: the secondary workspace is provisioned but idle, and failover is triggered manually or via orchestration. **Warm Standby** goes a step further -- clusters and SQL warehouses are created but not started, reducing your recovery time objective. **Active-Active** runs workloads in both regions simultaneously, giving you continuous availability but at higher cost and complexity. And **Multi-Site** is the gold standard -- both sites fully operational, with new requests automatically routed to the DR site during a failure.

For data replication, Delta Lake is your best friend. Its ACID guarantees virtually eliminate data corruption risks during failover. Deep clone gives you incremental replication -- you copy only the changes since the last sync, avoiding unnecessary data transfer costs. On AWS you use cross-region replication for S3, on Azure you use read-access geo-redundant storage for ADLS, and on GCP you use dual-region buckets. The key is that your Delta transaction logs must also be replicated -- they are what gives you consistent, point-in-time recovery in the secondary region.

Failover itself requires a shutdown process on the primary site -- disabling pools, clusters, and scheduled jobs -- followed by activation of the secondary. And here is an often-overlooked detail: end-user access. If hundreds of BI tools and downstream consumers are pointing at the primary workspace via personal access tokens, every one of those connections breaks during failover because PATs are tied to a single workspace. This is why Databricks recommends OAuth for programmatic access -- it is workspace-portable in a way that PATs are not. DNS reconfiguration or load balancer routing can handle the switch transparently for end users.

Failback follows the reverse path: stop work on the secondary, start recovery on the primary, replicate data back, and reroute traffic. The entire process should be tested regularly -- not just documented. The organizations that handle regional outages gracefully are the ones that practice failover like a fire drill, not the ones with a runbook nobody has opened since it was written.

---

## Closing

Let me bring all of this together. Governance used to be the thing you bolted on at the end -- after the data platform was built, after the models were trained, after the dashboards were shipped. That does not work anymore. Not when AI agents are making autonomous decisions on your data. Not when a single misconfigured permission can expose PII across an organization. Not when you are running on three clouds and need a consistent security posture across all of them.

Unity Catalog makes governance foundational -- not an afterthought. RBAC gives you the building blocks. ABAC gives you the scale. Databricks' multi-cloud architecture ensures your governance travels with your data, no matter which hyperscaler it lives on. Databricks Apps solves the last mile, turning your governed data into real applications without separate infrastructure. Managed tables with predictive optimization and automatic liquid clustering make your data faster and cheaper without manual work. And a well-architected disaster recovery strategy ensures that all of it survives when a region does not.

This is what a complete data intelligence platform looks like. Not a collection of features, but an integrated system where governance, applications, data management, and resilience all reinforce each other. You govern your data with Unity Catalog. You build on it with Apps. You optimize it with managed tables. You protect it with DR. And you do all of it across AWS, Azure, and GCP with the same abstractions, the same policies, and the same confidence.

Governance is not a constraint. It is the thing that lets you move fast. At scale, confidence is everything.

Thank you.
