# F1 Platform

Distributed microservices platform for historical Formula 1 analytics, telemetry replay, and strategy simulation. Built as a learning project for distributed systems, ML engineering, and modern backend patterns.

> **Status:** M2.5 complete — Stats API, Pipelines ingestion (lap times + GPS positions), Race Replay backend, React frontend all running.

---

## What it does

| Milestone | Service | What's live |
|-----------|---------|-------------|
| M1 | **Stats Service** `:8001` | Drivers, races, results, qualifying — full historical F1 data via REST API |
| M1 | **Frontend** `:3000` | React SPA — driver profiles, season race lists, race timing tower |
| M2 | **Pipelines Service** `:8002` | Scheduled + manual FastF1 ingestion — lap times, weather, tyre data |
| M2.5 | **Race Replay backend** | GPS position samples (~600k rows/race) + circuit layout derivation |
| M3 | Predict Service | _(planned)_ lap-time ML model |
| M4 | Simulator Service | _(planned)_ async pit-stop strategy worker |

---

## Prerequisites

- **Docker Desktop** (with Compose v2) — runs everything; no local installs required for the services themselves
- **`make`** — command runner (comes with macOS Xcode tools; `brew install make` on Linux)
- **Git**
- **~5 GB free disk** — Docker images + Postgres data + FastF1 cache

Optional (needed only for migrations and local testing):
- Python 3.11+ with `pip` — for running `make alembic-upgrade` locally
- Node 20+ — for local frontend dev outside Docker (`make frontend`)

---

## First-time setup

### 1. Clone and configure

```bash
git clone <repo-url> f1-platform
cd f1-platform
cp .env.example .env          # defaults work out of the box for local dev
```

### 2. Start infrastructure

```bash
make up                       # starts postgres, redis, stats, pipelines, frontend
make ps                       # all services should show "healthy" within ~30s
```

### 3. Load historical data (one-time, ~5 min)

```bash
make bootstrap                # downloads Kaggle CSV snapshot, loads ~90k rows
```

This populates: seasons, circuits, drivers (865), teams (214), races (1171), results (27k), qualifying (11k), standings snapshots.

Verify it worked:

```bash
make psql
# inside psql:
SELECT COUNT(*) FROM stats.drivers;   -- 865
SELECT COUNT(*) FROM stats.races;     -- 1171
\q
```

### 4. Apply database migrations

```bash
# Install the sync Postgres driver that Alembic needs (one-time per machine)
/Library/Frameworks/Python.framework/Versions/3.13/bin/pip3 install psycopg2-binary
# Or whichever Python your `alembic` binary uses:
# python3 -c "import sys; print(sys.executable)" -- then pip install for that path

make alembic-upgrade          # applies all pending migrations (0001, 0002, ...)
```

### 5. Check the API

```bash
curl http://localhost:8001/drivers/hamilton
curl 'http://localhost:8001/races/2024'          # note: quote URLs with ? or & in zsh
open http://localhost:8001/docs                  # Swagger UI
```

### 6. Open the frontend

```
http://localhost:3000
```

Browse drivers → click Hamilton → see career stats → click 2008 British GP → P1 ✓

### 7. (Optional) Ingest FastF1 telemetry for a specific race

```bash
# Lap times, weather, pit stops for Abu Dhabi 2024
make pipelines-trigger-race RACE=2024_22
make pipelines-logs           # watch progress (~30s if cache is warm)

# GPS position data for Race Replay
make positions-trigger-race RACE=2024_22
# then hit the replay endpoint:
curl http://localhost:8001/races/2024_22/replay-data | python3 -m json.tool | head -30
```

---

## Project structure

```
f1-platform/
├── docker-compose.yml          # all services wired together
├── Makefile                    # all operational commands
├── .env.example                # copy to .env — defaults work locally
├── infra/
│   └── postgres/init.sql       # full schema (M1–M4); auto-applied on first `make up`
├── services/
│   ├── stats/                  # FastAPI — historical data API (:8001)
│   │   ├── app/api/            # routes: drivers.py, races.py (incl. replay-data)
│   │   ├── app/models/         # Pydantic response models
│   │   └── tests/              # 25+ integration tests (real Postgres + Redis)
│   ├── pipelines/              # FastAPI — ingestion scheduler (:8002)
│   │   ├── app/api/            # routes: jobs.py, runs.py
│   │   ├── jobs/ingestion/     # bootstrap_kaggle.py, fastf1_session.py, fastf1_positions.py
│   │   ├── jobs/shared/        # driver_code_map, watermark, fastf1_client
│   │   └── alembic/versions/   # 0001 (FastF1 cols), 0002 (position_samples + circuit_layouts)
│   ├── predict/                # (M3 — planned)
│   └── simulator/              # (M4 — planned)
├── frontend/                   # React + Vite + TanStack Router/Query + Tailwind (:3000)
├── load-tests/                 # k6 scripts (M5 — planned)
└── docs/                       # ADR, architecture, runbook, query plans
```

