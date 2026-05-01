# F1 Platform — Architecture Decision Record

**Distributed microservices for historical analytics & strategy simulation**

| | |
|---|---|
| **Project** | F1 Platform |
| **Document** | Architecture Decision Record (ADR) |
| **Version** | 1.0 |
| **Status** | Architecture locked — ready for implementation |
| **Phase** | Design phase complete; build phase beginning |

---

## Document Purpose

This document captures every architectural decision made during the design phase of the F1 Platform project, along with the reasoning behind each choice. It serves three purposes: (1) a reference for the developer during build, (2) a record of *why* the system looks the way it does so future changes can be made with full context, and (3) a defensible artifact when explaining the architecture to others.

Every decision below was made by walking the design tree top-down: product scope → architectural justification → load characteristics → service decomposition → data model → build order. Decisions deeper in the tree depend on decisions higher up. If a high-level decision changes, lower decisions must be re-examined.

---

## 1. Product Definition

### 1.1 Goals

- **Primary product spine:** Historical Analytics + Strategy Simulator
- **Simulator scope (initial):** Pit-stop optimizer + Lap-time predictor
- **ML scope:** Predictive ML primary; LLM-powered chatbot agent secondary
- **Audience:** Open and free; no specific target persona at this stage
- **Project goal:** Learn distributed systems and ML engineering using F1 as the domain

### 1.2 Explicitly Out of Scope

The following were considered and deliberately removed:

- **News aggregation** — wrong fit for goals; legally murky scraping; sites actively block scrapers
- **Fantasy/predictions game** — would require user accounts and anti-cheat work that distracts from core learning
- **Full race simulation engine** — 6+ month project on its own; deferred
- **Engineer/race-engineer data** — no structured public source available
- **Detailed car spec data** — guarded by teams; not publicly available

---

## 2. Data Sources

All sources are free. Paid feeds were ruled out per project constraints.

| Source | Role | Phase |
|---|---|---|
| Kaggle F1 dataset | Bulk bootstrap of historical results, drivers, races | Day 1 |
| FastF1 (Python lib) | Ongoing post-race ingestion; telemetry; weather; tires; sectors | Phase 1 |
| Jolpica F1 API | Standings, results; lighter-weight backfill (Ergast successor) | Phase 1 |
| OpenF1 API | Live timing during race weekends | Phase 3 (deferred) |

> **Why FastF1 is non-negotiable:** the Strategy Simulator needs lap-by-lap telemetry and tire data, which Kaggle does not provide. FastF1 is the only free source giving us the data depth required for ML.

---

## 3. Non-Functional Requirements

### 3.1 Load Profile

- **Read/write ratio:** ~1000:1 reads — system is heavily read-skewed
- **Traffic shape:** Bursty — race weekends produce 10–100x baseline
- **Scale strategy:** Build at demo scale; design for real scale; prove via load tests (k6/Locust)
- **Consistency:** Eventual everywhere; strong consistency only when authentication is added

### 3.2 Latency Budgets (p95)

Budgets chosen based on user-perception research and the latency-stacking rule (each network hop costs 1–50ms, and stacked p99s amplify quickly).

| Feature | p95 target | Rationale |
|---|---|---|
| Browse historical stats | 300 ms | Read-only, cacheable, snappy navigation |
| Lap-time prediction | 200 ms | Single inference, hot path, must feel instant |
| Pit-stop simulation | 5 s (async) | Compute-heavy; users tolerate spinner for complex ops |
| LLM/chatbot | 3 s | Users expect AI to "think" |
| Data ingestion job | Minutes to hours | Background batch; no user waiting |

---

## 4. Service Inventory

Services are decomposed by business capability (Domain-Driven Design) with scaling/latency profile as a tiebreaker. Phase 1 has 4 services; Phase 2 grows to 7. We deliberately resisted splitting into more.

