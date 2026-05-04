# F1 Platform — Build Progress

> **How to use this file:** Update after every meaningful session. Keep it short — bullet points, not essays. Re-upload to Project knowledge so every new chat starts with current context. This file is the source of truth for "where am I right now?"

---

## 📍 Current Position

**Active milestone:** M1 — Stats Service + Frontend (Schema design complete; SQL writing next)
**Active service:** Stats Service (schema phase)
**Last session date:** 2026-05-02
**Next action:** Receive `init.sql` from chat session, drop into `infra/postgres/init.sql`, commit, then switch to Claude Code to write the bootstrap loader.

---

## ✅ Completed Milestones

### M0 — Project Skeleton _(completed)_

- Monorepo created at `f1-platform/`
- Directory structure matches ADR §11
- `docker-compose.yml` with Postgres + Redis running
- `.env.example` with required env vars
- `Makefile` with `up`, `down`, `logs`, `psql`, `redis-cli` commands
- Empty service folders with placeholder Dockerfiles
- README in place
- `docker-compose up` verified working
- `psql` connects to Postgres
- `redis-cli ping` returns PONG
- Committed and pushed

---

## 🚧 In Progress

### M1 — Stats Service + Frontend _(Week 1–2)_

**Schema design phase — COMPLETE (2026-05-02 session)**

- [x] Verified primary data source — switched from rohanrao to **jtrotman** dataset via TracingInsights GitHub mirror (strict superset, auto-updated within 3hrs of every race, CC0 license)
- [x] Audited all 16 CSV files in dataset — column-by-column inventory done
- [x] Made all schema decisions for M1–M4 (see "Decisions Made During Build" below)
- [x] Decided race_id format: derived single-column `f"{year}_{round:02d}"` → e.g. `'2024_05'`, `VARCHAR(10)`
- [x] Locked workflow: schema written collaboratively in chat session, loader script to be written in Claude Code

**Schema writing phase — NEXT**

- [ ] `infra/postgres/init.sql` — complete schema for M1–M4 (concept-first walkthrough in chat)
- [ ] Drop file into repo, commit, push

**Bootstrap loader phase — Claude Code session**

- [ ] Python loader script in `services/pipelines/jobs/ingestion/bootstrap_kaggle.py`
  - Source: `https://github.com/TracingInsights/RaceData/releases/latest/download/data.zip`
  - Idempotent: every INSERT uses `ON CONFLICT DO UPDATE` upsert
  - Loads M1's tables only: seasons, circuits, drivers, teams, status_codes, races, results, qualifying, ergast_standings_snapshot
  - Skips lap_times, pit_stops, race events (deferred to M2/M4)
  - Logs run to `pipelines.ingestion_runs`
  - Reusable: re-running picks up new races without duplicating
- [ ] Run loader, verify row counts, spot-check Hamilton's career end-to-end via SQL

**Stats Service phase**

- [ ] FastAPI scaffolding for `services/stats/`
- [ ] Endpoints: `GET /drivers`, `GET /drivers/{id}`, `GET /races/{season}`, `GET /races/{race_id}/results`, `GET /drivers/{id}/results`
- [ ] Redis caching layer (3-tier cache strategy per ADR §10)
- [ ] EXPLAIN ANALYZE every query, confirm indexes used

**Frontend phase**

- [ ] Minimal React + Vite + Tailwind setup
- [ ] Pages: driver list, driver profile, race results

**Demo target:** browse drivers list, click Hamilton, see his complete career stats end-to-end.

**Notes / open questions:**

- _(none currently)_

---

## 📋 Upcoming Milestones

### M2 — Pipelines Service _(Week 3)_

- APScheduler-based pipeline runner
- Extend bootstrap loader to handle FastF1 source (telemetry, weather)
- Populate `lap_times` and `pit_stops` tables (already created in M1)
- Schema evolution + Alembic migrations setup

### M3 — Predict Service + ML Model _(Week 4–5)_

- Lap-time prediction model
- MinIO for model artifacts
- Feature store tables in `pipelines` schema
- `POST /predict/laptime` endpoint

### M4 — Simulator Service + Async Jobs _(Week 6–7)_

- Redis-backed Arq queue
- Pit-stop simulation worker
- **Populate Tier B tables** (red flags, safety cars, VSC, fatal accidents) — they'll already exist from M1's CREATE
- Frontend with progress indicator

