"""Calibration of Model B with differential evolution + GLUE-style behavioural ensemble.

* Objective: KGE on daily discharge in the calibration window (spin-up excluded), optionally combined with
  an SWE term (catchment-mean SWE vs. observed, e.g. CAMELS-CH SWE) and a glacier mass-balance term (GLAMOS),
  so that the partitioning between snow and ice is constrained by independent observations and not by
  discharge alone.
* Equifinality: every parameter set evaluated by the optimiser plus a Latin-hypercube sample is stored; the
  sets above the behavioural threshold form the ensemble used for all source-fraction uncertainty ranges.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.optimize import differential_evolution
from scipy.stats import qmc

from ..utils.logging import get_logger, log_ctx
from .hbv import PARAM_NAMES, HBVModel
from .metrics import all_metrics, kge

log = get_logger("calibration")


@dataclass
class CalibrationResult:
    best_params: dict[str, float]
    best_score: float
    behavioural: pd.DataFrame          # parameter sets + scores above threshold
    all_evaluations: pd.DataFrame
    metrics_cal: dict[str, float]
    metrics_val: dict[str, float]


def _objective_factory(model: HBVModel, forcing: pd.DataFrame, q_obs: pd.Series, window: tuple[str, str],
                       swe_obs: pd.Series | None, glamos_mb: pd.Series | None, weights: dict[str, float],
                       record: list):
    sl = slice(*window)

    def score(params: dict[str, float]) -> float:
        r = model.run(forcing, params)
        q = r.q_total[r.q_total.index >= r.spinup_end]
        s = kge(q_obs.loc[sl], q.loc[sl].reindex(q_obs.loc[sl].index))
        total = weights.get("q", 1.0) * (s if np.isfinite(s) else -10)
        if swe_obs is not None and weights.get("swe", 0) > 0:
            sw = r.states["swe_mm"].loc[sl]
            k = kge(swe_obs.loc[sl], sw.reindex(swe_obs.loc[sl].index))
            total += weights["swe"] * (k if np.isfinite(k) else -10)
        if glamos_mb is not None and weights.get("glacier", 0) > 0:
            sim_mb = _glacier_wide_mb(r, model)
            j = pd.concat({"o": glamos_mb, "s": sim_mb}, axis=1).dropna()
            if len(j) >= 3:
                # scaled absolute error relative to observed variability (1 = perfect)
                err = 1 - np.mean(np.abs(j.s - j.o)) / max(j.o.std(), 100.0)
                total += weights["glacier"] * err
        total /= sum(v for v in weights.values() if v > 0)
        record.append({**params, "score": total, "kge_q": s})
        return total

    return score


def _glacier_wide_mb(r, model: HBVModel) -> pd.Series:
    a = model.c.area_frac[None, :] * r.glacier_frac.to_numpy()
    with np.errstate(invalid="ignore", divide="ignore"):
        mb = (r.glacier_mb.to_numpy() * a).sum(axis=1) / a.sum(axis=1)
    return pd.Series(mb, index=r.glacier_mb.index, name="mb_mmwe")


def calibrate(model: HBVModel, forcing: pd.DataFrame, q_obs: pd.Series, cfg: dict,
              swe_obs: pd.Series | None = None, glamos_mb: pd.Series | None = None,
              weights: dict[str, float] | None = None, fixed: dict[str, float] | None = None) -> CalibrationResult:
    ccfg = cfg["calibration"]
    pcfg = cfg["hbv"]["parameters"]
    fixed = fixed or {}
    if model.c.glacier_area_km2 <= 0:
        fixed.setdefault("CFGLAC", float(pcfg["CFGLAC"]["init"]))   # not identifiable without glaciers
    free = [n for n in PARAM_NAMES if n not in fixed]
    bnds = [(pcfg[n]["min"], pcfg[n]["max"]) for n in free]
    w = weights or {"q": 1.0, "swe": 0.3 if swe_obs is not None else 0.0, "glacier": 0.3 if glamos_mb is not None else 0.0}
    cal = tuple(ccfg["split"]["calibration"])
    val = tuple(ccfg["split"]["validation"])
    record: list[dict] = []
    f = _objective_factory(model, forcing, q_obs, cal, swe_obs, glamos_mb, w, record)

    def neg(x):
        return -f({**fixed, **dict(zip(free, x, strict=True))})

    res = differential_evolution(neg, bnds, maxiter=int(ccfg["maxiter"]), popsize=int(ccfg["popsize"]),
                                 seed=int(ccfg["seed"]), tol=1e-4, polish=False, updating="deferred")
    best = {**fixed, **dict(zip(free, res.x, strict=True))}
    # Latin hypercube for an unbiased behavioural sample (DE samples cluster around the optimum)
    sampler = qmc.LatinHypercube(d=len(free), seed=int(ccfg["seed"]))
    lhs = qmc.scale(sampler.random(1000), [b[0] for b in bnds], [b[1] for b in bnds])
    for x in lhs:
        f({**fixed, **dict(zip(free, x, strict=True))})
    evals = pd.DataFrame(record)
    thr = float(ccfg["behavioural_threshold_kge"])
    beh = evals[evals["kge_q"] >= thr].sort_values("score", ascending=False).head(int(ccfg["n_behavioural_keep"]))
    r = model.run(forcing, best)
    q = r.q_total
    m_cal = all_metrics(q_obs.loc[slice(*cal)], q.loc[slice(*cal)].reindex(q_obs.loc[slice(*cal)].index))
    m_val = all_metrics(q_obs.loc[slice(*val)], q.loc[slice(*val)].reindex(q_obs.loc[slice(*val)].index))
    log_ctx(log, 20, "calibrated", catchment=model.c.name, kge_cal=m_cal["kge"], kge_val=m_val["kge"],
            n_behavioural=len(beh))
    return CalibrationResult(best, -float(res.fun), beh, evals, m_cal, m_val)
