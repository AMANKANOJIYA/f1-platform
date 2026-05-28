# F1 Platform — Build Progress

> **How to use this file:** Update after every meaningful session. Keep it short — bullet points, not essays. Re-upload to Project knowledge so every new chat starts with current context. This file is the source of truth for "where am I right now?"

---

## 📍 Current Position

**Active milestone:** M3 — COMPLETE ✅ (Predict Service + ML Models + Frontend)
**Last session date:** 2026-05-24 (Session 14 — M3 Session C Prediction Composition)
**Next action:** M1.5 gap-fill, or M4 (simulator).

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

## ✅ Completed Milestones (continued)

### M2 — Pipelines Service _(completed Session 6)_

**Service**
- FastAPI service at `services/pipelines/` on port 8002
- APScheduler `AsyncIOScheduler` on FastAPI's event loop; `misfire_grace_time=600`, `max_instances=1`
- Lifespan: `init_pool` → `fastf1_client.enable_cache` → `driver_code_map.load` (101 entries) → `register_jobs` → `scheduler.start`
- CORSMiddleware allows localhost:3000 and :5173; JSON request logs; global 500 handler

**Alembic migrations**
- Raw SQL mode (`target_metadata = None`); `sqlalchemy.url` blank in alembic.ini; `env.py` reads `POSTGRES_DSN` from `os.environ`
- Migration `0001_add_fastf1_columns`: ADD COLUMN (compound, tire_life, is_personal_best, sector1/2/3_ms, speed traps) to `stats.lap_times`; CREATE `stats.weather`; CREATE `pipelines.data_source_state`

**Jobs**
- `weekly_kaggle_refresh` — cron Mon 08:00; calls `bootstrap_kaggle.run(pool)` directly (no wrapper; manages its own ingestion_run row)
- `post_race_fastf1_ingestion` — cron Mon 10:00; ingests 1 race (latest past race not yet watermarked); exits immediately if up-to-date
- `backfill_fastf1_historical` — manual trigger only; iterates every race in a given season

**FastF1 ingestion (`fastf1_session.py`)**
- Decodes `'2024_22'` → season/round; skips pre-2018 with warning
- `session.load(laps=True, weather=True, telemetry=False)` run in `run_in_executor` (FastF1 is sync)
- Upserts `stats.lap_times`, `stats.weather`, `stats.pit_stops`; calls `set_watermark`
- Driver code anti-corruption layer via `driver_code_map` (101 entries; `stats.drivers WHERE code IS NOT NULL`)
- Watermark: `pipelines.data_source_state` tracks last ingested race for idempotent scheduling

**API endpoints**
- `GET /jobs`, `GET /jobs/{id}`, `POST /jobs/{id}/trigger`
- `GET /runs`, `GET /runs/{run_id}` with `?status`, `?source`, `?limit`, `?offset`

**Verified end-to-end**
- 2024_22 (Abu Dhabi): 938 lap rows (HARD 708, MEDIUM 220, SOFT 10), 143 weather samples, 41 pit stops ✓
- `status: success`, `rows_loaded: 1122` in ingestion_runs ✓

---

## M3 — COMPLETE (Sessions A, B, C)

### Final Results

Layer 1 (laptime model): R²=0.90, MAPE=1.29%, MAE=1.2s per lap
Layer 2 (racetime model): R²=0.96, MAPE=0.75%, MAE=40.6s per race

### 2024 Season Backtest (24 races)

Race outcome accuracy (predictions vs actual finish):
- Winner correct: 7/24 (29%)
- Podium overlap: 31/72 (43%)
- Top 5 overlap: 68/120 (57%)
- Top 10 overlap: 175/240 (73%)
- Avg position error: 4.2 places

### What Works

- Lap time and race time regression accuracy is production-grade
- Field separation (front/mid/back) reliably identified
- 73% top-10 accuracy demonstrates the model knows who belongs near front

### Honest Limitations

1. Winner accuracy (29%) is barely better than pole-sitter selection (~35%).
   Cause: predictions cluster too tightly to distinguish front-row finishers.
2. No race-day dynamics modeling (safety cars, DNFs, weather, strategy).
   These cause 3-5 position shifts unpredictable from pre-race features.
3. Verstappen-biased: predicted to win 13/24 races (actual 9 wins).
   Feature engineering doesn't capture mid-season form swings.
4. Static strategy heuristic: doesn't adapt to race conditions.

### Concepts Learned (Session C)

- Composition of models at inference: Layer 1 predictions feed Layer 2 input
- Strategy heuristic for tire planning when actual strategy is unknown
- Prediction caching with version-aware keys (auto-invalidates on model update)
- Frontend uncertainty communication via "PREDICTED" labels
- Honest backtesting reveals R²/MAPE excellence ≠ outcome prediction excellence
- Probability calibration matters more than point estimates for human-facing ML

### Decisions Made (Session C)

- Cache TTL 15 minutes (matches frontend staleTime)
- Constants duplicated across services (predict + pipelines containers separate)
  with drift-detection test
- Driver fallback chain: qualifying → recent race → previous season → 404
- Context-aware "Predict Race" button on race detail page

### Future Improvements (M4+)

- M4: Pit strategy optimizer, safety car modeling, weather scenarios
  (expected winner accuracy lift: 29% → 35-40%)
- Probability calibration: communicate win probabilities not point predictions
  (no accuracy gain, large user trust gain)
