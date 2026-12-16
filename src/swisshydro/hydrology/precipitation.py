"""Elevation adjustment of forcing and rain–snow partitioning."""

from __future__ import annotations

from numba import njit


@njit(cache=True)
def band_temperature(t_ref: float, z_band: float, z_ref: float, lapse: float) -> float:
    """Linear lapse rate (°C m⁻¹, negative = cooling with height)."""
    return t_ref + lapse * (z_band - z_ref)


@njit(cache=True)
def band_precipitation(p_ref: float, z_band: float, z_ref: float, pcalt: float) -> float:
    """Relative precipitation increase per metre (HBV-light PCALT); never negative."""
    f = 1.0 + pcalt * (z_band - z_ref)
    if f < 0.0:
        f = 0.0
    return p_ref * f


@njit(cache=True)
def snow_fraction(t: float, tt: float, tti: float) -> float:
    """Linear transition: all snow below TT−TTI/2, all rain above TT+TTI/2."""
    if tti <= 0.0:
        return 1.0 if t <= tt else 0.0
    f = (tt + 0.5 * tti - t) / tti
    if f < 0.0:
        return 0.0
    if f > 1.0:
        return 1.0
    return f
