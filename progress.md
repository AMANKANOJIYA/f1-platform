# F1 Platform — Build Progress

> **How to use this file:** Update after every meaningful session. Keep it short — bullet points, not essays. Re-upload to Project knowledge so every new chat starts with current context. This file is the source of truth for "where am I right now?"

---

## 📍 Current Position

**Active milestone:** M1 — COMPLETE ✅
**Last session date:** 2026-05-06 (Session 5 — Frontend)
**Next action:** Decide between M2 (Pipelines Service + FastF1 ingestion) or M1.5 gap-fill (teams/circuits/qualifying endpoints + pages). Recommendation: M2.

---

## ✅ Completed Milestones

### M0 — Project Skeleton _(completed)_

- Monorepo created at `f1-platform/`
- Directory structure matches ADR §11
- `docker-compose.yml` with Postgres + Redis running
- `.env.example` with required env vars
- `Makefile` with `up`, `down`, `logs`, `psql`, `redis-cli` commands
- Empty service folders with placeholder Dockerfiles
- README in place; `docker compose up` verified working

### M1 — Stats Service + Frontend _(completed Session 5)_

**Schema design phase — COMPLETE (Session 2)**

- Switched primary data source from rohanrao to **jtrotman** dataset via TracingInsights GitHub mirror
- Audited all 16 CSV files; made all schema decisions for M1–M4
- `race_id` format: derived single-column `f"{year}_{round:02d}"` → e.g. `'2024_05'`, `VARCHAR(10)`

**Schema writing phase — COMPLETE (Session 2)**

- `infra/postgres/init.sql` — complete schema for M1–M4 (18 tables across `stats` and `pipelines` schemas)

**Bootstrap loader phase — COMPLETE (Session 3)**

- Python loader at `services/pipelines/jobs/ingestion/bootstrap_kaggle.py`
- Source: `https://github.com/TracingInsights/RaceData/releases/latest/download/data.zip`
- Idempotent: `INSERT ... ON CONFLICT DO UPDATE` everywhere
- Loaded 10 M1 tables: seasons (77), status_codes (140), circuits (78), drivers (865), teams (214), races (1171), results (27,235), qualifying (11,058), ergast_driver_standings_snapshot (35,449), ergast_constructor_standings_snapshot (13,675) — total **90,053 rows**
- Skips lap_times, pit_stops, race events (deferred to M2/M4 by design)
- Logs every run to `pipelines.ingestion_runs`
- `docker-compose.yml` updated: init.sql auto-mounted; `docker compose down -v && up -d` gives a fully-schemed DB
- Spot-check: Hamilton 2008 British GP (`2008_09`), position=1 ✓
- Idempotency verified: second run produces identical row counts

**Stats Service phase — COMPLETE (Session 4)**

- FastAPI service at `services/stats/`
- 5 endpoints: `GET /drivers`, `GET /drivers/{id}`, `GET /drivers/{id}/results`, `GET /races/{season}`, `GET /races/{race_id}/results`
- asyncpg pool + FastAPI `Depends(get_db)` pattern
- `cached_or_compute(key, ttl, fn)` cache-aside helper used everywhere
- `status_codes` (140 rows) loaded once at startup into in-memory dict — eliminates the most common JOIN
- `current_season` detected at startup; TTL splits 3600s for live / 86400s for settled history
- Loguru JSON logs per-request (method, path, status, latency_ms, request_id)
- Global 500 handler logs traceback, returns no stack trace to client
- 23 integration + unit tests passing
- EXPLAIN ANALYZE plans for all 8 SQL queries saved to `docs/m1-query-plans.md`
- Verified: cache hit ~28x faster than miss (3 ms vs 93 ms)
- CORS middleware added in Session 5 to allow frontend access

**Frontend phase — COMPLETE (Session 5)**

- React + Vite + TypeScript + TanStack Router + TanStack Query + Tailwind + shadcn/ui at `frontend/`
- 5 pages: home, drivers list, driver profile (bento grid), season races, race detail (timing-tower table)
- F1 broadcast / timing-tower aesthetic with design tokens (CSS vars + Tailwind theme.extend)
- Fonts: Titillium Web (display), Inter (body), JetBrains Mono (timing data) via Google Fonts
- Team color stripes on result rows (30+ team color map in `lib/team-colors.ts`)
- Driver code badges, fastest-lap purple highlights, DNF red status, stagger fade-in via Framer Motion
- Glassmorphism on RaceHeader; bento grid on driver profile
- All 4 states handled (skeleton / empty / error+retry / success)
- TanStack Router file-based routes with auto-generated route tree, type-safe Link, route loaders for primary data
- TanStack Query queryKeys: `['drivers', filters]`, `['driver', id]`, `['driver-results', id, season]`, `['races', season]`, `['race-results', season, round]`
- staleTime: 60s default; 5min for past-season data
- End-to-end demo verified: home → drivers → search Hamilton → profile → 2008 results → British GP → P1 ✓

