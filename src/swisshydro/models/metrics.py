"""Performance metrics. All functions ignore pairs where either value is NaN (never imputed)."""

from __future__ import annotations

import numpy as np
import pandas as pd


def _pair(obs, sim):
    o = np.asarray(obs, float)
    s = np.asarray(sim, float)
    m = np.isfinite(o) & np.isfinite(s)
    return o[m], s[m]


def rmse(obs, sim) -> float:
    o, s = _pair(obs, sim)
    return float(np.sqrt(np.mean((s - o) ** 2))) if len(o) else np.nan


def mae(obs, sim) -> float:
    o, s = _pair(obs, sim)
    return float(np.mean(np.abs(s - o))) if len(o) else np.nan


def pbias(obs, sim) -> float:
    """Percent bias: 100·Σ(sim−obs)/Σobs (positive = overestimation)."""
    o, s = _pair(obs, sim)
    return float(100 * (s.sum() - o.sum()) / o.sum()) if len(o) and o.sum() != 0 else np.nan


def r2(obs, sim) -> float:
    o, s = _pair(obs, sim)
    return float(np.corrcoef(o, s)[0, 1] ** 2) if len(o) > 2 else np.nan


def nse(obs, sim) -> float:
    """Nash & Sutcliffe (1970)."""
    o, s = _pair(obs, sim)
    if len(o) < 2:
        return np.nan
    return float(1 - np.sum((s - o) ** 2) / np.sum((o - o.mean()) ** 2))


def log_nse(obs, sim, eps: float | None = None) -> float:
    o, s = _pair(obs, sim)
    e = eps if eps is not None else 0.01 * np.mean(o)
    m = (o + e > 0) & (s + e > 0)        # statistical models can predict negative flow: excluded, not altered
    return nse(np.log(o[m] + e), np.log(s[m] + e))


def kge(obs, sim) -> float:
    """Kling–Gupta efficiency (Gupta et al., 2009): 1 − sqrt((r−1)² + (α−1)² + (β−1)²), α = σs/σo."""
    o, s = _pair(obs, sim)
    if len(o) < 3 or o.std() == 0:
        return np.nan
    r = np.corrcoef(o, s)[0, 1]
    alpha = s.std() / o.std()
    beta = s.mean() / o.mean()
    return float(1 - np.sqrt((r - 1) ** 2 + (alpha - 1) ** 2 + (beta - 1) ** 2))


def seasonal_volume_error(obs: pd.Series, sim: pd.Series) -> dict[str, float]:
    """Relative volume error per meteorological season [%]."""
    df = pd.concat({"o": obs, "s": sim}, axis=1).dropna()
    m = df.index.month
    seasons = {"DJF": [12, 1, 2], "MAM": [3, 4, 5], "JJA": [6, 7, 8], "SON": [9, 10, 11]}
    return {k: float(100 * (df.s[np.isin(m, v)].sum() - df.o[np.isin(m, v)].sum()) / df.o[np.isin(m, v)].sum())
            for k, v in seasons.items() if df.o[np.isin(m, v)].sum() > 0}


def peak_timing_error_days(obs: pd.Series, sim: pd.Series) -> float:
    """Mean absolute difference (days) between the day of annual maximum in obs and sim (hydrological years)."""
    df = pd.concat({"o": obs, "s": sim}, axis=1).dropna()
    hy = df.index.year + (df.index.month >= 10)
    errs = []
    for _, g in df.groupby(hy):
        if len(g) < 330:
            continue
        errs.append(abs((g.o.idxmax() - g.s.idxmax()).days))
    return float(np.mean(errs)) if errs else np.nan


def annual_water_balance_error(obs: pd.Series, sim: pd.Series) -> float:
    df = pd.concat({"o": obs, "s": sim}, axis=1).dropna()
    hy = df.index.year + (df.index.month >= 10)
    a = df.groupby(hy).sum()
    return float(np.mean(100 * (a.s - a.o) / a.o))


def all_metrics(obs: pd.Series, sim: pd.Series) -> dict[str, float]:
    out = {"n": int(pd.concat([obs, sim], axis=1).dropna().shape[0]),
           "rmse": rmse(obs, sim), "mae": mae(obs, sim), "pbias": pbias(obs, sim), "r2": r2(obs, sim),
           "nse": nse(obs, sim), "log_nse": log_nse(obs, sim), "kge": kge(obs, sim),
           "peak_timing_error_d": peak_timing_error_days(obs, sim),
           "annual_wb_error_pct": annual_water_balance_error(obs, sim)}
    out.update({f"svol_{k}": v for k, v in seasonal_volume_error(obs, sim).items()})
    return out
