"""Weekly energy balance of the Swiss storage-hydropower system → natural inflow energy.

Balance (all terms in MWh of electrical-energy equivalent over the exact interval [t0, t1) in UTC):

    I_w = ΔS_w + κ·(G_res,w + G_ps,w) − η_rt·P_w + Spill_w

    ΔS_w   = S(t1) − S(t0)            BFE ogd17 energy content (usable electrical energy → no η applied)
    G_res  = ENTSO-E B12 generation    (hydro water reservoir)
    G_ps   = ENTSO-E B10 generation    (hydro pumped storage, incl. natural inflow turbined by mixed plants)
    P      = ENTSO-E B10 consumption   (electricity used for pumping)
    η_rt   = round-trip efficiency: pumping P [MWh_el] adds ≈ η_pump·η_turb·P of storable electrical energy
    κ      = coverage factor ENTSO-E vs. the plants whose lakes are in ogd17 (estimated from BFE ogd51)
    Spill  = unobserved (spill/overflow, evaporation, unmetered releases). Not estimated → I_w is a lower
             bound in spill weeks; the residual diagnostics flag such weeks.

The inflow is defined as natural inflow ENERGY INTO THE STORAGE-PLANT SYSTEM (storage lakes plus water that
passes the storage plants without being stored), valued at the head of the cascade where it is collected.

Weekly flows are computed in MWh and only then converted to mean MW with the actual interval duration.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from ..utils.units import interval_hours, mwh_to_mean_mw


@dataclass(frozen=True)
class BalanceAssumptions:
    eta_rt: tuple[float, float] = (0.70, 0.80)      # uniform prior on round-trip efficiency
    kappa: tuple[float, float] = (0.95, 1.05)       # uniform prior on generation coverage factor
    storage_sigma_rel_capacity: float = 0.002       # 1σ reporting noise of S as fraction of national max
    n_samples: int = 2000
    seed: int = 7
    max_missing_hours_frac: float = 0.02            # weeks with more missing hourly data are flagged


def weekly_intervals(storage: pd.DataFrame, region: str = "CH") -> pd.DataFrame:
    """Consecutive storage observations → intervals with ΔS (MWh) and exact duration."""
    s = storage[storage["region"] == region].sort_values("timestamp_utc").reset_index(drop=True)
    out = pd.DataFrame({
        "t0": s["timestamp_utc"].iloc[:-1].to_numpy(),
        "t1": s["timestamp_utc"].iloc[1:].to_numpy(),
        "S0_mwh": s["storage_gwh"].iloc[:-1].to_numpy(dtype=float) * 1e3,
        "S1_mwh": s["storage_gwh"].iloc[1:].to_numpy(dtype=float) * 1e3,
    })
    out["t0"] = pd.to_datetime(out["t0"], utc=True)
    out["t1"] = pd.to_datetime(out["t1"], utc=True)
    out["hours"] = interval_hours(out["t0"], out["t1"])
    out["dS_mwh"] = out["S1_mwh"] - out["S0_mwh"]
    # Irregular gaps (missing weeks) are kept but flagged – their ΔS spans more than one week.
    out["irregular_interval"] = ~np.isclose(out["hours"], 168.0)
    if "storage_max_gwh" in s:
        out["S_max_mwh"] = s["storage_max_gwh"].iloc[1:].to_numpy(dtype=float) * 1e3
    return out


def aggregate_generation(hourly: pd.DataFrame, intervals: pd.DataFrame) -> pd.DataFrame:
    """Sum ENTSO-E energy (MWh) per interval, separately for B12 gen, B10 gen and B10 consumption.

    ``hourly`` columns: start_utc, resolution, psr_type, direction, mwh.
    """
    h = hourly.copy()
    edges = pd.DatetimeIndex(intervals["t0"]).append(pd.DatetimeIndex(intervals["t1"].iloc[-1:]))
    h["iv"] = pd.cut(h["start_utc"], bins=edges, right=False, labels=False)
    h = h.dropna(subset=["iv"])
    h["iv"] = h["iv"].astype(int)
    keys = {("B12", "generation"): "G_res_mwh", ("B10", "generation"): "G_ps_mwh", ("B10", "consumption"): "P_mwh"}
    res = intervals.copy()
    for (psr, direc), col in keys.items():
        sub = h[(h["psr_type"] == psr) & (h["direction"] == direc)]
        res[col] = sub.groupby("iv")["mwh"].sum(min_count=1).reindex(range(len(res))).to_numpy()
        covered = sub.groupby("iv")["resolution"].apply(lambda r: r.dt.total_seconds().sum() / 3600.0)
        valid = sub.dropna(subset=["mwh"]).groupby("iv")["resolution"].apply(lambda r: r.dt.total_seconds().sum() / 3600.0)
        res[col.replace("_mwh", "_missing_frac")] = 1.0 - (valid.reindex(range(len(res))).fillna(0.0).to_numpy()
                                                           / res["hours"].to_numpy())
        del covered
    return res


def reconstruct_inflows(weekly: pd.DataFrame, assumptions: BalanceAssumptions | None = None,
                        kappa_estimate: tuple[float, float] | None = None) -> pd.DataFrame:
    """Monte Carlo propagation of parameter and measurement uncertainty. Nothing is clipped."""
    a = assumptions or BalanceAssumptions()
    rng = np.random.default_rng(a.seed)
    n = a.n_samples
    eta = rng.uniform(*a.eta_rt, size=n)
    k_lo, k_hi = kappa_estimate or a.kappa
    kappa = rng.uniform(k_lo, k_hi, size=n)

    dS = weekly["dS_mwh"].to_numpy()[:, None]
    G = (weekly["G_res_mwh"] + weekly["G_ps_mwh"]).to_numpy()[:, None]   # NaN stays NaN (never filled)
    P = weekly["P_mwh"].to_numpy()[:, None]
    smax = weekly["S_max_mwh"].to_numpy()[:, None] if "S_max_mwh" in weekly else np.nanmax(weekly["S1_mwh"])
    # Independent reporting noise at both ends of the interval
    noise = rng.normal(0, a.storage_sigma_rel_capacity, size=(len(weekly), n)) * smax * np.sqrt(2)

    samples = dS + noise + kappa[None, :] * G - eta[None, :] * P
    out = weekly.copy()
    out["I_mwh_central"] = (dS + np.mean(a.kappa if kappa_estimate is None else kappa_estimate) * G
                            - np.mean(a.eta_rt) * P)[:, 0]
    q = np.nanpercentile(samples, [5, 50, 95], axis=1)
    out["I_mwh_p05"], out["I_mwh_p50"], out["I_mwh_p95"] = q
    for c in ("I_mwh_central", "I_mwh_p05", "I_mwh_p50", "I_mwh_p95", "dS_mwh", "G_res_mwh", "G_ps_mwh", "P_mwh"):
        out[c.replace("_mwh", "_mw")] = mwh_to_mean_mw(out[c], out["hours"])
    out["data_status"] = "reconstructed"
    out = diagnose(out, a)
    return out


def diagnose(df: pd.DataFrame, a: BalanceAssumptions) -> pd.DataFrame:
    """Flag implausible weeks and attach candidate explanations. Negative inflows are reported, not clipped."""
    d = df.copy()
    flags = []
    for _, r in d.iterrows():
        f = []
        if r["I_mwh_p95"] < 0:
            f.append("negative_inflow_significant")
        elif r["I_mwh_central"] < 0:
            f.append("negative_inflow_within_uncertainty")
        if r.get("irregular_interval", False):
            f.append("irregular_interval")
        for c in ("G_res_missing_frac", "G_ps_missing_frac", "P_missing_frac"):
            if c in r and r[c] > a.max_missing_hours_frac:
                f.append(f"{c.replace('_missing_frac', '')}_incomplete")
        if r["I_mwh_central"] < 0 and r.get("P_mwh", 0) > 0.3 * max(r.get("G_res_mwh", 0) + r.get("G_ps_mwh", 0), 1):
            f.append("pumping_dominated_week:eta_or_coverage_sensitive")
        if r["I_mwh_central"] < 0 and abs(r["dS_mwh"]) < 0.01 * max(r.get("S_max_mwh", 1e9), 1):
            f.append("small_storage_change:reporting_noise_or_timing")
        flags.append(";".join(f))
    d["flags"] = flags
    return d


def coverage_ratio_vs_bfe(entsoe_daily_storage_mwh: pd.Series, bfe_wednesday: pd.DataFrame) -> pd.DataFrame:
    """Compare ENTSO-E (B12+B10 gen) daily energy with BFE ogd51 Wednesday storage-plant production.

    Returns the ratio per Wednesday; its distribution informs the κ prior (coverage of ENTSO-E vs. official
    statistics). ogd51 is a single-day sample, so it is compared day-by-day, never scaled to weeks.
    """
    b = bfe_wednesday.set_index("date_local")["storage_plants_gwh_per_day"] * 1e3
    e = entsoe_daily_storage_mwh.copy()
    e.index = pd.DatetimeIndex(e.index).tz_localize(None).normalize() if getattr(e.index, "tz", None) else e.index
    j = pd.concat({"entsoe_mwh": e, "bfe_mwh": b}, axis=1).dropna()
    j["ratio_bfe_over_entsoe"] = j["bfe_mwh"] / j["entsoe_mwh"]
    return j


def storage_at(storage: pd.DataFrame, when_utc: pd.DatetimeIndex, region: str = "CH") -> np.ndarray:
    """Linear interpolation of weekly storage [MWh] to arbitrary instants (no extrapolation → NaN)."""
    s = storage[storage["region"] == region].sort_values("timestamp_utc")
    x = pd.to_datetime(s["timestamp_utc"], utc=True).astype("int64").to_numpy() / 1e9
    y = s["storage_gwh"].to_numpy(float) * 1e3
    xq = pd.DatetimeIndex(when_utc).astype("int64").to_numpy() / 1e9
    out = np.interp(xq, x, y)
    out[(xq < x.min()) | (xq > x.max())] = np.nan
    return out


def interpolation_error_mwh(storage: pd.DataFrame, region: str = "CH") -> float:
    """Empirical 1σ error of linear interpolation half-way between weekly samples (leave-one-out).

    Month boundaries fall on average ~3.5 days from the nearest sample; predicting sample k from k−1 and k+1
    (a 7-day offset over a 14-day span) gives a conservative (upper-bound) estimate of that error.
    """
    s = storage[storage["region"] == region].sort_values("timestamp_utc")["storage_gwh"].to_numpy(float) * 1e3
    pred = 0.5 * (s[:-2] + s[2:])
    return float(np.nanstd(s[1:-1] - pred))


def reconstruct_monthly_bfe(storage: pd.DataFrame, monthly: pd.DataFrame,
                            eta_rt: tuple[float, float] = (0.70, 0.80), kappa: tuple[float, float] = (0.98, 1.02),
                            n_samples: int = 2000, seed: int = 11) -> pd.DataFrame:
    """National natural inflow energy per calendar month from BFE statistics only (2000 → present).

    I_m = ΔS_m + κ·G_storageplants,m − η_rt·P_pumps,m   with ΔS from weekly ogd17 storage interpolated to the
    month boundaries (00:00 local time) and G, P from ogd35 (full monthly sums).
    """
    rng = np.random.default_rng(seed)
    m = monthly.sort_values("month_start_local").reset_index(drop=True)
    t0 = pd.DatetimeIndex(m["month_start_local"]).tz_localize("Europe/Zurich").tz_convert("UTC")
    t1 = (pd.DatetimeIndex(m["month_start_local"]) + pd.offsets.MonthBegin(1)).tz_localize("Europe/Zurich").tz_convert("UTC")
    out = pd.DataFrame({"t0": t0, "t1": t1, "year": m["Jahr"].to_numpy(), "month": m["Monat"].to_numpy(),
                        "provisional": m["provisional"].to_numpy()})
    out["hours"] = (out["t1"] - out["t0"]).dt.total_seconds() / 3600
    out["S0_mwh"] = storage_at(storage, t0)
    out["S1_mwh"] = storage_at(storage, t1)
    out["dS_mwh"] = out["S1_mwh"] - out["S0_mwh"]
    out["G_mwh"] = m["Erzeugung_Speicherwerk_GWh"].to_numpy(float) * 1e3
    out["P_mwh"] = m["Verbrauch_Speicherpumpen_GWh"].to_numpy(float) * 1e3
    sig = interpolation_error_mwh(storage)
    eta = rng.uniform(*eta_rt, n_samples)
    kap = rng.uniform(*kappa, n_samples)
    noise = rng.normal(0, sig, (len(out), n_samples)) * np.sqrt(2)
    smp = out["dS_mwh"].to_numpy()[:, None] + noise + kap[None] * out["G_mwh"].to_numpy()[:, None] \
        - eta[None] * out["P_mwh"].to_numpy()[:, None]
    out["I_mwh_central"] = out["dS_mwh"] + np.mean(kappa) * out["G_mwh"] - np.mean(eta_rt) * out["P_mwh"]
    out["I_mwh_p05"], out["I_mwh_p50"], out["I_mwh_p95"] = np.nanpercentile(smp, [5, 50, 95], axis=1)
    for c in ("I_mwh_central", "I_mwh_p05", "I_mwh_p50", "I_mwh_p95", "dS_mwh", "G_mwh", "P_mwh"):
        out[c.replace("_mwh", "_mw")] = out[c] / out["hours"]
    out["interp_sigma_mwh"] = sig
    out["flags"] = np.where(out["I_mwh_p95"] < 0, "negative_inflow_significant",
                            np.where(out["I_mwh_central"] < 0, "negative_inflow_within_uncertainty", ""))
    out.loc[out["provisional"], "flags"] = (out.loc[out["provisional"], "flags"] + ";provisional_bfe_month").str.strip(";")
    out.loc[out["dS_mwh"].isna(), "flags"] = "storage_not_available"
    out["data_status"] = "reconstructed"
    out["source"] = "BFE ogd17 + ogd35"
    return out


def climatology_by_week(df: pd.DataFrame, value: str = "I_mw_central", ref: tuple[str, str] | None = None) -> pd.DataFrame:
    x = df.copy()
    x["iso_week"] = x["t0"].dt.tz_convert("Europe/Zurich").dt.isocalendar().week.astype(int)
    if ref:
        x = x[(x["t0"] >= pd.Timestamp(ref[0], tz="UTC")) & (x["t0"] <= pd.Timestamp(ref[1], tz="UTC"))]
    return x.groupby("iso_week")[value].describe(percentiles=[0.1, 0.5, 0.9])