**M1 demo target achieved.** Browse drivers, click Hamilton, see his complete career stats end-to-end.

---

## 📋 Upcoming Milestones

### M2 — Pipelines Service _(Week 3, next)_

- APScheduler-based pipeline runner
- Extend bootstrap loader to handle FastF1 source (telemetry, weather)
- Populate `lap_times` and `pit_stops` tables (already created in M1)
- Schema evolution + Alembic migrations setup

### M1.5 — Optional gap-fill _(deferred)_

- `GET /teams`, `GET /teams/{team_id}` endpoints + team profile page
- `GET /circuits`, `GET /circuits/{circuit_id}` endpoints + circuit profile page
- Qualifying data inside race detail page
- Cheaper to add after M2 patterns are established (~30 min each)

### M3 — Predict Service + ML Model _(Week 4–5)_

- Lap-time prediction model
- MinIO for model artifacts
- Feature store tables in `pipelines` schema
- `POST /predict/laptime` endpoint

### M4 — Simulator Service + Async Jobs _(Week 6–7)_

- Redis-backed Arq queue
- Pit-stop simulation worker
- Populate Tier B tables (red flags, safety cars, VSC, fatal accidents)
- Frontend with progress indicator

### M5 — Load Testing + Observability _(Week 8)_

- k6 scripts
- Structured JSON logging across all services
- Prometheus + Grafana dashboard

---

## 🧠 Decisions Made During Build

| Date       | Decision                                                                    | Why                                                                                                                                 |
| ---------- | --------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| 2026-05-02 | Primary data source: jtrotman via TracingInsights GitHub mirror             | Superset of rohanrao (adds red_flags, safety_cars, VSC, fatal_accidents); auto-updated within 3hrs of every race; stable URL; CC0   |
| 2026-05-02 | race_id format: derived single-column `'YYYY_RR'`, VARCHAR(10)              | Composite (season, round) PKs are clunky to propagate; derived single-col is debuggable and sortable                                |
| 2026-05-02 | Status as normalized lookup table `stats.status_codes`                      | Ergast already normalizes status; preserve normalization for storage + integrity                                                    |
| 2026-05-02 | Standings: computed from `results` is source of truth                       | Avoids two-sources-of-truth drift; standings are derived data                                                                       |
| 2026-05-02 | Standings: also import Ergast snapshot table for verification               | Real-world data has retroactive penalties (2007 spygate, half-points races); snapshot for reconciliation testing only               |
| 2026-05-02 | Schema-everything-now, populate-M1-only                                     | Per Concepts Handbook §31 (thin slices); avoids stretching M1 from 2 weeks to 4+; preserves M2's purpose                            |
| 2026-05-02 | Tier B tables created in M1 schema, populated in M4                         | Schema is permanent; population is incremental; needed for Simulator pit-strategy decisions in M4                                   |
| 2026-05-02 | lap_times and pit_stops created in M1 schema, populated in M2               | 600k rows in lap_times alone; deferring to M2 keeps M1 a true thin slice                                                            |
| 2026-05-02 | Idempotent loader pattern: `INSERT ... ON CONFLICT DO UPDATE` everywhere    | "Re-run safely picks up new races" requirement; reused as foundation for M2 FastF1 ingestion                                        |
| 2026-05-02 | ID resolution at ingest: anti-corruption layer pattern                      | Ergast uses integer surrogate IDs; our schema uses natural keys; translation happens once via lookup dicts                          |
| 2026-05-02 | Preserve all source columns (URLs, codes, text formats, alt, etc.)          | UI principle: "show all possible data, can't miss a single detail"; storage cost trivial                                            |
| 2026-05-02 | Preserve raw `time_text` alongside parsed `*_ms` columns                    | Source text is what humans read ('+1 Lap', '1:23.456'); parsed columns are for queries; both have UX value                          |
| 2026-05-02 | Workflow: schema in chat, code in Claude Code, both converge via repo       | Schema deserves slow concept-first conversation; iterative file-edit work better suited to Claude Code                              |
| 2026-05-04 | init.sql auto-applied via docker-entrypoint-initdb.d volume mount           | Eliminates manual `psql < init.sql` step; `down -v && up -d` gives a clean, fully-schemed DB every time                             |
| 2026-05-04 | position/grid CHECK constraints relaxed from 30 → 50                        | Early F1 had 31+ starters; Ergast positionOrder values exceed 30 for those races                                                    |
| 2026-05-04 | asyncpg requires `datetime.date` / `datetime.time` objects, not ISO strings | `_date()` and `_time()` helpers convert source data; ISO strings fail at executemany                                                |
| 2026-05-04 | Loader reports attempted inserts, not unique DB rows                        | 27,326 logged vs 27,235 in DB: 91 duplicate (raceId, driverId) pairs in source CSV; upsert picks last value                         |
| 2026-05-04 | Sprint results: separate table `stats.sprint_results`, populated in M2      | Different points scale, no fastest-lap point, different parc fermé rules; semantic separation prevents silent wrong-answer bugs     |
| 2026-05-05 | Stats Service: raw asyncpg, no SQLAlchemy ORM                               | All Stats endpoints are reads; explicit SQL is clearer and faster; ORM hydration adds cost we don't need                            |
| 2026-05-05 | Cache-aside pattern via `cached_or_compute(key, ttl, fn)` helper            | Every endpoint repeats check-cache → fallback-DB → write-back; helper centralizes boilerplate; consistent key naming enforced       |
| 2026-05-05 | TTL split: 3600s for current-season data, 86400s for past seasons           | Past data is settled (decades unchanged); current-season is live; 1h is the staleness budget                                        |
| 2026-05-05 | Tests use real Postgres + Redis, function-scoped fixtures                   | pytest-asyncio cross-scope event loop bug forced function scope; overhead negligible (23 tests in 1.0s); mocking hides real bugs    |
| 2026-05-05 | Test fixtures call `init_pool` / `init_redis` manually, not via lifespan    | `httpx.ASGITransport` doesn't trigger ASGI lifespan events; pattern documented for all future async services                        |
| 2026-05-06 | Frontend: TanStack Router (not React Router) + TanStack Query               | Type-safe routes (compile-time URL contract); built-in integration with TanStack Query so loaders gate render — no spinner flash    |
| 2026-05-06 | F1 broadcast / timing-tower aesthetic (not F1.com clone)                    | Honest match for product (data analytics, not marketing); dark mode, F1 red as accent only, carbon neutrals dominant                |
| 2026-05-06 | shadcn/ui copy-pasted, not as runtime dependency                            | Full component ownership, no version-lock surprises, theme-able via CSS vars                                                        |
| 2026-05-06 | CORS middleware as default for browser-facing services                      | Frontend on :3000, backend on :8001 = different origins; SOP blocks fetches without explicit CORS headers. curl unaffected (no SOP) |

