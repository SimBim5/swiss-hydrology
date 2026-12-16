"""Delta-change scenario construction.

Projection deltas are COMPUTED from ingested climate-model series (reference window vs. horizon window, per
calendar month): ΔT additive [°C], ΔP multiplicative [ratio]. Sensitivity deltas come from
config/climate_scenarios.yaml and are always labelled ``scenario_class = "sensitivity"``.

Transient forcing for glacier evolution: hydrological years of the observed reference period are resampled
(block bootstrap of whole hydrological years, preserving within-year weather sequences) and the monthly
deltas are interpolated linearly in time between the centre of the reference period and each horizon centre.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def monthly_deltas(model_series: pd.DataFrame, ref: tuple[str, str], horizon: tuple[str, str]) -> pd.DataFrame:
    """``model_series``: daily columns t_mean_c, precip_mm of ONE climate-model chain (same grid/catchment)."""
    r = model_series.loc[slice(*ref)]
    h = model_series.loc[slice(*horizon)]
    dt = h["t_mean_c"].groupby(h.index.month).mean() - r["t_mean_c"].groupby(r.index.month).mean()
    pr = h["precip_mm"].groupby(h.index.month).mean() / r["precip_mm"].groupby(r.index.month).mean()
    return pd.DataFrame({"dT_C": dt, "dP_ratio": pr}).rename_axis("month")


def sensitivity_deltas(spec: dict) -> pd.DataFrame:
    """Translate a sensitivity spec (seasonal or monthly) into monthly ΔT / ΔP-ratio."""
    seasons = {"DJF": (12, 1, 2), "MAM": (3, 4, 5), "JJA": (6, 7, 8), "SON": (9, 10, 11)}
    dT = pd.Series(0.0, index=range(1, 13))
    dP = pd.Series(1.0, index=range(1, 13))
    if "dT_C" in spec:
        dT[:] = float(spec["dT_C"])
    for m, v in spec.get("dT_C_months", {}).items():
        dT[int(m)] = float(v)
    for s, v in spec.get("dP_rel", {}).items():
        for m in seasons[s]:
            dP[m] = 1.0 + float(v)
    for m, v in spec.get("dP_rel_months", {}).items():
        dP[int(m)] = 1.0 + float(v)
    return pd.DataFrame({"dT_C": dT, "dP_ratio": dP}).rename_axis("month")


def apply_deltas(forcing: pd.DataFrame, deltas: pd.DataFrame, weight: np.ndarray | float = 1.0) -> pd.DataFrame:
    """Apply monthly deltas; ``weight`` (0..1 per day) scales the change for transient runs."""
    f = forcing.copy()
    m = f.index.month
    w = np.broadcast_to(np.asarray(weight, float), (len(f),))
    f["t_mean_c"] = f["t_mean_c"] + w * deltas.loc[m, "dT_C"].to_numpy()
    f["precip_mm"] = f["precip_mm"] * (1 + w * (deltas.loc[m, "dP_ratio"].to_numpy() - 1))
    for c in ("t_min_c", "t_max_c"):
        if c in f:
            f[c] = f[c] + w * deltas.loc[m, "dT_C"].to_numpy()
    return f


def bootstrap_years(obs: pd.DataFrame, ref: tuple[str, str], start_hy: int, end_hy: int, seed: int) -> pd.DataFrame:
    """Build a synthetic daily forcing from start_hy to end_hy by resampling whole hydrological years.

    Leap days: a resampled 365-day year placed into a 366-day target (or vice versa) is aligned by day of
    hydrological year; the missing 29 Feb is filled with the 28 Feb values of the same sampled year
    (documented, deterministic, no random values).
    """
    rng = np.random.default_rng(seed)
    o = obs.loc[slice(*ref)]
    hy = o.index.year + (o.index.month >= 10)
    years = np.unique(hy)
    years = years[[(hy == y).sum() >= 365 for y in years]]
    parts = []
    for y in range(start_hy, end_hy + 1):
        src = o[hy == rng.choice(years)]
        target = pd.date_range(f"{y - 1}-10-01", f"{y}-09-30", freq="D")
        vals = src.reset_index(drop=True)
        if len(vals) < len(target):
            feb28 = np.where((src.index.month == 2) & (src.index.day == 28))[0][0]
            vals = pd.concat([vals.iloc[:feb28 + 1], vals.iloc[[feb28]], vals.iloc[feb28 + 1:]], ignore_index=True)
        elif len(vals) > len(target):
            feb29 = np.where((src.index.month == 2) & (src.index.day == 29))[0][0]
            vals = vals.drop(index=feb29).reset_index(drop=True)
        vals.index = target
        vals["source_year"] = int(src.index[-1].year)
        parts.append(vals)
    return pd.concat(parts)


def transient_weight(index: pd.DatetimeIndex, ref_center: int, horizon_center: int) -> np.ndarray:
    """Linear ramp: 0 at the reference-period centre, 1 at the horizon centre, extrapolated linearly beyond."""
    yrs = index.year + (index.dayofyear - 1) / 365.25
    return np.clip((yrs - ref_center) / (horizon_center - ref_center), 0, None)
