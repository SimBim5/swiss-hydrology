"""Trend detection with autocorrelation awareness.

* Mann–Kendall test (with tie correction)
* Modified MK with variance correction for autocorrelation (Hamed & Rao, 1998)
* Trend-free pre-whitening (Yue et al., 2002)
* Sen's slope with rank-based confidence interval (Sen, 1968)
* Pettitt change-point test (Pettitt, 1979)

A trend is only labelled "significant" if the autocorrelation-corrected test rejects at the chosen α; short
series (n < 20) are labelled "too_short" regardless of p-value.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from scipy import stats


def _s_stat(x: np.ndarray) -> float:
    n = len(x)
    s = 0.0
    for k in range(n - 1):
        s += np.sign(x[k + 1:] - x[k]).sum()
    return s


def _var_s(x: np.ndarray) -> float:
    n = len(x)
    _, counts = np.unique(x, return_counts=True)
    ties = counts[counts > 1]
    return (n * (n - 1) * (2 * n + 5) - np.sum(ties * (ties - 1) * (2 * ties + 5))) / 18.0


def _z(s: float, var: float) -> float:
    if var <= 0:
        return 0.0
    if s > 0:
        return (s - 1) / np.sqrt(var)
    if s < 0:
        return (s + 1) / np.sqrt(var)
    return 0.0


def sens_slope(x: np.ndarray, t: np.ndarray | None = None, alpha: float = 0.05) -> tuple[float, float, float]:
    x = np.asarray(x, float)
    t = np.arange(len(x), dtype=float) if t is None else np.asarray(t, float)
    i, j = np.triu_indices(len(x), k=1)
    slopes = (x[j] - x[i]) / (t[j] - t[i])
    slopes = np.sort(slopes[np.isfinite(slopes)])
    n_s = len(slopes)
    med = float(np.median(slopes))
    c = stats.norm.ppf(1 - alpha / 2) * np.sqrt(_var_s(x))
    lo = int(np.floor((n_s - c) / 2))
    hi = int(np.ceil((n_s + c) / 2))
    return med, float(slopes[max(lo, 0)]), float(slopes[min(hi, n_s - 1)])


@dataclass
class TrendResult:
    n: int
    slope_per_step: float
    slope_ci_low: float
    slope_ci_high: float
    p_mk: float
    p_hamed_rao: float
    p_tfpw: float
    lag1_autocorr: float
    verdict: str

    def as_dict(self) -> dict:
        return asdict(self)


def mann_kendall(x) -> tuple[float, float]:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    s = _s_stat(x)
    z = _z(s, _var_s(x))
    return s, float(2 * (1 - stats.norm.cdf(abs(z))))


def hamed_rao(x, alpha_acf: float = 0.05) -> float:
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    slope, _, _ = sens_slope(x)
    detr = x - slope * np.arange(n)
    r = stats.rankdata(detr)
    r = r - r.mean()
    if np.sum(r * r) == 0:
        return 1.0
    acf = np.array([np.sum(r[:n - k] * r[k:]) / np.sum(r * r) for k in range(1, n)])
    bound = stats.norm.ppf(1 - alpha_acf / 2) / np.sqrt(n)
    sig = np.abs(acf) > bound
    k = np.arange(1, n)
    corr = 1 + 2 / (n * (n - 1) * (n - 2)) * np.sum(((n - k) * (n - k - 1) * (n - k - 2) * acf)[sig])
    s = _s_stat(x)
    var = _var_s(x) * max(corr, 1e-6)
    return float(2 * (1 - stats.norm.cdf(abs(_z(s, var)))))


def tfpw(x) -> tuple[float, float]:
    """Yue et al. (2002): remove trend, pre-whiten lag-1 AR, re-add trend, then MK. Returns (p, r1)."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    b, _, _ = sens_slope(x)
    y = x - b * np.arange(n)
    r1 = float(np.corrcoef(y[:-1], y[1:])[0, 1]) if n > 3 and np.std(y) > 0 else 0.0
    yp = y[1:] - r1 * y[:-1]
    z = yp + b * np.arange(1, n)
    _, p = mann_kendall(z)
    return p, r1


def trend_test(x, alpha: float = 0.05, min_n: int = 20) -> TrendResult:
    arr = np.asarray(x, float)
    arr = arr[np.isfinite(arr)]
    n = len(arr)
    if n < 8:
        return TrendResult(n, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, np.nan, "too_short")
    b, lo, hi = sens_slope(arr, alpha=alpha)
    _, p_mk = mann_kendall(arr)
    p_hr = hamed_rao(arr)
    p_tf, r1 = tfpw(arr)
    if n < min_n:
        verdict = "too_short"
    elif max(p_hr, p_tf) < alpha:
        verdict = "significant_increase" if b > 0 else "significant_decrease"
    elif min(p_hr, p_tf) < alpha:
        verdict = "inconclusive_autocorrelation_sensitive"
    else:
        verdict = "not_significant"
    return TrendResult(n, b, lo, hi, p_mk, p_hr, p_tf, r1, verdict)


def pettitt(x) -> tuple[int, float]:
    """Return (index of the most likely change point, approximate p-value)."""
    x = np.asarray(x, float)
    x = x[np.isfinite(x)]
    n = len(x)
    r = stats.rankdata(x)
    u = np.array([2 * r[:t + 1].sum() - (t + 1) * (n + 1) for t in range(n)])
    k = int(np.argmax(np.abs(u)))
    kmax = np.abs(u[k])
    p = 2 * np.exp(-6 * kmax ** 2 / (n ** 3 + n ** 2))
    return k, float(min(p, 1.0))