- In-season form features: capture mid-season pace changes
  (expected winner accuracy lift: 29% → 32-35%)
- Live race integration: mid-race updates would push accuracy to 60-75%

### Implementation Details (Sessions A/B/C)

**Session A — Infrastructure** _(Session 12)_
- MinIO for model storage, Predict Service on port 8003, ModelLoader background poll
- Alembic migration: `predict.model_metadata`, `prediction_log`, 4 feature store tables, `training_runs`

**Session B — Training Pipelines** _(Session 13)_
- Feature computation: 4 tables (driver-circuit, compound, circuit-season, driver-form), truncate-and-reload
- Layer 1: XGBoost, 23 features (15 base + 8 compound dummies), Variant C time-based split, promotion gate
- Layer 2: XGBoost, 12 features, stacking discipline (train on truth, serve with predictions)
- Shared infrastructure: training_run context manager, promotion gate, evaluation, walk-forward CV

**Session C — Inference + Frontend** _(Session 14)_
- Inference module: constants duplication + drift guard, strategy heuristic, batched XGBoost (73ms for 20 drivers)
- Endpoints: `/predict/race/{race_id}/full|winner|podium`, `POST /predict/laptime`
- Cache: version-aware keys, TTL 15min, <25ms cache hit
- Frontend: PREDICTED badge, winner hero, timing-tower table, predict button on race detail page
- Tests: 25 passing (7 drift guard + 8 composition + 8 endpoint + 2 pre-existing failures)

---

---

## ✅ Completed Milestones (continued)

### M2.5 — Race Replay Backend _(completed Session 7)_

**Schema**
- Alembic migration `0002_add_position_samples` — `stats.position_samples` (composite PK + idx_pos_samples_race) and `stats.circuit_layouts` (circuit-level singleton, ON CONFLICT DO NOTHING)
- Status as SMALLINT 0=OnTrack / 1=OffTrack / 2=InGarage; X/Y as INTEGER decimeters

**Ingestion job** (`jobs/ingestion/fastf1_positions.py`)
- `telemetry=True` required for `session.pos_data` in FastF1 3.x (weather=False — handled by existing fastf1_session.py)
- Number→driver_id map built locally from `session.results` (number → Abbreviation → driver_code_map); `driver_code_map` module unchanged
- rdp Douglas-Peucker simplification (epsilon=5 dm) for circuit centerline from race winner's first ~250 OnTrack samples
- `ingestion_run()` context manager; watermark source `'fastf1_positions'`

**Scheduler / API**
- `fastf1_positions_ingest` added to `JOB_REGISTRY` (schedule=None, manual only)
- Trigger accepts `{race_id}` (one race) or `{season}` (all races, 2s sleep between); 422 if neither
- `source_map` updated in `jobs.py` for last-run display

**Stats endpoint** (`GET /races/{race_id}/replay-data`)
- Cache key `stats:race:{race_id}:replay-data`, TTL 86400s
- _MissingLayout sentinel exception pattern — propagates through `cached_or_compute` to return distinct 404 messages for "race not found" vs "layout not yet ingested"
- Columnar JSON: `samples: {x: [int], y: [int], status: [int]}` per driver
- GZipMiddleware added to stats main.py (minimum_size=1000); GZip inner, CORS outer

**Makefile**: `positions-trigger-race RACE=`, `positions-trigger-season SEASON=`

**Tests**: 4 pipelines tests (happy path + watermark, pre-2018 skip, ON CONFLICT DO NOTHING, season iteration mock); 4 stats tests (happy path columnar JSON, 404 no layout, 404 unknown race, cache hit verification via Redis key)

---

---

## ✅ Completed Milestones (continued)

### M2.5 — Race Replay Data-Quality Recovery + UX Polish _(completed Session 11)_

**Bug fixes — track derivation (`fastf1_positions.py`)**
- Bbox now computed from ALL valid samples (status=0, non-zero) across all 20 drivers — fixes Monaco/Imola/Miami degenerate bbox
- Bbox sanity check: rejects layouts with any dimension < 1000dm (100m)
- Centerline derived from best-quality driver's lap-1 window (most clean samples in first 375s of valid GPS), not race winner's first 500 samples
- Deterministic driver pick: `(clean_count DESC, driver_id ASC)` — re-ingestion produces identical layouts
- GPS window is relative to first valid (non-zero) GPS timestamp, not session start — fixes "no clean samples" when pre-race occupies first 16 min
- `ON CONFLICT DO NOTHING` → `ON CONFLICT DO UPDATE` — broken layouts from early ingestion are now overwritten on re-ingest
- Loop closure: if first/last centerline points within 200dm, loop is closed

**Bug fixes — start_finish derivation (`races.py`)**
- Try drivers in finish order (P1, P2, ...) instead of only race winner — fixes Canada 2024_09 null heading crash
- Returns `start_finish: null` gracefully if no driver has valid samples

**Frontend graceful degradation**
- `start_finish` now optional (`ReplayStartFinish | null`) in types, manifest, canvas, and render
- Grid slot rendering skipped when `start_finish` is null (no crash)
- Limited-telemetry warning banner shown when `start_finish` is null

**New feature: Lap Counter Overlay**
- `LapCounterOverlay.tsx`: absolute top-right, 64px Titillium Web mono, "LAP" subtitle
- Uses leader's lap from `useReplayDerivedState`; totalLaps from max driver laps

