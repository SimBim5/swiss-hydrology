"""Model B – HBV-inspired, semi-distributed (elevation bands), glacier-enabled, with source tagging.

Structure per elevation band b (catchment area fraction a_b, glacier fraction g_b):
  ice-free part (1−g_b): snow routine → soil routine → recharge to the catchment response routine
  glacier part  (g_b)  : snow routine on the glacier surface; exposed-ice melt; outflow goes directly to the
                         upper response zone (no soil on ice)
Catchment-lumped response routine (upper / lower zone) and MAXBAS routing, as in HBV-light (Seibert & Vis, 2012).

All stores carry ORIGIN tags (rain / snowmelt / icemelt / unclassified), see hydrology/source_tracking.py.
Water balance (catchment mm): ΣP + ΣIceMelt = ΣQ + ΣET + ΔStorage, checked every day.

Glacier area:
  mode 0 – prescribed: glacier fraction per band and hydrological year from observations (e.g. CAMELS-CH)
  mode 1 – dynamic   : Δh-parameterisation updated at the end of each hydrological year
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd
from numba import njit

from ..hydrology.glaciers import DH_PARAMS, delta_h_update, size_class
from ..hydrology.groundwater import response_step
from ..hydrology.pet import extraterrestrial_radiation
from ..hydrology.precipitation import band_precipitation, band_temperature, snow_fraction
from ..hydrology.routing import maxbas_weights, route_step
from ..hydrology.snow import ice_melt, snow_step
from ..hydrology.soil import soil_step
from ..hydrology.source_tracking import ICE, INIT, NTAG, TAG_NAMES, total

PARAM_NAMES = ("TT", "TTI", "CFMAX", "CFGLAC", "SFCF", "PCALT", "CFR", "CWH", "FC", "LP", "BETA",
               "PERC", "UZL", "K0", "K1", "K2", "MAXBAS")


@dataclass
class Catchment:
    """Static description. Elevation bands: mean elevation [m], area fraction (Σ=1), glacier fraction (0–1)."""
    name: str
    area_km2: float
    z_ref: float                       # elevation the forcing refers to [m]
    lat_deg: float
    z_bands: np.ndarray
    area_frac: np.ndarray
    glacier_frac: np.ndarray           # initial (or reference) glacier fraction per band
    glacier_frac_by_year: pd.DataFrame | None = None   # index: hydrological year, columns: band index
    ice_thickness_m: np.ndarray | None = None          # for dynamic glacier mode
    meta: dict = field(default_factory=dict)

    def __post_init__(self) -> None:
        self.z_bands = np.asarray(self.z_bands, float)
        self.area_frac = np.asarray(self.area_frac, float)
        self.glacier_frac = np.asarray(self.glacier_frac, float)
        if not np.isclose(self.area_frac.sum(), 1.0, atol=1e-6):
            raise ValueError(f"area fractions must sum to 1 (got {self.area_frac.sum():.6f})")
        if np.any((self.glacier_frac < 0) | (self.glacier_frac > 1)):
            raise ValueError("glacier fractions must be in [0, 1]")

    @property
    def glacier_area_km2(self) -> float:
        return float((self.area_frac * self.glacier_frac).sum() * self.area_km2)


@njit(cache=True)
def _kernel(P, T, RE, hyd_year_idx, year_end, z, afrac, gfrac_years, z_ref, lapse, p, weights,
            dynamic, thick, dh_gamma, dh_a, dh_b, dh_c, pass_through, sm_init_frac, lz_init):
    nd = P.shape[0]
    nb = z.shape[0]
    ny = gfrac_years.shape[0]
    TT, TTI, CFMAX, CFGLAC, SFCF, PCALT, CFR, CWH, FC, LP, BETA, PERC, UZL, K0, K1, K2 = (
        p[0], p[1], p[2], p[3], p[4], p[5], p[6], p[7], p[8], p[9], p[10], p[11], p[12], p[13], p[14], p[15])

    # states (mm over the area of the respective band part)
    sol = np.zeros((nb, 2, NTAG))
    liq = np.zeros((nb, 2, NTAG))
    sm = np.zeros((nb, NTAG))
    for b in range(nb):
        sm[b, INIT] = sm_init_frac * FC
    uz = np.zeros(NTAG)
    lz = np.zeros(NTAG)
    lz[INIT] = lz_init
    buf = np.zeros((weights.shape[0], NTAG))
    g = gfrac_years[0].copy()

    q_tag = np.zeros((nd, NTAG))
    et_out = np.zeros(nd)
    swe_out = np.zeros(nd)
    sm_out = np.zeros(nd)
    gw_out = np.zeros(nd)
    icemelt_out = np.zeros(nd)
    snowmelt_out = np.zeros(nd)
    wb_err = np.zeros(nd)
    gmb = np.zeros((ny, nb))          # annual glacier-surface mass balance per band [mm w.e.]
    gfr = np.zeros((ny, nb))
    firn_out = np.zeros(nd)           # snow converted to firn/ice at year end (leaves the water cycle)
    glac_out = np.zeros(nd)           # water released from the glacier part (all tags) – "runoff from glacierised area"

    s_prev = _storage_total(afrac, sol, liq, sm, uz, lz, buf, g)
    # scratch vectors (allocated once; numba allocations inside the loop dominate runtime otherwise)
    recharge = np.zeros(NTAG)
    out = np.zeros(NTAG)
    rech = np.zeros(NTAG)
    eto = np.zeros(NTAG)
    q_gw = np.zeros(NTAG)
    q = np.zeros(NTAG)
    for d in range(nd):
        yi = hyd_year_idx[d]
        if dynamic == 0:
            g_new = gfrac_years[yi]
            # mass-conserving transfer of storage when glacier fraction changes
            for b in range(nb):
                if g_new[b] != g[b]:
                    _transfer(sol, liq, sm, b, g[b], g_new[b])
                    g[b] = g_new[b]
        recharge[:] = 0.0
        p_in = 0.0
        ice_in = 0.0
        et_d = 0.0
        for b in range(nb):
            tb = band_temperature(T[d], z[b], z_ref, lapse)
            pb = band_precipitation(P[d], z[b], z_ref, PCALT)
            fs = snow_fraction(tb, TT, TTI)
            snowfall = pb * fs * SFCF
            rain = pb * (1.0 - fs)
            pet = RE[d] / 2.45 * (tb + 5.0) / 100.0 if tb + 5.0 > 0.0 else 0.0
            for k in range(2):
                frac = (1.0 - g[b]) if k == 0 else g[b]
                if frac <= 0.0:
                    continue
                w = afrac[b] * frac
                p_in += w * (snowfall + rain)
                out[:] = 0.0
                melt, unused = snow_step(sol[b, k], liq[b, k], snowfall, rain, tb, TT, CFMAX, CFR, CWH, out)
                snowmelt_out[d] += w * melt
                if k == 0:
                    rech[:] = 0.0
                    eto[:] = 0.0
                    soil_step(sm[b], out, pet, FC, LP, BETA, rech, eto, pass_through)
                    et_d += w * total(eto)
                    for t_ in range(NTAG):
                        recharge[t_] += w * rech[t_]
                else:
                    im = 0.0
                    if total(sol[b, 1]) <= 0.0:
                        im = ice_melt(tb, TT, CFMAX, CFGLAC, unused)
                    out[ICE] += im
                    ice_in += w * im
                    icemelt_out[d] += w * im
                    glac_out[d] += w * total(out)
                    for t_ in range(NTAG):
                        recharge[t_] += w * out[t_]
                    # surface mass balance of the glacier part: inputs minus everything that left (incl. ice)
                    gmb[yi, b] += snowfall + rain - total(out)
        q_gw[:] = 0.0
        response_step(uz, lz, recharge, PERC, UZL, K0, K1, K2, q_gw)
        q[:] = 0.0
        route_step(buf, q_gw, weights, q)
        for t_ in range(NTAG):
            q_tag[d, t_] = q[t_]
        et_out[d] = et_d

        # end of hydrological year: firnification of residual snow on glaciers, glacier geometry update
        if year_end[d]:
            for b in range(nb):
                if g[b] > 0.0:
                    left = total(sol[b, 1]) + total(liq[b, 1])
                    firn_out[d] += afrac[b] * g[b] * left
                    for t_ in range(NTAG):
                        sol[b, 1, t_] = 0.0
                        liq[b, 1, t_] = 0.0
            if dynamic == 1:
                g_upd = g.copy()
                delta_h_update(z, afrac, g_upd, thick, gmb[yi], dh_gamma, dh_a, dh_b, dh_c)
                for b in range(nb):
                    if g_upd[b] != g[b]:
                        _transfer(sol, liq, sm, b, g[b], g_upd[b])
                        g[b] = g_upd[b]

        s_now = _storage_total(afrac, sol, liq, sm, uz, lz, buf, g)
        wb_err[d] = p_in + ice_in - total(q) - et_d - firn_out[d] - (s_now - s_prev)
        s_prev = s_now
        # diagnostics
        sw = 0.0
        smm = 0.0
        for b in range(nb):
            sw += afrac[b] * ((1.0 - g[b]) * (total(sol[b, 0]) + total(liq[b, 0]))
                              + g[b] * (total(sol[b, 1]) + total(liq[b, 1])))
            smm += afrac[b] * (1.0 - g[b]) * total(sm[b])
        swe_out[d] = sw
        sm_out[d] = smm
        for b in range(nb):
            gfr[yi, b] = g[b]
        gw_out[d] = total(uz) + total(lz)
    return q_tag, et_out, swe_out, sm_out, gw_out, icemelt_out, snowmelt_out, firn_out, glac_out, wb_err, gmb, gfr


@njit(cache=True)
def _storage_total(afrac, sol, liq, sm, uz, lz, buf, g):
    s = 0.0
    for b in range(afrac.shape[0]):
        s += afrac[b] * (1.0 - g[b]) * (total(sol[b, 0]) + total(liq[b, 0]) + total(sm[b]))
        s += afrac[b] * g[b] * (total(sol[b, 1]) + total(liq[b, 1]))
    s += total(uz) + total(lz)
    for i in range(buf.shape[0]):
        s += total(buf[i])
    return s


@njit(cache=True)
def _transfer(sol, liq, sm, b, g_old, g_new):
    """Move storage between glacier and ice-free parts of band b when the glacier fraction changes.

    Stores are mm over their part. Per-mm values of the part that keeps its area are unchanged; the part
    that receives area is mixed. Band-level mass (mm × area) is conserved exactly.
    """
    f_old = 1.0 - g_old
    f_new = 1.0 - g_new
    moved = abs(g_new - g_old)
    for t in range(sol.shape[2]):
        if g_new < g_old:   # glacier shrinks → released area (with its glacier snowpack) joins the ice-free part
            sol[b, 0, t] = (sol[b, 0, t] * f_old + sol[b, 1, t] * moved) / f_new
            liq[b, 0, t] = (liq[b, 0, t] * f_old + liq[b, 1, t] * moved) / f_new
            sm[b, t] = sm[b, t] * f_old / f_new           # newly exposed ground starts with dry soil
        else:               # glacier grows → snow and soil water of the newly glaciated area join the glacier part
            sol[b, 1, t] = (sol[b, 1, t] * g_old + sol[b, 0, t] * moved) / g_new
            liq[b, 1, t] = (liq[b, 1, t] * g_old + (liq[b, 0, t] + sm[b, t]) * moved) / g_new
            if f_new <= 0.0:
                sol[b, 0, t] = 0.0
                liq[b, 0, t] = 0.0
                sm[b, t] = 0.0


@dataclass
class HBVResult:
    index: pd.DatetimeIndex
    q_by_source: pd.DataFrame          # mm d-1 at the outlet by origin tag
    states: pd.DataFrame               # swe, soil moisture, groundwater, et, melt production, wb error
    glacier_mb: pd.DataFrame           # annual glacier-surface mass balance per band [mm w.e.]
    glacier_frac: pd.DataFrame         # glacier fraction per band used/simulated per hydrological year
    params: dict
    spinup_end: pd.Timestamp

    @property
    def q_total(self) -> pd.Series:
        return self.q_by_source.sum(axis=1).rename("q_sim_mm")


class HBVModel:
    def __init__(self, catchment: Catchment, lapse_rate: float = -0.0065, pass_through: bool = False,
                 dynamic_glacier: bool = False, spinup_years: int = 3) -> None:
        self.c = catchment
        self.lapse = lapse_rate
        self.pass_through = pass_through
        self.dynamic = dynamic_glacier
        self.spinup_years = spinup_years

    def _glacier_years(self, years: np.ndarray) -> np.ndarray:
        nb = len(self.c.z_bands)
        out = np.tile(self.c.glacier_frac, (len(years), 1))
        if self.c.glacier_frac_by_year is not None and not self.dynamic:
            gy = self.c.glacier_frac_by_year.sort_index()
            for i, y in enumerate(years):
                # use the latest available observation at or before year y (step function, no extrapolation)
                prior = gy.loc[:y]
                row = prior.iloc[-1] if len(prior) else gy.iloc[0]
                out[i] = row.to_numpy(float)[:nb]
        return out

    def run(self, forcing: pd.DataFrame, params: dict[str, float]) -> HBVResult:
        """``forcing``: daily DataFrame with columns precip_mm, t_mean_c (at z_ref). NaNs are not allowed:
        gaps must be handled explicitly before (the model never invents forcing)."""
        f = forcing[["precip_mm", "t_mean_c"]]
        if f.isna().any().any():
            raise ValueError("forcing contains NaN – fill or cut explicitly before running the model")
        idx = pd.DatetimeIndex(f.index)
        hy = idx.year + (idx.month >= 10)
        years = np.unique(hy)
        hyi = np.searchsorted(years, hy)
        year_end = np.zeros(len(idx), dtype=np.bool_)
        year_end[:-1] = hy[1:] != hy[:-1]
        year_end[-1] = idx[-1].month == 9 and idx[-1].day == 30
        re = extraterrestrial_radiation(idx, self.c.lat_deg)
        pv = np.array([float(params[n]) for n in PARAM_NAMES[:-1]])
        w = maxbas_weights(float(params["MAXBAS"]))
        gy = self._glacier_years(years)
        thick = (self.c.ice_thickness_m.copy() if self.c.ice_thickness_m is not None
                 else np.zeros(len(self.c.z_bands)))
        dh = DH_PARAMS[size_class(self.c.glacier_area_km2)]
        res = _kernel(f["precip_mm"].to_numpy(float), f["t_mean_c"].to_numpy(float), re, hyi, year_end,
                      self.c.z_bands, self.c.area_frac, gy, float(self.c.z_ref), float(self.lapse), pv, w,
                      1 if self.dynamic else 0, thick, *dh, self.pass_through, 0.5, 50.0)
        q, et, swe, sm, gw, im, smelt, firn, gout, wb, gmb, gfr = res
        qdf = pd.DataFrame(q, index=idx, columns=list(TAG_NAMES))
        states = pd.DataFrame({"et_mm": et, "swe_mm": swe, "soil_mm": sm, "gw_mm": gw,
                               "icemelt_prod_mm": im, "snowmelt_prod_mm": smelt, "firn_mm": firn,
                               "glacier_area_outflow_mm": gout,
                               "wb_error_mm": wb}, index=idx)
        spinup_end = idx[0] + pd.DateOffset(years=self.spinup_years)
        return HBVResult(idx, qdf, states, pd.DataFrame(gmb, index=years), pd.DataFrame(gfr, index=years),
                         dict(params), spinup_end)


def default_params(cfg: dict) -> dict[str, float]:
    return {k: float(v["init"]) for k, v in cfg["hbv"]["parameters"].items()}


def bounds(cfg: dict) -> dict[str, tuple[float, float]]:
    return {k: (float(v["min"]), float(v["max"])) for k, v in cfg["hbv"]["parameters"].items()}
