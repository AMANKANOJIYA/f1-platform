"""
Shared parsing helpers — lifted from bootstrap_kaggle.py so FastF1 jobs
can reuse them without importing from the bootstrap module.

All functions are pure (no I/O) and null-safe.
"""

from __future__ import annotations

from datetime import date, time as time_type

import pandas as pd


def parse_lap_time_to_ms(value: str | None) -> int | None:
    """
    Parse a lap/quali time string to integer milliseconds.

    Accepted formats:
      '1:23.456'  → 83_456 ms
      '83.456'    → 83_456 ms   (seconds only, rare)

    Returns None for empty, null, or unparseable input.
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
    """Return datetime.date or None. asyncpg requires date objects for DATE columns."""
    s = _str(val)
    if s is None:
        return None
    try:
        return pd.to_datetime(s).date()
    except Exception:
        return None


def _time(val) -> time_type | None:
    """Return datetime.time or None. asyncpg requires time objects for TIME columns."""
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
