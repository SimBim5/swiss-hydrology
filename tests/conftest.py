"""Shared fixtures. Everything here is SYNTHETIC test data, used only for tests (data_status='synthetic')."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from swisshydro.config import get_settings
from swisshydro.models.hbv import Catchment, default_params


@pytest.fixture(autouse=True)
def isolated_data_dir(tmp_path, monkeypatch):
    """Never touch the real data/ directory from tests."""
    monkeypatch.setenv("SWISSHYDRO_DATA_DIR", str(tmp_path / "data"))
    get_settings.cache_clear()
    get_settings().paths.ensure()
    yield
    get_settings.cache_clear()


@pytest.fixture
def params():
    return default_params(get_settings().model)


@pytest.fixture
def synthetic_forcing():
    rng = np.random.default_rng(42)
    idx = pd.date_range("2000-10-01", "2008-09-30", freq="D")
    doy = idx.dayofyear.to_numpy()
    t = 5 - 10 * np.cos(2 * np.pi * (doy - 15) / 365) + rng.normal(0, 3, len(idx))
    p = np.where(rng.random(len(idx)) < 0.4, rng.gamma(1.2, 8, len(idx)), 0.0)
    return pd.DataFrame({"precip_mm": p, "t_mean_c": t}, index=idx)


@pytest.fixture
def glacier_catchment():
    return Catchment("synthetic_glacier", 100.0, 1500.0, 46.5, z_bands=[1500, 2000, 2500, 3000, 3500],
                     area_frac=[0.2, 0.25, 0.25, 0.2, 0.1], glacier_frac=[0, 0, 0.1, 0.5, 0.9])


@pytest.fixture
def rain_catchment():
    return Catchment("synthetic_lowland", 50.0, 500.0, 47.3, z_bands=[450, 550], area_frac=[0.5, 0.5],
                     glacier_frac=[0, 0])
