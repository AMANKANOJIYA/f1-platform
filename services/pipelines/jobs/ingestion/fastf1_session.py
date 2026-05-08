"""
FastF1 ingestion job — ingests one race weekend (Race session only for M2).

ingest(race_id, pool) is the schedulable entry point.

Scope:
  - 2018–present only (FastF1 telemetry not available pre-2018)
  - Race session (R) only; FP/Quali deferred to M3
  - Laps, weather, pit_stops populated; telemetry deferred to M3

Idempotency: every INSERT uses ON CONFLICT DO UPDATE on the table PK.
Re-running the same race produces identical row counts.
"""

from __future__ import annotations

import asyncio
import time

import asyncpg
import pandas as pd
from loguru import logger

from jobs.shared import driver_code_map, watermark
from jobs.shared.fastf1_client import load_session

FIRST_FASTF1_SEASON = 2018
SOURCE = "fastf1_lap_times"

# FastF1 returns NaT / NaN for missing timing data — guard every access.
_MISS = {None, float("nan")}


def _ms(td) -> int | None:
    """pandas Timedelta → integer ms, or None for NaT / missing."""
    try:
        if pd.isna(td):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return int(td.total_seconds() * 1000)
    except (AttributeError, TypeError):
        return None


def _f(val) -> float | None:
    """Coerce to float, returning None for NaN / missing."""
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _bool(val) -> bool | None:
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    if isinstance(val, bool):
        return val
    if isinstance(val, (int, float)):
        return bool(val)
    return None


def _int(val) -> int | None:
    try:
        if pd.isna(val):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return int(val)
    except (TypeError, ValueError):
        return None


def _str_clean(val) -> str | None:
    if val is None:
        return None
    s = str(val).strip()
    return None if s in ("", "nan", "NaT", "None") else s


