"""Glacier geometry: initial ice volume and Δh-parameterised retreat (Huss et al., 2010).

Δh(h_r) = (h_r + a)^γ + b (h_r + a) + c,  h_r = (z_max − z)/(z_max − z_min)
Size classes (Huss et al., 2010, Fig. 3b): large (A > 20 km²): γ=6, a=−0.02, b=0.12, c=0 (c read from a
garbled figure label, see docs/assumptions.md A-G3); medium (5–20 km²): γ=4, a=−0.05, b=0.19, c=0.01;
small (< 5 km²): γ=2, a=−0.30, b=0.60, c=0.09.

The annual glacier-wide mass change ΔM is distributed as h_b ← h_b + f_s·Δh_b with
f_s = ΔM / (ρ_ice Σ A_b Δh_b). Bands whose thickness drops to ≤ 0 lose their glacier area. For positive
mass balance the change is distributed uniformly (the parameterisation is designed for retreat).
"""

from __future__ import annotations

import numpy as np
from numba import njit

RHO_ICE = 900.0
DH_PARAMS = {  # (gamma, a, b, c)
    "large": (6.0, -0.02, 0.12, 0.0),
    "medium": (4.0, -0.05, 0.19, 0.01),
    "small": (2.0, -0.30, 0.60, 0.09),
}


def size_class(area_km2: float) -> str:
    return "large" if area_km2 > 20 else ("medium" if area_km2 > 5 else "small")


def volume_area_scaling(area_km2: float, c: float = 0.034, gamma: float = 1.375) -> float:
    """Initial ice volume [km³] from area (Bahr et al., 1997). Uncertain by a factor ~2 for single glaciers."""
    return c * area_km2 ** gamma


def initial_band_thickness(z_bands: np.ndarray, glac_area_km2: np.ndarray, total_volume_km3: float) -> np.ndarray:
    """Distribute the total ice volume over bands with a transparent rule: thickness ∝ sqrt(band glacier area),
    normalised so that Σ thickness·area = volume. This is an assumption (docs/assumptions.md A-G2); measured
    thickness fields (e.g. Grab et al., 2021) should replace it where available."""
    a = np.asarray(glac_area_km2, float)
    w = np.sqrt(np.clip(a, 0, None))
    if (w * a).sum() <= 0:
        return np.zeros_like(a)
    h_km = total_volume_km3 * w / (w * a).sum()
    return h_km * 1000.0  # m


@njit(cache=True)
def delta_h_update(z: np.ndarray, area_frac_band: np.ndarray, glac_frac: np.ndarray, thick_m: np.ndarray,
                   mb_mmwe_band: np.ndarray, gamma: float, a: float, b: float, c: float) -> None:
    """In-place annual update of ice thickness [m] and glacier fraction per band.

    ``mb_mmwe_band``: annual mass balance on the glacier part of each band [mm w.e.] (model output).
    Areas are relative (catchment fraction × glacier fraction); only ratios matter for f_s.
    """
    nb = z.shape[0]
    total_mass = 0.0       # relative units: Σ A_b·mb_b  (mm w.e. × area fraction)
    zmax = -1e9
    zmin = 1e9
    for i in range(nb):
        ag = area_frac_band[i] * glac_frac[i]
        if ag > 0.0:
            total_mass += ag * mb_mmwe_band[i]
            if z[i] > zmax:
                zmax = z[i]
            if z[i] < zmin:
                zmin = z[i]
    if zmax < zmin:
        return
    if total_mass >= 0.0 or zmax == zmin:
        for i in range(nb):
            if glac_frac[i] > 0.0:
                mean_mb_mmwe = total_mass / max(1e-12, sum_glac(area_frac_band, glac_frac))
                thick_m[i] += mean_mb_mmwe / RHO_ICE      # mm w.e. / (kg m-3) → m ice
        return
    dh = np.zeros(nb)
    denom = 0.0
    for i in range(nb):
        ag = area_frac_band[i] * glac_frac[i]
        if ag > 0.0:
            hr = (zmax - z[i]) / (zmax - zmin)
            x = hr + a
            val = (x ** gamma if x > 0 else 0.0) + b * x + c
            if val < 0.0:
                val = 0.0
            dh[i] = val
            denom += ag * val
    if denom <= 0.0:
        return
    # mass in mm w.e. × area → metres of ice
    fs = (total_mass / 1000.0) * (1000.0 / RHO_ICE) / denom   # negative
    for i in range(nb):
        if glac_frac[i] > 0.0:
            thick_m[i] += fs * dh[i]
            if thick_m[i] <= 0.0:
                thick_m[i] = 0.0
                glac_frac[i] = 0.0


@njit(cache=True)
def sum_glac(area_frac_band: np.ndarray, glac_frac: np.ndarray) -> float:
    s = 0.0
    for i in range(area_frac_band.shape[0]):
        s += area_frac_band[i] * glac_frac[i]
    return s
