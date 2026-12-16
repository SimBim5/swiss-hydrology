"""Build model catchments (elevation bands, glacier distribution) from CAMELS-CH attributes.

Preferred: real hypsometry from a DEM and catchment polygons (requires the `geo` extra) – see
``geospatial.hypsometry``. Fallback used when no DEM is available: a triangular hypsometry between the
CAMELS-CH minimum, mean and maximum elevation, with glacier area placed in the highest bands. The fallback is
an approximation and every catchment built this way carries ``meta['hypsometry'] = 'approx_triangular'``,
which is propagated into all outputs and reports.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from ..models.hbv import Catchment


def triangular_hypsometry(zmin: float, zmean: float, zmax: float, width: float = 200.0) -> tuple[np.ndarray, np.ndarray]:
    edges = np.arange(np.floor(zmin / width) * width, zmax + width, width)
    if len(edges) < 2:
        edges = np.array([zmin, zmax])
    # mode chosen so that the triangular mean equals zmean: mean = (a + b + c)/3 → c = 3·zmean − a − b
    mode = float(np.clip(3 * zmean - zmin - zmax, zmin, zmax))

    def cdf(x):
        x = np.clip(x, zmin, zmax)
        return np.where(x <= mode, (x - zmin) ** 2 / ((zmax - zmin) * max(mode - zmin, 1e-9)),
                        1 - (zmax - x) ** 2 / ((zmax - zmin) * max(zmax - mode, 1e-9)))

    frac = np.diff(cdf(edges))
    keep = frac > 1e-6
    centres = ((edges[:-1] + edges[1:]) / 2)[keep]
    frac = frac[keep] / frac[keep].sum()
    return centres, frac


def percentile_hypsometry(points: list[tuple[float, float]], width: float = 200.0) -> tuple[np.ndarray, np.ndarray]:
    """Piecewise-linear hypsometric CDF through (elevation, cumulative fraction) points (CAMELS-CH min,
    p10, p25, p50, p75, p90, max) → band centres and area fractions."""
    pts = sorted(points)
    z = np.array([p[0] for p in pts], float)
    f = np.array([p[1] for p in pts], float)
    edges = np.arange(np.floor(z[0] / width) * width, z[-1] + width, width)
    frac = np.diff(np.interp(edges, z, f))
    keep = frac > 1e-6
    centres = ((edges[:-1] + edges[1:]) / 2)[keep]
    return centres, frac[keep] / frac[keep].sum()


def glacier_in_top_bands(area_frac: np.ndarray, glacier_fraction_total: float) -> np.ndarray:
    """Fill bands from the top until the catchment glacier fraction is reached (approximation)."""
    g = np.zeros_like(area_frac)
    remaining = glacier_fraction_total
    for i in range(len(area_frac) - 1, -1, -1):
        take = min(area_frac[i], remaining)
        g[i] = take / area_frac[i] if area_frac[i] > 0 else 0.0
        remaining -= take
        if remaining <= 1e-12:
            break
    return g


def from_camels_attributes(gauge_id: str, topo: pd.Series, glacier: pd.Series | None, z_ref: float | None = None,
                           lat: float | None = None, annual: pd.DataFrame | None = None) -> Catchment:
    def pick(s: pd.Series, *names):
        for n in names:
            if n in s and pd.notna(s[n]):
                return float(s[n])
        raise KeyError(f"none of {names} in attributes for {gauge_id}: {list(s.index)}")

    area = pick(topo, "area")
    zmean = pick(topo, "elev_mean")
    pct = {0.0: "elev_min", 0.1: "elev_percentile10", 0.25: "elev_percentile25", 0.5: "elev_percentile50",
           0.75: "elev_percentile75", 0.9: "elev_percentile90", 1.0: "elev_max"}
    if all(c in topo and pd.notna(topo[c]) for c in pct.values()):
        z, a = percentile_hypsometry([(float(topo[c]), q) for q, c in pct.items()])
        hyps = "camels_percentiles_piecewise_linear"
    else:
        zmin = pick(topo, "elev_min") if "elev_min" in topo else zmean - 500
        zmax = pick(topo, "elev_max") if "elev_max" in topo else zmean + 800
        z, a = triangular_hypsometry(zmin, zmean, zmax)
        hyps = "approx_triangular"
    gfrac_total = 0.0
    if glacier is not None:
        ga = sum(float(glacier[c]) for c in ("glac_area", "glac_area_neighbours") if c in glacier and pd.notna(glacier[c]))
        gfrac_total = min(ga / area, 1.0) if area > 0 else 0.0
    g = glacier_in_top_bands(a, gfrac_total)
    gby = None
    if annual is not None and "glacier_area_km2" in annual and annual["glacier_area_km2"].max() > 0:
        gby = pd.DataFrame({y: glacier_in_top_bands(a, min(v / area, 1.0)) for y, v in annual["glacier_area_km2"].items()}).T
        # hydrological year y ends 30 Sep of y: use the area of calendar year y−1 as the state at the start
        gby.index = gby.index.astype(int) + 1
        g = gby.iloc[0].to_numpy()
    latv = lat if lat is not None else (pick(topo, "gauge_lat", "lat") if any(c in topo for c in ("gauge_lat", "lat")) else 46.8)
    return Catchment(name=str(gauge_id), area_km2=area, z_ref=z_ref if z_ref is not None else zmean, lat_deg=latv,
                     z_bands=z, area_frac=a, glacier_frac=g, glacier_frac_by_year=gby,
                     meta={"hypsometry": hyps, "glacier_distribution": "top_bands_approx",
                           "glacier_area_series": "CAMELS-CH annual" if gby is not None else "static",
                           "source": "CAMELS-CH attributes"})