async def ingest(race_id: str, pool: asyncpg.Pool) -> int:
    """
    Ingest one race into lap_times, weather, and pit_stops.
    Returns total rows written across all three tables.
    """
    # ------------------------------------------------------------------
    # 1. Decode race_id → (season, round); look up race_date
    # ------------------------------------------------------------------
    parts = race_id.split("_")
    if len(parts) != 2:
        raise ValueError(f"Invalid race_id format: {race_id!r} (expected 'YYYY_RR')")
    season, round_number = int(parts[0]), int(parts[1])

    if season < FIRST_FASTF1_SEASON:
        logger.warning(
            f"FastF1 telemetry not available pre-{FIRST_FASTF1_SEASON}; "
            f"use Kaggle data for {race_id}"
        )
        return 0

    async with pool.acquire() as conn:
        race_row = await conn.fetchrow(
            "SELECT race_date, name FROM stats.races WHERE race_id = $1", race_id
        )
    if race_row is None:
        raise ValueError(f"Race '{race_id}' not found in stats.races")

    log = logger.bind(race_id=race_id, season=season, round=round_number)
    log.info(f"Starting FastF1 ingest for {race_row['name']} ({race_id})")

    # ------------------------------------------------------------------
    # 2. Load FastF1 session (runs in executor — FastF1 is synchronous)
    # ------------------------------------------------------------------
    session = await asyncio.get_event_loop().run_in_executor(
        None, load_session, season, round_number, "R"
    )

    # ------------------------------------------------------------------
    # 3. Build driver code → driver_id map for this session
    # ------------------------------------------------------------------
    code_map = driver_code_map.all_codes()
    missing_codes: set[str] = set()

    # ------------------------------------------------------------------
    # 4. Upsert lap_times
    # ------------------------------------------------------------------
    laps_df = session.laps
    lap_records = []
    for _, lap in laps_df.iterrows():
        code = _str_clean(lap.get("Driver"))
        if code is None:
            continue
        driver_id = code_map.get(code)
        if driver_id is None:
            missing_codes.add(code)
            continue

        time_ms = _ms(lap.get("LapTime"))
        if time_ms is None or time_ms <= 0:
            continue

        lap_records.append((
            race_id,
            driver_id,
            _int(lap.get("LapNumber")),
            _int(lap.get("Position")),
            None,              # time_text — FastF1 gives Timedelta, not string
            time_ms,
            _str_clean(lap.get("Compound")),
            _int(lap.get("TyreLife")),
            _bool(lap.get("IsPersonalBest")),
            _ms(lap.get("Sector1Time")),
            _ms(lap.get("Sector2Time")),
            _ms(lap.get("Sector3Time")),
            _f(lap.get("SpeedI1")),
            _f(lap.get("SpeedI2")),
            _f(lap.get("SpeedFL")),
            _f(lap.get("SpeedST")),
        ))

    if missing_codes:
        log.warning(f"driver codes not in driver_code_map (skipped): {sorted(missing_codes)}")

    async with pool.acquire() as conn:
        await conn.executemany(
            """
            INSERT INTO stats.lap_times
                (race_id, driver_id, lap, position, time_text, time_ms,
                 compound, tire_life, is_personal_best,
                 sector1_ms, sector2_ms, sector3_ms,
                 speed_i1, speed_i2, speed_fl, speed_st)
            VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10,$11,$12,$13,$14,$15,$16)
            ON CONFLICT (race_id, driver_id, lap) DO UPDATE SET
                position         = EXCLUDED.position,
                time_text        = EXCLUDED.time_text,
                time_ms          = EXCLUDED.time_ms,
                compound         = EXCLUDED.compound,
                tire_life        = EXCLUDED.tire_life,
                is_personal_best = EXCLUDED.is_personal_best,
                sector1_ms       = EXCLUDED.sector1_ms,
                sector2_ms       = EXCLUDED.sector2_ms,
                sector3_ms       = EXCLUDED.sector3_ms,
                speed_i1         = EXCLUDED.speed_i1,
                speed_i2         = EXCLUDED.speed_i2,
                speed_fl         = EXCLUDED.speed_fl,
                speed_st         = EXCLUDED.speed_st
            """,
            lap_records,
        )
    log.info(f"lap_times: upserted {len(lap_records)} rows")

    # ------------------------------------------------------------------
    # 5. Upsert weather
    # ------------------------------------------------------------------
    weather_records = []
    if session.weather_data is not None and len(session.weather_data) > 0:
        try:
            session_start_ms = int(session.t0_date.timestamp() * 1000)
        except Exception:
            session_start_ms = 0  # t0_date requires telemetry=True; offsets remain unique for PK
        for _, w in session.weather_data.iterrows():
            offset_ms = _ms(w.get("Time")) or 0
            sample_ms = session_start_ms + offset_ms
            weather_records.append((
                race_id,
                "R",
                sample_ms,
                _f(w.get("AirTemp")),
                _f(w.get("TrackTemp")),
                _f(w.get("Humidity")),
                _f(w.get("Pressure")),
                _f(w.get("WindSpeed")),
                _int(w.get("WindDirection")),
                _bool(w.get("Rainfall")),
            ))

        async with pool.acquire() as conn:
            await conn.executemany(
                """
                INSERT INTO stats.weather
                    (race_id, session_type, sample_at_ms,
                     air_temp_c, track_temp_c, humidity, pressure,
                     wind_speed, wind_direction, rainfall)
                VALUES ($1,$2,$3,$4,$5,$6,$7,$8,$9,$10)
                ON CONFLICT (race_id, session_type, sample_at_ms) DO UPDATE SET
                    air_temp_c    = EXCLUDED.air_temp_c,
                    track_temp_c  = EXCLUDED.track_temp_c,
                    humidity      = EXCLUDED.humidity,
                    pressure      = EXCLUDED.pressure,
                    wind_speed    = EXCLUDED.wind_speed,
                    wind_direction = EXCLUDED.wind_direction,
                    rainfall      = EXCLUDED.rainfall
                """,
                weather_records,
            )
        log.info(f"weather: upserted {len(weather_records)} rows")

    # ------------------------------------------------------------------
    # 6. Upsert pit_stops from FastF1 laps (enriches Kaggle/Ergast data)
    # ------------------------------------------------------------------
    pit_records = []
    pit_laps = laps_df[laps_df["PitOutTime"].notna() | laps_df["PitInTime"].notna()].copy()

    stop_counter: dict[str, int] = {}
    for _, lap in pit_laps.iterrows():
        code = _str_clean(lap.get("Driver"))
        if code is None:
            continue
        driver_id = code_map.get(code)
        if driver_id is None:
            continue

        # Only count laps with a pit-in (car entered pits this lap)
        pit_in = lap.get("PitInTime")
        try:
            if pd.isna(pit_in):
                continue
        except (TypeError, ValueError):
            continue

        stop_counter[driver_id] = stop_counter.get(driver_id, 0) + 1
        stop_num = stop_counter[driver_id]
        lap_num = _int(lap.get("LapNumber")) or 0

        duration_ms = _ms(lap.get("PitInTime")) if _ms(lap.get("PitInTime")) else None

        pit_records.append((
            race_id,
            driver_id,
            stop_num,
            lap_num,
            None,             # stop_time (TIME) — FastF1 gives offset, not wall clock
            None,             # duration_text
            duration_ms or 0,
        ))

    if pit_records:
        async with pool.acquire() as conn:
            await conn.executemany(
                """
                INSERT INTO stats.pit_stops
                    (race_id, driver_id, stop, lap, stop_time, duration_text, duration_ms)
                VALUES ($1,$2,$3,$4,$5,$6,$7)
                ON CONFLICT (race_id, driver_id, stop) DO UPDATE SET
                    lap           = EXCLUDED.lap,
                    stop_time     = EXCLUDED.stop_time,
                    duration_text = EXCLUDED.duration_text,
                    duration_ms   = EXCLUDED.duration_ms
                """,
                pit_records,
            )
        log.info(f"pit_stops: upserted {len(pit_records)} rows")

    # ------------------------------------------------------------------
    # 7. Update watermark
    # ------------------------------------------------------------------
    async with pool.acquire() as conn:
        await watermark.set_watermark(conn, SOURCE, race_id)
    log.info(f"watermark updated source={SOURCE} race_id={race_id}")

    total = len(lap_records) + len(weather_records) + len(pit_records)
    log.info(f"FastF1 ingest complete total_rows={total}")
    return total
