"""
Unit tests for inference composition and strategy.
"""

import pytest
from app.inference.strategy import compound_and_tire_age, get_stint_plan
from app.inference.composition import _resolve_drivers, _resolve_total_laps
from app import db


def test_stint_plan_1stop_covers_all_laps():
    plan = get_stint_plan("monaco", 78)
    laps_covered = set()
    for _, start, end in plan:
        for lap in range(start, end + 1):
            assert lap not in laps_covered, f"Lap {lap} covered twice"
            laps_covered.add(lap)
    assert laps_covered == set(range(1, 79))


def test_stint_plan_2stop_covers_all_laps():
    plan = get_stint_plan("bahrain", 57)
    laps_covered = set()
    for _, start, end in plan:
        for lap in range(start, end + 1):
            assert lap not in laps_covered
            laps_covered.add(lap)
    assert laps_covered == set(range(1, 58))


def test_stint_plan_unknown_circuit_defaults_2stop():
    plan = get_stint_plan("unknown_new_circuit", 60)
    assert len(plan) == 3


def test_compound_and_tire_age_first_lap():
    plan = get_stint_plan("bahrain", 57)
    compound, age = compound_and_tire_age(plan, 1)
    assert compound == "MEDIUM"
    assert age == 1


def test_compound_and_tire_age_mid_stint():
    plan = get_stint_plan("bahrain", 57)
    third = 57 // 3
    compound, age = compound_and_tire_age(plan, third)
    assert compound == "MEDIUM"
    assert age == third


def test_compound_and_tire_age_second_stint():
    plan = get_stint_plan("bahrain", 57)
    third = 57 // 3
    compound, age = compound_and_tire_age(plan, third + 1)
    assert compound == "HARD"
    assert age == 1


def test_1stop_strategy_compounds():
    plan = get_stint_plan("monaco", 78)
    assert plan[0][0] == "MEDIUM"
    assert plan[1][0] == "HARD"
    assert len(plan) == 2


def test_2stop_strategy_compounds():
    plan = get_stint_plan("silverstone", 52)
    assert plan[0][0] == "MEDIUM"
    assert plan[1][0] == "HARD"
    assert plan[2][0] == "HARD"
    assert len(plan) == 3


# ---------------------------------------------------------------------------
# Integration tests for driver fallback + total_laps resolution
# ---------------------------------------------------------------------------

@pytest.fixture
async def pool():
    await db.init_pool()
    yield db._pool
    await db.close_pool()


@pytest.mark.asyncio
async def test_driver_fallback_returns_unique_drivers(pool):
    """
    For a race with no qualifying data, fallback should return ~20 unique
    drivers from a single recent race — not duplicates across multiple races.
    """
    async with pool.acquire() as conn:
        drivers, meta, fallback = await _resolve_drivers(conn, "2026_05", 2026)
    driver_ids = [d[0] for d in drivers]
    assert len(driver_ids) == len(set(driver_ids)), (
        f"Duplicates in fallback: {len(driver_ids)} total vs {len(set(driver_ids))} unique"
    )
    assert 15 <= len(driver_ids) <= 25, f"Expected ~20 drivers, got {len(driver_ids)}"
    assert fallback in ("qualifying", "recent_race_same_season", "previous_season_final")
    # Meta should have surname and team_id for each driver
    for did in driver_ids:
        assert did in meta, f"Missing meta for {did}"
        assert "surname" in meta[did]
        assert "team_id" in meta[did]


@pytest.mark.asyncio
async def test_driver_fallback_round_1_uses_previous_season(pool):
    """
    For the first race of a season with no qualifying, should fall through
    to the last race of the previous season.
    """
    async with pool.acquire() as conn:
        # Check if 2026_01 has qualifying data
        qual_count = await conn.fetchval(
            "SELECT COUNT(*) FROM stats.qualifying WHERE race_id = '2026_01'"
        )

        drivers, meta, fallback = await _resolve_drivers(conn, "2026_01", 2026)
    driver_ids = [d[0] for d in drivers]
    assert len(driver_ids) == len(set(driver_ids)), "Duplicates in fallback"
    assert 15 <= len(driver_ids) <= 25, f"Expected ~20 drivers, got {len(driver_ids)}"

    # If no qualifying for round 1 and no earlier 2026 race exists,
    # fallback should be previous_season_final
    if qual_count == 0:
        assert fallback == "previous_season_final"


@pytest.mark.asyncio
async def test_total_laps_fallback_for_future_season(pool):
    """
    For a circuit+season combo not in the feature store (e.g. 2026),
    should fall back to the most recent season's value, not 57.
    """
    async with pool.acquire() as conn:
        laps = await _resolve_total_laps(conn, "villeneuve", 2026)
    # Canadian GP is 70 laps, not the old hardcoded 57
    assert laps == 70, f"Expected 70 laps for villeneuve, got {laps}"