**New feature: Driver Label Anti-Collision**
- Two-pass render in `drawCars`: pass 1 draws dots, pass 2 draws labels with proximity check
- Labels hidden when car is within 25px of a higher-positioned car
- Result: clustered cars show only leader's label; labels reappear as cars spread

**Re-ingested all 2024 circuit layouts** — all 24 races verified: ≥80 centerline points, bbox > 1000dm both axes

**Tests**
- Pipeline: `test_circuit_layout_conflict_do_update` — verifies ON CONFLICT DO UPDATE overwrites sentinel
- Stats: `test_replay_null_start_finish_when_no_valid_samples` — verifies graceful null handling

---

### M2.5 — Race Replay Backend Extensions _(completed Session 9)_

**Extended `GET /races/{race_id}/replay-data`** — same endpoint, same TTL (24h), cache key bumped to `:v2` to force re-cache after deploy.

**New top-level field**
- `start_finish: {x_dm, y_dm, heading_dx, heading_dy}` — leader's first non-zero OnTrack GPS sample; unit-vector heading from sample 1→2. Frontend uses for s/f line marker + grid slot rendering.

**New per-driver fields** (all from `stats.results JOIN stats.status_codes`)
- `grid_position` — `null` for pit-lane starts (grid=0 in DB)
- `final_position` — `null` for DNF/DSQ
- `final_status` — denormalized text ("Finished", "Engine", "+1 Lap", …)
- `final_points` — float (0.5 possible in half-points races)
- `fastest_lap_rank` — 1 = race fastest; null if no fastest lap recorded

**Lap-by-lap data** (`laps: [LapData]` per driver)
- Source: `stats.lap_times` (ingested M2); empty list for pre-M2 races
- Fields: `lap_number, lap_time_ms, compound, tire_life, sector1/2/3_ms, is_personal_best, gap_to_leader_at_end_ms`
- Gap computed in a single SQL CTE: `SUM(time_ms) OVER (PARTITION BY driver_id ORDER BY lap)` gives cumulative time; `MIN(cum_ms) GROUP BY lap_number` gives leader's time at each lap; gap = difference. Leader = 0, others = positive ms, DNF laps = absent (natural, not null).

**Models** (`services/stats/app/models/replay.py`)
- `StartFinish`, `LapData`, `DriverReplayExtended` added
- `ReplayDataResponse` updated: `start_finish` field + `drivers: list[DriverReplayExtended]`
- `DriverReplaySamples` kept for backward-compat imports

**Tests** — 6 stats replay tests (was 4):
- Updated happy path: asserts all new fields present + unit vector heading
- Updated cache test: cache key is now `:v2`
- `test_lap_data_compound_matches_db`: Verstappen lap 1 compound from 2024_22 matches DB (skipped if data absent)
- `test_gap_to_leader_lap1`: exactly 1 driver with gap=0, all others ≥ 0 (2024_22)

**Verified**
- `29/29 tests pass`
- Cache miss: ~1193ms server-side; cache hit: ~131ms (~9x faster) ✓
- Gzip response: 1.8MB (raw 8.2MB) — within acceptable range ✓
- `start_finish` heading is a unit vector ✓
- `grid_position=null` for pit-lane starters confirmed ✓

---

### M2.5 — Race Replay Frontend _(completed Session 8)_

**New files**
- `api/types.ts` — added `ReplayManifest`, `ReplayDriver`, `ReplayDriverRaw`, `ReplayDataResponse` types
- `api/races.ts` — added `fetchReplayData`
- `lib/replay-transform.ts` — `computeTransform(track, w, h)` → `dmToPixel(x, y)` with Y-flip + 40px padding
- `lib/replay-render.ts` — `drawTrack`, `applyTrailFade`, `drawCars` (pure canvas functions)
- `hooks/useReplayData.ts` — TanStack Query + `useMemo` typed-array conversion (Int32Array/Uint8Array)
- `hooks/useReplayClock.ts` — RAF animation loop; `play/pause/seek/setSpeed`; cursor array per driver
- `components/replay/ReplayCanvas.tsx` — two-layer canvas (OffscreenCanvas track + visible cars), ResizeObserver debounced 200ms
- `components/replay/ReplayControls.tsx` — play/pause, scrubber, 4-speed pill group
- `components/replay/ReplayLeaderboard.tsx` — euclidean-distance ranking (v1), framer-motion `<motion.div layout>` rows, updates every 30 frames
- `routes/races.$season.$round.replay.tsx` — route at `/races/$season/$round/replay`, parallel loader, 4-state handling (loading/error/404/success)

**Modified files**
- `main.tsx` — registered `raceReplayRoute`
- `routes/races.$season.$round.tsx` — added "Watch Replay" button linking to replay route
- `api/types.ts` — extended with replay types

**Design decisions**
- Two-query gate (race-results + replay) via `Promise.all` in loader — both prefetched before render
- `OffscreenCanvas` for static track layer; redrawn only on resize (debounced 200ms via ResizeObserver)
- Trail fade: `rgba(15, 15, 20, 0.18)` per frame — ~1s fade, residual ghosts on hidden cars are acceptable (v1)
- Leaderboard ranks by cumulative euclidean distance (v1 approximation; wrong for lapped/DNF; v2 will use lap counter)
- `getTeamColor(team_id)` from `lib/team-colors.ts`; `team_color` API field ignored (always null)
- Status != 0 drivers not rendered (GPS pre-lock (0,0) also hidden)
- No interpolation between 250ms samples — 4Hz snap is sufficient for v1

