"""
FastF1 position data ingestion — populates stats.position_samples and
derives stats.circuit_layouts for the Race Replay feature (M2.5).

ingest(race_id, pool) is the schedulable entry point.

Scope:
  - 2018–present only (FastF1 position data not available pre-2018)
  - Race session (R) only
  - X/Y stored as INTEGER decimeters — FastF1 pos_data is already in dm
  - Status stored as SMALLINT: 0=OnTrack, 1=OffTrack, 2=InGarage

Driver number mapping: pos_data keys are driver NUMBER strings ('44', '1'),
not 3-letter codes. A number→driver_id map is built locally from
session.results for this job (number → Abbreviation → driver_id via the
shared driver_code_map). The driver_code_map module is NOT modified.

Circuit layout: derived from the race winner's first ~250 OnTrack samples,
simplified with Douglas-Peucker (epsilon=5 dm). INSERT ON CONFLICT DO NOTHING
— the first race ingested for a circuit wins; later races don't overwrite.
"""

from __future__ import annotations

import asyncio
import json

import fastf1
import pandas as pd
from loguru import logger
from rdp import rdp
from tenacity import retry, stop_after_attempt, wait_exponential

import asyncpg

from jobs.shared import driver_code_map, watermark

FIRST_FASTF1_SEASON = 2018
SOURCE = "fastf1_positions"

# FastF1 status strings → SMALLINT enum
_STATUS_MAP: dict[str, int] = {
    "OnTrack": 0,
    "OffTrack": 1,
    "InGarage": 2,
}


def _ms(td) -> int | None:
    """pandas Timedelta → integer ms from session start, or None for NaT."""
    try:
        if pd.isna(td):
            return None
    except (TypeError, ValueError):
        pass
    try:
        return int(td.total_seconds() * 1000)
    except (AttributeError, TypeError):
        return None


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=5, max=120),
    reraise=True,
)
def _load_session_sync(season: int, round_number: int) -> fastf1.core.Session:
    """
    Load session with telemetry=True — required for session.pos_data in FastF1 3.x.

    pos_data (car GPS position) lives in the same load path as telemetry and is
    NOT populated when telemetry=False. We load telemetry but discard the raw
    per-lap telemetry DataFrames; only pos_data is consumed in this job. Weather
    is handled separately by fastf1_session.py, so weather=False here.
    """
    logger.info(
        f"Loading FastF1 positions session season={season} round={round_number}"
    )
    session = fastf1.get_session(season, round_number, "R")
    session.load(laps=True, telemetry=True, weather=False, messages=False)
    # Probe laps to surface DataNotLoadedError so tenacity can retry.
    _ = len(session.laps)
    logger.info(
        f"FastF1 positions session loaded: {session.event['EventName']} "
        f"drivers={len(session.results)}"
    )
    return session


