from __future__ import annotations

from .constants import PIT_STOP_HEURISTIC


def get_stint_plan(
    circuit_id: str, total_laps: int
) -> list[tuple[str, int, int]]:
    """
    Heuristic tire strategy for inference.

    Returns list of (compound, start_lap, end_lap) tuples.
    Laps are 1-indexed, end_lap is inclusive.

    1-stop: MEDIUM first half, HARD second half
    2-stop: MEDIUM 1st third, HARD 2nd third, HARD 3rd third
    """
    stops = PIT_STOP_HEURISTIC.get(circuit_id, 2)

    if stops == 1:
        mid = total_laps // 2
        return [
            ("MEDIUM", 1, mid),
            ("HARD", mid + 1, total_laps),
        ]

    # 2-stop
    third = total_laps // 3
    return [
        ("MEDIUM", 1, third),
        ("HARD", third + 1, 2 * third),
        ("HARD", 2 * third + 1, total_laps),
    ]


def compound_and_tire_age(
    stint_plan: list[tuple[str, int, int]], lap_number: int
) -> tuple[str, int]:
    """Return (compound, tire_age_laps) for a given lap number."""
    for compound, start, end in stint_plan:
        if start <= lap_number <= end:
            return compound, lap_number - start + 1
    return stint_plan[-1][0], 1
