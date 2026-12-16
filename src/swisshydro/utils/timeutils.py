"""Time handling: local civil time (Europe/Zurich) ↔ UTC, hydrological years, completeness."""

from __future__ import annotations

import numpy as np
import pandas as pd

LOCAL_TZ = "Europe/Zurich"


def local_to_utc(ts, tz: str = LOCAL_TZ, ambiguous="raise", nonexistent="raise") -> pd.DatetimeIndex:
    """Localise naive local timestamps and convert to UTC.

    DST handling is explicit: ambiguous (autumn) and non-existent (spring) wall-clock times raise by default
    so that they are never silently shifted. Callers that know the convention of a source pass e.g.
    ``ambiguous='infer'``.
    """
    idx = pd.DatetimeIndex(pd.to_datetime(ts))
    if idx.tz is not None:
        return idx.tz_convert("UTC")
    return idx.tz_localize(tz, ambiguous=ambiguous, nonexistent=nonexistent).tz_convert("UTC")


def bfe_sunday_24h_to_utc(dates) -> pd.DatetimeIndex:
    """BFE ogd17 reports storage at 'Sonntag 24h' local time = Monday 00:00 Europe/Zurich.

    The published date column may be the Monday (bulletins label 'Montag 00:00h') or the Sunday; this function
    expects the calendar date of the Monday and returns the exact UTC instant.
    """
    d = pd.DatetimeIndex(pd.to_datetime(dates)).normalize()
    return local_to_utc(d)


def hydrological_year(index: pd.DatetimeIndex, start_month: int = 10) -> np.ndarray:
    """Swiss hydrological year label: 1 Oct 2019 – 30 Sep 2020 → 2020."""
    idx = pd.DatetimeIndex(index)
    return (idx.year + (idx.month >= start_month).astype(int)).to_numpy() if start_month != 1 else idx.year.to_numpy()


def season(index: pd.DatetimeIndex) -> np.ndarray:
    m = pd.DatetimeIndex(index).month
    return np.select([np.isin(m, [12, 1, 2]), np.isin(m, [3, 4, 5]), np.isin(m, [6, 7, 8])],
                     ["DJF", "MAM", "JJA"], default="SON")


def winter_summer_half(index: pd.DatetimeIndex) -> np.ndarray:
    """Swiss electricity-sector convention: winter half-year Oct–Mar, summer half-year Apr–Sep."""
    m = pd.DatetimeIndex(index).month
    return np.where((m >= 10) | (m <= 3), "winter", "summer")


def year_completeness(series: pd.Series, start_month: int = 1) -> pd.Series:
    """Fraction of valid daily values per (calendar or hydrological) year.

    The denominator is the full number of days of the year, so a year whose record starts or ends inside it
    is correctly reported as incomplete (never presented as a complete annual value).
    """
    idx = pd.DatetimeIndex(series.index)
    labels = hydrological_year(idx, start_month) if start_month != 1 else idx.year.to_numpy()
    valid = pd.Series(series.notna().to_numpy(), index=labels).groupby(level=0).sum()
    out = {}
    for y, n in valid.items():
        start = pd.Timestamp(int(y) - (1 if start_month != 1 else 0), start_month, 1)
        end = pd.Timestamp(int(y) + (0 if start_month != 1 else 1), start_month, 1)
        out[int(y)] = n / (end - start).days
    return pd.Series(out, name="completeness")


def complete_years(series: pd.Series, threshold: float = 0.95, start_month: int = 1) -> list[int]:
    c = year_completeness(series, start_month)
    return [int(y) for y, f in c.items() if f >= threshold]