async def ingest(race_id: str, pool: asyncpg.Pool) -> int:
    """
    Ingest position samples for one race into stats.position_samples and
    derive a stats.circuit_layouts row if one does not already exist.
    Returns total position_samples rows upserted.
    """
    # ------------------------------------------------------------------
    # 1. Decode race_id → (season, round)
    # ------------------------------------------------------------------
    parts = race_id.split("_")
    if len(parts) != 2:
        raise ValueError(f"Invalid race_id format: {race_id!r} (expected 'YYYY_RR')")
    season, round_number = int(parts[0]), int(parts[1])

    if season < FIRST_FASTF1_SEASON:
        logger.warning(
            f"FastF1 position data not available pre-{FIRST_FASTF1_SEASON}; "
            f"skipping {race_id}"
        )
        return 0

    async with pool.acquire() as conn:
        race_row = await conn.fetchrow(
            "SELECT name, circuit_id FROM stats.races WHERE race_id = $1", race_id
        )
    if race_row is None:
        raise ValueError(f"Race '{race_id}' not found in stats.races")

    circuit_id: str = race_row["circuit_id"]
    log = logger.bind(race_id=race_id, season=season, round=round_number)
    log.info(f"Starting positions ingest for {race_row['name']} ({race_id})")

    # ------------------------------------------------------------------
    # 2. Load FastF1 session in executor (FastF1 is synchronous)
    # ------------------------------------------------------------------
    loop = asyncio.get_event_loop()
    session: fastf1.core.Session = await loop.run_in_executor(
        None, _load_session_sync, season, round_number
    )

    # ------------------------------------------------------------------
    # 3. Build driver number → driver_id map for this session.
    #    pos_data keys are car NUMBER strings ('44', '1') — not 3-letter codes.
    #    Bridge: number → Abbreviation (from session.results) → driver_id
    #    (from driver_code_map). driver_code_map module is not modified.
    # ------------------------------------------------------------------
    code_map = driver_code_map.all_codes()
    num_to_driver: dict[str, str] = {}
    for _, row in session.results.iterrows():
        num = str(row.get("DriverNumber", "")).strip()
        abbr = str(row.get("Abbreviation", "")).strip()
        driver_id = code_map.get(abbr)
        if num and driver_id:
            num_to_driver[num] = driver_id

    log.info(f"Number→driver_id map built: {len(num_to_driver)} drivers")

    # ------------------------------------------------------------------
    # 4. Process pos_data → position_samples rows
    # ------------------------------------------------------------------
    pos_data: dict = session.pos_data  # dict[str, DataFrame]; keys are number strings

    all_records: list[tuple] = []
    all_x: list[int] = []
    all_y: list[int] = []
    sanity_logged = False

    for driver_num, df in pos_data.items():
        driver_id = num_to_driver.get(str(driver_num))
        if driver_id is None:
            log.warning(f"No driver_id for car number {driver_num!r}; skipping")
            continue

        records: list[tuple] = []
        for _, row in df.iterrows():
            sample_ms = _ms(row.get("Time"))
            if sample_ms is None:
                continue

            x_raw = row.get("X")
            y_raw = row.get("Y")
            try:
                if pd.isna(x_raw) or pd.isna(y_raw):
                    continue
            except (TypeError, ValueError):
                continue

            # FastF1 pos_data X/Y are already in decimeters — just cast to int.
            x_dm = int(x_raw)
            y_dm = int(y_raw)
            status = _STATUS_MAP.get(str(row.get("Status", "")), 1)

            records.append((race_id, driver_id, sample_ms, x_dm, y_dm, status))
            all_x.append(x_dm)
            all_y.append(y_dm)

        if not sanity_logged and records:
            # Sanity check: a real circuit spans ~5,000–15,000 dm in each axis.
            log.info(
                f"sanity check: driver={driver_id} first_sample "
                f"x_dm={records[0][3]} y_dm={records[0][4]} "
                f"(expect ~thousands of dm for a real circuit)"
            )
            sanity_logged = True

        all_records.extend(records)

    if not all_records:
        log.warning(f"No position samples extracted for {race_id}")
        return 0

    # ------------------------------------------------------------------
    # 5. Bulk upsert into stats.position_samples
    # ------------------------------------------------------------------
    async with pool.acquire() as conn:
        await conn.executemany(
            """
            INSERT INTO stats.position_samples
                (race_id, driver_id, sample_at_ms, x_dm, y_dm, status)
            VALUES ($1, $2, $3, $4, $5, $6)
            ON CONFLICT (race_id, driver_id, sample_at_ms) DO UPDATE SET
                x_dm   = EXCLUDED.x_dm,
                y_dm   = EXCLUDED.y_dm,
                status = EXCLUDED.status
            """,
            all_records,
        )
    log.info(f"position_samples: upserted {len(all_records)} rows")

    # ------------------------------------------------------------------
    # 6. Derive circuit_layouts row (ON CONFLICT DO NOTHING — first wins)
    # ------------------------------------------------------------------
    await _store_circuit_layout(pool, log, circuit_id, race_id, all_x, all_y)

    # ------------------------------------------------------------------
    # 7. Update watermark
    # ------------------------------------------------------------------
    async with pool.acquire() as conn:
        await watermark.set_watermark(conn, SOURCE, race_id)
    log.info(f"watermark updated source={SOURCE} race_id={race_id}")

    log.info(f"positions ingest complete total_rows={len(all_records)}")
    return len(all_records)


