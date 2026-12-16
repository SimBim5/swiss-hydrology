"""Validation designs: split-sample, rolling-origin, dry/wet-year and spatial (leave-catchments-out) tests."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .hbv import HBVModel
from .metrics import all_metrics


def annual_totals(q: pd.Series) -> pd.Series:
    hy = q.index.year + (q.index.month >= 10)
    return q.groupby(hy).sum(min_count=330)


def dry_wet_years(q_obs: pd.Series, quantile: float = 0.2) -> tuple[list[int], list[int]]:
    a = annual_totals(q_obs).dropna()
    return (a[a <= a.quantile(quantile)].index.tolist(), a[a >= a.quantile(1 - quantile)].index.tolist())


def evaluate_years(model: HBVModel, forcing: pd.DataFrame, q_obs: pd.Series, params: dict, years: list[int]) -> dict:
    r = model.run(forcing, params)
    q = r.q_total
    hy = q_obs.index.year + (q_obs.index.month >= 10)
    mask = np.isin(hy, years) & (q_obs.index >= r.spinup_end)
    return all_metrics(q_obs[mask], q.reindex(q_obs.index)[mask])


def rolling_origin(model: HBVModel, forcing: pd.DataFrame, q_obs: pd.Series, calibrate_fn, start_year: int,
                   end_year: int, cal_len: int = 10, val_len: int = 3) -> pd.DataFrame:
    """Calibrate on [y, y+cal_len), validate on the following ``val_len`` years; slide by ``val_len``.

    ``calibrate_fn(cal_window) -> params``. Validation data are never seen by the calibration (no leakage).
    """
    rows = []
    y = start_year
    while y + cal_len + val_len <= end_year + 1:
        cal = (f"{y - 1}-10-01", f"{y + cal_len - 1}-09-30")
        val = (f"{y + cal_len - 1}-10-01", f"{y + cal_len + val_len - 1}-09-30")
        params = calibrate_fn(cal)
        q = model.run(forcing, params).q_total
        m = all_metrics(q_obs.loc[slice(*val)], q.loc[slice(*val)].reindex(q_obs.loc[slice(*val)].index))
        rows.append({"cal_start": cal[0], "val_start": val[0], "val_end": val[1], **m})
        y += val_len
    return pd.DataFrame(rows)


def parameter_sensitivity(model: HBVModel, forcing: pd.DataFrame, q_obs: pd.Series, params: dict,
                          bounds: dict[str, tuple[float, float]], window: tuple[str, str], n: int = 7) -> pd.DataFrame:
    """One-at-a-time sensitivity of KGE and of the ice/snow/rain fractions around the best parameter set."""
    from .metrics import kge
    rows = []
    for name, (lo, hi) in bounds.items():
        for v in np.linspace(lo, hi, n):
            p = dict(params, **{name: v})
            r = model.run(forcing, p)
            q = r.q_total.loc[slice(*window)]
            share = r.q_by_source.loc[slice(*window)].sum() / max(q.sum(), 1e-9)
            rows.append({"param": name, "value": v,
                         "kge": kge(q_obs.loc[slice(*window)], q.reindex(q_obs.loc[slice(*window)].index)),
                         **{f"share_{k}": float(share[k]) for k in share.index}})
    return pd.DataFrame(rows)