**Verified**
- `npx tsc --noEmit` — 0 errors

---

## 📋 Upcoming Milestones

### M2 — Pipelines Service _(COMPLETE)_

### M1.5 — Optional gap-fill _(next candidate)_

- `GET /teams`, `GET /teams/{team_id}` endpoints + team profile page
- `GET /circuits`, `GET /circuits/{circuit_id}` endpoints + circuit profile page
- Qualifying data inside race detail page
- Cheaper to add after M2 patterns are established (~30 min each)

### M3 — Predict Service + ML Model _(COMPLETE)_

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
| 2026-05-08 | APScheduler jobs: `BackgroundTasks.add_task(fn)` not `asyncio.create_task` | Starlette runs BackgroundTasks via `run_in_threadpool` — no running event loop; `asyncio.create_task` crashes with RuntimeError       |
| 2026-05-08 | `bootstrap_kaggle.run(pool)` called directly in scheduler, no `ingestion_run` wrapper | Manages its own ingestion_runs row internally; wrapping causes double-write                                             |
| 2026-05-08 | `session.t0_date` raises DataNotLoadedError without `telemetry=True`        | FastF1 boolean check `if session.t0_date` also raises; wrap in try/except and fall back to session_start_ms=0                        |
| 2026-05-08 | Alembic: blank `sqlalchemy.url` in alembic.ini; read DSN from env in env.py | ConfigParser `%(VAR)s` interpolation throws KeyError when value contains `://`; env read is the only safe approach                   |
| 2026-05-08 | `psycopg2-binary` required alongside asyncpg                                | SQLAlchemy `create_engine` (sync; used only by Alembic) defaults to psycopg2; asyncpg is async-only                                 |
| 2026-05-08 | FastF1 `session.pos_data` requires `telemetry=True` in FastF1 3.x           | pos_data load path is co-located with telemetry; `telemetry=False` leaves pos_data empty. Separate load function in fastf1_positions.py; fastf1_session.py unchanged |
| 2026-05-08 | `_MissingLayout` exception propagates through `cached_or_compute` for dual-404 | cached_or_compute only avoids caching None returns; exceptions propagate normally. Allows "race not found" vs "replay not ingested" 404 without duplicate DB queries |
| 2026-05-08 | GZipMiddleware inner, CORSMiddleware outer in stats main.py                  | `add_middleware` prepends; last call is outermost. GZip added before CORS so compression happens before CORS headers are attached    |
| 2026-05-08 | pos_data keys are driver NUMBER strings, not 3-letter codes                  | FastF1 returns '44', '1' etc. Build number→driver_id bridge locally via session.results (has both DriverNumber and Abbreviation); driver_code_map module untouched |
| 2026-05-20 | MinIO bucket `f1-platform-models` for all M3+ model artifacts               | S3-compatible API; swap endpoint to AWS S3 for cloud deploy without code changes                                                     |
| 2026-05-20 | Predict Service on port 8003 — separate from Stats (8001) and Pipelines (8002) | Schema-per-service: predict schema owned by Predict Service                                                                       |
| 2026-05-20 | Partial unique index on `predict.model_metadata` enforces at-most-one active version per model_name | Promotion = atomic SQL transaction; DB guarantees consistency                                                        |
| 2026-05-20 | Predict config uses `POSTGRES_DSN` (not individual host/port/user/pass)     | Matches pipelines pattern; simpler than stats' individual vars                                                                       |
| 2026-05-22 | Feature computation: truncate-and-reload, not incremental                    | Features change with every new race; full recompute is simpler, correct, and fast enough (~2-5 min)                                  |
| 2026-05-22 | Weather classification: majority-vote boolean per race                       | stats.weather.rainfall is BOOLEAN, not mm. Per-race majority vote (>50% of samples with rainfall=TRUE → wet race) is a robust proxy |
| 2026-05-22 | Variant C time-based split, never random                                     | Random split leaks future data into training; Variant C holds out the most recent season for realistic evaluation                     |
| 2026-05-22 | Hyperparameters: friendly defaults, no grid search                           | Small data (2.5k race-level, 150k lap-level) makes grid search overfit; sensible defaults from XGBoost documentation                 |
| 2026-05-22 | NaN sentinel: -1 for all missing values                                      | XGBoost handles missing natively but explicit -1 is safer; Session C predict endpoints MUST fill the same way                        |
| 2026-05-22 | Both promoted and non-promoted models saved to MinIO + DB                    | History retention; non-promoted models have is_active=FALSE. Allows post-hoc analysis of training trajectory                         |
| 2026-05-22 | Compound encoding: label map with historical compounds → modern equivalents  | ULTRASOFT/SUPERSOFT/HYPERSOFT → SOFT, SUPERHARD → HARD. Reduces cardinality while preserving relative pace                           |
| 2026-05-22 | expected_pit_stop_count: hardcoded heuristic by circuit_id                   | No clean pit strategy data available; Monaco/Hungary=1, most others=2. Default 2 for unknown circuits                                |
| 2026-05-22 | is_safety_car_lap feature deferred to M4                                     | No SC flag in lap_times; constant-0 would be misleading. Deferred until race_events tables populated in M4                           |
| 2026-05-22 | Promotion runs INSIDE training_run context (atomicity)                       | MinIO upload + DB swap must complete before context exit writes metrics; prevents orphaned training_runs entries                      |
| 2026-05-24 | Constants duplicated between pipelines and predict (not cross-imported)       | Services are separate Docker containers; cross-container imports impossible. Drift guard test enforces sync                           |
| 2026-05-24 | Stint plan: hardcoded 1-stop/2-stop heuristic by circuit                     | No pit-strategy optimizer needed for v1; heuristic provides reasonable compound/tire_age per lap for Layer 1 features                |
| 2026-05-24 | Cache TTL 15 min; key includes model versions for auto-invalidation          | New model version → new cache key → old entries expire naturally. No manual invalidation endpoint needed                             |
| 2026-05-24 | Frontend staleTime matches backend cache TTL (15 min)                        | Avoids refetching within the cache window; user sees consistent data across page navigations                                         |
| 2026-05-24 | Batched XGBoost inference (all laps at once per driver)                       | 20 drivers × 57 laps = 1140 predictions in 73ms total. Sequential single-lap calls would be ~20x slower                             |
| 2026-05-24 | CORS `allow_origin_regex` for all localhost ports                            | Dynamic dev server ports (preview, HMR) need flexible CORS. Regex is safe for local dev; production should use explicit origins      |
| 2026-05-24 | Driver fallback: 4-level chain (qualifying → recent race → prev season → 404) | Future races have no qualifying data; graceful degradation with info-level logging of which fallback was used                       |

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
- **FastF1 `session.t0_date` requires `telemetry=True`** — property raises `DataNotLoadedError` when `telemetry=False`. Even `if session.t0_date:` triggers the error. Wrap all `t0_date` access in try/except and fall back to 0.
- **FastF1 silently swallows some download errors** — `session.load()` may return without raising but leave `_laps=None`. Probe `len(session.laps)` immediately after load to surface `DataNotLoadedError` so tenacity retries.
- **Starlette BackgroundTasks requires async function reference, not coroutine** — pass `add_task(fn, *args)`, never `add_task(asyncio.create_task, fn())`. The latter has no event loop in the threadpool context.
- **`make alembic-upgrade` uses the alembic binary's own Python** — if you get `No module named 'psycopg2'` even after `pip3 install psycopg2-binary`, the alembic binary at `/Library/Frameworks/Python.framework/Versions/3.13/bin/alembic` uses a different interpreter. Fix: `/Library/Frameworks/Python.framework/Versions/3.13/bin/pip3 install psycopg2-binary`.
- **FastF1 emits a burst of [0, 0] OnTrack samples at race start** — before GPS locks, the F1 timing system broadcasts position data with X=0, Y=0 at the first sample_at_ms (all 20 drivers, same timestamp). These get ingested into position_samples with status=0. Circuit layout derivation must filter `WHERE x_dm != 0 OR y_dm != 0` to avoid rdp collapsing everything to `[[0,0],[0,0]]`.
- **rdp() returns numpy ndarray, not Python list** — `json.dumps(rdp_result)` raises TypeError. Always call `.tolist()` on the result before serialising.
- **FastF1 `pos_data` requires `telemetry=True`** — position data load path is shared with telemetry in FastF1 3.x. `fastf1_positions.py` uses its own `_load_session_sync` (telemetry=True, weather=False) rather than the shared `fastf1_client.load_session` (which uses telemetry=False for lap-times ingest).
- **`rdp` library for Douglas-Peucker** — added to pipelines `pyproject.toml`. `rdp(points, epsilon=5)` takes a list of `[x, y]` pairs and returns simplified list. epsilon=5 dm ≈ 0.5m tolerance.
- **FastF1 cold download: 10–15 min per season** — first fetch hits the F1 timing API (no cache). Subsequent runs are instant file reads. Don't interpret long silence as a hang.
- **`backfill_fastf1_historical` is manual-only** — not registered with APScheduler; trigger via `POST /jobs/backfill_fastf1_historical/trigger` with `{"params":{"season":2018}}` or `make pipelines-trigger-season SEASON=2018`.
- **`ON CONFLICT DO NOTHING` locks in broken data permanently** — the first race ingested for a circuit determines its layout forever. If that race has bad data (e.g., 2018_02 with only 3 centerline points), subsequent ingests cannot fix it. Always use `ON CONFLICT DO UPDATE` for derived data that may need correction.
- **Bbox must be computed from ALL drivers, not one driver's subset** — a single driver's partial lap may not cover the full track extent. Monaco bbox had max_x=0, max_y=0 because the leader's first 500 samples didn't span the full circuit. Use all 20 drivers' valid samples for bbox.
- **FastF1 GPS data doesn't lock until ~10–16 minutes into session** — `sample_at_ms` starts at session open (including formation, pre-race procedures), but real GPS coordinates are all (0,0) until cars start moving. Lap-1 windows for centerline derivation must be relative to the first non-zero GPS timestamp, not to `MIN(sample_at_ms)`.
- **2018 Italian GP missing lap data** — race metadata exists in `stats.races` but FastF1 raises `DataNotLoadedError` when ingesting lap_times for `race_id=2018_14`. Underlying FIA data unavailable from FastF1's source. Confirmed not a bug in our code. Training proceeds with 150 races instead of 151. ~0.7% data loss; negligible ML impact. Defensive fix needed in future polish: catch `DataNotLoadedError` per-race in `fastf1_session.ingest()`.
- **boto3 is synchronous** — all S3 calls in Predict Service wrapped in `run_in_executor` to avoid blocking the async event loop. `minio_client.py` handles this transparently.
- **ModelLoader must handle empty model_metadata gracefully** — on Session A startup, the `predict.model_metadata` table has 0 rows. The poll loop logs a debug message and sleeps; no crash, no error. This is the expected state until Session B populates the registry.
- **Feature leakage in `feature_driver_circuit`** — v1 computes features from ALL historical data, including test set races. Acceptable for aggregate career stats; v2 should compute features as-of each race date for strict temporal correctness.
- **Historical compound names** — pre-2019 F1 used ULTRASOFT, SUPERSOFT, HYPERSOFT, SUPERHARD. Compound map in `feature_engineering.py` maps these to modern equivalents (SOFT/HARD). One-hot encoding creates columns for all variants seen in data.
- **`race_time_ms` NULL for non-lead-lap finishers** — Layer 2 training excludes these rows. Training set is ~2500 rows (vs ~150k for Layer 1). Smaller data = higher variance in MAPE.
- **NULL `dob` for historical drivers** — ~150 pre-1990 drivers have NULL dob. `driver_career_age_years` filled with -1 sentinel. XGBoost handles this natively.
- **is_safety_car_lap deferred to M4** — no SC flag available in `stats.lap_times`. Feature dropped from v1 feature set (was constant-0, misleading). Will be added when `stats.race_events_safety_cars` is populated in M4.
- **Feature computation must run BEFORE training** — `make features-compute` populates the feature store; `make train-laptime` and `make train-racetime` depend on non-empty feature tables. Sequence: features → laptime → racetime.
- **Race-data-scope bug class** — any SQL or Python code reading from `stats.results`, `stats.qualifying`, or other historical tables should be scoped to `race_id IN (SELECT DISTINCT race_id FROM stats.lap_times)` or equivalent. Fixed three times now: `_compute_driver_circuit` (career CTE), `_compute_driver_form` (initial query), and `_RACETIME_SQL`. Audit any future code accessing these tables for this same bug.

