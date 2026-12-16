"""Triangular unit-hydrograph routing (HBV MAXBAS) applied to tagged runoff."""

from __future__ import annotations

import math

import numpy as np
from numba import njit


def maxbas_weights(maxbas: float) -> np.ndarray:
    """Weights of a symmetric triangle with base ``maxbas`` days, integrated per daily step (sum = 1)."""
    if maxbas <= 1.0:
        return np.array([1.0])
    n = math.ceil(maxbas)
    w = np.zeros(n)
    half = maxbas / 2.0

    def cdf(x: float) -> float:
        x = min(max(x, 0.0), maxbas)
        if x <= half:
            return x * x / (maxbas * half)
        return 1.0 - (maxbas - x) ** 2 / (maxbas * half)

    for i in range(n):
        w[i] = cdf(i + 1.0) - cdf(float(i))
    return w / w.sum()


@njit(cache=True)
def route_step(buffer: np.ndarray, q_in: np.ndarray, weights: np.ndarray, q_out: np.ndarray) -> None:
    """``buffer`` (n_lags × NTAG) holds water already generated but not yet at the outlet."""
    n = weights.shape[0]
    for lag in range(n):
        for k in range(q_in.shape[0]):
            buffer[lag, k] += q_in[k] * weights[lag]
    for k in range(q_in.shape[0]):
        q_out[k] = buffer[0, k]
    for lag in range(n - 1):
        for k in range(q_in.shape[0]):
            buffer[lag, k] = buffer[lag + 1, k]
    for k in range(q_in.shape[0]):
        buffer[n - 1, k] = 0.0
