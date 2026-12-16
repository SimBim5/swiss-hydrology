"""Historical indicators and trend tests computed from observed / reconstructed data only."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .trends import pettitt, trend_test


def _row(dataset: str, entity: str, variable: str, unit: str, series: pd.Series, ref: tuple[int, int] = (1991, 2020)) -> dict:
    s = series.dropna().sort_index()
    t = trend_test(s.to_numpy())
    cp_idx, cp_p = pettitt(s.to_numpy()) if len(s) >= 10 else (None, np.nan)
    in_ref = s[(s.index >= ref[0]) & (s.index <= ref[1])]
    return {"dataset": dataset, "entity": entity, "variable": variable, "unit": unit,
            "first_year": int(s.index.min()) if len(s) else None, "last_year": int(s.index.max()) if len(s) else None,
            "n_years": t.n, "mean": float(s.mean()) if len(s) else np.nan,
            "ref_mean_1991_2020": float(in_ref.mean()) if len(in_ref) >= 20 else np.nan,
            "sen_slope_per_decade": 10 * t.slope_per_step, "slope_ci_low_per_decade": 10 * t.slope_ci_low,
            "slope_ci_high_per_decade": 10 * t.slope_ci_high, "p_hamed_rao": t.p_hamed_rao, "p_tfpw": t.p_tfpw,
            "lag1_autocorr": t.lag1_autocorr, "verdict": t.verdict,
            "pettitt_year": int(s.index[cp_idx]) if cp_idx is not None and len(s) else None, "pettitt_p": cp_p}


def inflow_indicators(monthly: pd.DataFrame) -> pd.DataFrame:
    """Annual (hydrological-year) indicators from the monthly reconstruction; complete years only."""
    m = monthly.copy()
    m["hy"] = m["year"] + (m["month"] >= 10)
    full = m.groupby("hy")["month"].nunique() == 12
    m = m[m["hy"].isin(full[full].index)]
    winter = m["month"].isin([10, 11, 12, 1, 2, 3])
    out = pd.DataFrame({
        "inflow_twh": m.groupby("hy")["I_mwh_central"].sum() / 1e6,
        "inflow_twh_p05": m.groupby("hy")["I_mwh_p05"].sum() / 1e6,
        "inflow_twh_p95": m.groupby("hy")["I_mwh_p95"].sum() / 1e6,
        "winter_inflow_twh": m[winter].groupby("hy")["I_mwh_central"].sum() / 1e6,
        "summer_inflow_twh": m[~winter].groupby("hy")["I_mwh_central"].sum() / 1e6,
        "pumping_twh": m.groupby("hy")["P_mwh"].sum() / 1e6,
        "provisional_months": m.groupby("hy")["provisional"].sum(),
    })
    # timing: month index (Oct = 1) in which 50 % of the annual inflow has arrived (linear within month)
    def centroid(g):
        g = g.sort_values(["year", "month"])
        c = g["I_mwh_central"].clip(lower=0).cumsum() / g["I_mwh_central"].clip(lower=0).sum()
        k = int(np.argmax(c.to_numpy() >= 0.5))
        prev = c.iloc[k - 1] if k > 0 else 0.0
        return k + (0.5 - prev) / (c.iloc[k] - prev)
    out["half_inflow_month_since_oct"] = m.groupby("hy").apply(centroid, include_groups=False)
    out["data_status"] = "reconstructed"
    return out


def swe_indicators(swe: pd.DataFrame, min_obs: int = 8) -> pd.DataFrame:
    """Per station and hydrological year: max SWE and its date (biweekly manual data → ±1 week timing)."""
    d = swe.dropna(subset=["swe_mm"]).copy()
    d["hy"] = d["date"].dt.year + (d["date"].dt.month >= 10)
    rows = []
    for (st, hy), g in d.groupby(["station", "hy"]):
        if len(g) < min_obs:
            continue
        i = g["swe_mm"].idxmax()
        rows.append({"station": st, "hy": hy, "max_swe_mm": g.loc[i, "swe_mm"],
                     "doy_max_swe_since_oct": (g.loc[i, "date"] - pd.Timestamp(hy - 1, 10, 1)).days,
                     "mean_swe_apr1_mm": g.loc[g["date"].dt.month == 4, "swe_mm"].mean()})
    out = pd.DataFrame(rows)
    out["data_status"] = "observed"
    return out


def glacier_indicators(mb: pd.DataFrame, min_years: int = 30) -> pd.DataFrame:
    g = mb.dropna(subset=["annual_mb_mmwe"])
    counts = g.groupby("glacier")["hydrological_year"].nunique()
    keep = counts[counts >= min_years].index
    return g[g["glacier"].isin(keep)]


def trend_table(inflow: pd.DataFrame | None, swe: pd.DataFrame | None, glac: pd.DataFrame | None,
                discharge: dict[str, pd.Series] | None = None) -> pd.DataFrame:
    rows = []
    if inflow is not None:
        for v, u in (("inflow_twh", "TWh"), ("winter_inflow_twh", "TWh"), ("summer_inflow_twh", "TWh"),
                     ("half_inflow_month_since_oct", "months since 1 Oct"), ("pumping_twh", "TWh")):
            rows.append(_row("natural_inflow_CH (BFE)", "CH", v, u, inflow[v]))
    if swe is not None:
        for st, g in swe.groupby("station"):
            s = g.set_index("hy")
            rows.append(_row("SLF GCOS SWE", st, "max_swe_mm", "mm", s["max_swe_mm"]))
            rows.append(_row("SLF GCOS SWE", st, "doy_max_swe_since_oct", "days", s["doy_max_swe_since_oct"]))
    if glac is not None:
        for gl, g in glac.groupby("glacier"):
            s = g.groupby("hydrological_year")["annual_mb_mmwe"].mean()
            rows.append(_row("GLAMOS", gl, "annual_mb_mmwe", "mm w.e.", s))
    for gid, q in (discharge or {}).items():
        hy = q.index.year + (q.index.month >= 10)
        for var, months, minn in (("annual_q_mm", None, 347), ("jja_q_mm", [6, 7, 8], 87), ("djf_q_mm", [12, 1, 2], 85)):
            x = q if months is None else q[q.index.month.isin(months)]
            h = x.index.year + (x.index.month >= 10)
            a = x.groupby(h).sum(min_count=minn)
            rows.append(_row("CAMELS-CH discharge", str(gid), var, "mm", a))
        del hy
    return pd.DataFrame(rows)