---

## Common commands

### Stack

| Command | What it does |
|---------|-------------|
| `make up` | Start all services (detached) |
| `make down` | Stop services, keep volumes |
| `make down-clean` | Stop services, **destroy volumes** (full reset) |
| `make restart` | Restart all services |
| `make logs` | Tail all logs |
| `make ps` | Show service status |
| `make psql` | Open psql shell |
| `make redis-cli` | Open redis-cli shell |
| `make reset` | Wipe + rebuild + bootstrap (takes ~5 min) |

### Data ingestion

| Command | What it does |
|---------|-------------|
| `make bootstrap` | Load Kaggle historical CSV snapshot (idempotent) |
| `make pipelines-trigger-race RACE=2024_22` | Ingest lap times + weather for one race |
| `make pipelines-trigger-season SEASON=2024` | Ingest lap times for entire season |
| `make positions-trigger-race RACE=2024_22` | Ingest GPS position data for one race |
| `make positions-trigger-season SEASON=2024` | Ingest GPS position data for entire season |
| `make pipelines-logs` | Tail pipelines service logs |

### Migrations

| Command | What it does |
|---------|-------------|
| `make alembic-upgrade` | Apply all pending migrations |
| `make alembic-downgrade` | Roll back one migration |
| `make alembic-revision MSG='describe'` | Create a new migration file |

### Testing

```bash
make test SERVICE=stats        # stats service tests (~25 tests)
make test SERVICE=pipelines    # pipelines ingestion tests
```

Tests run against real Postgres and Redis (spun up automatically).

### Frontend

```bash
make frontend                  # start Vite dev server at localhost:3000
make frontend-install          # npm install (after fresh clone)
make frontend-build            # production build
```

---

## API endpoints

### Stats Service — `http://localhost:8001`

| Method | Path | Description |
|--------|------|-------------|
| GET | `/drivers` | All drivers (filterable by name) |
| GET | `/drivers/{driver_id}` | Driver profile |
| GET | `/drivers/{driver_id}/results` | Career results |
| GET | `/races/{season}` | All races in a season |
| GET | `/races/{race_id}/results` | Race result timing tower |
| GET | `/races/{race_id}/replay-data` | Full GPS replay data (columnar JSON, gzip) |
| GET | `/docs` | Swagger UI |

### Pipelines Service — `http://localhost:8002`

| Method | Path | Description |
|--------|------|-------------|
| GET | `/jobs` | All registered jobs and schedules |
| GET | `/jobs/{job_id}` | Job detail + last 10 runs |
| POST | `/jobs/{job_id}/trigger` | Trigger a job manually |
| GET | `/runs` | Ingestion run history |
| GET | `/runs/{run_id}` | Single run detail |

---

## Build roadmap

- [x] **M0** — Project skeleton (compose, Makefile, directory structure)
- [x] **M1** — Stats Service + React frontend (drivers, races, results, qualifying)
- [x] **M2** — Pipelines Service (FastF1 lap times, weather, tyre data, APScheduler)
- [x] **M2.5** — Race Replay backend (GPS position samples, circuit layout, replay-data endpoint)
- [ ] **M2.5 frontend** — Race Replay visualiser (canvas animation of driver positions)
- [ ] **M3** — Predict Service + ML model (lap-time predictor, MinIO, feature store)
- [ ] **M4** — Simulator Service + async job queue (pit-stop strategy, Arq + Redis)
- [ ] **M5** — Load testing + observability (k6, Prometheus, Grafana)
- [ ] **Phase 2** — Kubernetes, API Gateway, GraphQL BFF, LLM chatbot

---

## Architecture and design

- [Architecture Decision Record](./docs/F1_Platform_Architecture_Decision_Record.md)
- [Concepts Handbook](./docs/Distributed_Systems_and_ML_Concepts_Handbook.md)
- [Progress tracker](./progress.md) — current milestone, completed work, gotchas
- [Query plans](./docs/m1-query-plans.md)

---

## Troubleshooting

**`make alembic-upgrade` fails with `No module named 'psycopg2'`**
Alembic runs locally and needs psycopg2 in its specific Python interpreter:
```bash
/Library/Frameworks/Python.framework/Versions/3.13/bin/pip3 install psycopg2-binary
```

**`curl http://localhost:8001/drivers?limit=2` fails in zsh**
zsh treats `?` as a glob. Quote URLs that contain `?` or `&`:
```bash
curl 'http://localhost:8001/drivers?limit=2'
```

**FastF1 ingest takes 10–20 minutes the first time**
FastF1 downloads from the F1 live timing API on first run and caches to disk. Subsequent runs for the same race are instant. Don't interpret silence as a hang.

**`make reset` vs `make down-clean`**
`make down-clean` only wipes volumes. `make reset` wipes volumes, brings everything back up, and re-runs `make bootstrap` — full clean slate in one command.

---

## License

Personal learning project. No license specified.
