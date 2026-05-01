# Distributed Systems & ML Engineering — Concepts Handbook

*Every concept covered during the F1 Platform design phase, organized for revision and reuse on future projects.*

> **How to use this document:** read top to bottom for full curriculum, or jump to a specific concept via the table of contents. Each section ends with a "Key takeaway" — these are the load-bearing ideas worth memorizing.

---

## Table of Contents

1. [Designing Software: Walk the Tree, Don't Pick Patterns First](#1-designing-software-walk-the-tree-dont-pick-patterns-first)
2. [Microservices vs Monolith: When and Why](#2-microservices-vs-monolith-when-and-why)
3. [Service Decomposition: Three Schools of Thought](#3-service-decomposition-three-schools-of-thought)
4. [The Five Heuristics for Splitting Services](#4-the-five-heuristics-for-splitting-services)
5. [Read-Heavy vs Write-Heavy Systems](#5-read-heavy-vs-write-heavy-systems)
6. [Latency, Percentiles, and Why p95 Matters](#6-latency-percentiles-and-why-p95-matters)
7. [Tail Amplification: The Hidden Cost of Many Services](#7-tail-amplification-the-hidden-cost-of-many-services)
8. [Bursty Traffic: Designing for Spikes](#8-bursty-traffic-designing-for-spikes)
9. [Eventual vs Strong Consistency](#9-eventual-vs-strong-consistency)
10. [Caching Strategy: Three Layers, Different TTLs](#10-caching-strategy-three-layers-different-ttls)
11. [Cache Key Conventions and Invalidation](#11-cache-key-conventions-and-invalidation)
12. [API Gateways: Encapsulation + Cross-Cutting Concerns](#12-api-gateways-encapsulation--cross-cutting-concerns)
13. [SPA vs SSR (and Why They're Independent of WebSockets)](#13-spa-vs-ssr-and-why-theyre-independent-of-websockets)
14. [WebSockets, Server-Sent Events, and Polling](#14-websockets-server-sent-events-and-polling)
15. [REST vs GraphQL: Real Trade-offs](#15-rest-vs-graphql-real-trade-offs)
16. [The Backend-for-Frontend (BFF) Pattern](#16-the-backend-for-frontend-bff-pattern)
17. [Synchronous vs Asynchronous Service Communication](#17-synchronous-vs-asynchronous-service-communication)
18. [The Async Job Pattern (HTTP 202 + Job ID)](#18-the-async-job-pattern-http-202--job-id)
19. [Schema-per-Service Database Isolation](#19-schema-per-service-database-isolation)
20. [Cross-Service Data Access: Three Patterns](#20-cross-service-data-access-three-patterns)
21. [Feature Stores in ML](#21-feature-stores-in-ml)
22. [Training-Serving Skew (the #1 Silent Failure in ML)](#22-training-serving-skew-the-1-silent-failure-in-ml)
23. [Model Artifact Storage and Versioning](#23-model-artifact-storage-and-versioning)
24. [Object Storage and Why MinIO/S3](#24-object-storage-and-why-minios3)
25. [Pipelines, ETL, and Data Engineering Vocabulary](#25-pipelines-etl-and-data-engineering-vocabulary)
26. [CQRS: What It Is and Why You Probably Don't Need It](#26-cqrs-what-it-is-and-why-you-probably-dont-need-it)
27. [Event Sourcing and Streaming (Kafka): When They Apply](#27-event-sourcing-and-streaming-kafka-when-they-apply)
28. [The "Premature Pattern Adoption" Trap](#28-the-premature-pattern-adoption-trap)
29. [LLM Architectures: Text-to-SQL, Text-to-GraphQL, Tool-Calling](#29-llm-architectures-text-to-sql-text-to-graphql-tool-calling)
30. [Modern AI Agent Patterns (Function Calling)](#30-modern-ai-agent-patterns-function-calling)
31. [End-to-End Thin Slices vs Horizontal Layers](#31-end-to-end-thin-slices-vs-horizontal-layers)
32. [Monorepo vs Polyrepo](#32-monorepo-vs-polyrepo)
33. [docker-compose vs Kubernetes (and the Migration Path)](#33-docker-compose-vs-kubernetes-and-the-migration-path)
34. [Observability: Logs, Metrics, Traces](#34-observability-logs-metrics-traces)
35. [Load Testing: How to Actually Measure](#35-load-testing-how-to-actually-measure)
36. [Natural Keys vs Surrogate Keys](#36-natural-keys-vs-surrogate-keys)
37. [Storing Time as Integer Milliseconds](#37-storing-time-as-integer-milliseconds)
38. [Postgres Schemas and Logical Isolation](#38-postgres-schemas-and-logical-isolation)
39. [Indexing and Query Patterns](#39-indexing-and-query-patterns)
40. [Partitioning Large Tables](#40-partitioning-large-tables)

---

## 1. Designing Software: Walk the Tree, Don't Pick Patterns First

Most engineers start system design by listing technologies — "we'll use Kafka, Kubernetes, microservices, and GraphQL." This is backwards. Technologies are *answers*; you don't pick answers before stating questions.

Instead, walk the design tree top-down. Each level depends on decisions above it:

- **Level 1 — Product:** What are you building? Who uses it?
- **Level 2 — Justification:** Why this architecture? What pain does it solve?
- **Level 3 — Domain:** What data, what operations?
- **Level 4 — Load:** Read-heavy or write-heavy? Bursty? What latency is acceptable?
- **Level 5 — Decomposition:** What are the bounded contexts? How many services?
- **Level 6 — Tech stack:** Now (and only now) pick technologies
- **Level 7 — Data model:** Who owns which tables, how does data flow?
- **Level 8 — Build order:** What ships first?

> **🔑 Key takeaway:** Decisions deeper in the tree depend on decisions higher up. If you change a high-level decision, re-examine everything below it. This top-down discipline is the difference between a design that survives and a design that gets ripped out three weeks in.

---

## 2. Microservices vs Monolith: When and Why

Microservices solve *organizational* problems, not technical ones. Amazon adopted microservices because thousands of engineers were stepping on each other's toes — not because their software ran faster. For a small team or solo developer, microservices almost always cost more than they pay back.

### Costs of microservices

- 10x operational complexity (service discovery, distributed tracing, network failures)
- Distributed transactions you didn't have before
- Debugging across many terminals instead of one
- Slower iteration speed (deploy multiple things in coordination)

### Benefits of microservices

- Independent teams can deploy independently
- Independent scaling per service
- Independent tech stacks per service (rarely valuable)
- Fault isolation: one service's failure doesn't crash the whole system

For a learning project, the question shifts: are you here to *learn microservices* (in which case, build them — F1 is just the vehicle), or to *build a product* (in which case, a modular monolith you can split later is faster)? Be honest about the answer; it shapes everything.

> **🔑 Key takeaway:** Microservice ≠ tiny service. It means a service with a clear bounded context. Don't split things prematurely. The pain that justifies splitting will show up loudly when it shows up; you don't have to anticipate it.

---

## 3. Service Decomposition: Three Schools of Thought

### School 1: Decompose by technical layer (BAD)

"Frontend service, backend service, database service." This is just a 3-tier monolith with extra steps. Every feature change touches every layer/service. Don't do this. It looks like microservices but isn't.

### School 2: Decompose by business capability (DDD — GOOD)

Group code by *what the business does*, not how it does it. Each service owns a "bounded context" — a coherent slice of the domain with its own language, rules, and data. This is the industry standard.

### School 3: Decompose by rate of change / scaling needs (GOOD as tiebreaker)

Split things that change at different rates or scale differently. If one piece needs to handle 1000 req/sec and another runs once a week, those are different services even if they're in the same domain.

> **🔑 Key takeaway:** Use School 2 (DDD) as primary, School 3 as a tiebreaker. Avoid School 1.

---

## 4. The Five Heuristics for Splitting Services

When you're not sure whether two pieces of code should be one service or two, ask:

- **Do they share a database?** Yes → probably one service. Shared DB across services = distributed monolith.
- **Do they change together?** If a feature requires editing both, frequently → one service.
- **Do they have different scaling needs?** Yes → probably separate.
- **Do they have different latency requirements?** Yes → probably separate (don't let a slow one drag a fast one down).
- **Do they have different tech needs?** (e.g., ML libraries vs CRUD) → probably separate, BUT this alone isn't enough.

> **🔑 Key takeaway:** If two pieces can be deployed independently AND don't share storage, they *are* separate services. Otherwise you're fooling yourself.

---

## 5. Read-Heavy vs Write-Heavy Systems

Most products are read-heavy: many users read what few users (or scheduled jobs) wrote. Read-heavy systems are **easy** to scale — cache everything, use read replicas, put a CDN in front.

Write-heavy systems (e.g., logging, IoT telemetry, real-time gaming state) are genuinely hard. They need write-optimized storage, careful sharding, and often eventual consistency on reads.

Compute the ratio for your system. For typical content products: 1000:1 reads to writes is normal. For analytics dashboards: even higher. Be honest — most systems people think are write-heavy are actually read-heavy with bursty writes.

> **🔑 Key takeaway:** Read-heavy = easy to scale (cache, replicate). Write-heavy = hard. Don't claim "we have a write-heavy system" without doing the math.

---

## 6. Latency, Percentiles, and Why p95 Matters

### The problem with averages

Imagine 100 requests: 95 take 100ms, 5 take 10000ms. Average = 595ms. Looks okay. But 5% of users wait 10 seconds. The average *hid* the disaster.

### Percentiles

- **p50 (median):** half of requests are faster, half slower
- **p95:** 95% of requests are faster than this; 5% slower (1 in 20 users)
- **p99:** 99% faster; 1% slower (1 in 100 users)
- **p99.9:** 1 in 1000

### Why p95 is the standard

p50 hides too much. p99 is too noisy on small samples. p95 is the sweet spot — strict enough to catch real problems, stable enough to be a reliable metric. Google, Amazon, Netflix all set SLOs (Service Level Objectives) like "p95 < 200ms".

### How to measure

In production: Prometheus histograms + Grafana queries like `histogram_quantile(0.95, ...)`. In dev: tools like k6, wrk, or hey print percentiles automatically.

### How to set budgets

Work backwards from user perception:

- **<100ms:** feels instant
- **<300ms:** feels responsive
- **<1s:** feels like the system is working
- **<3s:** noticeable wait — tolerable for "expensive" operations (search, AI)
- **>3s:** users start abandoning

Then subtract overhead. If your user-facing budget is 300ms, your service budget might be 200ms, your database query budget 50ms.

> **🔑 Key takeaway:** Never report averages for latency. Always report percentiles. p95 + p99 is the minimum useful pair. Set budgets per feature based on user expectations, then subtract overhead to get service-level targets.

---

## 7. Tail Amplification: The Hidden Cost of Many Services

If a homepage makes 20 parallel backend calls, and each has p99 = 1 second, the chance the page takes >1s is:

```
P(at least one slow) = 1 − (0.99)^20 ≈ 18%
```

Each call sounds fine in isolation, but 18% of page loads are slow. This is **tail amplification**. As the number of dependent calls grows, the probability of hitting at least one slow call grows fast.

### Mitigations

- Reduce the number of synchronous calls per request (parallelize, batch, cache)
- Tighten p99 targets, not just p95, on every service
- Use timeouts + fallbacks (e.g., return cached/stale data if a downstream is slow)
- Avoid chains of synchronous calls (A → B → C → D)

> **🔑 Key takeaway:** Microservices don't just add latency linearly — they amplify slow tails multiplicatively. Aggressive p99 targets per service are mandatory at scale.

---

## 8. Bursty Traffic: Designing for Spikes

Many products see bursty traffic: 10–100x baseline during specific events. F1 sites burst on race weekends. E-commerce bursts on Black Friday. News bursts during breaking events. Designing for steady state misses the point.

### Bursty design principles

- **Aggressive caching** — cache everything that doesn't have to be live
- **Pre-computation** — compute expensive things during low-traffic windows
- **Autoscaling** — scale out automatically during bursts (Phase 3 concern)
- **Rate limiting** — protect expensive endpoints from accidental or malicious bursts
- **Graceful degradation** — at peak load, serve cached / simplified responses rather than failing

> **🔑 Key takeaway:** Caching is cheap to add early and painful to retrofit. Even before autoscaling exists, designing the cache topology for burst is mandatory.

---

## 9. Eventual vs Strong Consistency

**Strong consistency:** after a write completes, every subsequent read sees that write. Necessary for: bank account balances, auth tokens, inventory in checkout, anything financial.

**Eventual consistency:** after a write, reads *eventually* see it — but might be momentarily stale (milliseconds to seconds). Fine for: news feeds, analytics dashboards, like counts, search indexes, most public content.

Strong consistency is more expensive (locks, coordination, slower writes). Eventual consistency is cheaper and scales further. Pick eventual unless the data demands strong.

> **🔑 Key takeaway:** Default to eventual consistency. Reach for strong only when correctness demands it (money, auth, inventory). Most data is fine with eventual.

---

## 10. Caching Strategy: Three Layers, Different TTLs

Production systems use multiple cache layers. Each catches a different category of request:

- **CDN cache** (Cloudflare, Fastly): caches full HTTP responses at the edge, close to users. Good for public, immutable, GET responses.
- **Application cache** (Redis, Memcached): caches computed results, ML predictions, session data, anything inside your service.
- **Database cache** (Postgres internal cache, materialized views): caches expensive query results in the DB itself.
- **Process memory cache** (in-memory dictionary in the service): hot path, sub-millisecond lookup, tiny TTL.

### TTLs are chosen per data type

- **Immutable historical data:** indefinite (a 2008 race result never changes)
- **Slow-changing data:** hours (driver profiles)
- **Live-ish data:** minutes (current standings)
- **Real-time data:** seconds or no cache (live race position)

> **🔑 Key takeaway:** Layer caches by access pattern, not by "whatever Redis caches". Set TTL by the slowest staleness you can tolerate.

---

## 11. Cache Key Conventions and Invalidation

Use namespaced keys: `<service>:<entity>:<id>:<aspect>`. Examples:

```
stats:driver:hamilton:profile
stats:race:2024:monza:results
predict:laptime:hash:abc123
sim:job:sim_xyz789
```

This pattern enables wildcard invalidation: `DEL stats:driver:hamilton:*` clears everything driver-specific when their data updates.

For deterministic computations (ML predictions, chatbot answers), key by SHA-256 of the canonicalized input JSON. Same input → same hash → same cache hit.

> **🔑 Key takeaway:** Cache invalidation is famously one of the two hard problems in CS. Good key naming is half the solution; the other half is keeping TTLs short enough that stale data is never a disaster.

---

## 12. API Gateways: Encapsulation + Cross-Cutting Concerns

An API gateway is a single entry point that sits in front of all your services. It serves two purposes:

### Purpose 1: Hide internal topology

Without a gateway, the frontend hardcodes service addresses (`http://stats:8001/...`, `http://predict:8002/...`). Now the frontend depends on your internal layout. Reorganizing services breaks clients.

With a gateway, the frontend sees one URL: `https://api.yoursite.com/...`. The gateway routes `/drivers/*` to Stats, `/predict/*` to Predict, etc. Internal topology can change without breaking clients.

### Purpose 2: Cross-cutting concerns "once"

Things every service needs but aren't core business logic — auth, rate limits, request logging, CORS, SSL termination, request IDs. Implementing these per service = code duplication and inconsistency. The gateway does them once, before forwarding to services. Services trust the gateway has done it.

> **🔑 Key takeaway:** Gateways pay off at 5+ services with multiple clients. For 2 services and one frontend, you can defer; add the gateway when the duplication starts to bite.

---

## 13. SPA vs SSR (and Why They're Independent of WebSockets)

### Single-Page App (SPA)

Browser downloads a JS bundle. JS builds the page in the browser. HTML is minimal at first, populated by JS. Pros: trivial to host (CDN), independent deploys. Cons: slower first paint, weak SEO without extra work.

### Server-Side Rendering (SSR)

Server runs JS to produce HTML, sends finished HTML to browser, then "hydrates" with JS for interactivity. Pros: fast first paint, great SEO. Cons: a server to operate, more complex deploys.

### These are about *initial page delivery*, nothing else

Live data updates (e.g., race telemetry streaming to a 3D canvas) and interactive visualizations (Three.js) work identically in both SPA and SSR — they happen *after* the page loads, in the browser, regardless of how the initial HTML was delivered.

> **🔑 Key takeaway:** Don't conflate rendering strategy (SPA vs SSR) with data delivery (REST/WebSockets/SSE) or with rendering tech (WebGL/Three.js). They are three independent decisions.

---

## 14. WebSockets, Server-Sent Events, and Polling

Three ways to deliver server data to a browser after the page loads:

- **Polling:** Browser asks "any updates?" on a timer. Simple, wasteful, slow.
- **Long polling:** Browser asks; server holds the request open until there's news. Less wasteful but holds connections.
- **Server-Sent Events (SSE):** One persistent connection, server pushes updates. One-way only (server → client). HTTP-friendly, simple.
- **WebSockets:** Persistent two-way connection. Server can push; client can send. The standard for live, bidirectional features (chat, gaming, live racing).

WebSocket services are **stateful** — they hold open connections in process memory. This breaks naive horizontal scaling. To scale, you need:

- **Sticky sessions** at the load balancer (a client always reaches the same instance)
- **Fan-out via Redis pub/sub** (one instance receives an upstream event, broadcasts to all instances, each instance forwards to its own connections)
- **Connection pooling and rate limiting** per instance

> **🔑 Key takeaway:** Polling is the simplest, but wasteful. SSE for one-way streams. WebSockets for true two-way. Stateful WebSocket services scale differently from stateless HTTP.

---

## 15. REST vs GraphQL: Real Trade-offs

### REST

- **Pros:** Free CDN caching (URL-based); simple to load-test; easy to reason about; ubiquitous tooling
- **Cons:** Over-fetching (server returns more than needed) or under-fetching (client makes multiple calls); each new screen often needs a new endpoint

### GraphQL

- **Pros:** Client specifies exactly what it wants; great for many clients with different needs (mobile vs desktop); strong typing via schema
- **Cons:** Caching is hard (one URL, POST queries — HTTP cache doesn't help); N+1 queries are easy to write; rate limiting is complex (queries vary in cost); auth must check every nested field

### When each wins

- REST wins for: simple CRUD, public APIs, heavy CDN caching, single client
- GraphQL wins for: many clients with varying needs, deeply nested relational data, fast frontend iteration without backend changes

> **🔑 Key takeaway:** Default REST. Add GraphQL as a BFF layer if and when frontend complexity justifies it. Don't pay GraphQL's caching/auth cost upfront.

---

## 16. The Backend-for-Frontend (BFF) Pattern

A BFF is a thin service that sits between a specific frontend and your general-purpose backend services. It exists to serve *that frontend's* needs — composing data from multiple services, reshaping responses, handling client-specific concerns.

Common pattern: a GraphQL BFF wraps your REST services. The frontend talks GraphQL to the BFF; the BFF talks REST to the backend. You get GraphQL's frontend ergonomics without rewriting backend services.

Other BFF use cases: a mobile-specific BFF that returns smaller payloads; a legacy-client BFF that handles old API formats; a region-specific BFF for compliance.

> **🔑 Key takeaway:** BFFs let you have multiple "shapes" of frontend without forcing every backend service to know about every client's needs. Each frontend gets a backend tailored to it.

---

## 17. Synchronous vs Asynchronous Service Communication

### Synchronous (HTTP/REST)

Service A calls Service B over HTTP, waits for response, continues. Simple, easy to debug, tightly coupled (A is down if B is down). Use for: most request/response work.

### Asynchronous (queues, events)

Service A publishes a message to a queue or event bus. Service B consumes later. A doesn't wait. Decoupled, scalable, complex (eventual consistency, idempotency, ordering, dead-letter queues). Use for: long-running jobs, fan-out to many consumers, decoupling timing.

### The pragmatic default

Use sync HTTP for most service-to-service calls. Use async only when you *need* to decouple — typically because the work is long-running (don't make the user wait) or because multiple consumers need the same event.

> **🔑 Key takeaway:** Don't reach for Kafka/RabbitMQ on day 1. Start with HTTP. Add async only when a specific workflow demands it. A Redis-backed job queue covers most small-system async needs.

---

## 18. The Async Job Pattern (HTTP 202 + Job ID)

When work is too slow to wait for synchronously (5+ seconds, or unpredictable duration), use this pattern:

```
POST /sim/pitstop  →  HTTP 202 Accepted, { job_id: 'sim_abc123' }
GET /sim/jobs/sim_abc123  →  { status: 'running', progress: 0.4 }
GET /sim/jobs/sim_abc123  →  { status: 'complete', result: {...} }
```

### Why this matters

- Browsers time out long HTTP connections
- Retries on long requests re-run the whole expensive operation
- You can't show progress to users mid-request
- One slow operation can consume server resources holding the connection open

The result can be polled (GET on a timer) or pushed (WebSocket subscription). Polling is simpler; push is more responsive.

> **🔑 Key takeaway:** Anything that takes >5 seconds — uploads, video processing, ML training, report generation, race simulations — should use the async job pattern. Never make a user's browser hold a connection open that long.

---

## 19. Schema-per-Service Database Isolation

Strict microservice doctrine says each service owns its own database. Reality is more nuanced. Three options:

- **One DB per service:** total isolation, services communicate only via APIs. Most pure but operationally heavy (multiple DBs to back up, monitor, version).
- **One DB, schema per service:** logical isolation via Postgres schemas (namespaces). Each service owns its schema. Cross-schema reads forbidden by convention. Pragmatic and scales until you genuinely need separate DBs.
- **Shared schema:** antipattern. Services reading/writing each other's tables = distributed monolith.

For most projects, **one DB with schema-per-service** is the right call. It teaches the discipline of ownership without paying for multiple databases.

> **🔑 Key takeaway:** Schemas inside one Postgres give you logical isolation. Migrate to DB-per-service only when the operational burden is justified by real benefits (independent scaling, compliance, regional distribution).

---

## 20. Cross-Service Data Access: Three Patterns

Service A needs data that lives in Service B's database. How does A get it?

### Pattern 1: Synchronous API call

A calls B's REST endpoint. B queries its own DB, returns JSON. A uses it.

- **Pros:** simple, always fresh, single source of truth
- **Cons:** latency stacks; coupling (B down → A down); B has to expose internal-shaped endpoints for A's needs

### Pattern 2: Shared read access (anti-pattern)

A opens a DB connection and queries B's tables directly.

- **Pros:** fastest possible; no JSON overhead
- **Cons:** violates ownership; A breaks when B refactors schema; distributed monolith

### Pattern 3: Materialized projection (feature store, denormalized cache)

B's data is precomputed and written to a place A can read directly — but in a shape designed for A's needs, not B's. Updates flow asynchronously.

- **Pros:** fastest online path; consistent with how data is used; reusable across consumers
- **Cons:** more upfront design work; data is eventually consistent

> **🔑 Key takeaway:** Use Pattern 1 (API) for general data needs. Use Pattern 3 (projection) for hot ML inference paths. Pattern 2 is the anti-pattern that disguises a distributed monolith as microservices.

---

## 21. Feature Stores in ML

A feature store is a database (or convention) for storing pre-computed ML features. The core idea: separate **feature computation** (slow, batch, complex) from **feature retrieval** (fast, online, simple).

In a feature store: an offline pipeline reads raw data, computes features (aggregations, rolling windows, derived metrics), writes them to feature-shaped tables. Online inference reads features directly — one query, all features ready, ms latency.

You don't need a SaaS feature store (Feast, Tecton, Vertex AI Feature Store) to start. **A Postgres table with the right shape is a feature store.** The pattern matters more than the tool.

### Three benefits

- **Online speed:** one indexed lookup vs many joins/aggregations
- **Training-serving consistency:** same features used in training and serving (see next concept)
- **Feature reuse:** one feature can power many models

> **🔑 Key takeaway:** Feature stores are not a luxury — they're how production ML stays fast and correct. Implement the pattern with a simple Postgres table; graduate to a real feature store SaaS only when scale demands it.

---

## 22. Training-Serving Skew (the #1 Silent Failure in ML)

When you train a model, you compute features from historical data with a specific formula — say, "average lap time over last 5 races, dry only."

When you serve the model in production, you must compute that exact same feature for the live request. If the production code computes it differently (by accident — averages over all conditions, not just dry), the model gets garbage input and produces garbage output.

**Nothing crashes.** The model still returns predictions. They're just bad. This is training-serving skew — the most common silent failure in production ML. It can persist for months before someone notices model performance dropping.

### How feature stores prevent it

Both training and serving read features from the same precomputed table. Same source, same formula, by construction. Skew is impossible.

> **🔑 Key takeaway:** Training-serving skew is the bug that doesn't crash. Architectures that compute features inline both at train time and serve time will eventually drift. Feature stores eliminate the bug class entirely.

---

## 23. Model Artifact Storage and Versioning

Trained ML models are files (often hundreds of MB). They flow from training to serving via storage:

Training pipeline → serializes model (joblib, ONNX) → uploads to object storage (path: `models/laptime/v1.3/model.bin`) → records metadata in a DB table → atomically marks the new version "active".

Serving service → on startup, reads "active" version from DB → downloads from storage → loads into memory → polls every few minutes for version changes → swaps in new version (zero-downtime model rollouts).

### Why version registry in a DB, not a config file?

Config file changes require redeploy (slow). DB row updates are instant. When a bad model goes live, you want to roll back in seconds, not minutes.

> **🔑 Key takeaway:** Always version your models. Always store them in object storage, not on local disks. Always have a DB-backed registry that says which version is active, so rollback is one row update.

---

## 24. Object Storage and Why MinIO/S3

Object storage stores files identified by paths, with simple HTTP-like APIs (GET, PUT, LIST, DELETE). Unlike a filesystem, it scales infinitely and is accessible from anywhere with credentials.

S3 is AWS's flagship. MinIO is an open-source, S3-compatible alternative you self-host (single binary, runs in Docker). Same API. When you migrate to cloud, swapping MinIO for S3 is a config change.

### What goes in object storage

- ML model artifacts
- Large files (videos, images, datasets)
- Database backups
- Static frontend assets (sometimes)
- Anything that doesn't fit cleanly in a relational DB and is read more than written

> **🔑 Key takeaway:** Files don't belong in a relational DB. Object storage is the right home for binary artifacts. MinIO gives you S3 semantics for free during development.

---

## 25. Pipelines, ETL, and Data Engineering Vocabulary

**Pipeline:** a sequence of data processing steps, run on a schedule or trigger, taking data from one form to another.

**ETL:** Extract-Transform-Load. Pull data from a source (extract), reshape it (transform), write it to a destination (load). The classic data-engineering pattern.

**ELT:** same idea but transform happens after load — useful when the destination has more compute than the source.

### Common pipelines

- **Ingestion pipeline:** external API → raw data → cleaned → loaded into your DB
- **Feature pipeline:** raw stats → aggregated stats → feature store
- **Training pipeline:** features → train/test split → train model → evaluate → save artifact
- **Reverse-ETL:** data warehouse → operational systems (CRM, ad tools)

### Tools (in increasing order of complexity)

- **Cron + Python scripts:** simplest, fragile
- **APScheduler:** in-process Python scheduler, good for simple cases
- **Prefect / Dagster:** modern Python-native workflow tools
- **Airflow:** mature, complex, the industry workhorse
- **Temporal:** for durable, long-running, fault-tolerant workflows

> **🔑 Key takeaway:** "Pipeline" is just code that runs on a schedule and moves/transforms data. Start with cron or APScheduler. Graduate to Prefect/Dagster/Airflow when you need DAGs, retries, observability, and orchestration.

---

## 26. CQRS: What It Is and Why You Probably Don't Need It

**CQRS = Command Query Responsibility Segregation.** Split read paths and write paths into separate code paths, often separate services, sometimes separate databases.

Why people do it: when reads and writes have wildly different needs. Writes want transactions and normalized schemas; reads want denormalized, pre-joined data optimized for fast queries. At extreme scale, one DB can't optimize for both — so you use a write-DB and a read-DB, with replication between.

### Costs of CQRS

- Two databases to operate
- Replication lag (writes don't immediately appear in reads)
- A whole new class of bugs around eventual consistency between sides
- Complex operational tooling

When CQRS is justified: very-high-write systems, fundamentally different storage tech for reads (e.g., Postgres for writes, Elasticsearch for reads), or event-sourced systems where the read model is materialized from events.

> **🔑 Key takeaway:** CQRS is a tool for specific pains. Don't adopt it because it sounds professional. A single Postgres with read replicas + good caching scales remarkably far before CQRS is the right answer.

---

## 27. Event Sourcing and Streaming (Kafka): When They Apply

### Event sourcing

Don't store current state — store the sequence of events that produced it. Replay events to rebuild state. Useful for: audit-heavy domains (banking, compliance), systems where "how did we get here" matters as much as "where we are now", complex undo/redo. Cost: hard to query, complex to evolve.

### Streaming (Kafka, Pulsar, Kinesis)

A durable, ordered log of events. Multiple consumers can read independently at their own pace. Useful for: high-throughput event ingestion, fan-out to many consumers, decoupling producers from consumers.

### When to skip them

- If you have one writer and one reader → just call an API
- If your event volume is low → use a simple queue (Redis, RabbitMQ)
- If your team is small → operational cost outweighs benefits
- If you've never operated Kafka before → you'll spend weeks on it

> **🔑 Key takeaway:** Kafka is for genuine event-streaming use cases. It is famously expensive to operate well. Reach for it only when you have actual streaming load, multiple independent consumers, or a real audit-trail requirement.

---

## 28. The "Premature Pattern Adoption" Trap

Every architectural pattern has a textbook explanation that makes it sound universally good. None is universally good. Each is a solution to a specific pain.

If you adopt a pattern without feeling the pain it solves, you pay the cost (complexity, cognitive load, operational burden) without getting the benefit. This is the single most common reason "microservice" projects collapse: too many patterns adopted in advance, none of them earned.

### The discipline

- When considering a pattern, name the specific pain it solves
- Ask: do we have that pain right now?
- If not: don't adopt the pattern; document the decision; revisit when the pain shows up
- When the pain arrives, adopt the pattern with full understanding of why

> **🔑 Key takeaway:** Patterns are tools. Tools without problems are clutter. The senior engineer's skill is not knowing many patterns — it's knowing which patterns NOT to adopt right now.

---

## 29. LLM Architectures: Text-to-SQL, Text-to-GraphQL, Tool-Calling

Three ways to let an LLM answer questions about your data:

### Text-to-SQL

User asks question → LLM generates SQL → server runs SQL → LLM formats answer.

- **Pros:** maximum flexibility — any query expressible in SQL
- **Cons:** LLMs hallucinate column names, write subtly wrong joins, SQL injection risk; the LLM needs your full schema in every prompt

### Text-to-GraphQL

User asks question → LLM generates a GraphQL query → server validates against schema → LLM formats answer.

- **Pros:** schema-typed; LLM literally cannot ask for fields that don't exist; safer than SQL
- **Cons:** rarer pattern, fewer learning resources, expensive nested queries possible

### Tool-calling (function calling)

LLM is given a curated set of functions (e.g., `get_driver_stats`, `get_race_results`). LLM picks which function to call with which arguments. Server runs the function. LLM formats the answer.

- **Pros:** safest (constrained surface); easy to debug (you see exactly which tool was called); the modern industry default for AI agents
- **Cons:** limited to the tools you expose — less flexible than free-form query generation

> **🔑 Key takeaway:** Tool-calling is the modern standard for production AI agents (Claude, OpenAI function calling, all major frameworks). It's safer, more debuggable, and the skill most worth learning. Text-to-SQL and text-to-GraphQL are valid alternatives for specific cases.

---

## 30. Modern AI Agent Patterns (Function Calling)

An "agent" is an LLM that uses tools to accomplish a task, in a loop:

```
1. Receive user request
2. Decide: respond directly, or call a tool?
3. If tool: pick which one, with what arguments
4. Run the tool, get result
5. Feed result back to LLM
6. Repeat until LLM is ready to respond to user
```

### Concrete example

```
User: "Compare Hamilton and Verstappen at Monaco"
→ LLM calls get_driver_stats(driver='hamilton', circuit='monaco')
→ LLM calls get_driver_stats(driver='verstappen', circuit='monaco')
→ LLM synthesizes both results into prose
→ User sees comparison
```

Multi-step plans (LLM calls A, sees result, decides to call B based on it) are the difference between a chatbot and a real agent. This is what frameworks like LangChain and the OpenAI/Anthropic SDKs orchestrate.

> **🔑 Key takeaway:** An agent is just an LLM in a loop with tools. The loop is simple; the magic is in (a) the tools you expose, (b) the system prompt, and (c) handling errors and ambiguity gracefully. Start simple — three tools, one loop.

---

## 31. End-to-End Thin Slices vs Horizontal Layers

Two ways to build a multi-layer system:

### Horizontal (BAD for solo/small teams)

Spend month 1 perfecting the database. Month 2 perfecting the backend. Month 3 starting the frontend. Result: nothing works until month 3, and you've almost certainly built layers that don't fit together.

### Vertical / End-to-end thin slice (GOOD)

Pick the smallest possible feature. Build it through every layer (DB, backend, frontend) in 1–2 weeks. Demo it. Then thicken the slice with the next feature.

### Why this works

- You always have a working system
- Integration problems surface week 1, not month 3
- Motivation stays high because you can demo progress
- Architectural assumptions get tested early, when they're cheap to fix

> **🔑 Key takeaway:** Always build a thin end-to-end slice first. Pick the smallest feature that exercises every layer. After that's working, add features by thickening — never by descending into one layer for weeks.

---

## 32. Monorepo vs Polyrepo

**Monorepo:** all services in one git repository.

- Pros: atomic cross-service changes, one shared tooling setup, easy refactoring across services, simple onboarding
- Cons: CI must be smart about only-build-what-changed at scale

**Polyrepo:** one repo per service.

- Pros: independent release cycles, clear team ownership, smaller per-repo build
- Cons: cross-service changes are multi-PR coordination problems; tooling duplicated; refactors are painful

**When polyrepo wins:** separate teams owning separate services, each releasing on different cadences, each with its own tech stack. This is rarely the case for solo developers or small teams.

> **🔑 Key takeaway:** For solo developers and small teams: monorepo. Polyrepo is for organizational scale, not technical merit. Don't impose polyrepo because you've heard "real microservices use polyrepo" — that's cargo-culting.

---

## 33. docker-compose vs Kubernetes (and the Migration Path)

### docker-compose

Single YAML file describing your services, networks, volumes. One command up, one command down. No orchestration, no autoscaling, single host. Perfect for local development and small production deployments.

### Kubernetes

Industrial-strength container orchestration. Schedules containers across many machines. Self-healing, autoscaling, rolling deploys, service discovery. Powerful, complex, steep learning curve.

### The migration path that works

Start with docker-compose. Build a real, working system. Once it's stable, migrate one service at a time to Kubernetes (k3s or kind locally first, then real cluster). Every docker-compose service maps to a K8s Deployment + Service. Volumes become PersistentVolumeClaims. Env vars become ConfigMaps or Secrets. Same mental model — K8s adds orchestration on top.

### Why not start on K8s

K8s punishes every mistake with opaque failure modes. Beginners spend weeks on cluster issues with nothing to show. docker-compose lets you learn containerization, networking, volumes, secrets — all the K8s prerequisites — while building a real system. Then K8s becomes a translation exercise, not a learn-fifteen-things-at-once exercise.

> **🔑 Key takeaway:** Start docker-compose. Migrate to K8s once your system is stable and you understand the fundamentals. K8s-from-day-1 kills more learning projects than any other single decision.

---

## 34. Observability: Logs, Metrics, Traces

Three pillars of understanding production systems:

- **Logs:** human-readable records of what happened. Useful for debugging individual requests. Use structured (JSON) logs with request IDs that propagate across services.
- **Metrics:** aggregate numbers (counts, latencies, error rates). Useful for dashboards and alerts. Prometheus is the standard.
- **Traces:** end-to-end view of a single request across all services. Useful for finding where time is spent in a distributed call. Jaeger and OpenTelemetry are standards.

Phase 1 minimum: structured JSON logs with request IDs. That's enough to debug 80% of issues.

Phase 2: add Prometheus + Grafana for metrics. Now you can answer "is service X slow?"

Phase 3: add tracing. Now you can answer "WHERE in service X is it slow?"

> **🔑 Key takeaway:** Build observability incrementally. Logs → metrics → traces, in that order. Don't try to set up Jaeger before you have JSON logs.

---

## 35. Load Testing: How to Actually Measure

Load testing tools (k6, Locust, wrk) simulate many concurrent users hitting your service. They report percentile latencies and error rates under load.

### How to actually use them

- **Start with a baseline:** 10 concurrent users for 1 minute. Note p95, p99.
- **Ramp up:** 100, 1000, 10000 users. Find where latency starts climbing.
- **Find the knee:** the load level beyond which latency degrades sharply. That's your effective capacity.
- **Test individual endpoints:** not just "the homepage" — every important endpoint under realistic mix.
- **Test the failure modes:** what happens when DB is slow? Redis is down? Disk is full?

Load tests are not benchmarks. They're tools to validate that your system meets its latency budgets under expected load — and to find capacity limits before users do.

> **🔑 Key takeaway:** Without load testing, latency budgets are wishes. Load test before production, after major changes, and as part of CI for critical paths. k6 has the best DX of the modern tools.

---

## 36. Natural Keys vs Surrogate Keys

**Surrogate key:** auto-incrementing integer or UUID with no business meaning. `driver_id = 42`.

**Natural key:** a value with business meaning. `driver_id = 'hamilton'`.

### Trade-offs

- **Natural keys:** queries are readable; debugging is easier; data is sensible without joins; vulnerable to renames
- **Surrogate keys:** always stable; smaller storage; opaque (need joins to make sense); "safer" for systems where natural identifiers can change

For domains with stable, well-known identifiers (F1 drivers, ISO country codes, USDA food codes), natural keys are great. For user-generated content where names can change, surrogate keys are safer.

> **🔑 Key takeaway:** Use natural keys when they're stable and meaningful. Use surrogate keys when natural identifiers might change or don't exist. Don't blindly follow the "always use auto-increment IDs" advice — context matters.

---

## 37. Storing Time as Integer Milliseconds

For lap times, response times, durations — store as integer milliseconds, not as TIME, not as floats.

### Why

- **Fast comparisons** — integer comparison is trivial
- **No rounding errors** — floats lose precision (0.1 + 0.2 ≠ 0.3)
- **Easy aggregations** — SUM, AVG, MIN, MAX all work cleanly
- **Compact storage** — 4 or 8 bytes per value
- **Universal** — every language and DB handles integers identically

Convert to human-readable formats (1:23.456) only at display time, in the frontend. Never store the human-readable string.

> **🔑 Key takeaway:** Store durations as integers (ms or μs). Store timestamps as Unix epoch (seconds or ms since 1970). Convert to human formats only at display.

---

## 38. Postgres Schemas and Logical Isolation

A Postgres schema is a namespace within a database. Tables in different schemas don't conflict by name: `stats.drivers` and `chatbot.drivers` are different tables.

You can grant different DB users different access to different schemas — so the Stats Service user has full access to the stats schema and read-only on shared reference tables, while the Predict user has its own schema and feature-store read access.

This gives you logical separation (each service "owns" its schema, others can't accidentally write to it) without operating multiple databases.

> **🔑 Key takeaway:** Schemas are Postgres's built-in mechanism for multi-tenant or multi-service isolation in one DB. Use them. They cost nothing and document ownership structurally, not just by convention.

---

## 39. Indexing and Query Patterns

Indexes make reads fast at the cost of writes (each write must update each index). The art of indexing is matching indexes to your query patterns.

### Rules of thumb

- Index columns used in WHERE clauses
- Index columns used in JOIN conditions
- Index foreign keys (Postgres doesn't auto-index them, surprisingly)
- Composite indexes match composite queries: an index on `(race_id, driver_id)` helps queries filtering by both, but not by `driver_id` alone
- Don't over-index — every index slows writes

Use `EXPLAIN ANALYZE` to see how Postgres plans your queries. If it's doing a Seq Scan on a large table when you have a WHERE clause, you're missing an index. If it's not using an index you expected, the query shape may not match the index.

> **🔑 Key takeaway:** Don't pre-index every column. Add indexes when EXPLAIN ANALYZE shows a slow scan on a real query. Composite index column order matters: leading columns must appear in the WHERE clause for the index to help.

---

## 40. Partitioning Large Tables

When a single table grows to billions of rows, queries slow down even with indexes. **Partitioning** splits the table into smaller physical pieces (partitions) by some key — typically date or category. Postgres treats them as one logical table; queries that include the partition key only scan relevant partitions.

### Common partitioning strategies

- **Range partitioning:** by date (one partition per month/year) — great for time-series
- **List partitioning:** by category (one partition per region/tenant)
- **Hash partitioning:** by hash of a key — for even distribution

Partitioning pays off at very large scale. For most projects under 100M rows, good indexes are enough. Partition when EXPLAIN shows queries scanning more than they should despite proper indexes.

> **🔑 Key takeaway:** Partitioning is for tables that have grown beyond what indexes alone can speed up. Plan partition keys carefully — repartitioning later is painful. For an F1 telemetry table, partitioning by season is natural.

---

## Closing Thoughts

These forty concepts are the core of distributed systems and ML engineering as they apply to real, small-team projects. Master them and you can reason about almost any backend or ML system you encounter — not by memorizing patterns, but by understanding the trade-offs underneath.

The most important meta-lesson is the discipline of **walking the design tree top-down** and refusing to adopt patterns until you feel the pain they solve. Most production complexity comes from premature pattern adoption. Most production wisdom comes from resisting it.

Reuse this handbook for future projects. The F1 Platform is just one instance of these ideas; they apply to any product you'll build.
