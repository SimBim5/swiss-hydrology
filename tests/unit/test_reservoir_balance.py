import numpy as np
import pandas as pd
import pytest

from swisshydro.hydropower.regional_allocation import constrained_allocation
from swisshydro.hydropower.reservoir_balance import (
    BalanceAssumptions,
    aggregate_generation,
    reconstruct_inflows,
    reconstruct_monthly_bfe,
    storage_at,
    weekly_intervals,
)


def _storage(values_gwh, start="2024-01-01", region="CH", smax=8000.0):
    ts = pd.date_range(start, periods=len(values_gwh), freq="7D").tz_localize("Europe/Zurich").tz_convert("UTC")
    return pd.DataFrame({"timestamp_utc": ts, "region": region, "storage_gwh": values_gwh, "storage_max_gwh": smax})


def _hourly(intervals, g_res_mw, g_ps_mw, p_mw):
    start = intervals["t0"].iloc[0]
    end = intervals["t1"].iloc[-1]
    hrs = pd.date_range(start, end, freq="h", inclusive="left")
    rows = []
    for psr, direc, mw in (("B12", "generation", g_res_mw), ("B10", "generation", g_ps_mw), ("B10", "consumption", p_mw)):
        rows.append(pd.DataFrame({"start_utc": hrs, "resolution": pd.Timedelta("1h"), "psr_type": psr,
                                  "direction": direc, "mw": mw, "mwh": mw}))
    return pd.concat(rows, ignore_index=True)


def test_energy_balance_analytical():
    """Constant flows: ΔS = +168 GWh/week, G = 500 MW, P = 100 MW, η=0.75 → I = 1000 + 500 − 75 MW."""
    st = _storage([4000, 4168, 4336])
    iv = weekly_intervals(st)
    w = aggregate_generation(_hourly(iv, 300.0, 200.0, 100.0), iv)
    a = BalanceAssumptions(eta_rt=(0.75, 0.75), kappa=(1.0, 1.0), storage_sigma_rel_capacity=0.0, n_samples=10)
    r = reconstruct_inflows(w, a)
    np.testing.assert_allclose(r["I_mw_central"], 1000 + 500 - 75, rtol=1e-12)
    np.testing.assert_allclose(r["I_mw_p05"], r["I_mw_p95"])


def test_dst_week_uses_actual_hours():
    """Week containing the spring DST switch has 167 h; mean MW must use 167, not 168."""
    st = _storage([4000, 4000], start="2024-03-25")      # Monday 25 Mar → Monday 1 Apr 2024 (DST on 31 Mar)
    iv = weekly_intervals(st)
    assert iv["hours"].iloc[0] == pytest.approx(167.0)


def test_pumping_without_natural_inflow_gives_zero():
    """Pure pumped-storage cycle with η_rt exactly right: no natural inflow is created."""
    eta = 0.75
    st = _storage([4000, 4000 + eta * 0.1 * 168, 4000 + eta * 0.1 * 168])
    iv = weekly_intervals(st)
    # week 1: pump 100 MW (stored η·P); week 2: nothing
    h = _hourly(iv, 0.0, 0.0, 0.0)
    h.loc[(h.psr_type == "B10") & (h.direction == "consumption") & (h.start_utc < iv.t1.iloc[0]), ["mw", "mwh"]] = 100.0
    w = aggregate_generation(h, iv)
    r = reconstruct_inflows(w, BalanceAssumptions(eta_rt=(eta, eta), kappa=(1, 1), storage_sigma_rel_capacity=0, n_samples=5))
    np.testing.assert_allclose(r["I_mwh_central"], 0.0, atol=1e-6)


def test_negative_inflows_are_flagged_not_clipped():
    st = _storage([4000, 3000])          # −1000 GWh with no generation → impossible → negative
    iv = weekly_intervals(st)
    w = aggregate_generation(_hourly(iv, 0.0, 0.0, 0.0), iv)
    r = reconstruct_inflows(w, BalanceAssumptions(n_samples=50))
    assert r["I_mwh_central"].iloc[0] < 0
    assert "negative_inflow_significant" in r["flags"].iloc[0]


def test_missing_generation_stays_missing():
    st = _storage([4000, 4100])
    iv = weekly_intervals(st)
    h = _hourly(iv, 300.0, 0.0, 0.0)
    h.loc[h.psr_type == "B12", ["mw", "mwh"]] = np.nan
    w = aggregate_generation(h, iv)
    r = reconstruct_inflows(w, BalanceAssumptions(n_samples=5))
    assert np.isnan(r["I_mwh_central"].iloc[0])
    assert "G_res_incomplete" in r["flags"].iloc[0]


def test_empty_reservoir_and_overflow_edge_cases():
    st = _storage([0.0, 0.0, 8000.0, 8000.0])
    iv = weekly_intervals(st)
    w = aggregate_generation(_hourly(iv, 0.0, 0.0, 0.0), iv)
    r = reconstruct_inflows(w, BalanceAssumptions(n_samples=5, storage_sigma_rel_capacity=0))
    assert r["I_mwh_central"].iloc[0] == 0.0
    assert r["I_mwh_central"].iloc[1] == pytest.approx(8e6)
    # full reservoir, no generation: spill is unobserved → reconstructed inflow is a lower bound (0 here)
    assert r["I_mwh_central"].iloc[2] == 0.0


def test_monthly_bfe_balance_and_interpolation():
    st = _storage(np.linspace(3000, 3000 + 52 * 70, 53), start="2024-01-01")
    assert storage_at(st, pd.DatetimeIndex([st.timestamp_utc.iloc[3]]))[0] == pytest.approx((3000 + 3 * 70) * 1e3)
    m = pd.DataFrame({"Jahr": 2024, "Monat": range(2, 12), "Erzeugung_Speicherwerk_GWh": 1000.0,
                      "Verbrauch_Speicherpumpen_GWh": 0.0, "provisional": False,
                      "month_start_local": pd.date_range("2024-02-01", periods=10, freq="MS")})
    r = reconstruct_monthly_bfe(st, m, eta_rt=(0.75, 0.75), kappa=(1, 1))
    expected = r["dS_mwh"] + 1e6
    np.testing.assert_allclose(r["I_mwh_central"], expected)
    assert (r["dS_mwh"] > 0).all()


def test_regional_allocation_constraints():
    x = constrained_allocation(100.0, np.array([0.4, 0.3, 0.2, 0.1]), np.array([0.0, 0.0, 50.0, 0.0]))
    assert x.sum() == pytest.approx(100.0)
    assert x[2] >= 50.0 - 1e-9 and np.all(x >= -1e-12)


def test_regional_allocation_infeasible_returns_lower_bounds():
    x = constrained_allocation(10.0, np.array([0.5, 0.5]), np.array([20.0, 0.0]))
    np.testing.assert_allclose(x, [20.0, 0.0])
