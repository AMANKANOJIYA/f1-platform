-- =============================================================================
-- F1 Platform — Postgres Schema
-- =============================================================================
-- Generated: 2026-05-02 (M1)
-- Scope: Complete schema for M1 through M4. M1 active tables are populated by
--        the bootstrap loader. M2/M4 tables are created with NO ROWS.
--
-- Reading order:
--   1. Schemas + extensions
--   2. Reference tables: seasons, status_codes
--   3. Entity tables: drivers, teams, circuits
--   4. Spine table: races
--   5. M1 fact tables: results, qualifying
--   6. M2 reserved fact tables: lap_times, pit_stops
--   7. M1 verification + M4 reserved race events
--   8. pipelines schema: ingestion_runs
--
-- Conventions:
--   - Natural keys throughout (handbook §36); status_codes is an intentional
--     surrogate exception because Ergast's source uses it.
--   - All durations are integer ms (handbook §37). DATE/TIME for calendar
--     points. NUMERIC for points (no float precision issues).
--   - Schemas fully qualified at every reference site (handbook §38).
--   - FKs are explicitly indexed because Postgres does not auto-index them
--     (handbook §39 gotcha).
--   - All NULL columns are documented in their column comment.
--   - All CHECK constraints are domain-bounded sanity checks.
-- =============================================================================


-- =============================================================================
-- 1. SCHEMAS + EXTENSIONS
-- =============================================================================

CREATE SCHEMA IF NOT EXISTS stats;
CREATE SCHEMA IF NOT EXISTS pipelines;

CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- Defensive: prevent accidental table creation in stats/pipelines without
-- explicit qualification. Every CREATE TABLE in this file is fully qualified.
SET search_path = public;


-- =============================================================================
-- 2. REFERENCE TABLES — load first, no FKs out
-- =============================================================================

-- ---------------------------------------------------------------------------
-- stats.seasons
-- Master list of F1 championship seasons. Year IS the natural key.
-- ~76 rows (1950–2025). Loaded from: seasons.csv
-- ---------------------------------------------------------------------------
CREATE TABLE stats.seasons (
    season  INTEGER       PRIMARY KEY,
    url     VARCHAR(500),                                  -- Wikipedia link, preserve source

    CONSTRAINT seasons_year_sane CHECK (season >= 1950 AND season <= 2100)
);


-- ---------------------------------------------------------------------------
-- stats.status_codes
-- Normalized lookup for race-finish status (~140 codes: 'Finished', 'Engine',
-- '+1 Lap', etc.). Surrogate SMALLINT PK matches Ergast source — exception
-- to natural-keys-everywhere rule, justified by storage savings on results.
-- Loaded from: status.csv
-- ---------------------------------------------------------------------------
CREATE TABLE stats.status_codes (
    status_id    SMALLINT     PRIMARY KEY,
    status_text  VARCHAR(50)  NOT NULL UNIQUE              -- UNIQUE doubles as index for reverse lookup
);


-- =============================================================================
-- 3. ENTITY TABLES — drivers, teams, circuits
-- =============================================================================

-- ---------------------------------------------------------------------------
-- stats.drivers
-- All F1 drivers. Natural key driver_id matches Kaggle's driverRef.
-- ~860 rows. Loaded from: drivers.csv
-- ---------------------------------------------------------------------------
CREATE TABLE stats.drivers (
    driver_id         VARCHAR(20)   PRIMARY KEY,           -- 'hamilton', 'max_verstappen'
    forename          VARCHAR(50)   NOT NULL,
    surname           VARCHAR(50)   NOT NULL,
    dob               DATE,                                -- NULL for some old drivers (missing in source)
    nationality       VARCHAR(50),
    code              VARCHAR(3),                          -- 'HAM', 'VER' — NULL pre-2014 era
    permanent_number  SMALLINT,                            -- 1–99; NULL pre-2014 era
    url               VARCHAR(500),

    CONSTRAINT drivers_number_sane
        CHECK (permanent_number IS NULL OR (permanent_number BETWEEN 1 AND 99))
);


