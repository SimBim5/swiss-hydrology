"""Peak Water analysis.

Four distinct quantities are analysed separately (they generally peak in different years):
  1. annual glacier ICE-melt runoff                      (origin tag ICE at the outlet)
  2. annual total runoff from the glacierised area       (all tags generated on the glacier part)
  3. annual total catchment discharge
  4. annual glacier-related reservoir inflow energy      (ICE share × inflow energy, where a reservoir link exists)

Peak year estimation: the annual series (observed+simulated history, then projected ensemble) is smoothed with
a centred moving window (default 11 years, i.e. climate-scale), the maximum of the smoothed series is the peak.
Uncertainty: peak years are computed for every behavioural parameter set × climate ensemble member; the
distribution gives the confidence interval.

Classification relative to a reference year (default: last complete observed year):
  likely_before_peak  – P(peak > ref + 5) ≥ 0.66
  likely_after_peak   – P(peak < ref − 5) ≥ 0.66
  likely_near_peak    – P(|peak − ref| ≤ 5) ≥ 0.66
  insufficient_evidence – otherwise, or if the ensemble is too small (< 10 members) or the peak sits at the
                          edge of the analysed period (edge peaks are not identifiable)
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def smoothed_peak_year(annual: pd.Series, window: int = 11) -> tuple[int | None, bool]:
    s = annual.dropna().sort_index()
    if len(s) < window + 2:
        return None, True
    sm = s.rolling(window, center=True, min_periods=window).mean().dropna()
    yr = int(sm.idxmax())
    at_edge = yr in (int(sm.index.min()), int(sm.index.max()))
    return yr, at_edge


def peak_distribution(ensemble: pd.DataFrame, window: int = 11) -> pd.DataFrame:
    """``ensemble``: index = year, columns = members. Returns per-member peak year and edge flag."""
    rows = []
    for col in ensemble.columns:
        y, edge = smoothed_peak_year(ensemble[col], window)
        rows.append({"member": col, "peak_year": y, "at_edge": edge})
    return pd.DataFrame(rows)


def classify(dist: pd.DataFrame, ref_year: int, tol: int = 5, p_thr: float = 0.66, min_members: int = 10) -> dict:
    """Probabilistic class relative to ``ref_year``.

    Interior peaks give a peak year. Edge maxima carry direction only: a maximum at the END of the period
    means "still rising" (counts towards before-peak), at the START "declining throughout" (after-peak).
    """
    d = dist[dist["peak_year"].notna()]
    n = len(d)
    edge_frac = float(dist["at_edge"].mean()) if len(dist) else 1.0
    if n < min_members:
        return {"class": "insufficient_evidence", "n_valid": int((~d["at_edge"]).sum()), "edge_fraction": edge_frac}
    interior = d[~d["at_edge"]]
    edge = d[d["at_edge"]]
    py = interior["peak_year"].astype(int).to_numpy()
    end_edge = int((edge["peak_year"] >= ref_year).sum())
    start_edge = len(edge) - end_edge
    p_before = (np.sum(py > ref_year + tol) + end_edge) / n
    p_after = (np.sum(py < ref_year - tol) + start_edge) / n
    p_near = np.sum(np.abs(py - ref_year) <= tol) / n
    cls = "insufficient_evidence"
    if p_before >= p_thr:
        cls = "likely_before_peak"
    elif p_after >= p_thr:
        cls = "likely_after_peak"
    elif p_near >= p_thr:
        cls = "likely_near_peak"
    out = {"class": cls, "p_before": float(p_before), "p_near": float(p_near), "p_after": float(p_after),
           "n_valid": int(len(interior)), "edge_fraction": edge_frac}
    if len(py):
        out.update({"peak_year_median": float(np.median(py)), "peak_year_p05": float(np.percentile(py, 5)),
                    "peak_year_p95": float(np.percentile(py, 95))})
    return out


def annual_quantities(q_by_source: pd.DataFrame, glacier_runoff: pd.Series | None = None) -> pd.DataFrame:
    hy = q_by_source.index.year + (q_by_source.index.month >= 10)
    a = q_by_source.groupby(hy).sum(min_count=360)
    out = pd.DataFrame({"icemelt_runoff_mm": a["icemelt"], "total_runoff_mm": a.sum(axis=1, min_count=1)})
    if glacier_runoff is not None:
        out["glacierised_area_runoff_mm"] = glacier_runoff.groupby(hy).sum(min_count=360)
    return out