### M5 — Load Testing + Observability _(Week 8)_

- k6 scripts
- Structured JSON logging
- Prometheus + Grafana dashboard

---

## 🧠 Decisions Made During Build

| Date       | Decision                                                                  | Why                                                                                                                               |
| ---------- | ------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| 2026-05-02 | Primary data source: jtrotman via TracingInsights GitHub mirror           | Superset of rohanrao (adds red_flags, safety_cars, VSC, fatal_accidents); auto-updated within 3hrs of every race; stable URL; CC0 |
| 2026-05-02 | race_id format: derived single-column `'YYYY_RR'`, VARCHAR(10)            | Composite (season, round) PKs are clunky to propagate to FKs; derived single-col is debuggable and sortable                       |
| 2026-05-02 | Status as normalized lookup table `stats.status_codes`                    | Ergast already normalizes status; preserve normalization for storage + integrity                                                  |
| 2026-05-02 | Standings: computed from `results` is source of truth                     | Avoids two-sources-of-truth drift; standings are derived data                                                                     |
| 2026-05-02 | Standings: also import Ergast snapshot table for verification             | Real-world data has retroactive penalties (2007 spygate, half-points races); snapshot used for reconciliation testing only        |
| 2026-05-02 | Schema-everything-now, populate-M1-only                                   | Per Concepts Handbook §31 (thin slices); avoids stretching M1 from 2 weeks to 4+; preserves M2's purpose                          |
| 2026-05-02 | Tier B tables (red_flags, safety_cars, VSC, fatal_accidents) created in M1 schema, populated in M4 | Schema is permanent; population is incremental; needed for Simulator pit-strategy decisions in M4    |
| 2026-05-02 | lap_times and pit_stops created in M1 schema, populated in M2             | 600k rows in lap_times alone; deferring to M2 keeps M1 a true thin slice                                                          |
| 2026-05-02 | Idempotent loader pattern: `INSERT ... ON CONFLICT DO UPDATE` everywhere  | "Re-run safely picks up new races" requirement; reused as foundation for M2 FastF1 ingestion                                      |
| 2026-05-02 | ID resolution at ingest: anti-corruption layer pattern                    | Ergast uses integer surrogate IDs; our schema uses natural keys; translation happens once via lookup dicts in the loader          |
| 2026-05-02 | Preserve all source columns (URLs, codes, text formats, alt, etc.)        | UI principle: "show all possible data, can't miss a single detail"; storage cost trivial                                          |
| 2026-05-02 | Preserve raw `time_text` alongside parsed `*_ms` columns                  | Source text is what humans read ('+1 Lap', '1:23.456'); parsed columns are for queries; both have UX value                        |
| 2026-05-02 | Workflow: schema in chat, loader in Claude Code, both converge via repo   | Schema deserves slow concept-first conversation; loader is iterative file-edit work better suited to Claude Code                  |

---

## ❓ Open Questions

- _(none currently)_

---

## 🐛 Known Issues / Gotchas

- **Ergast `time` column for non-winners is messy text** — `'+12.345'` (gap as duration), `'+1 Lap'` (laps down), or `null`. Bootstrap loader will store raw `time_text` verbatim and skip parsing into `gap_to_winner_ms` / `laps_down` for M1; that parsing logic moves to M2 ingestion service.
- **Kaggle `lng` vs Ergast `long`** — Kaggle CSV uses `lng` for longitude; our schema follows Kaggle naming.
- **Kaggle has BOTH integer surrogate `*Id` AND natural-key `*Ref` columns** — we use the `*Ref` version (e.g., `driverRef='hamilton'`) and ignore the integer `*Id`. Loader builds in-memory dicts to resolve.
- **positionText character set is 7 codes, not 5** — `'R'` retired, `'D'` disqualified, `'E'` excluded, `'W'` withdrawn, `'F'` failed to qualify, `'N'` not classified, plus integers. VARCHAR(5) handles all.

---

## 📚 Concepts Learned This Session

### Session 2 — 2026-05-02 (Schema design)

