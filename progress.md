# F1 Platform — Build Progress

> **How to use this file:** Update after every meaningful session. Keep it short — bullet points, not essays. Re-upload to Project knowledge so every new chat starts with current context. This file is the source of truth for "where am I right now?"

---

## 📍 Current Position

**Active milestone:** M1 — Stats Service + Frontend (Stats Service complete; Frontend next)
**Active service:** Frontend (React + Vite + Tailwind)
**Last session date:** 2026-05-05
**Next action:** Build minimal React + Vite frontend — driver list, driver profile, race results pages.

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
- [x] Decided race*id format: derived single-column `f"{year}*{round:02d}"`→ e.g.`'2024_05'`, `VARCHAR(10)`
- [x] Locked workflow: schema written collaboratively in chat session, loader script to be written in Claude Code

**Schema writing phase — COMPLETE (2026-05-02 session)**

- [x] `infra/postgres/init.sql` — complete schema for M1–M4

**Bootstrap loader phase — COMPLETE (2026-05-04 session)**

- [x] Python loader script at `services/pipelines/jobs/ingestion/bootstrap_kaggle.py`
  - Source: `https://github.com/TracingInsights/RaceData/releases/latest/download/data.zip`
  - Idempotent: every INSERT uses `ON CONFLICT DO UPDATE` — re-run twice, identical row counts
  - Loads M1's tables: seasons (77), status_codes (140), circuits (78), drivers (865), teams (214), races (1171), results (27235), qualifying (11058), ergast_driver_standings_snapshot (35449), ergast_constructor_standings_snapshot (13675)
  - Skips lap_times, pit_stops, race events (deferred to M2/M4)
  - Logs every run to `pipelines.ingestion_runs` (status='running' → 'success'/'failed')
  - `docker-compose.yml` updated: init.sql auto-mounted; `docker compose down -v && up -d` gives fully-schemed DB
- [x] Row counts verified via psql
- [x] Spot-check SQL confirmed: Hamilton 2008 British GP (`2008_09`), position=1 ✓
- [x] Idempotency verified: second run produces identical row counts, no duplicates

**Stats Service phase — COMPLETE (2026-05-05 session)**

- [x] FastAPI scaffolding for `services/stats/`
- [x] Endpoints: `GET /drivers`, `GET /drivers/{id}`, `GET /races/{season}`, `GET /races/{race_id}/results`, `GET /drivers/{id}/results`
- [x] Redis caching layer — `cached_or_compute(key, ttl, fn)` helper; 28x speedup on cache hit measured
- [x] EXPLAIN ANALYZE all 8 queries — outputs in `docs/m1-query-plans.md`; all using indexes, no Seq Scan on large tables
- [x] 23 integration + unit tests passing (15 endpoint tests + 8 cache/TTL unit tests)
- [x] Canonical spot-check: Hamilton 2008 British GP = position 1 ✓
- [x] `docker compose up -d stats` works; `/docs` renders; `make stats-logs` target added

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

## 📚 Concepts Learned This Session

### Session 4 — 2026-05-05 (Stats Service)

- **Handbook §10 — Three-layer caching**: Redis as application cache with `cached_or_compute(key, ttl, fn)` helper. Cache miss calls DB; cache hit is pure Redis (28x faster in measurement). TTLs differentiated by data staleness: 3600s current season, 86400s historical.
- **asyncpg connection pool + FastAPI Depends pattern**: Pool created once at startup via `asyncpg.create_pool()`. `get_db()` is an async generator that yields a borrowed connection via `async with pool.acquire()`. FastAPI's `Depends(get_db)` injects the connection per-request; the generator's `yield` suspends during the request body and auto-returns the connection on completion or exception — no leaks possible.
- **cached_or_compute contract**: `compute_fn` is a zero-arg async callable (usually a lambda capturing `conn`). Returns `None` to signal "not found" — None is deliberately NOT cached, so 404s don't mask later data corrections. All non-None results are JSON-serialized with `default=str` to handle asyncpg's Decimal and date types.
- **status_codes startup loader**: 140-row lookup table loaded once into `dict[int, str]` at startup. Routes call `get_status_text(status_id)` — O(1) dict lookup, ~100 ns, no per-request JOIN. This eliminates the most common JOIN in results queries.
- **EXPLAIN ANALYZE methodology**: All 5 endpoints → 8 queries. `idx_results_driver` and `races_season_round_unique` confirmed used. Only Seq Scans are on reference tables ≤1171 rows (correct — smaller than index overhead threshold). Plans saved to `docs/m1-query-plans.md`.
- **pytest-asyncio + ASGI lifespan gotcha**: `httpx.ASGITransport` only handles `http` scope — it does NOT send lifespan startup events. Solution: manually call `init_pool()`, `init_redis()`, etc. in the test fixture rather than relying on lifespan. This gotcha is NOT in the handbook.
- **Handbook §39 — FKs not auto-indexed**: Confirmed in practice — `idx_results_driver` was the explicit index that made the career-results query use a Bitmap Index Scan instead of Seq Scan on results (27k rows).
- **Cache key convention** (§11): `stats:<entity>:<id>:<aspect>` with params sorted alphabetically. Enables wildcard invalidation. Race-ID's season parsed directly from the ID string (`"2008_09"` → 2008) so TTL is computed without a DB round-trip.

