"""Model-based regional inflow estimates (Wallis, Graubünden, Tessin, Übrige Schweiz).

Public weekly generation exists only at national level. Regional natural inflows are therefore NOT
identifiable from data alone. This module produces *estimates* under explicit, testable constraints:

  1. Σ_r G_r = G_CH − η_rt·P_CH             (national net turbined energy is conserved)
  2. G_r ≥ max(0, −ΔS_r)                     (a region whose storage fell must have released at least that)
  3. G_r is as close as possible to a prior share w_r·G (weighted least squares)

The prior shares w_r come from public plant statistics (BFE WASTA: expected production of storage and
pumped-storage plants per canton → region). They are perturbed with a Dirichlet distribution to express
uncertainty. Results are labelled ``data_status = "estimated"`` and must never be shown as measured.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

REGION_OF_CANTON = {"VS": "VS", "GR": "GR", "TI": "TI"}


def prior_shares_from_wasta(wasta: pd.DataFrame, canton_col: str, type_col: str, prod_col: str,
                            storage_types: tuple[str, ...]) -> pd.Series:
    """Expected production of storage-type plants aggregated to BFE regions → shares summing to 1."""
    w = wasta[wasta[type_col].isin(storage_types)].copy()
    w["region"] = w[canton_col].map(REGION_OF_CANTON).fillna("OTHER")
    s = w.groupby("region")[prod_col].sum()
    s = s.reindex(["VS", "GR", "TI", "OTHER"]).fillna(0.0)
    if s.sum() <= 0:
        raise ValueError("no storage plant production found in WASTA subset")
    return s / s.sum()


def constrained_allocation(total: float, prior: np.ndarray, lower: np.ndarray) -> np.ndarray:
    """min Σ (x_r − p_r·T)² / p_r  s.t. Σ x_r = T, x_r ≥ l_r   (water-filling, exact for this QP).

    If Σ l_r > T the constraints are infeasible: the lower bounds are returned and the infeasibility is
    signalled by the caller through the residual (Σ x − T > 0).
    """
    p = np.clip(np.asarray(prior, float), 1e-9, None)
    p = p / p.sum()
    lo = np.asarray(lower, float)
    if np.isnan(total):
        return np.full_like(p, np.nan)
    if lo.sum() >= total:
        return lo.copy()
    free = np.ones_like(p, dtype=bool)
    x = np.zeros_like(p)
    for _ in range(len(p) + 1):
        remaining = total - lo[~free].sum()
        x[free] = p[free] / p[free].sum() * remaining
        x[~free] = lo[~free]
        viol = free & (x < lo)
        if not viol.any():
            break
        free &= ~viol
    return x


def allocate(weekly_regional_dS: pd.DataFrame, national: pd.DataFrame, prior: pd.Series,
             eta_rt: float = 0.75, n_samples: int = 500, concentration: float = 50.0, seed: int = 3) -> pd.DataFrame:
    """Regional inflow estimates with Dirichlet-perturbed priors.

    ``weekly_regional_dS``: index = interval id, columns = regions (ΔS in MWh).
    ``national``: columns G_res_mwh, G_ps_mwh, P_mwh, hours (same index).
    """
    regions = ["VS", "GR", "TI", "OTHER"]
    rng = np.random.default_rng(seed)
    p0 = prior.reindex(regions).to_numpy(float)
    net = (national["G_res_mwh"] + national["G_ps_mwh"] - eta_rt * national["P_mwh"]).to_numpy()
    dS = weekly_regional_dS[regions].to_numpy(float)
    lower = np.clip(-dS, 0, None)
    draws = rng.dirichlet(p0 * concentration, size=n_samples)
    res = np.empty((len(net), len(regions), n_samples))
    infeasible = np.zeros(len(net), dtype=bool)
    for i in range(len(net)):
        for k in range(n_samples):
            g = constrained_allocation(net[i], draws[k], lower[i])
            res[i, :, k] = dS[i] + g
        infeasible[i] = lower[i].sum() > net[i] if not np.isnan(net[i]) else False
    rows = []
    for j, r in enumerate(regions):
        q = np.nanpercentile(res[:, j, :], [5, 50, 95], axis=1)
        rows.append(pd.DataFrame({
            "interval": weekly_regional_dS.index, "region": r,
            "I_mwh_p05": q[0], "I_mwh_p50": q[1], "I_mwh_p95": q[2],
            "I_mw_p50": q[1] / national["hours"].to_numpy(),
            "constraint_infeasible": infeasible, "data_status": "estimated",
        }))
    return pd.concat(rows, ignore_index=True)
