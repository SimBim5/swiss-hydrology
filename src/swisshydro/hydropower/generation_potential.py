"""Translate hydrology into energy-relevant indicators.

Distinctions kept throughout (docs/scientific_methodology.md §5):
  natural potential      – energy content of natural runoff at a given head (no plant constraints)
  technically usable     – limited by installed capacity / design discharge (run-of-river saturation)
  actual generation      – observed (ENTSO-E/BFE); depends on prices, dispatch, outages, environmental flows
Climate-driven changes of inflow are NOT equal to changes of actual generation.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit

from ..utils.units import hydraulic_energy_mwh


def runoff_energy_mwh(q_mm: pd.Series | np.ndarray, area_km2: float, head_m: float, efficiency: float = 0.85):
    """Energy obtainable from runoff depth over a catchment at a net head (natural potential if η=1)."""
    volume_m3 = np.asarray(q_mm, float) * 1e-3 * area_km2 * 1e6
    return hydraulic_energy_mwh(volume_m3, head_m, efficiency)


def saturating_curve(q, a, q_design, k):
    """Run-of-river generation vs. discharge: linear-ish rise, saturation at design flow (smooth min)."""
    q = np.asarray(q, float)
    return a * q_design * (1 - np.exp(-np.clip(q, 0, None) / q_design * k)) / (1 - np.exp(-k))


def fit_run_of_river(gen_mw: pd.Series, discharge_m3s: pd.Series, capacity_mw: pd.Series | None = None) -> dict:
    """Fit capacity-normalised run-of-river generation against a discharge index (e.g. Rhein–Rheinfelden).

    If an installed-capacity series is given, generation is normalised to capacity factor first so that the
    fitted hydrological relationship is not confounded with capacity additions.
    """
    df = pd.concat({"g": gen_mw, "q": discharge_m3s}, axis=1).dropna()
    if capacity_mw is not None:
        cap = capacity_mw.reindex(df.index, method="ffill")
        df["g"] = df["g"] / cap
    p0 = [df.g.max() / df.q.quantile(0.9), df.q.quantile(0.9), 2.0]
    popt, pcov = curve_fit(saturating_curve, df.q, df.g, p0=p0, maxfev=20000)
    pred = saturating_curve(df.q, *popt)
    resid = df.g - pred
    return {"params": dict(zip(["a", "q_design", "k"], popt, strict=True)),
            "param_se": dict(zip(["a", "q_design", "k"], np.sqrt(np.diag(pcov)), strict=True)),
            "r2": float(1 - resid.var() / df.g.var()), "normalised_by_capacity": capacity_mw is not None,
            "n": len(df)}


def seasonal_energy_split(energy: pd.Series) -> pd.DataFrame:
    """Winter (Oct–Mar) / summer (Apr–Sep) energy per hydrological year (Swiss electricity convention)."""
    m = energy.index.month
    hy = energy.index.year + (m >= 10)
    half = np.where((m >= 10) | (m <= 3), "winter", "summer")
    return energy.groupby([hy, half]).sum().unstack()