---

## 🧠 Decisions Made During Build

| Date       | Decision                                                                                           | Why                                                                                                                                                                                                                                    |
| ---------- | -------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| 2026-05-02 | Primary data source: jtrotman via TracingInsights GitHub mirror                                    | Superset of rohanrao (adds red_flags, safety_cars, VSC, fatal_accidents); auto-updated within 3hrs of every race; stable URL; CC0                                                                                                      |
| 2026-05-02 | race_id format: derived single-column `'YYYY_RR'`, VARCHAR(10)                                     | Composite (season, round) PKs are clunky to propagate to FKs; derived single-col is debuggable and sortable                                                                                                                            |
| 2026-05-02 | Status as normalized lookup table `stats.status_codes`                                             | Ergast already normalizes status; preserve normalization for storage + integrity                                                                                                                                                       |
| 2026-05-02 | Standings: computed from `results` is source of truth                                              | Avoids two-sources-of-truth drift; standings are derived data                                                                                                                                                                          |
| 2026-05-02 | Standings: also import Ergast snapshot table for verification                                      | Real-world data has retroactive penalties (2007 spygate, half-points races); snapshot used for reconciliation testing only                                                                                                             |
| 2026-05-02 | Schema-everything-now, populate-M1-only                                                            | Per Concepts Handbook §31 (thin slices); avoids stretching M1 from 2 weeks to 4+; preserves M2's purpose                                                                                                                               |
| 2026-05-02 | Tier B tables (red_flags, safety_cars, VSC, fatal_accidents) created in M1 schema, populated in M4 | Schema is permanent; population is incremental; needed for Simulator pit-strategy decisions in M4                                                                                                                                      |
| 2026-05-02 | lap_times and pit_stops created in M1 schema, populated in M2                                      | 600k rows in lap_times alone; deferring to M2 keeps M1 a true thin slice                                                                                                                                                               |
| 2026-05-02 | Idempotent loader pattern: `INSERT ... ON CONFLICT DO UPDATE` everywhere                           | "Re-run safely picks up new races" requirement; reused as foundation for M2 FastF1 ingestion                                                                                                                                           |
| 2026-05-02 | ID resolution at ingest: anti-corruption layer pattern                                             | Ergast uses integer surrogate IDs; our schema uses natural keys; translation happens once via lookup dicts in the loader                                                                                                               |
| 2026-05-02 | Preserve all source columns (URLs, codes, text formats, alt, etc.)                                 | UI principle: "show all possible data, can't miss a single detail"; storage cost trivial                                                                                                                                               |
| 2026-05-02 | Preserve raw `time_text` alongside parsed `*_ms` columns                                           | Source text is what humans read ('+1 Lap', '1:23.456'); parsed columns are for queries; both have UX value                                                                                                                             |
| 2026-05-02 | Workflow: schema in chat, loader in Claude Code, both converge via repo                            | Schema deserves slow concept-first conversation; loader is iterative file-edit work better suited to Claude Code                                                                                                                       |
| 2026-05-04 | init.sql auto-applied via docker-entrypoint-initdb.d volume mount                                  | Eliminates manual `psql < init.sql` step; `down -v && up -d` gives a clean, fully-schemed DB every time                                                                                                                                |
| 2026-05-04 | position/grid CHECK constraints relaxed from 30 → 50                                               | Early F1 had 31+ starters; Ergast positionOrder values exceed 30 for those races; discovered during bootstrap load                                                                                                                     |
| 2026-05-04 | asyncpg requires datetime.date / datetime.time objects, not ISO strings                            | \_date() and \_time() helpers convert source data to Python date/time objects before executemany; ISO strings fail silently                                                                                                            |
| 2026-05-04 | Loader reports attempted inserts, not unique DB rows                                               | 27,326 logged by loader vs 27,235 in DB: 91 duplicate (raceId, driverId) pairs in source CSV; upsert picks the last value                                                                                                              |
| 2026-05-04 | Sprint results: separate table `stats.sprint_results`, populated in M2                             | Sprint races have different points scale, no fastest-lap point, different parc fermé rules; semantic separation prevents silent wrong-answer bugs in career queries; source CSV is already separate; GP-only is dominant query pattern |
| 2026-05-05 | `httpx.ASGITransport` does not trigger ASGI lifespan in tests                                       | Only sends `http` scope; manually initialize pool/redis/status_codes/current_season in test fixture |
| 2026-05-05 | status_codes loaded into `dict[int, str]` at startup, not joined per request                         | 140-row table that never changes mid-run; startup load eliminates the most common JOIN on results queries; O(1) lookup per result row |
| 2026-05-05 | TTL differentiated by season: 3600s current, 86400s past                                            | Current-season data can change (race in progress, corrections); historical data is immutable; parsed from race_id string, no extra DB round-trip                             | Sprint races have different points scale, no fastest-lap point, different parc fermé rules; semantic separation prevents silent wrong-answer bugs in career queries; source CSV is already separate; GP-only is dominant query pattern |