async def _store_circuit_layout(
    pool: asyncpg.Pool,
    log,
    circuit_id: str,
    race_id: str,
    all_x: list[int],
    all_y: list[int],
) -> None:
    """
    Derive centerline + bounding box from stats.position_samples (the rows we
    just wrote) and INSERT into stats.circuit_layouts ON CONFLICT DO NOTHING.

    Reading from the DB rather than from raw pos_data avoids two FastF1 quirks:
      1. The first N samples of pos_data are at [0, 0] (telemetry not yet
         initialized at race start — before the lights go out the F1 timing
         system reports a default origin).
      2. rdp() returns a numpy ndarray which json.dumps cannot serialize;
         we call .tolist() to convert to plain Python lists.

    The first race ingested for a circuit determines its layout permanently.
    """
    async with pool.acquire() as conn:
        # Find race winner's driver_id (P1 = most representative clean lap)
        leader_row = await conn.fetchrow(
            """
            SELECT driver_id FROM stats.results
            WHERE race_id = $1 AND position = 1
            """,
            race_id,
        )
        if leader_row is None:
            # Fallback: any driver with OnTrack samples for this race
            leader_row = await conn.fetchrow(
                """
                SELECT driver_id FROM stats.position_samples
                WHERE race_id = $1 AND status = 0
                LIMIT 1
                """,
                race_id,
            )
        if leader_row is None:
            log.warning("No leader found for circuit layout derivation; skipping")
            return

        leader_driver_id = leader_row["driver_id"]

        # First 500 non-zero OnTrack samples for the leader.
        # Exclude x=0/y=0 rows — FastF1 emits a burst of [0,0] samples at the
        # very first timing broadcast (before GPS locks, typically at the same
        # sample_at_ms). 500 samples at ~250 ms each ≈ 125 s ≈ one lap.
        sample_rows = await conn.fetch(
            """
            SELECT x_dm, y_dm FROM stats.position_samples
            WHERE race_id = $1 AND driver_id = $2 AND status = 0
              AND (x_dm != 0 OR y_dm != 0)
            ORDER BY sample_at_ms
            LIMIT 500
            """,
            race_id,
            leader_driver_id,
        )

    if len(sample_rows) < 3:
        log.warning(
            f"Only {len(sample_rows)} OnTrack DB samples for circuit layout; skipping"
        )
        return

    raw_points = [[r["x_dm"], r["y_dm"]] for r in sample_rows]

    # Douglas-Peucker simplification: epsilon=5 dm ≈ 0.5 m, preserves corners.
    # rdp() returns a numpy ndarray — call .tolist() for json.dumps compatibility.
    simplified_arr = rdp(raw_points, epsilon=5)
    try:
        simplified = simplified_arr.tolist()
    except AttributeError:
        simplified = [list(p) for p in simplified_arr]  # already a list of lists

    bounding_box = {
        "min_x": min(all_x),
        "max_x": max(all_x),
        "min_y": min(all_y),
        "max_y": max(all_y),
    }

    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO stats.circuit_layouts
                (circuit_id, race_id_source, centerline_points, bounding_box)
            VALUES ($1, $2, $3, $4)
            ON CONFLICT (circuit_id) DO NOTHING
            """,
            circuit_id,
            race_id,
            json.dumps(simplified),
            json.dumps(bounding_box),
        )
    log.info(
        f"circuit_layouts: inserted for {circuit_id} "
        f"({len(simplified)} centerline points after rdp, "
        f"from {len(raw_points)} raw OnTrack samples)"
    )