-- ---------------------------------------------------------------------------
-- stats.teams
-- F1 constructors / teams. Natural key team_id matches Kaggle's constructorRef.
-- (We rename "constructor" → "team" because that's how humans speak.)
-- ~210 rows. Loaded from: constructors.csv
-- ---------------------------------------------------------------------------
CREATE TABLE stats.teams (
    team_id      VARCHAR(30)   PRIMARY KEY,                -- 'mercedes', 'red_bull', 'ferrari'
    name         VARCHAR(100)  NOT NULL,                   -- 'Mercedes', 'Red Bull Racing'
    nationality  VARCHAR(50),
    url          VARCHAR(500)
);


-- ---------------------------------------------------------------------------
-- stats.circuits
-- All F1 circuits. Natural key circuit_id matches Kaggle's circuitRef.
-- Note: Kaggle uses 'lng' for longitude (Ergast API uses 'long'). We follow
-- Kaggle's naming since the loader reads from Kaggle CSVs.
-- ~80 rows. Loaded from: circuits.csv
-- ---------------------------------------------------------------------------
CREATE TABLE stats.circuits (
    circuit_id  VARCHAR(30)        PRIMARY KEY,            -- 'monaco', 'silverstone'
    name        VARCHAR(100)       NOT NULL,               -- 'Circuit de Monaco'
    location    VARCHAR(100),                              -- 'Monte Carlo' (city)
    country     VARCHAR(50),                               -- 'Monaco'
    lat         DOUBLE PRECISION,                          -- decimal degrees
    lng         DOUBLE PRECISION,                          -- decimal degrees (Kaggle naming)
    alt         INTEGER,                                   -- meters above sea level
    url         VARCHAR(500),

    CONSTRAINT circuits_lat_sane CHECK (lat IS NULL OR (lat BETWEEN -90  AND  90)),
    CONSTRAINT circuits_lng_sane CHECK (lng IS NULL OR (lng BETWEEN -180 AND 180))
);


-- =============================================================================
-- 4. SPINE TABLE — races
-- =============================================================================

-- ---------------------------------------------------------------------------
-- stats.races
-- Every F1 race ever. Spine of the schema — every fact table FKs here.
-- race_id is derived at load: f"{year}_{round:02d}" → '2024_05', '1950_01'
-- (zero-padded so they sort lexically).
-- ~1,150 rows. Loaded from: races.csv
-- ---------------------------------------------------------------------------
CREATE TABLE stats.races (
    race_id     VARCHAR(10)   PRIMARY KEY,                 -- '2024_05'
    season      INTEGER       NOT NULL,
    round       SMALLINT      NOT NULL,                    -- 1..30
    circuit_id  VARCHAR(30)   NOT NULL,
    name        VARCHAR(100)  NOT NULL,                    -- 'Monaco Grand Prix'
    race_date   DATE          NOT NULL,                    -- date of the race itself
    race_time   TIME,                                      -- start time UTC, NULL pre-internet era
    url         VARCHAR(500),

    -- Free practice / quali / sprint scheduling — populated for modern races,
    -- NULL for historical. Per "preserve everything" UI principle, all kept.
    fp1_date     DATE,
    fp1_time     TIME,
    fp2_date     DATE,
    fp2_time     TIME,
    fp3_date     DATE,
    fp3_time     TIME,
    quali_date   DATE,
    quali_time   TIME,
    sprint_date  DATE,
    sprint_time  TIME,

    -- (season, round) uniquely identifies a race. UNIQUE constraint doubles
    -- as the index for "list races in season X" (handbook §39).
    CONSTRAINT races_season_round_unique UNIQUE (season, round),

    CONSTRAINT races_round_sane CHECK (round BETWEEN 1 AND 30),

    CONSTRAINT races_season_fk
        FOREIGN KEY (season)     REFERENCES stats.seasons(season)
        ON DELETE RESTRICT  ON UPDATE CASCADE,
    CONSTRAINT races_circuit_fk
        FOREIGN KEY (circuit_id) REFERENCES stats.circuits(circuit_id)
        ON DELETE RESTRICT  ON UPDATE CASCADE
);


-- =============================================================================
-- 5. M1 FACT TABLES — results, qualifying (populated by bootstrap loader)
-- =============================================================================

-- ---------------------------------------------------------------------------
-- stats.results
-- Per-driver-per-race result. Core fact table.
-- Composite PK (race_id, driver_id) — no surrogate result_id.
-- ~26,000 rows. Loaded from: results.csv
--
-- NULL semantics deliberately encoded:
--   - position (SMALLINT NULL): NULL for not-classified (DNF/DSQ/etc).
--                               Pairs with position_text (always populated).
--   - position_text (NOT NULL): always populated; carries '1','2',...
--                               or 'R'/'D'/'E'/'W'/'F'/'N'. UI reads this.
--   - position_order (NOT NULL): Ergast's always-populated ordering integer.
--                                Used for sorting result tables.
-- ---------------------------------------------------------------------------
CREATE TABLE stats.results (
    race_id                VARCHAR(10)   NOT NULL,
    driver_id              VARCHAR(20)   NOT NULL,

    -- Team for THIS race (drivers can switch mid-season).
    team_id                VARCHAR(30)   NOT NULL,

    -- Car number that race (per-race; differs from drivers.permanent_number).
    car_number             SMALLINT,                       -- NULL pre-numbering era

    -- Starting grid: 0 = pit-lane start, 1+ = grid slot.
    grid                   SMALLINT      NOT NULL,

    -- Three position columns by design (see file header):
    position               SMALLINT,                       -- numeric finish; NULL when not classified
    position_text          VARCHAR(5)    NOT NULL,         -- categorical finish; always populated
    position_order         SMALLINT      NOT NULL,         -- ordering integer for sort

    status_id              SMALLINT      NOT NULL,         -- FK → status_codes
    laps_completed         SMALLINT      NOT NULL,

    -- Timing — RAW + PARSED pattern.
    -- time_text: source string verbatim ('+12.345', '+1 Lap', '1:23:45.678').
    -- race_time_ms: clean ms; populated only for lead-lap finishers (this is
    --   what Kaggle's `milliseconds` column gives us cleanly). Parsing the
    --   messy gap text into gap_to_winner_ms and laps_down is M2's job.
    time_text              VARCHAR(20),
    race_time_ms           BIGINT,

    -- Fastest lap — RAW + PARSED.
    fastest_lap            SMALLINT,                       -- lap number of fastest
    rank                   SMALLINT,                       -- rank of fastest (1 = race-fastest)
    fastest_lap_time_text  VARCHAR(15),                    -- '1:23.456' from source
    fastest_lap_time_ms    INTEGER,                        -- parsed ms (INT fine; lap times << 24 days)
    fastest_lap_speed_kmh  NUMERIC(7,3),                   -- avg speed of fastest lap, km/h

    points                 NUMERIC(4,1)  NOT NULL DEFAULT 0,  -- NUMERIC for fractional (0.5 in half-points races)

    CONSTRAINT results_pk PRIMARY KEY (race_id, driver_id),

    CONSTRAINT results_grid_sane             CHECK (grid >= 0 AND grid <= 50),
    CONSTRAINT results_position_sane         CHECK (position       IS NULL OR (position       BETWEEN 1 AND 50)),
    CONSTRAINT results_position_order_sane   CHECK (position_order BETWEEN 1 AND 50),
    CONSTRAINT results_points_nonneg         CHECK (points >= 0),
    CONSTRAINT results_laps_nonneg           CHECK (laps_completed >= 0),

    CONSTRAINT results_race_fk
        FOREIGN KEY (race_id)   REFERENCES stats.races(race_id)
        ON DELETE CASCADE   ON UPDATE CASCADE,
    CONSTRAINT results_driver_fk
        FOREIGN KEY (driver_id) REFERENCES stats.drivers(driver_id)
        ON DELETE RESTRICT  ON UPDATE CASCADE,
    CONSTRAINT results_team_fk
        FOREIGN KEY (team_id)   REFERENCES stats.teams(team_id)
        ON DELETE RESTRICT  ON UPDATE CASCADE,
    CONSTRAINT results_status_fk
        FOREIGN KEY (status_id) REFERENCES stats.status_codes(status_id)
        ON DELETE RESTRICT  ON UPDATE CASCADE
);

-- Explicit indexes (FKs not auto-indexed in Postgres — handbook §39 gotcha).
-- PK on (race_id, driver_id) already serves "results in this race".
CREATE INDEX idx_results_driver ON stats.results (driver_id);
CREATE INDEX idx_results_team   ON stats.results (team_id);
CREATE INDEX idx_results_status ON stats.results (status_id);


-- ---------------------------------------------------------------------------
-- stats.qualifying
-- Per-driver-per-race qualifying. Composite PK (race_id, driver_id).
-- Q1/Q2/Q3 are nullable: drivers eliminated in Q1 don't have Q2/Q3 times.
-- ~10,000 rows. Loaded from: qualifying.csv
-- ---------------------------------------------------------------------------
CREATE TABLE stats.qualifying (
    race_id     VARCHAR(10)   NOT NULL,
    driver_id   VARCHAR(20)   NOT NULL,
    team_id     VARCHAR(30)   NOT NULL,
    car_number  SMALLINT,
    position    SMALLINT,                                  -- final qualifying position; NULL if no time set

    -- Q1/Q2/Q3 — RAW + PARSED. Format 'M:SS.SSS'; loader parses to ms because
    -- qualifying format is consistent across history.
    q1_text     VARCHAR(15),
    q2_text     VARCHAR(15),
    q3_text     VARCHAR(15),
    q1_ms       INTEGER,
    q2_ms       INTEGER,
    q3_ms       INTEGER,

    CONSTRAINT qualifying_pk PRIMARY KEY (race_id, driver_id),

    CONSTRAINT qualifying_position_sane
        CHECK (position IS NULL OR (position BETWEEN 1 AND 50)),

    CONSTRAINT qualifying_race_fk
        FOREIGN KEY (race_id)   REFERENCES stats.races(race_id)
        ON DELETE CASCADE   ON UPDATE CASCADE,
    CONSTRAINT qualifying_driver_fk
        FOREIGN KEY (driver_id) REFERENCES stats.drivers(driver_id)
        ON DELETE RESTRICT  ON UPDATE CASCADE,
    CONSTRAINT qualifying_team_fk
        FOREIGN KEY (team_id)   REFERENCES stats.teams(team_id)
        ON DELETE RESTRICT  ON UPDATE CASCADE
);

CREATE INDEX idx_qualifying_driver ON stats.qualifying (driver_id);
CREATE INDEX idx_qualifying_team   ON stats.qualifying (team_id);


-- =============================================================================
-- 6. M2 RESERVED FACT TABLES — created now, populated in M2
-- =============================================================================

-- ---------------------------------------------------------------------------
-- stats.lap_times — RESERVED, populated in M2.
-- Composite PK (race_id, driver_id, lap). ~600k rows when populated.
-- Future: partition by season when row count justifies (handbook §40).
-- Loaded from: lap_times.csv (deferred to M2)
-- ---------------------------------------------------------------------------
CREATE TABLE stats.lap_times (
    race_id    VARCHAR(10)   NOT NULL,
    driver_id  VARCHAR(20)   NOT NULL,
    lap        SMALLINT      NOT NULL,
    position   SMALLINT,                                   -- running position at end of lap
    time_text  VARCHAR(15),                                -- '1:23.456' from source
    time_ms    INTEGER       NOT NULL,                     -- already in ms in source

    CONSTRAINT lap_times_pk PRIMARY KEY (race_id, driver_id, lap),

    CONSTRAINT lap_times_lap_sane    CHECK (lap     BETWEEN 1 AND 200),
    CONSTRAINT lap_times_ms_positive CHECK (time_ms > 0),

    CONSTRAINT lap_times_race_fk
        FOREIGN KEY (race_id)   REFERENCES stats.races(race_id)
        ON DELETE CASCADE   ON UPDATE CASCADE,
    CONSTRAINT lap_times_driver_fk
        FOREIGN KEY (driver_id) REFERENCES stats.drivers(driver_id)
        ON DELETE RESTRICT  ON UPDATE CASCADE
);

CREATE INDEX idx_lap_times_driver ON stats.lap_times (driver_id);


-- ---------------------------------------------------------------------------
-- stats.pit_stops — RESERVED, populated in M2 (basic) and used in M4.
-- Composite PK (race_id, driver_id, stop). ~12k rows when populated.
-- Loaded from: pit_stops.csv (deferred to M2)
-- ---------------------------------------------------------------------------
CREATE TABLE stats.pit_stops (
    race_id        VARCHAR(10)   NOT NULL,
    driver_id      VARCHAR(20)   NOT NULL,
    stop           SMALLINT      NOT NULL,                 -- nth pit stop in race
    lap            SMALLINT      NOT NULL,                 -- lap when stop occurred
    stop_time      TIME,                                   -- time-of-day of the stop
    duration_text  VARCHAR(15),                            -- '23.456' (formatted seconds)
    duration_ms    INTEGER       NOT NULL,                 -- already in ms in source

    CONSTRAINT pit_stops_pk PRIMARY KEY (race_id, driver_id, stop),

    CONSTRAINT pit_stops_stop_sane         CHECK (stop        BETWEEN 1 AND  20),
    CONSTRAINT pit_stops_lap_sane          CHECK (lap         BETWEEN 1 AND 200),
    CONSTRAINT pit_stops_duration_positive CHECK (duration_ms > 0),

    CONSTRAINT pit_stops_race_fk
        FOREIGN KEY (race_id)   REFERENCES stats.races(race_id)
        ON DELETE CASCADE   ON UPDATE CASCADE,
    CONSTRAINT pit_stops_driver_fk
        FOREIGN KEY (driver_id) REFERENCES stats.drivers(driver_id)
        ON DELETE RESTRICT  ON UPDATE CASCADE
);

CREATE INDEX idx_pit_stops_driver ON stats.pit_stops (driver_id);


-- =============================================================================
-- 7. M1 VERIFICATION + M4 RESERVED RACE EVENTS
-- =============================================================================

-- ---------------------------------------------------------------------------
-- stats.ergast_driver_standings_snapshot
-- Ergast's pre-computed driver standings — verification baseline only.
-- NOT a source of truth. Our system computes standings from results.
-- This snapshot is for reconciliation testing (echoes handbook §22 skew detection).
-- Loaded from: driver_standings.csv (in M1)
-- ---------------------------------------------------------------------------
CREATE TABLE stats.ergast_driver_standings_snapshot (
    race_id        VARCHAR(10)   NOT NULL,
    driver_id      VARCHAR(20)   NOT NULL,
    points         NUMERIC(6,1)  NOT NULL,
    position       SMALLINT,
    position_text  VARCHAR(5)    NOT NULL,
    wins           SMALLINT      NOT NULL DEFAULT 0,

    CONSTRAINT ergast_drv_standings_pk PRIMARY KEY (race_id, driver_id),

    CONSTRAINT ergast_drv_standings_race_fk
        FOREIGN KEY (race_id)   REFERENCES stats.races(race_id)
        ON DELETE CASCADE   ON UPDATE CASCADE,
    CONSTRAINT ergast_drv_standings_driver_fk
        FOREIGN KEY (driver_id) REFERENCES stats.drivers(driver_id)
        ON DELETE RESTRICT  ON UPDATE CASCADE
);


-- ---------------------------------------------------------------------------
-- stats.ergast_constructor_standings_snapshot
-- Same pattern for constructor (team) standings — verification baseline only.
-- Loaded from: constructor_standings.csv (in M1)
-- ---------------------------------------------------------------------------
CREATE TABLE stats.ergast_constructor_standings_snapshot (
    race_id        VARCHAR(10)   NOT NULL,
    team_id        VARCHAR(30)   NOT NULL,
    points         NUMERIC(6,1)  NOT NULL,
    position       SMALLINT,
    position_text  VARCHAR(5)    NOT NULL,
    wins           SMALLINT      NOT NULL DEFAULT 0,

    CONSTRAINT ergast_team_standings_pk PRIMARY KEY (race_id, team_id),

    CONSTRAINT ergast_team_standings_race_fk
        FOREIGN KEY (race_id) REFERENCES stats.races(race_id)
        ON DELETE CASCADE   ON UPDATE CASCADE,
    CONSTRAINT ergast_team_standings_team_fk
        FOREIGN KEY (team_id) REFERENCES stats.teams(team_id)
        ON DELETE RESTRICT  ON UPDATE CASCADE
);


-- ---------------------------------------------------------------------------
-- stats.race_events_red_flags — RESERVED, populated in M4.
-- Source CSV references races by free-text name; loader will resolve race_id
-- via fuzzy match, leaving NULL if match fails (preserve source either way).
-- Loaded from: red_flags.csv (deferred to M4)
-- ---------------------------------------------------------------------------
CREATE TABLE stats.race_events_red_flags (
    id              BIGSERIAL     PRIMARY KEY,             -- surrogate; source has no PK
    race_name_text  VARCHAR(100)  NOT NULL,                -- '2021 Italian Grand Prix' (verbatim)
    race_id         VARCHAR(10),                           -- resolved by loader; NULL if unmatched
    lap             SMALLINT,
    resumed         CHAR(1),                               -- Y/N/R/S from source
    incident        TEXT,
    excluded        TEXT,                                  -- comma-separated driver list

    CONSTRAINT red_flags_race_fk
        FOREIGN KEY (race_id) REFERENCES stats.races(race_id)
        ON DELETE SET NULL  ON UPDATE CASCADE
);


-- ---------------------------------------------------------------------------
-- stats.race_events_safety_cars — RESERVED, populated in M4.
-- Loaded from: safety_cars.csv (deferred to M4)
-- ---------------------------------------------------------------------------
CREATE TABLE stats.race_events_safety_cars (
    id              BIGSERIAL     PRIMARY KEY,
    race_name_text  VARCHAR(100)  NOT NULL,
    race_id         VARCHAR(10),
    cause           TEXT,
    deployed_lap    SMALLINT,
    retreated_lap   SMALLINT,
    full_laps       SMALLINT,

    CONSTRAINT safety_cars_race_fk
        FOREIGN KEY (race_id) REFERENCES stats.races(race_id)
        ON DELETE SET NULL  ON UPDATE CASCADE
);


-- ---------------------------------------------------------------------------
-- stats.race_events_vsc — RESERVED, populated in M4.
-- Source: virtual_safety_car_estimates.json maps race name → list of laps.
-- We flatten to one row per (race, lap).
-- Loaded from: virtual_safety_car_estimates.json (deferred to M4)
-- ---------------------------------------------------------------------------
CREATE TABLE stats.race_events_vsc (
    id              BIGSERIAL     PRIMARY KEY,
    race_name_text  VARCHAR(100)  NOT NULL,
    race_id         VARCHAR(10),
    lap             SMALLINT      NOT NULL,

    CONSTRAINT vsc_race_fk
        FOREIGN KEY (race_id) REFERENCES stats.races(race_id)
        ON DELETE SET NULL  ON UPDATE CASCADE
);


-- ---------------------------------------------------------------------------
-- stats.fatal_accidents_drivers — RESERVED, populated in M4.
-- Reference / historical content. driver_name is free text (not FK).
-- Loaded from: fatal_accidents_drivers.csv (deferred to M4)
-- ---------------------------------------------------------------------------
CREATE TABLE stats.fatal_accidents_drivers (
    id             BIGSERIAL     PRIMARY KEY,
    driver_name    VARCHAR(100)  NOT NULL,                 -- free text, not FK to drivers
    age            SMALLINT,
    accident_date  DATE,
    event          TEXT,
    car            TEXT,
    session        VARCHAR(50)                             -- 'Practice', 'Race', etc.
);


-- ---------------------------------------------------------------------------
-- stats.fatal_accidents_marshalls — RESERVED, populated in M4.
-- Loaded from: fatal_accidents_marshalls.csv (deferred to M4)
-- ---------------------------------------------------------------------------
CREATE TABLE stats.fatal_accidents_marshalls (
    id             BIGSERIAL     PRIMARY KEY,
    name           VARCHAR(100)  NOT NULL,
    age            SMALLINT,
    accident_date  DATE,
    event          TEXT
);


-- =============================================================================
-- 8. PIPELINES SCHEMA — observability backbone for all ingestion jobs
-- =============================================================================

-- ---------------------------------------------------------------------------
-- pipelines.ingestion_runs
-- Audit log for every ingestion job. Used by:
--   M1: bootstrap_kaggle.py
--   M2: FastF1 ingestion
--   M3: training data pipeline
-- One row per run. status: 'running' → 'success' | 'failed'.
-- run_id format (loader convention): f"{source}_{started_at_iso}"
--   e.g. 'kaggle_bootstrap_20260502T120000Z'
-- ---------------------------------------------------------------------------
CREATE TABLE pipelines.ingestion_runs (
    run_id           VARCHAR(80)   PRIMARY KEY,
    source           VARCHAR(40)   NOT NULL,               -- 'kaggle', 'fastf1', 'jolpica'
    status           VARCHAR(20)   NOT NULL,               -- 'running' | 'success' | 'failed'
    started_at_ms    BIGINT        NOT NULL,               -- unix epoch ms
    finished_at_ms   BIGINT,                               -- NULL while running
    rows_loaded      INTEGER,                              -- NULL until finished
    error_message    TEXT,                                 -- NULL on success

    CONSTRAINT ingestion_status_valid
        CHECK (status IN ('running', 'success', 'failed'))
);

-- DESC index supports "show me the most recent runs" — natural read pattern.
CREATE INDEX idx_ingestion_runs_started ON pipelines.ingestion_runs (started_at_ms DESC);


-- =============================================================================
-- END OF SCHEMA
-- =============================================================================