---

## ❓ Open Questions

- _(none currently)_

---

## 🐛 Known Issues / Gotchas

- **`httpx.ASGITransport` does NOT trigger ASGI lifespan**: Only sends `http` scope events. In tests, manually call `db.init_pool()`, `cache.init_redis()`, etc. instead of relying on FastAPI's lifespan. This affects all services tested with `httpx.AsyncClient`.
- **pytest-asyncio 1.3.0 cross-scope event loop issue**: Session-scoped async fixtures and function-scoped tests run in different event loops. asyncio-bound objects (Redis client, asyncpg pool) created in the session loop cannot be used from a function loop. Solution: use function-scoped fixtures and keep all async resources in the same loop as the test.



- **Ergast `time` column for non-winners is messy text** — `'+12.345'` (gap as duration), `'+1 Lap'` (laps down), or `null`. Bootstrap loader stores raw `time_text` verbatim and skips parsing into `gap_to_winner_ms` / `laps_down`; that parsing logic moves to M2 ingestion service.
- **Kaggle `lng` vs Ergast `long`** — Kaggle CSV uses `lng` for longitude; our schema follows Kaggle naming.
- **Kaggle has BOTH integer surrogate `*Id` AND natural-key `*Ref` columns** — we use the `*Ref` version (e.g., `driverRef='hamilton'`) and ignore the integer `*Id`. Loader builds in-memory dicts to resolve.
- **positionText character set is 7 codes, not 5** — `'R'` retired, `'D'` disqualified, `'E'` excluded, `'W'` withdrawn, `'F'` failed to qualify, `'N'` not classified, plus integers. VARCHAR(5) handles all.
- **asyncpg DATE/TIME columns require Python objects, not strings** — `asyncpg.executemany` rejects ISO string '2024-01-01' for DATE columns; must pass `datetime.date` objects. Same for TIME → `datetime.time`. Fixed in `_date()` and `_time()` helpers.
- **Early F1 race entry counts exceed 30** — `positionOrder` in Ergast can be 31+ for 1950s–1980s races with large fields. CHECK constraints on `position`/`position_order`/`grid` are now `BETWEEN 1 AND 50` in init.sql (updated 2026-05-04).
- **91 duplicate (raceId, driverId) rows in results.csv** — source data has 27,326 rows but only 27,235 unique (race_id, driver_id) pairs; 91 are duplicated. ON CONFLICT DO UPDATE handles silently (last write wins). Not a bug in the loader.
- **sprint_results.csv is separate from results.csv** — sprint race results are NOT included in the main results table. Sprint results are in their own CSV. M1 does not load them; this is a future decision point for whether sprint results should be in `stats.results` or a separate table.

---

## 📚 Concepts Learned This Session

### Session 3 — 2026-05-04 (Bootstrap loader)

- **Handbook §25 — ETL pipelines**: Extract (download to tempfile) is separated from Transform+Load so each step is independently retryable. `TemporaryDirectory` auto-cleans on exit — zero manual cleanup.
- **asyncpg executemany vs COPY**: `COPY` protocol is 5–10x faster but cannot express `ON CONFLICT DO UPDATE`. `executemany` is used in M1 because idempotency is non-negotiable. Revisit for lap_times (600k rows) in M2 using a hybrid approach.
- **N+1 avoidance via lookup dicts** (Handbook §39): building `driver_lookup: dict[int, str]` once during `load_drivers()` gives O(1) FK resolution for all 27k result rows, instead of 27k DB round-trips.
- **ON CONFLICT DO UPDATE — two patterns**: (1) reference tables (insert-mostly, full column update on conflict); (2) fact tables (same pattern — Ergast retroactively corrects points/positions). Composite PKs are the natural conflict target for fact tables.
- **Error handling tiers**: fatal (crash immediately + mark ingestion_runs failed) vs non-fatal (warn + skip row + continue). Clean Ergast data → zero non-fatal failures in M1.
- **Fail-fast schema validation** (decision 3a): query `pg_tables` for all 17 expected tables at script start. "Relation does not exist" mid-load is a terrible debugging experience; catching it early with a clear message saves minutes.
- **File-listing log before any load** (decision 2): log all ZIP entries at startup. Surfaces filename changes (e.g. a future dataset rename) before they cause cryptic KeyErrors downstream.
- **asyncpg type strictness**: asyncpg requires Python `datetime.date`/`datetime.time` objects for DATE/TIME columns — not ISO strings. Document this in every project using asyncpg.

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
