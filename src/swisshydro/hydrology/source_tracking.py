"""Source tagging for conceptual stores.

Every store holds a vector of water amounts by ORIGIN tag (not by release mechanism):

    RAIN = 0   precipitation that fell in liquid phase
    SNOW = 1   precipitation that fell in solid phase (seasonal snow and firn)
    ICE  = 2   glacier ice melt (water released from the glacier ice body)
    INIT = 3   water present in the stores at model start (unclassified until flushed)

Assumptions (docs/scientific_methodology.md §2.3):
* Stores are completely mixed: any outflow carries the current composition of the store.
* Phase changes keep the origin tag: melted snow stays SNOW, rain that refreezes in the snowpack stays RAIN.
* Snow on a glacier surface that melts is SNOW, not ICE; only melt of exposed ice is ICE. Seasonal snow that
  survives the hydrological year on a glacier is converted to firn/ice storage and leaves the water cycle;
  its later melt counts as ICE. This avoids double counting snowmelt on glaciers as ice melt.
"""

from __future__ import annotations

import numpy as np
from numba import njit

RAIN, SNOW, ICE, INIT = 0, 1, 2, 3
NTAG = 4
TAG_NAMES = ("rain", "snowmelt", "icemelt", "unclassified")


@njit(cache=True)
def total(store: np.ndarray) -> float:
    s = 0.0
    for i in range(store.shape[0]):
        s += store[i]
    return s


@njit(cache=True)
def take(store: np.ndarray, amount: float, out: np.ndarray) -> float:
    """Remove ``amount`` from a mixed store proportionally to its composition; add it into ``out``.

    Returns the amount actually removed (≤ store total). Exact mass conservation.
    """
    tot = total(store)
    if amount <= 0.0 or tot <= 0.0:
        return 0.0
    if amount >= tot:
        for i in range(store.shape[0]):
            out[i] += store[i]
            store[i] = 0.0
        return tot
    f = amount / tot
    for i in range(store.shape[0]):
        d = store[i] * f
        out[i] += d
        store[i] -= d
    return amount


@njit(cache=True)
def add(store: np.ndarray, flux: np.ndarray) -> None:
    for i in range(store.shape[0]):
        store[i] += flux[i]


@njit(cache=True)
def scale(vec: np.ndarray, f: float) -> None:
    for i in range(vec.shape[0]):
        vec[i] *= f
