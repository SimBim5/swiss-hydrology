"""Scenario engine: propagate forcing changes through Model B for an ensemble.

For each scenario and ensemble member:
  1. modify meteorological forcing (delta change, transient for projections)
  2–6. run the HBV model (rain/snow partitioning, snow, glacier with Δh geometry, soil, groundwater, routing)
  7. aggregate discharge by source over climatological windows (never single calendar years)
Hydropower translation is done in ``hydropower.generation_potential``.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..models.hbv import Catchment, HBVModel
from .delta import apply_deltas, bootstrap_years, sensitivity_deltas, transient_weight


@dataclass
class ScenarioOutput:
    scenario: str
    scenario_class: str        # "projection" | "sensitivity" | "baseline"
    window_stats: pd.DataFrame  # per window × member: annual & seasonal volumes by source
    annual: pd.DataFrame        # per year × member: annual volumes by source (for Peak Water)


def _window_stats(q: pd.DataFrame, windows: dict[str, tuple[str, str]], member: str) -> list[dict]:
    rows = []
    for name, (a, b) in windows.items():
        x = q.loc[a:b]
        if len(x) < 360 * 5:
            continue
        n_years = len(x) / 365.25
        m = x.index.month
        winter = (m >= 10) | (m <= 3)
        rec = {"window": name, "member": member}
        for tag in q.columns:
            rec[f"annual_{tag}_mm"] = x[tag].sum() / n_years
            rec[f"winter_{tag}_mm"] = x.loc[winter, tag].sum() / n_years
            rec[f"summer_{tag}_mm"] = x.loc[~winter, tag].sum() / n_years
        monthly = x.sum(axis=1).groupby(m).sum() / n_years
        for mo, v in monthly.items():
            rec[f"month_{mo:02d}_total_mm"] = v
        rows.append(rec)
    return rows


def run_sensitivity(catchment: Catchment, forcing: pd.DataFrame, params_list: list[dict], spec: dict,
                    name: str, ref: tuple[str, str]) -> ScenarioOutput:
    """Static-glacier stress test on the reference period. Labelled 'sensitivity'."""
    d = sensitivity_deltas(spec)
    f = apply_deltas(forcing.loc[slice(*ref)], d)
    rows, annual = [], []
    for i, p in enumerate(params_list):
        r = HBVModel(catchment).run(f, p)
        q = r.q_by_source[r.q_by_source.index >= r.spinup_end]
        rows += _window_stats(q, {"reference_perturbed": (str(q.index[0].date()), ref[1])}, f"p{i}")
        hy = q.index.year + (q.index.month >= 10)
        annual.append(q.groupby(hy).sum().assign(member=f"p{i}"))
    return ScenarioOutput(name, "sensitivity", pd.DataFrame(rows), pd.concat(annual))


def run_projection(catchment: Catchment, obs_forcing: pd.DataFrame, params_list: list[dict],
                   member_deltas: dict[str, dict[str, pd.DataFrame]], horizons: dict[str, tuple[str, str]],
                   ref: tuple[str, str], start_hy: int, end_hy: int, n_boot: int = 5,
                   name: str = "projection") -> ScenarioOutput:
    """Transient runs with Δh glacier evolution.

    ``member_deltas[climate_member][horizon] -> monthly deltas``; deltas between horizons are interpolated
    piecewise-linearly in time via the furthest horizon ramp (documented simplification).
    """
    ref_center = (pd.Timestamp(ref[0]).year + pd.Timestamp(ref[1]).year) // 2
    rows, annual = [], []
    far = max(horizons, key=lambda h: pd.Timestamp(horizons[h][1]))
    far_center = (pd.Timestamp(horizons[far][0]).year + pd.Timestamp(horizons[far][1]).year) // 2
    for cm, deltas in member_deltas.items():
        for b in range(n_boot):
            syn = bootstrap_years(obs_forcing, ref, start_hy, end_hy, seed=1000 + b)
            w = transient_weight(syn.index, ref_center, far_center)
            f = apply_deltas(syn, deltas[far], w)
            for i, p in enumerate(params_list):
                r = HBVModel(catchment, dynamic_glacier=True, spinup_years=0).run(f, p)
                mem = f"{cm}|boot{b}|p{i}"
                rows += _window_stats(r.q_by_source, horizons, mem)
                hy = r.q_by_source.index.year + (r.q_by_source.index.month >= 10)
                ann = r.q_by_source.groupby(hy).sum()
                ann["glacier_frac_total"] = (r.glacier_frac.to_numpy() * catchment.area_frac[None, :]).sum(axis=1)
                annual.append(ann.assign(member=mem))
    return ScenarioOutput(name, "projection", pd.DataFrame(rows), pd.concat(annual))


def summarise(out: ScenarioOutput, quantiles=(0.05, 0.5, 0.95)) -> pd.DataFrame:
    num = out.window_stats.drop(columns=["member"]).groupby("window")
    res = num.quantile(list(quantiles)).unstack()
    res.columns = [f"{c}_q{int(q * 100):02d}" for c, q in res.columns]
    res.insert(0, "scenario_class", out.scenario_class)
    res.insert(0, "scenario", out.scenario)
    res["n_members"] = out.window_stats.groupby("window")["member"].nunique()
    return res


def relative_change(fut: pd.DataFrame, base: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    return (fut[cols] - base[cols].to_numpy()) / np.where(base[cols].to_numpy() == 0, np.nan, base[cols].to_numpy())