| # | Service | Phase | Tech | Purpose |
|---|---|---|---|---|
| 1 | API Gateway | 2 | Nginx / Traefik | Routing, rate limit, cross-cutting concerns |
| 2 | Stats Service | 1 | Python / FastAPI | Historical F1 data; REST API |
| 3 | Predict Service | 1 | Python / FastAPI | Online ML inference (lap times) |
| 4 | Simulator Service | 1 | Python + Arq | Async strategy simulations (pit stops) |
| 5 | Pipelines Service | 1 | Python + APScheduler | Ingestion + feature compute + model training |
| 6 | Chatbot Service | 2 | Python + Groq/LLM | Tool-calling agent over REST |
| 7 | GraphQL BFF | 2 | Strawberry / Ariadne | Frontend query layer atop REST |
| 8 | Live Service | 3 | Python + WebSockets | Real-time race feed (deferred) |

**Shared infrastructure:** Postgres (one instance, schema-per-service), Redis (cache + job queue + chatbot memory), MinIO (S3-compatible model artifact store), Frontend SPA (separate build).

---

## 5. Architectural Patterns

| Concern | Chosen Pattern |
|---|---|
| Service decomposition | Domain-Driven Design (business capability) + scaling-tier tiebreaker |
| Cross-service data (ML hot path) | Pattern 3 — Feature Store (precomputed features in Postgres tables) |
| Cross-service data (general) | Pattern 1 — API call through owning service |
| Service-to-service sync | HTTP/REST |
| Service-to-service async | Redis-backed job queue (Arq); only Simulator needs it initially |
| Frontend rendering | SPA initially; SSR added later if SEO becomes important |
| Frontend ↔ backend protocol | REST initially; GraphQL BFF added in Phase 2 |
| Chatbot architecture | Tool-calling agent over REST endpoints; text-to-GraphQL as Phase 3 experiment |
| Stats querying | REST with aggressive caching (CDN + Redis) |
| Deployment | docker-compose (Phase 1) → k3s/kind (Phase 2) → cloud cluster (Phase 3) |

---

## 6. Data Model

### 6.1 Schema Ownership

Single Postgres database, namespaced by schema. Each schema is owned by exactly one service. Cross-schema reads are forbidden — services go through owning service's API. Exception: ML services read from feature store tables (by design — that is the feature store contract).

| Schema | Owner | Contains |
|---|---|---|
| `stats` | Stats Service | drivers, teams, team_seasons, circuits, seasons, races, results, qualifying, lap_times, pit_stops, telemetry, weather, championships |
| `pipelines` | Pipelines Service | ingestion_runs, data_source_state, training_runs, feature_cache tables |
| `predict` | Predict Service | prediction_log, model_metadata |
| `simulator` | Simulator Service | jobs, simulation_runs |
| `chatbot` | Chatbot Service | conversations, messages (Phase 2) |

### 6.2 Stats Schema Tables (final list)

Includes weather, sector times, speed traps, tire info on lap_times, X/Y/Z position on telemetry, and team_seasons for engine/chassis tracking.

- **drivers** — natural-key driver_id (`'hamilton'`), bio data
- **teams** — constructor info
- **team_seasons** — engine manufacturer + chassis per (team, season)
- **circuits** — track info, lat/lng
- **seasons** — yearly metadata
- **races** — round in season at circuit on date
- **results** — final position, points, status per (race, driver)
- **qualifying** — Q1/Q2/Q3 times
- **lap_times** — per-lap time + sectors + speed traps + tire compound + tire age
- **pit_stops** — stop number, lap, duration
- **telemetry** — sub-second sensor data + X/Y/Z position
- **weather** — air/track temp, humidity, pressure, wind, rainfall (~1 sample/min)
- **championships** — final standings per season

### 6.3 Conventions

- **Natural keys** over surrogate keys: `'hamilton'` not `42`
- **Time as integer milliseconds**, not floats or TIME — fast comparison, no rounding
- **Foreign keys retained** — catches bugs, documents relationships
- **Indexes on** `(driver_id, race_id)`, `(race_id)`, and `telemetry(race_id, driver_id, lap)` as a starting set; expanded as queries surface
- **Telemetry table will be partitioned by season** once row count grows (potentially billions of rows long-term)