- **Handbook §38 — Postgres schemas as namespaces** — designing `stats` and `pipelines` schemas, fully-qualified table names everywhere
- **Handbook §36 — Natural keys vs surrogate keys** — natural keys for stable F1 identifiers (drivers, teams, circuits); composite PKs for junction tables (results); ignored Ergast's integer surrogate keys
- **Handbook §39 — Indexing strategy** — match indexes to queries, not columns; PKs/uniques are free indexes; FKs are NOT auto-indexed in Postgres (required gotcha); explicit `idx_results_driver` and `idx_results_team` only
- **Handbook §37 — Time as integer milliseconds** — all duration columns BIGINT/INTEGER ms; never floats, never TIME type
- **NEW concept: NULL semantics** — "not applicable" vs "missing in source"; pairing nullable numeric column (`position`) with always-populated text column (`position_text`) preserves data without losing it
- **NEW concept: ON CONFLICT upsert pattern** — Postgres's idempotency primitive; foundation for re-runnable loaders
- **NEW concept: Anti-corruption layer (DDD)** — translate external IDs to internal natural keys at the ingest boundary, never let surrogate IDs leak into application code
- **NEW concept: CHECK constraints as cheap bug-catchers** — domain-bounded values validated at write time
- **NEW concept: Reconciliation pattern (echoes Handbook §22 training-serving skew)** — keep two computations of the same value, compare to detect drift; applied here as Ergast snapshot vs our computed standings

---

## 🔗 Quick References

- **Architecture spec:** `F1_Platform_Architecture_Decision_Record.md`
- **Concepts handbook:** `Distributed_Systems_and_ML_Concepts_Handbook.md`
- **This progress tracker:** `progress.md`

### Data sources (verified 2026-05-02)

- **Primary bootstrap source:** https://github.com/TracingInsights/RaceData/releases/latest/download/data.zip (auto-updated within 3hrs of every race)
- **Underlying Kaggle dataset:** https://www.kaggle.com/datasets/jtrotman/formula-1-race-data
- **Race-events extras dataset:** https://www.kaggle.com/datasets/jtrotman/formula-1-race-events
- **Schema documentation (data dictionary):** https://github.com/TracingInsights/RaceData (README)
- **Ergast API spec (status codes, positionText reference):** http://ergast.com/mrd/methods/results/

### Repo locations

- **GitHub repo:** _(fill in)_
- **Local path:** _(fill in)_

### Common commands cheat-sheet

```bash
# Start everything
make up

# Stop everything
make down

# Tail logs
make logs

# Connect to Postgres
make psql

# Connect to Redis
make redis-cli

# Run service tests
make test SERVICE=stats

# After receiving init.sql from chat:
mv ~/Downloads/init.sql infra/postgres/init.sql
docker-compose down -v   # wipe Postgres data volume
docker-compose up -d     # rebuild with new init.sql
make psql                # verify schemas exist: \dn
```

---

## 💬 Context Primer for New Chats

### For continuing in claude.ai chat (design / teaching sessions)

```
Working on the F1 Platform project. M0 complete; M1 in progress (schema design
done in prior session, init.sql about to be written). Architecture spec,
concepts handbook, and progress.md are in Project knowledge — please read them.

Today's goal: [SPECIFIC GOAL]
Teaching mode: [a — concept-first | d — pair-mode]

Open questions from last session:
- [QUESTION 1 or "none"]
```

### For Claude Code sessions (build / file-editing sessions)

```
This is the F1 Platform monorepo. Read these three files first to get full
context — they contain the architecture, learning curriculum, and current
build progress:

- F1_Platform_Architecture_Decision_Record.md
- Distributed_Systems_and_ML_Concepts_Handbook.md
- progress.md

The schema at infra/postgres/init.sql was designed in a prior chat session —
it captures all M1–M4 decisions. Read it carefully; it's the contract.

Today's goal: [SPECIFIC GOAL]
```

---

## 📊 Metrics (fill in once measurable)

| Metric                 | Target      | Current | Last measured |
| ---------------------- | ----------- | ------- | ------------- |
| Stats Service p95      | 300 ms      | —       | —             |
| Predict Service p95    | 200 ms      | —       | —             |
| Simulator p95 (async)  | 5 s         | —       | —             |
| Chatbot p95            | 3 s         | —       | —             |
| Test coverage          | 70%+        | —       | —             |
| Services up in compose | 4 (Phase 1) | 0       | —             |

---

_Update this file at the end of every session. Re-upload to Project knowledge so the next chat starts oriented._
