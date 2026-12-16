"""Unit conversions. All functions are explicit about units; no implicit conversions elsewhere."""

from __future__ import annotations

import numpy as np
import pandas as pd

SECONDS_PER_DAY = 86_400.0
HOURS_PER_DAY = 24.0


def m3s_to_mm_per_day(q_m3s, area_km2: float):
    """Discharge [m³ s⁻¹] → catchment-specific runoff [mm d⁻¹]."""
    if area_km2 <= 0:
        raise ValueError("area_km2 must be positive")
    return np.asarray(q_m3s, dtype=float) * SECONDS_PER_DAY / (area_km2 * 1e6) * 1e3


def mm_per_day_to_m3s(q_mm, area_km2: float):
    if area_km2 <= 0:
        raise ValueError("area_km2 must be positive")
    return np.asarray(q_mm, dtype=float) * 1e-3 * area_km2 * 1e6 / SECONDS_PER_DAY


def gwh_to_mwh(x):
    return np.asarray(x, dtype=float) * 1e3


def mwh_to_mean_mw(energy_mwh, interval_hours):
    """Energy over an interval [MWh] → mean power [MW] using the ACTUAL interval length in hours.

    Weekly intervals that contain a DST switch have 167 or 169 hours in local time, but intervals are
    always computed from UTC timestamps, so the duration is exact.
    """
    h = np.asarray(interval_hours, dtype=float)
    if np.any(h <= 0):
        raise ValueError("interval_hours must be positive")
    return np.asarray(energy_mwh, dtype=float) / h


def interval_hours(start: pd.Series | pd.DatetimeIndex, end: pd.Series | pd.DatetimeIndex) -> np.ndarray:
    """Exact duration in hours between tz-aware timestamps."""
    s = pd.Series(pd.to_datetime(start)).reset_index(drop=True)
    e = pd.Series(pd.to_datetime(end)).reset_index(drop=True)
    if s.dt.tz is None or e.dt.tz is None:
        raise ValueError("timestamps must be timezone-aware (UTC)")
    return ((e - s).dt.total_seconds() / 3600.0).to_numpy()


def hydraulic_energy_mwh(volume_m3, head_m, efficiency: float = 1.0, rho: float = 1000.0, g: float = 9.81):
    """Potential energy of a water volume at head h: E = ρ g h V η, returned in MWh."""
    joules = rho * g * np.asarray(head_m, dtype=float) * np.asarray(volume_m3, dtype=float) * efficiency
    return joules / 3.6e9