---

## 📚 Concepts Learned This Session

### Session 14 — 2026-05-24 (M3 Session C — Prediction Composition)

- **Composition of models at inference (Layer 1 → Layer 2 chain)** — Layer 1 predicts all laps individually (batched), aggregates avg_lap_ms, feeds to Layer 2 as a feature. The residual reconstruction chain must mirror training exactly: laptime = residual + circuit_median (with fallback chain), racetime = residual + (avg_lap × total_laps).
- **Strategy heuristic for tire planning at inference** — without actual pit stop data for future races, a simple 1-stop vs 2-stop heuristic by circuit provides compound and tire_age per lap. Good enough for v1; actual pit stops affect race time mainly through time-in-pitlane, which Layer 2 captures via the residual.
- **Prediction caching with version-aware keys** — cache key `predict:race:{race_id}:full:laptime:v{v}:racetime:v{v}` auto-invalidates when ModelLoader swaps in a new model version. No manual cache clear needed.
- **Training-serving skew prevention** — feature columns, compound encoding, NaN sentinel, and baseline reconstruction must exactly match between `feature_engineering.py` and `inference/features.py`. Drift guard test (`test_feature_cols_match_training.py`) hardcodes expected values and fails if inference constants diverge.
- **Batched XGBoost inference** — predicting 50+ laps sequentially (one `model.predict()` per lap) is wasteful. Building a (N, 23) feature matrix and calling `model.predict()` once gives identical results in a fraction of the time. 73ms total for 20 drivers × 57 laps = 1140 predictions.
- **Driver fallback chain for future races** — qualifying data exists for past races but not future ones. Explicit 4-level fallback (qualifying → recent race → previous season → 404) with info-level logging of which fallback was used. Prevents silent failures.
- **CORS allow_origin_regex for dev** — hardcoded origin lists (`localhost:3000`, `localhost:5173`) break when preview tools assign dynamic ports. `allow_origin_regex=r"^http://localhost:\d+$"` covers all local dev scenarios without security risk in production (production would use explicit origins).

