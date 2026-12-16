import numpy as np
import pandas as pd
import pytest

from swisshydro.analysis.peak_water import classify, peak_distribution, smoothed_peak_year
from swisshydro.analysis.trends import mann_kendall, pettitt, sens_slope, trend_test
from swisshydro.models.metrics import kge, nse, pbias
from swisshydro.scenarios.delta import apply_deltas, bootstrap_years, sensitivity_deltas
from swisshydro.utils.timeutils import complete_years, hydrological_year, local_to_utc
from swisshydro.utils.units import interval_hours, m3s_to_mm_per_day, mm_per_day_to_m3s, mwh_to_mean_mw


# ------------------------------------------------------------------ units & time
def test_discharge_conversion_roundtrip():
    q = m3s_to_mm_per_day(10.0, 86.4)            # 10 m3/s over 86.4 km² = 10 mm/d
    assert q == pytest.approx(10.0)
    assert mm_per_day_to_m3s(q, 86.4) == pytest.approx(10.0)


def test_mwh_to_mw_requires_positive_hours():
    assert mwh_to_mean_mw(1680.0, 168.0) == pytest.approx(10.0)
    with pytest.raises(ValueError):
        mwh_to_mean_mw(1.0, 0.0)


def test_interval_hours_rejects_naive():
    with pytest.raises(ValueError):
        interval_hours(pd.Series(pd.to_datetime(["2024-01-01"])), pd.Series(pd.to_datetime(["2024-01-02"])))


def test_dst_conversion_explicit():
    utc = local_to_utc(["2024-07-01 00:00"])
    assert utc[0] == pd.Timestamp("2024-06-30 22:00", tz="UTC")
    with pytest.raises(ValueError):   # NonExistentTimeError subclasses ValueError
        local_to_utc(["2024-03-31 02:30"])      # non-existent wall-clock time must not be shifted silently


def test_hydrological_year():
    idx = pd.DatetimeIndex(["2019-09-30", "2019-10-01", "2020-09-30"])
    np.testing.assert_array_equal(hydrological_year(idx, 10), [2019, 2020, 2020])


def test_incomplete_year_not_reported_as_complete():
    s = pd.Series(1.0, index=pd.date_range("2020-03-01", "2022-12-31"))
    assert complete_years(s) == [2021, 2022]


# ------------------------------------------------------------------ metrics
def test_perfect_metrics():
    o = np.array([1.0, 2.0, 3.0, 4.0])
    assert kge(o, o) == pytest.approx(1.0) and nse(o, o) == pytest.approx(1.0) and pbias(o, o) == 0.0


def test_metrics_ignore_nan_pairs():
    o = np.array([1.0, np.nan, 3.0, 4.0])
    assert nse(o, np.array([1.0, 100.0, 3.0, 4.0])) == pytest.approx(1.0)


# ------------------------------------------------------------------ trends
def test_sens_slope_exact_linear():
    b, lo, hi = sens_slope(np.arange(30) * 2.0 + 5)
    assert b == pytest.approx(2.0)


def test_trend_detected_and_absent():
    rng = np.random.default_rng(1)
    up = np.arange(40) * 0.5 + rng.normal(0, 2, 40)
    noise = rng.normal(0, 1, 40)
    assert trend_test(up).verdict == "significant_increase"
    assert trend_test(noise).verdict in ("not_significant", "inconclusive_autocorrelation_sensitive")


def test_short_series_never_significant():
    assert trend_test(np.arange(12.0)).verdict == "too_short"


def test_mann_kendall_symmetry():
    s1, p1 = mann_kendall(np.arange(20.0))
    s2, p2 = mann_kendall(-np.arange(20.0))
    assert s1 == -s2 and p1 == pytest.approx(p2)


def test_pettitt_finds_step():
    x = np.r_[np.zeros(20), np.ones(20) * 5] + np.random.default_rng(0).normal(0, 0.5, 40)
    k, p = pettitt(x)
    assert 17 <= k <= 21 and p < 0.01


# ------------------------------------------------------------------ peak water
def test_peak_year_and_classification():
    years = np.arange(1980, 2101)
    members = {}
    rng = np.random.default_rng(0)
    for i in range(30):
        peak = 2030 + rng.normal(0, 3)
        members[i] = pd.Series(np.exp(-((years - peak) / 25) ** 2) + rng.normal(0, 0.01, len(years)), index=years)
    ens = pd.DataFrame(members)
    y, edge = smoothed_peak_year(ens[0])
    assert abs(y - 2030) < 12 and not edge
    dist = peak_distribution(ens)
    assert classify(dist, ref_year=2000)["class"] == "likely_before_peak"
    assert classify(dist, ref_year=2060)["class"] == "likely_after_peak"
    assert classify(dist, ref_year=2030)["class"] == "likely_near_peak"


def test_peak_water_insufficient_evidence_for_short_series():
    ens = pd.DataFrame({i: pd.Series(np.arange(10.0), index=range(2000, 2010)) for i in range(5)})
    assert classify(peak_distribution(ens), ref_year=2005)["class"] == "insufficient_evidence"


# ------------------------------------------------------------------ scenarios
def test_sensitivity_deltas_and_application():
    d = sensitivity_deltas({"dT_C": 2.0, "dP_rel": {"JJA": -0.2}})
    f = pd.DataFrame({"precip_mm": 10.0, "t_mean_c": 0.0}, index=pd.date_range("2001-01-01", "2001-12-31"))
    g = apply_deltas(f, d)
    assert (g["t_mean_c"] == 2.0).all()
    assert g.loc["2001-07-15", "precip_mm"] == pytest.approx(8.0)
    assert g.loc["2001-01-15", "precip_mm"] == pytest.approx(10.0)


def test_bootstrap_years_handles_leap_days():
    obs = pd.DataFrame({"precip_mm": 1.0, "t_mean_c": 1.0}, index=pd.date_range("1990-10-01", "2000-09-30"))
    syn = bootstrap_years(obs, ("1990-10-01", "2000-09-30"), 2021, 2030, seed=3)
    assert syn.index.is_unique
    assert len(syn) == len(pd.date_range("2020-10-01", "2030-09-30"))
    assert syn["precip_mm"].notna().all()
