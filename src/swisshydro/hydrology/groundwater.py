"""HBV response routine: upper zone (quick + interflow) and lower zone (baseflow), tagged."""

from __future__ import annotations

import numpy as np
from numba import njit

from .source_tracking import add, take, total


@njit(cache=True)
def response_step(uz: np.ndarray, lz: np.ndarray, recharge: np.ndarray, perc: float, uzl: float,
                  k0: float, k1: float, k2: float, q_out: np.ndarray) -> None:
    add(uz, recharge)
    take(uz, perc, lz)                       # percolation (capped by availability inside `take`)
    s_uz = total(uz)
    q0 = k0 * (s_uz - uzl) if s_uz > uzl else 0.0
    q1 = k1 * s_uz
    q = q0 + q1
    if q > s_uz:
        q = s_uz
    take(uz, q, q_out)
    take(lz, k2 * total(lz), q_out)
