"""Model A – transparent statistical baseline (benchmark, not a source decomposition).

Features: liquid precipitation, SWE decrease (snowmelt proxy), positive degree days × glacier fraction,
antecedent precipitation/temperature (lags), seasonal harmonics. Models: OLS, non-negative least squares,
ridge. Coefficients are predictive weights and are NOT interpreted as water-source fractions.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import nnls

from .metrics import all_metrics


def build_features(df: pd.DataFrame, glacier_fraction: float, tt: float = 0.0, lags: tuple[int, ...] = (1, 2, 3, 7, 14, 30)) -> pd.DataFrame:
    """``df`` needs precip_mm, t_mean_c and optionally swe_mm (catchment means)."""
    x = pd.DataFrame(index=df.index)
    t = df["t_mean_c"]
    snow = (t <= tt).astype(float)
    x["p_liquid"] = df["precip_mm"] * (1 - snow)
    pdd = (t - tt).clip(lower=0)
    x["pdd"] = pdd
    x["pdd_glacier"] = pdd * glacier_fraction
    if "swe_mm" in df and df["swe_mm"].notna().any():
        x["swe_loss"] = (-df["swe_mm"].diff()).clip(lower=0)
    for k in lags:
        x[f"p_liquid_ma{k}"] = x["p_liquid"].rolling(k, min_periods=k).mean().shift(1)
        x[f"pdd_ma{k}"] = pdd.rolling(k, min_periods=k).mean().shift(1)
        if "swe_loss" in x:
            x[f"swe_loss_ma{k}"] = x["swe_loss"].rolling(k, min_periods=k).mean().shift(1)
    doy = df.index.dayofyear.to_numpy()
    x["sin1"] = np.sin(2 * np.pi * doy / 365.25)
    x["cos1"] = np.cos(2 * np.pi * doy / 365.25)
    return x


def fit_predict(x: pd.DataFrame, y: pd.Series, cal: tuple[str, str], val: tuple[str, str], method: str = "ridge",
                alpha: float = 1.0) -> tuple[pd.Series, dict, dict, pd.Series]:
    d = pd.concat([x, y.rename("y")], axis=1).dropna()
    tr = d.loc[slice(*cal)]
    mu, sd = tr.drop(columns="y").mean(), tr.drop(columns="y").std().replace(0, 1)

    def z(a):
        return (a - mu) / sd

    Xtr = np.column_stack([np.ones(len(tr)), z(tr.drop(columns="y")).to_numpy()])
    ytr = tr["y"].to_numpy()
    if method == "ols":
        beta = np.linalg.lstsq(Xtr, ytr, rcond=None)[0]
    elif method == "ridge":
        reg = alpha * np.eye(Xtr.shape[1])
        reg[0, 0] = 0
        beta = np.linalg.solve(Xtr.T @ Xtr + reg, Xtr.T @ ytr)
    elif method == "nnls":
        # non-negativity on raw (non-standardised, non-negative) drivers; harmonics excluded
        cols = [c for c in x.columns if not c.startswith(("sin", "cos"))]
        Xr = np.column_stack([np.ones(len(tr)), tr[cols].to_numpy()])
        b, _ = nnls(Xr, ytr)
        xa = d[cols].to_numpy()
        pred = pd.Series(np.column_stack([np.ones(len(d)), xa]) @ b, index=d.index)
        coefs = pd.Series(b, index=["intercept", *cols])
        return pred, all_metrics(d.loc[slice(*cal), "y"], pred.loc[slice(*cal)]), \
            all_metrics(d.loc[slice(*val), "y"], pred.loc[slice(*val)]), coefs
    else:
        raise ValueError(method)
    Xall = np.column_stack([np.ones(len(d)), z(d.drop(columns="y")).to_numpy()])
    pred = pd.Series(Xall @ beta, index=d.index)
    coefs = pd.Series(beta, index=["intercept", *x.columns])
    return pred, all_metrics(d.loc[slice(*cal), "y"], pred.loc[slice(*cal)]), \
        all_metrics(d.loc[slice(*val), "y"], pred.loc[slice(*val)]), coefs