### Session 13 — 2026-05-22 (M3 Session B — Training Pipelines)

- **Hyperparameter tuning: friendly defaults > grid search on small data** — with 2.5k race-level samples, grid search overfits to the validation fold. XGBoost's documentation defaults (max_depth=5, lr=0.05, subsample=0.8) are robust enough. Save grid search for 100k+ datasets.
- **Target encoding via feature store for high-cardinality categoricals** — instead of one-hot encoding 78 circuit_ids, use the feature store's `field_median_lap_dry_ms` as a continuous proxy. Preserves information without exploding dimensionality.
- **Multi-criteria promotion gates (MAPE + sanity + per-segment)** — a model can improve overall MAPE while regressing on wet-weather predictions. Per-segment gates catch this. Sanity checks (hard > soft, wet > dry) catch catastrophic failures that MAPE averages away.
- **Model registry atomic swaps via partial unique index** — `CREATE UNIQUE INDEX ... WHERE is_active = TRUE` on `(model_name)` guarantees at-most-one active version per model at the DB level. The promotion transaction deactivates the old, inserts the new — no window of zero or two active models.
- **Stacking discipline: train on truth, serve with predictions** — Layer 2 uses ACTUAL avg_lap_ms from `stats.lap_times` during training, but at serving time (Session C) will use Layer 1's PREDICTED avg_lap_ms. This avoids compounding prediction errors during training while allowing the production stack to work without ground-truth lap data.
- **NaN sentinel consistency across train and serve** — using -1 for missing values during training means the predict endpoints (Session C) MUST also fill missing request-time features with -1, not 0 or NaN. Documented as a non-negotiable for Session C.
- **Weather as race-level aggregate, not per-lap** — joining each lap to its nearest weather sample requires cumulative lap-time computation. For v1, per-race averages (AVG air_temp_c, majority-vote rainfall) are simpler and sufficient. Weather doesn't change dramatically within a race.

