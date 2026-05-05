# F1 Platform

Distributed microservices platform for historical Formula 1 analytics and strategy simulation. Built as a learning project for distributed systems, ML engineering, and modern backend patterns.

> **Status:** Phase 1, Milestone 0 — infrastructure scaffold. Postgres + Redis running via docker-compose. Service implementations begin in M1.

---

## What it does

The platform ingests historical F1 data (results, lap times, telemetry, weather, tires) and exposes it through a stats API, an ML-powered lap-time predictor, a pit-stop strategy simulator, and (later) an LLM chatbot.

See the [Architecture Decision Record](./F1_Platform_Architecture_Decision_Record.md) for the full design and the [Concepts Handbook](./Distributed_Systems_and_ML_Concepts_Handbook.md) for the reasoning behind each pattern.

---

## Prerequisites

- Docker Desktop (with Docker Compose v2)
- `make`
- ~2 GB free disk space for images and volumes

That's it for M0. Later milestones add Python 3.11+, Node 20+, and `psql` / `redis-cli` on the host (optional — both are also accessible via `make psql` / `make redis-cli`).

---

## Quick start

```bash
# 1. Clone
git clone <repo-url> f1-platform
cd f1-platform

# 2. Copy env template and edit if needed
cp .env.example .env

# 3. Bring up infrastructure
make up

# 4. Verify
make ps          # both services should show "healthy"
make psql        # opens psql shell; \q to exit
make redis-cli   # opens redis shell; exit to leave
```

Run `make` (no arguments) to see all available commands.

---

## Project structure

```
f1-platform/
├── docker-compose.yml      # service definitions (Postgres, Redis; more added per milestone)
├── Makefile                # operational commands (up, down, psql, redis-cli, etc.)
├── .env.example            # environment template — copy to .env
├── infra/                  # infrastructure config (init SQL, migrations, etc.)
├── services/               # application services
│   ├── stats/              # historical F1 data API (M1)
│   ├── predict/            # ML inference service (M3)
│   ├── simulator/          # async pit-stop simulations (M4)
│   └── pipelines/          # ingestion, feature compute, model training (M2+)
├── frontend/               # React SPA (M1+)
├── load-tests/             # k6 load test scripts (M5)
└── docs/                   # architecture notes, runbook, ADRs
```

---

## Common operations

| Command           | What it does                                         |
| ----------------- | ---------------------------------------------------- |
| `make up`         | Start all services in detached mode                  |
| `make down`       | Stop services (volumes preserved)                    |
| `make down-clean` | Stop services and **remove volumes** (destroys data) |
| `make logs`       | Tail logs from all services                          |
| `make ps`         | Show service status                                  |
| `make psql`       | Open psql shell against the running Postgres         |
| `make redis-cli`  | Open redis-cli shell against the running Redis       |
| `make restart`    | Restart all services without recreating              |

---

## Architecture and design

- [Architecture Decision Record](./F1_Platform_Architecture_Decision_Record.md) — services, data model, patterns, build roadmap
- [Concepts Handbook](./Distributed_Systems_and_ML_Concepts_Handbook.md) — the reasoning behind every architectural choice
- [Progress tracker](./progress.md) — current milestone, completed work, open questions

---

## Build roadmap

- [x] **M0** — Project skeleton (compose, Makefile, directory structure)
- [ ] **M1** — Stats Service + minimal frontend (drivers, races, results)
- [ ] **M2** — Pipelines Service (FastF1 ingestion, telemetry, weather)
- [ ] **M3** — Predict Service + ML model + MinIO + feature store
- [ ] **M4** — Simulator Service + async job queue
- [ ] **M5** — Load testing + observability
- [ ] **Phase 2** — K8s migration, API Gateway, Chatbot, GraphQL BFF
- [ ] **Phase 3** — Live Service (WebSockets), SSR, distributed tracing

---

## Quick start

```bash
cp .env.example .env
docker compose up -d
make bootstrap
```

Verify: `make psql` then `SELECT COUNT(*) FROM stats.drivers;` should return ~865.

## Reset database

`make reset` — wipes volumes, rebuilds schema, re-loads data.

## Re-import after race weekends

`make bootstrap` is idempotent. Safe to re-run; picks up new races, updates corrected rows.

## License

Personal learning project. No license specified.
