"""
Bootstrap loader: downloads the TracingInsights/RaceData ZIP and populates the
M1 Postgres tables defined in infra/postgres/init.sql.

Run:
    cd services/pipelines
    pip install -e .
    python jobs/ingestion/bootstrap_kaggle.py

Prerequisites:
    - Postgres running (make up)
    - Schema applied: docker compose down -v && docker compose up -d
      (init.sql is mounted at /docker-entrypoint-initdb.d/01_init.sql)
"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time
import zipfile
from datetime import date, time as time_type
from pathlib import Path

import asyncpg
import httpx
import pandas as pd
from dotenv import load_dotenv
from loguru import logger

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
DATA_URL = "https://github.com/TracingInsights/RaceData/releases/latest/download/data.zip"
SOURCE_NAME = "kaggle_bootstrap"

# Every table the loader may write to, in the order we validate them.
EXPECTED_TABLES: list[tuple[str, str]] = [
    ("stats", "seasons"),
    ("stats", "status_codes"),
    ("stats", "circuits"),
    ("stats", "drivers"),
    ("stats", "teams"),
    ("stats", "races"),
    ("stats", "results"),
    ("stats", "qualifying"),
    ("stats", "lap_times"),
    ("stats", "pit_stops"),
    ("stats", "ergast_driver_standings_snapshot"),
    ("stats", "ergast_constructor_standings_snapshot"),
    ("stats", "race_events_red_flags"),
    ("stats", "race_events_safety_cars"),
    ("stats", "race_events_vsc"),
    ("stats", "fatal_accidents_drivers"),
    ("stats", "fatal_accidents_marshalls"),
    ("pipelines", "ingestion_runs"),
]

# CSV filenames we expect inside the ZIP (lowercase).  The file-listing step
# will surface any mismatches before loading begins.
EXPECTED_CSV_FILES = {
    "seasons",
    "status",
    "circuits",
    "drivers",
    "constructors",
    "races",
    "results",
    "qualifying",
    "driver_standings",
    "constructor_standings",
}


# ---------------------------------------------------------------------------
# Helper: lap-time string → integer milliseconds
# ---------------------------------------------------------------------------
def parse_lap_time_to_ms(value: str | None) -> int | None:
    """
    Parse a consistent lap/quali time string to integer milliseconds.

    Accepted formats:
      '1:23.456'  → 83_456 ms   (standard qualifying format)
      '83.456'    → 83_456 ms   (seconds only, rare)

    Returns None for empty, null, or unparseable input.

    This is the ONLY time-string parsing done in M1.  The messy 'time' column
    in results.csv ('+1 Lap', '+12.345') is intentionally left unparsed until M2.
    """
    if not value or not str(value).strip() or str(value).strip() in ("\\N", "NA", "nan"):
        return None
    s = str(value).strip()
    try:
        if ":" in s:
            minutes_str, rest = s.split(":", 1)
            total_ms = int(minutes_str) * 60_000 + round(float(rest) * 1000)
        else:
            total_ms = round(float(s) * 1000)
        return total_ms if total_ms > 0 else None
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------------
# Helper: build asyncpg DSN from env vars
# ---------------------------------------------------------------------------
def get_db_dsn() -> str:
    host = os.environ.get("POSTGRES_HOST", "localhost")
    port = os.environ.get("POSTGRES_PORT", "5432")
    user = os.environ["POSTGRES_USER"]
    password = os.environ["POSTGRES_PASSWORD"]
    db = os.environ["POSTGRES_DB"]
    return f"postgresql://{user}:{password}@{host}:{port}/{db}"


# ---------------------------------------------------------------------------
# Helper: null-safe coerce for pandas NA / NaN / "\\N"
# ---------------------------------------------------------------------------
def _str(val) -> str | None:
    if val is None or (isinstance(val, float) and val != val):
        return None
    s = str(val).strip()
    return None if s in ("", "\\N", "NA", "nan", "NaN") else s


def _int(val) -> int | None:
    s = _str(val)
    if s is None:
        return None
    try:
        return int(float(s))
    except (ValueError, TypeError):
        return None


def _float(val) -> float | None:
    s = _str(val)
    if s is None:
        return None
    try:
        return float(s)
    except (ValueError, TypeError):
        return None


def _date(val) -> date | None:
    """Return datetime.date or None.  asyncpg requires date objects for DATE columns."""
    s = _str(val)
    if s is None:
        return None
    try:
        return pd.to_datetime(s).date()
    except Exception:
        return None


def _time(val) -> time_type | None:
    """Return datetime.time or None.  asyncpg requires time objects for TIME columns."""
    s = _str(val)
    if s is None:
        return None
    try:
        return pd.to_datetime(s, format="%H:%M:%S").time()
    except Exception:
        try:
            return pd.to_datetime(s).time()
        except Exception:
            return None


# ---------------------------------------------------------------------------
# Schema validation — fail fast before any data load
# ---------------------------------------------------------------------------
async def validate_schema(conn: asyncpg.Connection, log) -> None:
    """
    Query pg_tables for all 17 expected stats.* and pipelines.* tables.
    Crashes with a clear message if any are absent, pointing at init.sql.

    Rationale: a missing table discovered mid-load produces a confusing FK
    error.  Catching it here produces a clear, actionable message.
    """
    log.info("Validating schema — checking for all expected tables in pg_tables")
    missing = []
    for schema, table in EXPECTED_TABLES:
        row = await conn.fetchrow(
            "SELECT 1 FROM pg_tables WHERE schemaname=$1 AND tablename=$2",
            schema,
            table,
        )
        if row is None:
            missing.append(f"{schema}.{table}")

    if missing:
        msg = (
            f"Schema validation failed — {len(missing)} table(s) not found: "
            + ", ".join(missing)
            + "\n\nFix: docker compose down -v && docker compose up -d\n"
            "(init.sql is mounted as /docker-entrypoint-initdb.d/01_init.sql)"
        )
        log.error(msg)
        raise RuntimeError(msg)

    log.info(f"Schema OK — all {len(EXPECTED_TABLES)} expected tables present")


# ---------------------------------------------------------------------------
# Download and extract
# ---------------------------------------------------------------------------
async def download_and_extract(tmp_dir: Path, log) -> Path:
    """
    Download data.zip to tmp_dir, extract it, log the full file listing so
    filename mismatches are caught before any loading begins.

    Returns the directory containing the extracted CSVs.

    Why tmp_dir on disk rather than in-memory ZipFile:
      pandas reads CSVs by file path naturally; on-disk files allow re-reading
      in retry scenarios; TemporaryDirectory auto-cleans on script exit.
      (Handbook §25 — the Extract step lands on disk so Transform+Load can
      retry independently.)
    """
    zip_path = tmp_dir / "data.zip"
    log.info(f"Downloading {DATA_URL}")

    async with httpx.AsyncClient(follow_redirects=True, timeout=120) as client:
        async with client.stream("GET", DATA_URL) as resp:
            resp.raise_for_status()
            total = int(resp.headers.get("content-length", 0))
            downloaded = 0
            with open(zip_path, "wb") as fh:
                async for chunk in resp.aiter_bytes(chunk_size=65_536):
                    fh.write(chunk)
                    downloaded += len(chunk)
            log.info(f"Downloaded {downloaded:,} bytes (expected {total:,})")

    extract_dir = tmp_dir / "extracted"
    extract_dir.mkdir()
    with zipfile.ZipFile(zip_path) as zf:
        names = zf.namelist()
        log.info(f"ZIP contains {len(names)} entries:")
        for name in sorted(names):
            log.info(f"  {name}")
        zf.extractall(extract_dir)

    # Verify expected CSVs are present, log any mismatches
    csv_files = {p.stem.lower(): p for p in extract_dir.rglob("*.csv")}
    log.info(f"CSV stems found: {sorted(csv_files.keys())}")

    missing_csvs = EXPECTED_CSV_FILES - set(csv_files.keys())
    if missing_csvs:
        log.warning(f"Expected CSV files not found: {sorted(missing_csvs)}")
        log.warning("Loader will fail if these are required.  Check ZIP contents above.")

    extra_csvs = set(csv_files.keys()) - EXPECTED_CSV_FILES
    if extra_csvs:
        log.info(f"Extra CSV files (not loaded in M1): {sorted(extra_csvs)}")

    return extract_dir


# ---------------------------------------------------------------------------
# ingestion_runs bookkeeping
# ---------------------------------------------------------------------------
async def insert_ingestion_run(
    conn: asyncpg.Connection, run_id: str, started_at_ms: int
) -> None:
    await conn.execute(
        """
        INSERT INTO pipelines.ingestion_runs
            (run_id, source, status, started_at_ms)
        VALUES ($1, $2, 'running', $3)
        ON CONFLICT (run_id) DO UPDATE SET
            status       = 'running',
            started_at_ms = EXCLUDED.started_at_ms,
            finished_at_ms = NULL,
            rows_loaded  = NULL,
            error_message = NULL
        """,
        run_id,
        SOURCE_NAME,
        started_at_ms,
    )


async def update_ingestion_run(
    conn: asyncpg.Connection,
    run_id: str,
    status: str,
    finished_at_ms: int,
    rows_loaded: int | None = None,
    error_message: str | None = None,
) -> None:
    await conn.execute(
        """
        UPDATE pipelines.ingestion_runs
        SET status         = $2,
            finished_at_ms = $3,
            rows_loaded    = $4,
            error_message  = $5
        WHERE run_id = $1
        """,
        run_id,
        status,
        finished_at_ms,
        rows_loaded,
        error_message,
    )


# ---------------------------------------------------------------------------
# Reference table loaders
# ---------------------------------------------------------------------------

async def load_seasons(conn: asyncpg.Connection, log, df: pd.DataFrame) -> int:
    """
    Loads stats.seasons from seasons.csv.
    ~76 rows (1950–present).

    ON CONFLICT target: season (INTEGER PK — the natural key IS the year).
    Re-runs silently update the Wikipedia URL if Ergast corrects it.
    """
    records = []
    for _, row in df.iterrows():
        season = _int(row.get("year"))
        if season is None:
            log.warning(f"Skipping seasons row with null year: {dict(row)}")
            continue
        records.append((season, _str(row.get("url"))))

    await conn.executemany(
        """
        INSERT INTO stats.seasons (season, url)
        VALUES ($1, $2)
        ON CONFLICT (season) DO UPDATE SET
            url = EXCLUDED.url
        """,
        records,
    )
    log.info(f"seasons: loaded {len(records)} rows")
    return len(records)


async def load_status_codes(
    conn: asyncpg.Connection, log, df: pd.DataFrame
) -> tuple[int, dict[int, int]]:
    """
    Loads stats.status_codes from status.csv.
    ~140 rows.

    status_id is the intentional surrogate-key exception: Ergast uses integer
    status IDs and our schema preserves them.  The lookup dict maps source
    integer → same integer (trivial here, but keeps the anti-corruption layer
    pattern consistent with all other reference tables).
    """
    records = []
    lookup: dict[int, int] = {}
    for _, row in df.iterrows():
        sid = _int(row.get("statusId"))
        text = _str(row.get("status"))
        if sid is None or text is None:
            log.warning(f"Skipping status row: {dict(row)}")
            continue
        records.append((sid, text))
        lookup[sid] = sid

    await conn.executemany(
        """
        INSERT INTO stats.status_codes (status_id, status_text)
        VALUES ($1, $2)
        ON CONFLICT (status_id) DO UPDATE SET
            status_text = EXCLUDED.status_text
        """,
        records,
    )
    log.info(f"status_codes: loaded {len(records)} rows")
    return len(records), lookup


async def load_circuits(
    conn: asyncpg.Connection, log, df: pd.DataFrame
) -> tuple[int, dict[int, str]]:
    """
    Loads stats.circuits from circuits.csv.
    ~80 rows.  Kaggle uses 'lng' (not 'long'); we follow Kaggle naming.

    Lookup maps Ergast integer circuitId → natural-key circuit_id string.
    """
    records = []
    lookup: dict[int, str] = {}
    for _, row in df.iterrows():
        src_id = _int(row.get("circuitId"))
        circuit_id = _str(row.get("circuitRef"))
        if src_id is None or circuit_id is None:
            log.warning(f"Skipping circuits row with null id/ref: {dict(row)}")
            continue
        records.append((
            circuit_id,
            _str(row.get("name")),
            _str(row.get("location")),
            _str(row.get("country")),
            _float(row.get("lat")),
            _float(row.get("lng")),
            _int(row.get("alt")),
            _str(row.get("url")),
        ))
        lookup[src_id] = circuit_id

    await conn.executemany(
        """
        INSERT INTO stats.circuits
            (circuit_id, name, location, country, lat, lng, alt, url)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
        ON CONFLICT (circuit_id) DO UPDATE SET
            name       = EXCLUDED.name,
            location   = EXCLUDED.location,
            country    = EXCLUDED.country,
            lat        = EXCLUDED.lat,
            lng        = EXCLUDED.lng,
            alt        = EXCLUDED.alt,
            url        = EXCLUDED.url
        """,
        records,
    )
    log.info(f"circuits: loaded {len(records)} rows")
    return len(records), lookup


async def load_drivers(
    conn: asyncpg.Connection, log, df: pd.DataFrame
) -> tuple[int, dict[int, str]]:
    """
    Loads stats.drivers from drivers.csv.
    ~860 rows.

    Lookup maps Ergast integer driverId → natural-key driver_id (driverRef).
    Some drivers have NULL dob, code, permanent_number, url — schema allows NULL.
    """
    records = []
    lookup: dict[int, str] = {}
    for _, row in df.iterrows():
        src_id = _int(row.get("driverId"))
        driver_id = _str(row.get("driverRef"))
        if src_id is None or driver_id is None:
            log.warning(f"Skipping drivers row with null id/ref: {dict(row)}")
            continue
        records.append((
            driver_id,
            _str(row.get("forename")),
            _str(row.get("surname")),
            _date(row.get("dob")),
            _str(row.get("nationality")),
            _str(row.get("code")),
            _int(row.get("number")),
            _str(row.get("url")),
        ))
        lookup[src_id] = driver_id

    await conn.executemany(
        """
        INSERT INTO stats.drivers
            (driver_id, forename, surname, dob, nationality, code, permanent_number, url)
        VALUES ($1, $2, $3, $4, $5, $6, $7, $8)
        ON CONFLICT (driver_id) DO UPDATE SET
            forename         = EXCLUDED.forename,
            surname          = EXCLUDED.surname,
            dob              = EXCLUDED.dob,
            nationality      = EXCLUDED.nationality,
            code             = EXCLUDED.code,
            permanent_number = EXCLUDED.permanent_number,
            url              = EXCLUDED.url
        """,
        records,
    )
    log.info(f"drivers: loaded {len(records)} rows")
    return len(records), lookup


async def load_teams(
    conn: asyncpg.Connection, log, df: pd.DataFrame
) -> tuple[int, dict[int, str]]:
    """
    Loads stats.teams from constructors.csv.
    ~210 rows.

    Lookup maps Ergast integer constructorId → natural-key team_id (constructorRef).
    """
    records = []
    lookup: dict[int, str] = {}
    for _, row in df.iterrows():
        src_id = _int(row.get("constructorId"))
        team_id = _str(row.get("constructorRef"))
        if src_id is None or team_id is None:
            log.warning(f"Skipping constructors row with null id/ref: {dict(row)}")
            continue
        records.append((
            team_id,
            _str(row.get("name")),
            _str(row.get("nationality")),
            _str(row.get("url")),
        ))
        lookup[src_id] = team_id

    await conn.executemany(
        """
        INSERT INTO stats.teams (team_id, name, nationality, url)
        VALUES ($1, $2, $3, $4)
        ON CONFLICT (team_id) DO UPDATE SET
            name        = EXCLUDED.name,
            nationality = EXCLUDED.nationality,
            url         = EXCLUDED.url
        """,
        records,
    )
    log.info(f"teams: loaded {len(records)} rows")
    return len(records), lookup


# ---------------------------------------------------------------------------
# Spine table: races
# ---------------------------------------------------------------------------

async def load_races(
    conn: asyncpg.Connection,
    log,
    df: pd.DataFrame,
    circuit_lookup: dict[int, str],
) -> tuple[int, dict[int, str]]:
    """
    Loads stats.races from races.csv.
    ~1,150 rows.

    race_id is derived: f"{year}_{round:02d}" — zero-padded so they sort
    lexically ('1950_01' < '2024_05').  This is the anti-corruption layer:
    Ergast's integer raceId never enters our schema.

    Lookup maps Ergast integer raceId → our race_id string.
    Fails with a clear error if circuitId not found in circuit_lookup
    (would indicate a data integrity issue in the source files).
    """
    records = []
    lookup: dict[int, str] = {}
    skipped = 0
    for _, row in df.iterrows():
        src_race_id = _int(row.get("raceId"))
        year = _int(row.get("year"))
        rnd = _int(row.get("round"))
        src_circuit_id = _int(row.get("circuitId"))

        if any(v is None for v in [src_race_id, year, rnd, src_circuit_id]):
            log.warning(f"Skipping races row with null required field: {dict(row)}")
            skipped += 1
            continue

        circuit_id = circuit_lookup.get(src_circuit_id)
        if circuit_id is None:
            log.warning(f"races row: circuitId={src_circuit_id} not in circuit_lookup — skipping raceId={src_race_id}")
            skipped += 1
            continue

        race_id = f"{year}_{rnd:02d}"
        records.append((
            race_id,
            year,
            rnd,
            circuit_id,
            _str(row.get("name")),
            _date(row.get("date")),
            _time(row.get("time")),
            _str(row.get("url")),
            _date(row.get("fp1_date")),
            _time(row.get("fp1_time")),
            _date(row.get("fp2_date")),
            _time(row.get("fp2_time")),
            _date(row.get("fp3_date")),
            _time(row.get("fp3_time")),
            _date(row.get("quali_date")),
            _time(row.get("quali_time")),
            _date(row.get("sprint_date")),
            _time(row.get("sprint_time")),
        ))
        lookup[src_race_id] = race_id

    await conn.executemany(
        """
        INSERT INTO stats.races
            (race_id, season, round, circuit_id, name, race_date, race_time, url,
             fp1_date, fp1_time, fp2_date, fp2_time, fp3_date, fp3_time,
             quali_date, quali_time, sprint_date, sprint_time)
        VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18)
        ON CONFLICT (race_id) DO UPDATE SET
            season      = EXCLUDED.season,
            round       = EXCLUDED.round,
            circuit_id  = EXCLUDED.circuit_id,
            name        = EXCLUDED.name,
            race_date   = EXCLUDED.race_date,
            race_time   = EXCLUDED.race_time,
            url         = EXCLUDED.url,
            fp1_date    = EXCLUDED.fp1_date,
            fp1_time    = EXCLUDED.fp1_time,
            fp2_date    = EXCLUDED.fp2_date,
            fp2_time    = EXCLUDED.fp2_time,
            fp3_date    = EXCLUDED.fp3_date,
            fp3_time    = EXCLUDED.fp3_time,
            quali_date  = EXCLUDED.quali_date,
            quali_time  = EXCLUDED.quali_time,
            sprint_date = EXCLUDED.sprint_date,
            sprint_time = EXCLUDED.sprint_time
        """,
        records,
    )
    if skipped:
        log.warning(f"races: skipped {skipped} rows (see warnings above)")
    log.info(f"races: loaded {len(records)} rows")
    return len(records), lookup


# ---------------------------------------------------------------------------
# Fact table: results
# ---------------------------------------------------------------------------

async def load_results(
    conn: asyncpg.Connection,
    log,
    df: pd.DataFrame,
    race_lookup: dict[int, str],
    driver_lookup: dict[int, str],
    team_lookup: dict[int, str],
    status_lookup: dict[int, int],
) -> int:
    """
    Loads stats.results from results.csv.
    ~26,000 rows.

    Anti-corruption layer in action: Ergast integer raceId/driverId/
    constructorId/statusId are translated to natural keys via lookup dicts
    built during reference table loading.  None of Ergast's surrogate integers
    reach the database (except status_id which is the deliberate exception).

    Constraint #4 (M1): time_text stored verbatim; gap_to_winner_ms and
    laps_down left NULL.  Constraint #4 also: race_time_ms populated only
    where Kaggle's 'milliseconds' column has a clean integer value.
    """
    records = []
    skipped = 0
    for _, row in df.iterrows():
        src_race_id  = _int(row.get("raceId"))
        src_driver_id = _int(row.get("driverId"))
        src_team_id  = _int(row.get("constructorId"))
        src_status_id = _int(row.get("statusId"))

        race_id   = race_lookup.get(src_race_id)
        driver_id = driver_lookup.get(src_driver_id)
        team_id   = team_lookup.get(src_team_id)
        status_id = status_lookup.get(src_status_id) if src_status_id is not None else None

        if any(v is None for v in [race_id, driver_id, team_id, status_id]):
            log.warning(
                f"results row skipped — unresolved FK: "
                f"raceId={src_race_id}→{race_id}, "
                f"driverId={src_driver_id}→{driver_id}, "
                f"constructorId={src_team_id}→{team_id}, "
                f"statusId={src_status_id}→{status_id}"
            )
            skipped += 1
            continue

        pos_text = _str(row.get("positionText")) or _str(row.get("positionOrder")) or "N"
        pos_order = _int(row.get("positionOrder"))
        if pos_order is None:
            log.warning(f"results row missing positionOrder — skipping: raceId={src_race_id}, driverId={src_driver_id}")
            skipped += 1
            continue

        # fastest lap time: consistent format '1:23.456' — parse to ms
        fl_time_text = _str(row.get("fastestLapTime"))
        fl_time_ms   = parse_lap_time_to_ms(fl_time_text)

        records.append((
            race_id,
            driver_id,
            team_id,
            _int(row.get("number")),
            _int(row.get("grid")) or 0,
            _int(row.get("position")),           # NULL for DNF/DSQ
            pos_text,
            pos_order,
            status_id,
            _int(row.get("laps")) or 0,
            _str(row.get("time")),               # raw text, NOT parsed (M2 job)
            _int(row.get("milliseconds")),        # clean ms for lead-lap finishers only
            _int(row.get("fastestLap")),
            _int(row.get("rank")),
            fl_time_text,
            fl_time_ms,
            _float(row.get("fastestLapSpeed")),
            _float(row.get("points")) or 0.0,
        ))

    await conn.executemany(
        """
        INSERT INTO stats.results (
            race_id, driver_id, team_id, car_number, grid,
            position, position_text, position_order,
            status_id, laps_completed,
            time_text, race_time_ms,
            fastest_lap, rank, fastest_lap_time_text, fastest_lap_time_ms,
            fastest_lap_speed_kmh, points
        )
        VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16,$17,$18)
        ON CONFLICT (race_id, driver_id) DO UPDATE SET
            team_id                = EXCLUDED.team_id,
            car_number             = EXCLUDED.car_number,
            grid                   = EXCLUDED.grid,
            position               = EXCLUDED.position,
            position_text          = EXCLUDED.position_text,
            position_order         = EXCLUDED.position_order,
            status_id              = EXCLUDED.status_id,
            laps_completed         = EXCLUDED.laps_completed,
            time_text              = EXCLUDED.time_text,
            race_time_ms           = EXCLUDED.race_time_ms,
            fastest_lap            = EXCLUDED.fastest_lap,
            rank                   = EXCLUDED.rank,
            fastest_lap_time_text  = EXCLUDED.fastest_lap_time_text,
            fastest_lap_time_ms    = EXCLUDED.fastest_lap_time_ms,
            fastest_lap_speed_kmh  = EXCLUDED.fastest_lap_speed_kmh,
            points                 = EXCLUDED.points
        """,
        records,
    )
    if skipped:
        log.warning(f"results: skipped {skipped} rows (see warnings above)")
    log.info(f"results: loaded {len(records)} rows")
    return len(records)


# ---------------------------------------------------------------------------
# Fact table: qualifying
# ---------------------------------------------------------------------------

async def load_qualifying(
    conn: asyncpg.Connection,
    log,
    df: pd.DataFrame,
    race_lookup: dict[int, str],
    driver_lookup: dict[int, str],
    team_lookup: dict[int, str],
) -> int:
    """
    Loads stats.qualifying from qualifying.csv.
    ~10,000 rows.

    Q1/Q2/Q3 are stored both as raw text AND parsed to ms (constraint #5).
    Format is consistent ('1:23.456') so this is safe to parse in M1.
    Drivers eliminated in Q1 have NULL q2/q3 text → q2_ms/q3_ms also NULL.
    """
    records = []
    skipped = 0
    for _, row in df.iterrows():
        src_race_id   = _int(row.get("raceId"))
        src_driver_id = _int(row.get("driverId"))
        src_team_id   = _int(row.get("constructorId"))

        race_id   = race_lookup.get(src_race_id)
        driver_id = driver_lookup.get(src_driver_id)
        team_id   = team_lookup.get(src_team_id)

        if any(v is None for v in [race_id, driver_id, team_id]):
            log.warning(
                f"qualifying row skipped — unresolved FK: "
                f"raceId={src_race_id}→{race_id}, "
                f"driverId={src_driver_id}→{driver_id}, "
                f"constructorId={src_team_id}→{team_id}"
            )
            skipped += 1
            continue

        q1_text = _str(row.get("q1"))
        q2_text = _str(row.get("q2"))
        q3_text = _str(row.get("q3"))

        records.append((
            race_id,
            driver_id,
            team_id,
            _int(row.get("number")),
            _int(row.get("position")),
            q1_text, q2_text, q3_text,
            parse_lap_time_to_ms(q1_text),
            parse_lap_time_to_ms(q2_text),
            parse_lap_time_to_ms(q3_text),
        ))

    await conn.executemany(
        """
        INSERT INTO stats.qualifying
            (race_id, driver_id, team_id, car_number, position,
             q1_text, q2_text, q3_text, q1_ms, q2_ms, q3_ms)
        VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11)
        ON CONFLICT (race_id, driver_id) DO UPDATE SET
            team_id    = EXCLUDED.team_id,
            car_number = EXCLUDED.car_number,
            position   = EXCLUDED.position,
            q1_text    = EXCLUDED.q1_text,
            q2_text    = EXCLUDED.q2_text,
            q3_text    = EXCLUDED.q3_text,
            q1_ms      = EXCLUDED.q1_ms,
            q2_ms      = EXCLUDED.q2_ms,
            q3_ms      = EXCLUDED.q3_ms
        """,
        records,
    )
    if skipped:
        log.warning(f"qualifying: skipped {skipped} rows (see warnings above)")
    log.info(f"qualifying: loaded {len(records)} rows")
    return len(records)


# ---------------------------------------------------------------------------
# Verification snapshots: Ergast standings
# ---------------------------------------------------------------------------

async def load_driver_standings(
    conn: asyncpg.Connection,
    log,
    df: pd.DataFrame,
    race_lookup: dict[int, str],
    driver_lookup: dict[int, str],
) -> int:
    """
    Loads stats.ergast_driver_standings_snapshot from driver_standings.csv.
    Verification baseline only — NOT the source of truth for standings.
    (See init.sql comment and progress.md reconciliation decision.)
    """
    records = []
    skipped = 0
    for _, row in df.iterrows():
        src_race_id   = _int(row.get("raceId"))
        src_driver_id = _int(row.get("driverId"))
        race_id   = race_lookup.get(src_race_id)
        driver_id = driver_lookup.get(src_driver_id)

        if race_id is None or driver_id is None:
            skipped += 1
            continue

        pos_text = _str(row.get("positionText")) or str(_int(row.get("position")) or "N")

        records.append((
            race_id,
            driver_id,
            float(_str(row.get("points")) or 0),
            _int(row.get("position")),
            pos_text,
            _int(row.get("wins")) or 0,
        ))

    await conn.executemany(
        """
        INSERT INTO stats.ergast_driver_standings_snapshot
            (race_id, driver_id, points, position, position_text, wins)
        VALUES ($1,$2,$3,$4,$5,$6)
        ON CONFLICT (race_id, driver_id) DO UPDATE SET
            points        = EXCLUDED.points,
            position      = EXCLUDED.position,
            position_text = EXCLUDED.position_text,
            wins          = EXCLUDED.wins
        """,
        records,
    )
    if skipped:
        log.warning(f"driver_standings: skipped {skipped} rows")
    log.info(f"ergast_driver_standings_snapshot: loaded {len(records)} rows")
    return len(records)


async def load_constructor_standings(
    conn: asyncpg.Connection,
    log,
    df: pd.DataFrame,
    race_lookup: dict[int, str],
    team_lookup: dict[int, str],
) -> int:
    """
    Loads stats.ergast_constructor_standings_snapshot from constructor_standings.csv.
    Verification baseline only.
    """
    records = []
    skipped = 0
    for _, row in df.iterrows():
        src_race_id  = _int(row.get("raceId"))
        src_team_id  = _int(row.get("constructorId"))
        race_id  = race_lookup.get(src_race_id)
        team_id  = team_lookup.get(src_team_id)

        if race_id is None or team_id is None:
            skipped += 1
            continue

        pos_text = _str(row.get("positionText")) or str(_int(row.get("position")) or "N")

        records.append((
            race_id,
            team_id,
            float(_str(row.get("points")) or 0),
            _int(row.get("position")),
            pos_text,
            _int(row.get("wins")) or 0,
        ))

    await conn.executemany(
        """
        INSERT INTO stats.ergast_constructor_standings_snapshot
            (race_id, team_id, points, position, position_text, wins)
        VALUES ($1,$2,$3,$4,$5,$6)
        ON CONFLICT (race_id, team_id) DO UPDATE SET
            points        = EXCLUDED.points,
            position      = EXCLUDED.position,
            position_text = EXCLUDED.position_text,
            wins          = EXCLUDED.wins
        """,
        records,
    )
    if skipped:
        log.warning(f"constructor_standings: skipped {skipped} rows")
    log.info(f"ergast_constructor_standings_snapshot: loaded {len(records)} rows")
    return len(records)


# ---------------------------------------------------------------------------
# Main orchestrator
# ---------------------------------------------------------------------------

async def main() -> None:
    load_dotenv()
    logger.remove()
    logger.add(sys.stderr, format="{time:HH:mm:ss} | {level:<7} | {extra[run_id]} | {message}")

    started_at_ms = int(time.time() * 1000)
    run_id = f"kaggle_bootstrap_{pd.Timestamp.utcnow().strftime('%Y%m%dT%H%M%SZ')}"
    log = logger.bind(run_id=run_id)

    log.info(f"Bootstrap run starting — run_id={run_id}")

    dsn = get_db_dsn()
    conn: asyncpg.Connection = await asyncpg.connect(dsn)

    try:
        await validate_schema(conn, log)
        await insert_ingestion_run(conn, run_id, started_at_ms)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)
            extract_dir = await download_and_extract(tmp_dir, log)

            # Find CSVs by stem (case-insensitive)
            csv_map = {p.stem.lower(): p for p in extract_dir.rglob("*.csv")}

            def csv(name: str) -> pd.DataFrame:
                path = csv_map.get(name)
                if path is None:
                    raise FileNotFoundError(
                        f"Required CSV '{name}.csv' not found in ZIP. "
                        f"Available: {sorted(csv_map.keys())}"
                    )
                return pd.read_csv(path, keep_default_na=False, na_values=["\\N", ""])

            log.info("Loading reference tables …")
            n_seasons = await load_seasons(conn, log, csv("seasons"))
            n_status, status_lookup = await load_status_codes(conn, log, csv("status"))
            n_circuits, circuit_lookup = await load_circuits(conn, log, csv("circuits"))
            n_drivers, driver_lookup = await load_drivers(conn, log, csv("drivers"))
            n_teams, team_lookup = await load_teams(conn, log, csv("constructors"))

            log.info("Loading spine table …")
            n_races, race_lookup = await load_races(conn, log, csv("races"), circuit_lookup)

            log.info("Loading fact tables …")
            n_results = await load_results(
                conn, log, csv("results"),
                race_lookup, driver_lookup, team_lookup, status_lookup,
            )
            n_qualifying = await load_qualifying(
                conn, log, csv("qualifying"),
                race_lookup, driver_lookup, team_lookup,
            )

            log.info("Loading verification snapshots …")
            n_drv_standings = await load_driver_standings(
                conn, log, csv("driver_standings"),
                race_lookup, driver_lookup,
            )
            n_con_standings = await load_constructor_standings(
                conn, log, csv("constructor_standings"),
                race_lookup, team_lookup,
            )

        # Per-table summary (decision 3b)
        total = (
            n_seasons + n_status + n_circuits + n_drivers + n_teams
            + n_races + n_results + n_qualifying
            + n_drv_standings + n_con_standings
        )
        log.info("=" * 60)
        log.info("Per-table row counts:")
        log.info(f"  seasons                              : {n_seasons:>8,}")
        log.info(f"  status_codes                         : {n_status:>8,}")
        log.info(f"  circuits                             : {n_circuits:>8,}")
        log.info(f"  drivers                              : {n_drivers:>8,}")
        log.info(f"  teams                                : {n_teams:>8,}")
        log.info(f"  races                                : {n_races:>8,}")
        log.info(f"  results                              : {n_results:>8,}")
        log.info(f"  qualifying                           : {n_qualifying:>8,}")
        log.info(f"  ergast_driver_standings_snapshot     : {n_drv_standings:>8,}")
        log.info(f"  ergast_constructor_standings_snapshot: {n_con_standings:>8,}")
        log.info(f"  TOTAL                                : {total:>8,}")
        log.info("=" * 60)

        finished_at_ms = int(time.time() * 1000)
        elapsed_s = (finished_at_ms - started_at_ms) / 1000
        await update_ingestion_run(conn, run_id, "success", finished_at_ms, total)
        log.info(f"Run complete — status=success  elapsed={elapsed_s:.1f}s  total_rows={total:,}")

    except Exception as exc:
        finished_at_ms = int(time.time() * 1000)
        error_msg = str(exc)
        log.error(f"Run failed: {error_msg}")
        try:
            await update_ingestion_run(conn, run_id, "failed", finished_at_ms, None, error_msg[:2000])
        except Exception:
            pass
        raise
    finally:
        await conn.close()


if __name__ == "__main__":
    asyncio.run(main())
