"""
FastF1 cache configuration and session loader with tenacity retry.

Call enable_cache() once at service startup. All subsequent fastf1.get_session()
calls automatically use the on-disk cache — first run is slow (API hits),
subsequent runs are instant file reads.
"""

from __future__ import annotations

import fastf1
from loguru import logger
from tenacity import retry, stop_after_attempt, wait_exponential


def enable_cache(cache_dir: str) -> None:
    fastf1.Cache.enable_cache(cache_dir)
    logger.info(f"FastF1 cache enabled at {cache_dir}")


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=1, min=5, max=120),
    reraise=True,
)
def load_session(season: int, round_number: int, session_type: str = "R") -> fastf1.core.Session:
    """
    Load a FastF1 session with lap + weather data. Retries up to 3 times
    with exponential backoff (5s → 30s → 2min) on API failures.

    telemetry=False: sub-second GPS data deferred to M3 (too large for M2).
    """
    logger.info(f"Loading FastF1 session season={season} round={round_number} type={session_type}")
    session = fastf1.get_session(season, round_number, session_type)
    session.load(
        laps=True,
        weather=True,
        telemetry=False,
        messages=False,
    )
    # FastF1 swallows internal download errors and leaves session._laps=None.
    # Probing session.laps here surfaces DataNotLoadedError so tenacity retries.
    n_laps = len(session.laps)
    logger.info(
        f"FastF1 session loaded: {session.event['EventName']} "
        f"drivers={len(session.results)} laps={n_laps}"
    )
    return session