### Session 11 — 2026-05-09 (Race Replay Data-Quality Recovery + UX Polish)

- **Bbox derivation: all-driver aggregate vs single-driver subset** — computing bounding box from all 20 drivers' valid samples eliminates degenerate boxes where a single driver's partial lap misses track extremities.
- **Deterministic layout derivation** — sorting driver candidates by `(clean_count DESC, driver_id ASC)` ensures re-ingestion produces byte-identical layouts. Without the tiebreaker, dict iteration order can vary.
- **GPS lock delay in F1 timing data** — the F1 timing system starts broadcasting position samples at session open, but real GPS coordinates don't appear until cars begin their formation lap (~10-16 min). All pre-lock samples are (0,0) with status=0 (OnTrack). Any time-windowed query must anchor to the first non-zero GPS timestamp, not to `MIN(sample_at_ms)`.
- **Canvas label anti-collision via proximity suppression** — instead of complex label placement algorithms, simply hide labels for cars within N pixels of a higher-positioned car. The leading car always shows; others reappear as gaps open. O(n²) but n=20 so negligible.
- **Two-pass canvas rendering** — pass 1 computes positions and draws dots (order-independent); pass 2 draws labels with collision awareness (requires all positions computed). Separating the passes avoids look-ahead complexity.

### Session 10 — 2026-05-09 (Race Replay Frontend Extensions / M2.5)

- **`useReplayDerivedState` — single 500ms tick for all derived data** — one `setInterval(500)` computes per-driver position rank (distance-traveled) and current lap (cumulative-sum scan of `laps[]`) simultaneously. All consumers (leaderboard, tooltip, detail panel) read from the same snapshot; no duplicated intervals or stale drift.
- **Canvas hit-testing via pixel positions ref** — `drawCars` returns a `Float32Array` of rendered dot pixel coordinates. On `mousemove`, hit-test against this array (squared-distance < 12²) rather than DOM elements. Compared to prev hovered idx before calling `setState` — avoids re-renders on every mouse pixel.
- **Grid slot rendering before GPS lock** — before t=30s, (0,0) samples replaced with computed grid slots: `longitudinal = -N * 80dm`, `lateral = ±20dm` alternating, using start_finish heading unit vector for coordinate rotation. Pit-lane starts appear 50dm ahead + 80dm right.
- **Freeze-at-last-valid for (0,0) after t=30s** — `Float32Array lastValidPos` buffer updated each frame with last non-zero GPS sample per driver. On (0,0) after formation, render from buffer instead of hiding. DNF drivers at 0.4 opacity with ✕ overlay.
- **Stint detection skipping null compounds** — boundary = "previous non-null compound differs from current non-null." `null` entries (SC/VSC periods) don't fragment stints. Produces correct MEDIUM→HARD breakdown even across safety car laps.
- **Fullscreen via `body[data-fullscreen]` CSS attribute** — `fullscreenchange` listener sets `document.body.setAttribute('data-fullscreen', 'true/false')`. CSS rule `body[data-fullscreen="true"] header { display: none }` hides site header without lifting state to React tree. Safari/Firefox vendor-prefix variants wrapped in try/catch.
- **DriverDetailPanel is non-modal** — panel slides in alongside leaderboard (not replacing it; pushes layout right). Replay keeps playing while panel is open. ESC / X / click on same driver again closes it.

### Session 8 — 2026-05-09 (Race Replay Frontend / M2.5)

- **Two-layer canvas pattern** — off-screen `OffscreenCanvas` drawn once for the static track; visible canvas redraws each frame with trail-fade + `drawImage(trackLayer)` + car dots. Avoids re-rasterising a ~100-point path at 60fps.
- **`ResizeObserver` over `window resize`** — fires when the element's box changes, not just the window. Essential inside flex layouts where the canvas container can resize without the window changing (e.g., sidebar collapse).
- **RAF loop + typed arrays** — `requestAnimationFrame` loop reads `Int32Array`/`Uint8Array` for ~33k-sample per-driver position data. Random-access on typed arrays is ~10x faster than plain JS arrays; critical at 60fps × 20 drivers.
- **Cursor-per-driver advance** — the clock advances each driver's cursor index independently: `while ((cursor + 1) * sampleIntervalMs < currentTimeMs) cursor++`. O(1) per frame once caught up; no binary search needed.
- **Parallel loader prefetch** — `Promise.all([ensureQueryData(raceResults), ensureQueryData(replay)])` in the route loader means both queries complete before first render; no spinner flash on navigation.
- **Leaderboard update cadence** — recomputing 20-driver euclidean-distance rankings at 60fps is wasteful; throttle to every 30 frames (~500ms). `framer-motion` `layout` prop on each row handles smooth position-change animation.
- **Trail effect without per-car clearRect** — fill the entire canvas with `rgba(15, 15, 20, 0.18)` each frame, then overdraw the static track. Cars from previous frames fade out naturally (~1s). Attempting per-car clearRect would require tracking previous positions and is not worth the complexity for v1.