---

## ❓ Open Questions

- _(none currently)_

---

## 🐛 Known Issues / Gotchas

- **Ergast `time` column for non-winners is messy text** — `'+12.345'` (gap as duration), `'+1 Lap'` (laps down), or `null`. Bootstrap loader stores raw `time_text` verbatim; parsing into `gap_to_winner_ms` / `laps_down` moves to M2.
- **Kaggle `lng` vs Ergast `long`** — Kaggle CSV uses `lng` for longitude; our schema follows Kaggle naming.
- **Kaggle has BOTH integer surrogate `*Id` AND natural-key `*Ref` columns** — we use the `*Ref` version (`driverRef='hamilton'`) and ignore the integer. Loader builds in-memory dicts.
- **positionText character set is 7 codes, not 5** — `'R'` retired, `'D'` disqualified, `'E'` excluded, `'W'` withdrawn, `'F'` failed to qualify, `'N'` not classified, plus integers.
- **asyncpg DATE/TIME columns require Python objects, not strings** — `executemany` rejects ISO string `'2024-01-01'`; must pass `datetime.date` objects. Same for TIME.
- **Early F1 race entry counts exceed 30** — `positionOrder` in Ergast can be 31+ for 1950s–1980s races. CHECK constraints on `position`/`position_order`/`grid` are now `BETWEEN 1 AND 50`.
- **91 duplicate (raceId, driverId) rows in results.csv** — source has 27,326 rows but 27,235 unique PKs. ON CONFLICT DO UPDATE handles silently (last write wins).
- **sprint_results.csv is separate from results.csv** — sprint race results NOT in main results table. Decision: separate `stats.sprint_results` table, populated in M2.
- **httpx.ASGITransport does not trigger ASGI lifespan events** — async tests using `AsyncClient(transport=ASGITransport(app=app))` never run the FastAPI lifespan, so startup-initialized state is None. Test fixtures must call `init_*` functions explicitly. Applies to every future async service.
- **pytest-asyncio cross-scope event loop issue (1.3.0)** — session-scoped fixtures run in a session loop, function-scoped tests in function loops; asyncio resources created in one loop fail when used from another. Function-scoped fixtures everywhere.
- **Dockerfile must explicitly COPY tests/** — easy to forget when adding new top-level dirs; audit Dockerfile every time.
- **CORS middleware required for any browser-facing service** — Stats Service initially had no CORS config; frontend at :3000 was blocked. Added `CORSMiddleware` allowing `http://localhost:3000` and `http://localhost:5173`. Add to every future browser-facing service.
- **zsh treats `?` as glob char** — `curl http://localhost:8001/drivers?limit=2` fails on macOS zsh with "no matches found." Quote URLs containing `?` or `&`. Shell quirk, not a code bug.

---

## 📚 Concepts Learned This Session

### Session 5 — 2026-05-06 (Frontend)

- **Same-Origin Policy + CORS** — browsers block cross-origin fetches by default; curl/Postman don't enforce SOP. CORS middleware on every browser-facing service.
- **Server state vs client state** (the most important frontend concept) — TanStack Query owns API data; never `useState` for fetched data. Server state needs caching, refetching, deduplication, loading/error tracking. queryKey is your client-side cache key.
- **TanStack Router file-based routes** — typed route tree generated by Vite plugin, type-safe Link, route loaders fetch primary data before component mounts (no spinner flash on navigation).
- **4-state UI discipline** — every fetch handles loading/empty/error/success. Skeletons (matching final layout) over spinners. Empty is its own state with helpful copy.
- **Design tokens architecture** — CSS vars in `globals.css`, referenced from `tailwind.config.ts theme.extend` as `var(--color-x)`. Theme swap = change tokens, not components.
- **Broadcast / timing-tower aesthetic** — distinct from corporate marketing. Carbon neutrals dominant + F1 red as accent only + tabular numerals + driver code as recurring motif. Matches product (analytics) not brand (marketing).
- **shadcn/ui pattern** — components copy-pasted into your repo, not installed as dependency. Full ownership, no version-lock surprises.

### Session 4 — 2026-05-05 (Stats Service)

- **asyncpg connection pool + FastAPI Depends** — pool created at startup, destroyed at shutdown; per-request connection via `Depends(get_db)` generator pattern. `yield` in dependency = automatic cleanup after request.
- **Cache-aside pattern** — check cache → fallback DB on miss → write back with TTL. `cached_or_compute(key, ttl, fn)` helper centralizes the boilerplate.
- **Cache key construction** — `<service>:<entity>:<id>:<aspect>` discipline; query params sorted alphabetically for deterministic cache lookups.
- **In-memory reference cache** — `status_codes` (140 rows) loaded once at startup into `dict[int, str]`. Eliminates the most common JOIN.
- **Pydantic response models** — one class per response shape; inherit DriverDetail from DriverSummary; auto-generates OpenAPI docs at `/docs`.
- **HTTP status code discipline** — 404 via HTTPException; 422 free from Pydantic; 500 caught by global handler that logs traceback but returns no stack to client.
- **Real Postgres in tests > mocking** — function-scoped fixtures with rollback; catches real SQL bugs that mocks hide.

### Session 3 — 2026-05-04 (Bootstrap loader)

- **Handbook §25 — ETL pipelines**: Extract (download to tempfile) is separated from Transform+Load so each step is independently retryable.
- **asyncpg executemany vs COPY**: COPY is 5–10x faster but cannot express ON CONFLICT DO UPDATE. executemany used in M1 because idempotency is non-negotiable.
- **N+1 avoidance via lookup dicts** (Handbook §39): build `driver_lookup: dict[int, str]` once during `load_drivers()`; O(1) FK resolution for all 27k result rows instead of 27k DB round-trips.
- **ON CONFLICT DO UPDATE — two patterns**: reference tables (insert-mostly, full update on conflict) and fact tables (Ergast retroactively corrects points/positions; same upsert pattern).
- **Error handling tiers**: fatal (crash + mark ingestion_runs failed) vs non-fatal (warn + skip + counter).
- **Fail-fast schema validation**: query `pg_tables` for all expected tables at script start.
- **File-listing log before any load**: log all ZIP entries at startup; surfaces filename changes early.
- **asyncpg type strictness**: requires Python `datetime.date` / `datetime.time` for DATE/TIME columns.

### Session 2 — 2026-05-02 (Schema design)

- **Handbook §38 — Postgres schemas as namespaces** — `stats` and `pipelines` schemas; fully-qualified table names everywhere.
- **Handbook §36 — Natural keys vs surrogate keys** — natural keys for stable F1 identifiers; composite PKs for junction tables.
- **Handbook §39 — Indexing strategy** — match indexes to queries; PKs/uniques are free indexes; FKs are NOT auto-indexed in Postgres.
- **Handbook §37 — Time as integer milliseconds** — all duration columns BIGINT/INTEGER ms.
- **NULL semantics** — "not applicable" vs "missing in source"; pairing nullable numeric with always-populated text column.
- **ON CONFLICT upsert pattern** — Postgres's idempotency primitive.
- **Anti-corruption layer (DDD)** — translate external IDs to internal natural keys at the ingest boundary.
- **CHECK constraints as cheap bug-catchers**.
- **Reconciliation pattern** (echoes Handbook §22 training-serving skew) — Ergast snapshot vs our computed standings.

---

## 🔗 Quick References

- **Architecture spec:** `F1_Platform_Architecture_Decision_Record.md`
- **Concepts handbook:** `Distributed_Systems_and_ML_Concepts_Handbook.md`
- **This progress tracker:** `progress.md`
- **Query plans:** `docs/m1-query-plans.md`

### Data sources (verified 2026-05-02)

- **Primary bootstrap source:** https://github.com/TracingInsights/RaceData/releases/latest/download/data.zip
- **Underlying Kaggle dataset:** https://www.kaggle.com/datasets/jtrotman/formula-1-race-data
- **Race-events extras dataset:** https://www.kaggle.com/datasets/jtrotman/formula-1-race-events
- **Schema documentation:** https://github.com/TracingInsights/RaceData (README)
- **Ergast API spec:** http://ergast.com/mrd/methods/results/

### Repo locations

- **GitHub repo:** _(fill in)_
- **Local path:** _(fill in)_

### Common commands cheat-sheet

```bash
# Stack
make up                  # start all services
make down                # stop all services
make logs                # tail all logs
make psql                # connect to Postgres
make redis-cli           # connect to Redis
make reset               # wipe + rebuild + bootstrap (full reset)

# Data
make bootstrap           # run Kaggle ingestion (idempotent; safe to re-run)

# Stats Service
docker compose up -d stats
docker compose restart stats
make test SERVICE=stats

# Frontend
make frontend            # npm run dev (Vite at localhost:3000)
make frontend-install    # npm install (after fresh clone)
make frontend-build      # production build
make frontend-logs       # docker compose logs for frontend

# After receiving init.sql changes from chat:
mv ~/Downloads/init.sql infra/postgres/init.sql
docker compose down -v && docker compose up -d
make bootstrap
make psql                # verify: \dn (schemas), \dt stats.* (tables)

# Quick API smoke test (note: quote URLs with ? or & on zsh)
curl 'http://localhost:8001/drivers?limit=2'
curl http://localhost:8001/drivers/hamilton
curl http://localhost:8001/docs
```

---

## 💬 Context Primer for New Chats

### For continuing in claude.ai chat (design / teaching sessions)

```
Working on the F1 Platform project. M0 + M1 complete. Architecture spec,
concepts handbook, and progress.md are in Project knowledge — please read
them.

Today's goal: [SPECIFIC GOAL]
Teaching mode: [a — concept-first | b — light concept + prompt | c — pair-mode]

Open questions from last session:
- [QUESTION 1 or "none"]
```

### For Claude Code sessions (build / file-editing sessions)

```
This is the F1 Platform monorepo. Read these four files first to get full
context:

- F1_Platform_Architecture_Decision_Record.md
- Distributed_Systems_and_ML_Concepts_Handbook.md
- progress.md
- infra/postgres/init.sql

M0 + M1 are complete. Stats Service runs on :8001, frontend on :3000.

Today's goal: [SPECIFIC GOAL]
```

---

## 📊 Metrics

| Metric                         | Target      | Current                              | Last measured |
| ------------------------------ | ----------- | ------------------------------------ | ------------- |
| Stats Service p95 (cache miss) | 300 ms      | ~93 ms                               | Session 4     |
| Stats Service cache hit        | —           | ~3 ms (28x faster)                   | Session 4     |
| Predict Service p95            | 200 ms      | —                                    | —             |
| Simulator p95 (async)          | 5 s         | —                                    | —             |
| Chatbot p95                    | 3 s         | —                                    | —             |
| Stats test count / coverage    | 70%+ cov    | 23 tests pass                        | Session 4     |
| Frontend Lighthouse a11y       | ≥ 90        | _(verify)_                           | Session 5     |
| Services up in compose         | 4 (Phase 1) | 4 (postgres, redis, stats, frontend) | Session 5     |

---

_Update this file at the end of every session. Re-upload to Project knowledge so the next chat starts oriented._
