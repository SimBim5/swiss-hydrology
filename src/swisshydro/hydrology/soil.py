"""HBV soil moisture routine (tagged, completely mixed store)."""

from __future__ import annotations

import numpy as np
from numba import njit

from .source_tracking import NTAG, add, take, total


@njit(cache=True)
def soil_step(sm: np.ndarray, water_in: np.ndarray, pet: float, fc: float, lp: float, beta: float,
              recharge_out: np.ndarray, et_out: np.ndarray, pass_through: bool) -> None:
    """Infiltration, recharge and actual evapotranspiration for one day.

    recharge = W·(SM/FC)^β ; ET_a = PET·min(SM/(LP·FC), 1) ; overflow above FC recharges directly.
    ``pass_through=False`` (default): recharge leaves the mixed soil store.
    ``pass_through=True`` : recharge carries the composition of today's input (sensitivity option).
    """
    w = total(water_in)
    s0 = total(sm)
    ratio = s0 / fc if fc > 0 else 1.0
    if ratio > 1.0:
        ratio = 1.0
    rech = w * ratio ** beta if w > 0 else 0.0
    if pass_through:
        # recharge carries today's input composition; the rest of the input joins the soil store
        if w > 0:
            f = rech / w
            for i in range(water_in.shape[0]):
                recharge_out[i] += water_in[i] * f
                sm[i] += water_in[i] * (1.0 - f)
    else:
        add(sm, water_in)
        take(sm, rech, recharge_out)
    # evapotranspiration from the mixed store (non-fractionating)
    s = total(sm)
    lim = s / (lp * fc) if lp * fc > 0 else 1.0
    if lim > 1.0:
        lim = 1.0
    take(sm, pet * lim, et_out)
    # overflow above field capacity
    s = total(sm)
    if s > fc:
        take(sm, s - fc, recharge_out)


def empty_tag_vector() -> np.ndarray:
    return np.zeros(NTAG)