---

## 7. Caching Strategy

Three layers: CDN (edge cache for HTTP responses), Redis (computed results and session-like data), application-process memory (hot-path features). TTLs are chosen for the slowest-changing layer that still gives acceptable freshness.

| Data Type | Layer | TTL |
|---|---|---|
| Settled historical results | CDN + Redis | Indefinite / days |
| Current-season race results | Redis | 1 hour |
| Driver / team profiles | Redis | 1 hour |
| Standings (current season) | Redis | 15 minutes |
| Standings (settled seasons) | Redis | Indefinite |
| ML predictions | Redis (key = SHA-256 of input) | 1 hour |
| Simulation results | Redis (key = job id) | 24 hours |
| Feature store reads | App memory | 5 minutes per process |
| Chatbot answers | Redis (key = SHA-256 of question) | 1 hour |

> **Key naming convention:** `<service>:<entity-type>:<id>:<aspect>`
>
> Examples: `stats:driver:hamilton:profile`, `predict:laptime:hash:abc123`, `stats:race:2024:monza:results`.
>
> Allows wildcard invalidation (e.g. `DEL stats:driver:hamilton:*`).

---

## 8. ML Operations

### 8.1 Training and Serving Flow

- **Training (offline, in Pipelines):** read from `stats.*` → compute features → train model → serialize (joblib/ONNX) → upload to MinIO at `models/laptime/v1.3/` → record in `pipelines.training_runs` → atomically mark version as 'active' in `predict.model_metadata`
- **Serving (online, in Predict):** on startup, read active version from `model_metadata` → download from MinIO → load into memory → poll `model_metadata` every 5min for version changes → swap in new version (zero-downtime model rollouts)

### 8.2 Feature Store