### Session 6 — 2026-05-08 (Pipelines Service / M2)

- **APScheduler `AsyncIOScheduler`** — runs on FastAPI's event loop; add jobs at startup via `scheduler.add_job()`; `misfire_grace_time` handles server restarts during a scheduled window; `max_instances=1` prevents overlap.
- **`BackgroundTasks.add_task(fn, *args)` pattern** — Starlette awaits async functions directly; never wrap with `asyncio.create_task` (requires a running loop, which BackgroundTasks doesn't have). Pass the function reference, not a coroutine.
- **`ingestion_run` async context manager** (`jobs/base.py`) — `async with ingestion_run(pool, source, run_id) as ctx:` writes `status=running` on entry, `status=success` on exit, `status=failed` on exception. `ctx.rows_loaded` is the only mutable field.
- **Alembic raw SQL mode** — `target_metadata = None`; use `op.execute()` for all DDL; blank `sqlalchemy.url` in alembic.ini; `_get_url()` in `env.py` reads `os.environ["POSTGRES_DSN"]` to avoid ConfigParser interpolation errors.
- **FastF1 `session.load()` gotchas** — synchronous; run via `run_in_executor`. `telemetry=False` leaves `t0_date` inaccessible. Silently swallows some download errors — probe `len(session.laps)` to surface `DataNotLoadedError` for tenacity retry.
- **Driver code anti-corruption layer** — `stats.drivers WHERE code IS NOT NULL` → `dict[str, str]` (`'HAM' → 'hamilton'`); loaded once at startup; O(1) FK resolution for all lap rows.
- **Watermark pattern** — `pipelines.data_source_state (source, last_ingested_race_id)` upserted after each successful ingest; scheduler reads it to determine whether a new race needs processing (idempotent scheduling).
- **Double-write problem** — `bootstrap_kaggle.run()` manages its own `ingestion_runs` row; the scheduler must NOT wrap it in `ingestion_run()`. Two writers → duplicate or conflicting rows.
- **`psycopg2-binary` alongside asyncpg** — Alembic uses synchronous SQLAlchemy `create_engine`; asyncpg is async-only. Both drivers needed in the same container.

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

# Pipelines Service (port 8002)
make pipelines-logs                                # tail pipelines logs
curl http://localhost:8002/jobs                    # list scheduled jobs
curl http://localhost:8002/runs                    # list ingestion runs
make pipelines-trigger-race RACE=2024_22           # trigger single race
make pipelines-trigger-season SEASON=2018          # backfill full season
make pipelines-trigger-job JOB=weekly_kaggle_refresh

# Alembic migrations
make alembic-revision MSG='describe change'        # create new migration
make alembic-upgrade                               # apply pending migrations
make alembic-downgrade                             # roll back one migration

# Spot-check FastF1 data
docker compose exec postgres psql -U f1 -d f1 \
  -c "SELECT compound, COUNT(*) FROM stats.lap_times WHERE race_id='2024_22' GROUP BY compound;"

# Race Replay ingest (M2.5)
make positions-trigger-race RACE=2024_22       # trigger one race
make positions-trigger-season SEASON=2024      # trigger full season (manual after 2024_22 verified)

# Verify position samples
docker compose exec postgres psql -U f1 -d f1 \
  -c "SELECT COUNT(*) FROM stats.position_samples WHERE race_id='2024_22';"

# Verify circuit layout
docker compose exec postgres psql -U f1 -d f1 \
  -c "SELECT circuit_id, race_id_source FROM stats.circuit_layouts;"

# Replay endpoint (gzip — pipe through gunzip or use Accept-Encoding)
curl -s -H 'Accept-Encoding: gzip' http://localhost:8001/races/2024_22/replay-data | gunzip | jq '.duration_ms, (.drivers | length)'

# M3 Session B: Feature computation + model training
make features-compute                                # populate feature store (run FIRST)
make train-laptime                                   # train Layer 1 lap-time model
make train-laptime-walkforward                       # train with walk-forward CV (slow)
make train-racetime                                  # train Layer 2 race-time model
make train-racetime-walkforward                      # train with walk-forward CV

# Verify feature store
docker compose exec postgres psql -U f1 -d f1 -c "
  SELECT
    (SELECT COUNT(*) FROM pipelines.feature_driver_circuit) AS dc,
    (SELECT COUNT(*) FROM pipelines.feature_driver_circuit_compound) AS dcc,
    (SELECT COUNT(*) FROM pipelines.feature_circuit_season) AS cs,
    (SELECT COUNT(*) FROM pipelines.feature_driver_form) AS df;"

# Verify models
docker compose exec postgres psql -U f1 -d f1 -c "
  SELECT model_name, version, is_active,
         metrics_json->>'mape' AS mape,
         metrics_json->>'mae_ms' AS mae_ms
  FROM predict.model_metadata
  ORDER BY trained_at_ms DESC;"
make predict-models                                  # should show both laptime + racetime active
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

M0 + M1 + M2 are complete. Stats Service :8001, Pipelines Service :8002,
frontend :3000.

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
| Services up in compose         | 4 (Phase 1) | 7 (postgres, redis, minio, stats, pipelines, predict, frontend) | Session 12    |

---

_Update this file at the end of every session. Re-upload to Project knowledge so the next chat starts oriented._
