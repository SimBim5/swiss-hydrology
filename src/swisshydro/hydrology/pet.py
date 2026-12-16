"""Potential evapotranspiration (Oudin et al., 2005) from temperature and extraterrestrial radiation.

PE [mm d⁻¹] = Re / (λ ρ) · (T + 5) / 100   if T + 5 > 0, else 0
Re: extraterrestrial radiation [MJ m⁻² d⁻¹] (FAO-56 eqs. 21–25), λ = 2.45 MJ kg⁻¹, ρ = 1000 kg m⁻³.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

LAMBDA = 2.45
GSC = 0.0820  # solar constant [MJ m-2 min-1]


def extraterrestrial_radiation(dates: pd.DatetimeIndex, lat_deg: float) -> np.ndarray:
    j = pd.DatetimeIndex(dates).dayofyear.to_numpy(dtype=float)
    phi = np.deg2rad(lat_deg)
    dr = 1 + 0.033 * np.cos(2 * np.pi * j / 365)
    delta = 0.409 * np.sin(2 * np.pi * j / 365 - 1.39)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(delta), -1, 1))
    return 24 * 60 / np.pi * GSC * dr * (ws * np.sin(phi) * np.sin(delta) + np.cos(phi) * np.cos(delta) * np.sin(ws))


def oudin_pet(re: np.ndarray, t_mean: np.ndarray) -> np.ndarray:
    t = np.asarray(t_mean, float)
    return np.where(t + 5 > 0, np.asarray(re, float) / LAMBDA * (t + 5) / 100.0, 0.0)