Feature store is implemented as Postgres tables in the `pipelines` schema (e.g., `driver_circuit_features`, `tire_deg_features`). Pipelines computes features post-race; Predict reads them online. This pattern eliminates training-serving skew (the #1 silent-failure mode in production ML), keeps online inference fast (one indexed lookup vs many aggregations), and allows feature versioning without breaking old models.

### 8.3 Why MinIO

- Free, open-source, S3-compatible API
- Multiple Predict replicas can pull the same artifact (disk doesn't share)
- Path-based versioning is natural and durable
- When deploying to cloud, swapping MinIO for S3 is a config-only change

---

## 9. Patterns Deliberately Excluded (and Why)

Each item below is a popular pattern in microservice literature. We do not use them because we do not have the problem they solve. Adopting a pattern without the corresponding pain creates complexity for no benefit.

| Pattern | Why we don't use it |
|---|---|
| Kafka / event streaming | Sync HTTP and a Redis job queue cover all our async needs. Kafka adds enormous operational cost for no current benefit. |
| CQRS (separate read/write services) | Postgres handles our read+write loads on a single instance. CQRS is for write-volume problems we don't have. |
| Database-per-service | Schemas inside one Postgres give us logical isolation without operating multiple databases. Migrate later if needed. |
| Service mesh (Istio, Linkerd) | Direct service-to-service HTTP is sufficient. Mesh complexity isn't justified for ~5 services. |
| User/auth service | No users yet. Build only when accounts are added. |
| Separate Ingestion and Training services | Same operational profile (batch, Python, scheduled). Merging into Pipelines reduces overhead. |
| Feature store SaaS (Feast/Tecton) | Postgres tables with the right shape are a feature store. SaaS adds cost and learning overhead. |
| Distributed tracing (Jaeger) | Phase 3 concern. Logs with request IDs cover Phase 1 debugging. |
| Event sourcing | Historical F1 data is naturally append-only via ingestion; we don't need event-sourced rebuilds. |

---

## 10. Build Roadmap (Milestones)

We build end-to-end thin slices, not horizontal layers. Each milestone yields a working, demoable system. The goal is to have something to show after every milestone, not to perfect one layer in isolation.

### M0 — Project Skeleton  *(Day 1–2)*

- Monorepo with proposed directory structure
- `docker-compose.yml` running Postgres + Redis
- Empty service folders with placeholder Dockerfiles
- README with run instructions; Makefile with common commands
- **Demo:** `docker-compose up`; `psql` + `redis-cli` connect successfully

### M1 — First Slice: Stats Service + Frontend  *(Week 1–2)*

- Postgres schema for stats (drivers, races, results — minimal subset)
- Bootstrap loader: reads Kaggle CSV → loads into Postgres (script in Pipelines folder)
- Stats Service: FastAPI with `GET /drivers`, `GET /drivers/{id}`, `GET /races/{season}`
- Redis caching layer in Stats Service
- Minimal frontend: list drivers, show driver profile
- **Demo:** visit localhost, browse drivers, see Hamilton's career stats end-to-end
- **Concepts learned:** docker-compose, FastAPI, asyncpg + SQLAlchemy 2.0, Redis caching patterns, frontend ↔ API integration

### M2 — Pipelines Service: Automated Ingestion  *(Week 3)*

- Pipelines Service runs scheduled jobs (APScheduler)
- FastF1 ingestion job: pulls a season including weather + telemetry
- Adds telemetry / lap_times / weather tables and populates them
- Stats Service exposes new endpoints using richer data
- **Demo:** trigger pipeline manually; new endpoints work
- **Concepts learned:** scheduled jobs, batch ETL, working with external APIs, schema evolution + Alembic migrations

### M3 — Predict Service + First ML Model  *(Week 4–5)*

- Pipelines: training pipeline producing a lap-time prediction model
- MinIO added to compose stack
- Pipelines uploads model artifact to MinIO
- Predict Service loads model on startup, exposes `POST /predict/laptime`
- Feature store tables added in `pipelines` schema
- Pipelines computes features; Predict reads them
- Frontend: simple "predict lap time" form
- **Demo:** enter driver/track/tire → get a predicted lap time
- **Concepts learned:** ML training pipeline, model serving, feature store pattern, MinIO/S3 semantics, training-serving skew avoidance

### M4 — Simulator Service + Async Jobs  *(Week 6–7)*

- Job queue (Redis-backed, Arq)
- Simulator Service: workers consume jobs, run pit-stop simulations
- Frontend: "run pit-stop sim" with progress indicator and result display
- **Demo:** kick off a sim, watch it process, see strategy recommendations
- **Concepts learned:** async patterns, job queues, worker processes, polling vs WebSockets for results

### M5 — Load Testing + Observability  *(Week 8)*

- k6 or Locust scripts simulating realistic traffic
- Structured JSON logging; request IDs propagated across services
- Basic Prometheus metrics from each service
- Grafana dashboard showing p50 / p95 / p99 latency per service
- **Demo:** run a load test, watch Grafana light up, identify bottlenecks
- **Concepts learned:** load testing methodology, observability, percentile metrics in practice

### End of Phase 1

**You now have a real, measured, working distributed system.**

### Phase 2  *(Month 3+)*

- K8s migration (k3s/kind locally, then cloud)
- API Gateway introduction
- Chatbot Service (tool-calling agent over REST)
- GraphQL BFF for the frontend
- Each is its own milestone — planned in detail when reached

### Phase 3

- Live Service (WebSockets + OpenF1 stream)
- SSR for SEO if needed
- Text-to-GraphQL chatbot variant (experiment for comparison)
- Distributed tracing (Jaeger), autoscaling

---

## 11. Repository Structure

Monorepo. Solo developer + related services + atomic cross-service changes = monorepo is correct. Polyrepo wins only when you have separate teams with independent release cycles.

```
f1-platform/
├── docker-compose.yml
├── docker-compose.override.yml
├── .env.example
├── README.md
├── Makefile
│
├── infra/
│   ├── postgres/
│   │   ├── init.sql
│   │   └── migrations/
│   ├── redis/
│   └── minio/
│
├── services/
│   ├── stats/
│   │   ├── Dockerfile
│   │   ├── pyproject.toml
│   │   ├── app/
│   │   │   ├── main.py
│   │   │   ├── api/
│   │   │   ├── db/
│   │   │   ├── cache/
│   │   │   └── models/
│   │   └── tests/
│   ├── predict/
│   ├── simulator/
│   └── pipelines/
│       ├── jobs/
│       │   ├── ingestion/
│       │   ├── features/
│       │   └── training/
│       └── shared/
│
├── frontend/
│   ├── package.json
│   ├── src/
│   └── public/
│
├── load-tests/
│   └── k6/
│
└── docs/
    ├── architecture.md
    ├── runbook.md
    └── decisions/
```

---

## 12. Tech Stack (Locked)

| Component | Choice | Why |
|---|---|---|
| Service language | Python 3.11+ | ML ecosystem; same language across services |
| Web framework | FastAPI | Async, auto OpenAPI docs, modern Python |
| DB driver | asyncpg + SQLAlchemy 2.0 (async) | Performance + ergonomics |
| Migrations | Alembic | De facto standard for SQLAlchemy |
| Redis client | redis-py with async support | Standard |
| Job queue | Arq | Lighter than Celery; fits async stack |
| Scheduler | APScheduler → Prefect/Temporal later | Start simple |
| ML libs | scikit-learn + xgboost initially; PyTorch later | Cover 80% with simple tools |
| Frontend framework | React + Vite | Industry standard; large ecosystem |
| Frontend styling | TailwindCSS | Fastest path to non-ugly UI |
| Frontend state | TanStack Query (server) + Zustand (if needed) | Modern minimal stack |
| Container build | Dockerfile per service, multi-stage | Standard |
| Local orchestration | docker-compose | Phase 1 |
| Observability | Loguru → JSON logs; Prometheus + Grafana | Phase 1 viable minimum |
| Load testing | k6 | Best HTTP DX |
| LLM provider (initial) | Groq free tier | Fast, generous, no cost during development |

---

## 13. Decisions Index

Quick reference of major decisions made during the design grilling, in the order they were made.

| # | Decision | Outcome |
|---|---|---|
| 1 | Product use case | Historical Analytics + Strategy Simulator (cut News Aggregation, deferred Fantasy) |
| 2 | Project goal honesty | Learn distributed systems + ML; F1 is the vehicle |
| 3 | Data source | Kaggle bootstrap → FastF1 → Jolpica → OpenF1 (deferred) |
| 4 | Read/write profile | Read-heavy (~1000:1) |
| 5 | Latency budgets | p95 targets defined per feature |
| 6 | Caching from day 1 | Three layers; Redis included from start |
| 7 | Scale strategy | Build small, design for scale, prove with load tests |
| 8 | Deployment | docker-compose first (Phase 1), then K8s (Phase 2) |
| 9 | Service decomposition | DDD by capability + scaling tiebreaker; 4 services Phase 1 |
| 10 | API Gateway timing | Defer to Phase 2 |
| 11 | Ingestion + Training | Merged into single Pipelines Service |
| 12 | Predict vs Simulator | Kept separate (different latency profiles) |
| 13 | Database isolation | One Postgres, schema-per-service ownership |
| 14 | Service communication | Sync HTTP for most; async queue only for Simulator |
| 15 | Frontend rendering | SPA initially; SSR independent decision later |
| 16 | Stats query language | REST first, GraphQL BFF in Phase 2 |
| 17 | Chatbot architecture | Tool-calling over REST (modern agent pattern) |
| 18 | Cross-service ML data | Pattern 3 — Feature Store |
| 19 | Schema additions | Weather, sectors, speed traps, tire info, X/Y/Z position, team_seasons |
| 20 | Cache TTLs | 1h for predictions, 1h for profiles, 15min for live standings |
| 21 | Build order | M0 → M5 thin-slice milestones |
| 22 | Repo strategy | Monorepo |

---

## End of Document

*This document represents the complete architecture as of the end of the design phase. Treat it as living: when an assumption changes, update the document and create a dated decision record (ADR) capturing why.*
