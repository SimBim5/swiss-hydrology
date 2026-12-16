"""Degree-day snow routine with refreezing and liquid water retention, on tagged stores."""

from __future__ import annotations

import numpy as np
from numba import njit

from .source_tracking import RAIN, SNOW, take, total


@njit(cache=True)
def snow_step(solid: np.ndarray, liquid: np.ndarray, snowfall: float, rain: float, t: float,
              tt: float, cfmax: float, cfr: float, cwh: float, out: np.ndarray) -> tuple[float, float]:
    """Advance one day. Water leaving the snowpack (and rain on bare ground) is added to ``out`` (tagged).

    Returns (snowmelt_produced, unused_melt_fraction). ``unused_melt_fraction`` ∈ [0,1] is the share of the
    day's potential melt energy not consumed by snow – used by the glacier routine to melt exposed ice.
    """
    solid[SNOW] += snowfall
    pot = cfmax * (t - tt) if t > tt else 0.0
    melt = 0.0
    if pot > 0.0:
        melt = take(solid, pot, liquid)
    elif t < tt and cfr > 0.0:
        refreeze = cfr * cfmax * (tt - t)
        take(liquid, refreeze, solid)

    if total(solid) > 0.0:
        liquid[RAIN] += rain
        excess = total(liquid) - cwh * total(solid)
        if excess > 0.0:
            take(liquid, excess, out)
    else:
        # no snowpack: all liquid water and rain leave immediately
        take(liquid, total(liquid), out)
        out[RAIN] += rain

    unused = 1.0 - melt / pot if pot > 0.0 else 0.0
    return melt, unused


@njit(cache=True)
def ice_melt(t: float, tt: float, cfmax: float, cfglac: float, unused_fraction: float) -> float:
    """Melt of exposed glacier ice with an enhanced degree-day factor, only on the snow-free part of the day."""
    if t <= tt or unused_fraction <= 0.0:
        return 0.0
    return cfglac * cfmax * (t - tt) * unused_fraction

