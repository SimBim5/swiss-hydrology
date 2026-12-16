import numpy as np
import pytest

from swisshydro.hydrology.groundwater import response_step
from swisshydro.hydrology.precipitation import band_precipitation, band_temperature, snow_fraction
from swisshydro.hydrology.routing import maxbas_weights, route_step
from swisshydro.hydrology.snow import ice_melt, snow_step
from swisshydro.hydrology.soil import soil_step
from swisshydro.hydrology.source_tracking import ICE, NTAG, RAIN, SNOW, take, total


# ---------------------------------------------------------------- rain/snow partitioning
@pytest.mark.parametrize("t,expected", [(-5, 1.0), (5, 0.0), (0.0, 0.5), (-1.0, 1.0), (1.0, 0.0), (0.5, 0.25)])
def test_snow_fraction_linear_transition(t, expected):
    assert snow_fraction(t, 0.0, 2.0) == pytest.approx(expected)


def test_snow_fraction_zero_interval_is_step():
    assert snow_fraction(-0.1, 0.0, 0.0) == 1.0
    assert snow_fraction(0.1, 0.0, 0.0) == 0.0


def test_lapse_and_precip_gradient():
    assert band_temperature(10.0, 2000, 1000, -0.0065) == pytest.approx(3.5)
    assert band_precipitation(10.0, 2000, 1000, 0.0005) == pytest.approx(15.0)
    assert band_precipitation(10.0, 0, 3000, 0.0005) == 0.0     # never negative


# ---------------------------------------------------------------- tagged store primitives
def test_take_is_proportional_and_conservative():
    store = np.array([10.0, 30.0, 0.0, 0.0])
    out = np.zeros(NTAG)
    got = take(store, 20.0, out)
    assert got == 20.0
    np.testing.assert_allclose(out, [5.0, 15.0, 0, 0])
    np.testing.assert_allclose(store, [5.0, 15.0, 0, 0])


def test_take_more_than_available_empties_store():
    store = np.array([1.0, 2.0, 0, 0])
    out = np.zeros(NTAG)
    assert take(store, 99.0, out) == pytest.approx(3.0)
    assert total(store) == 0.0


# ---------------------------------------------------------------- snow
def test_snow_accumulates_below_threshold_no_outflow():
    sol, liq, out = np.zeros(NTAG), np.zeros(NTAG), np.zeros(NTAG)
    melt, unused = snow_step(sol, liq, 10.0, 0.0, -5.0, 0.0, 3.0, 0.05, 0.1, out)
    assert melt == 0.0 and total(out) == 0.0
    assert sol[SNOW] == pytest.approx(10.0)


def test_degree_day_melt_exact():
    sol, liq, out = np.array([0.0, 100.0, 0, 0]), np.zeros(NTAG), np.zeros(NTAG)
    melt, unused = snow_step(sol, liq, 0.0, 0.0, 4.0, 0.0, 3.0, 0.0, 0.0, out)
    assert melt == pytest.approx(12.0)                 # CFMAX·(T−TT)
    assert out[SNOW] == pytest.approx(12.0)            # CWH = 0 → all meltwater leaves, tagged SNOW
    assert unused == pytest.approx(0.0)


def test_rain_on_bare_ground_passes_tagged_rain():
    sol, liq, out = np.zeros(NTAG), np.zeros(NTAG), np.zeros(NTAG)
    snow_step(sol, liq, 0.0, 7.0, 10.0, 0.0, 3.0, 0.05, 0.1, out)
    assert out[RAIN] == pytest.approx(7.0) and out[SNOW] == 0.0


def test_refreezing_keeps_origin_tag():
    sol, liq, out = np.array([0.0, 50.0, 0, 0]), np.array([2.0, 0.0, 0, 0]), np.zeros(NTAG)
    snow_step(sol, liq, 0.0, 0.0, -10.0, 0.0, 3.0, 0.05, 0.1, out)
    assert sol[RAIN] > 0          # refrozen rain stays RAIN in the solid store


def test_ice_melt_only_on_unused_energy():
    assert ice_melt(5.0, 0.0, 3.0, 2.0, 0.0) == 0.0
    assert ice_melt(5.0, 0.0, 3.0, 2.0, 1.0) == pytest.approx(30.0)
    assert ice_melt(-1.0, 0.0, 3.0, 2.0, 1.0) == 0.0


def test_snow_on_glacier_is_not_counted_as_ice():
    """Partially consumed melt energy: snow melts first (SNOW tag), remaining energy melts ice."""
    sol, liq, out = np.array([0.0, 6.0, 0, 0]), np.zeros(NTAG), np.zeros(NTAG)
    melt, unused = snow_step(sol, liq, 0.0, 0.0, 4.0, 0.0, 3.0, 0.0, 0.0, out)
    assert melt == pytest.approx(6.0) and unused == pytest.approx(0.5)
    im = ice_melt(4.0, 0.0, 3.0, 2.0, unused)
    assert im == pytest.approx(12.0)          # 2·3·4·0.5
    assert out[ICE] == 0.0 and out[SNOW] == pytest.approx(6.0)


# ---------------------------------------------------------------- soil & groundwater
def test_soil_zero_input_dry_soil():
    sm, rech, et = np.zeros(NTAG), np.zeros(NTAG), np.zeros(NTAG)
    soil_step(sm, np.zeros(NTAG), 3.0, 200.0, 0.7, 2.0, rech, et, False)
    assert total(rech) == 0.0 and total(et) == 0.0


def test_soil_recharge_formula():
    sm = np.array([100.0, 0, 0, 0])
    rech, et = np.zeros(NTAG), np.zeros(NTAG)
    soil_step(sm, np.array([0.0, 10.0, 0, 0]), 0.0, 200.0, 0.7, 2.0, rech, et, False)
    assert total(rech) == pytest.approx(10.0 * (100 / 200) ** 2)
    assert total(sm) + total(rech) == pytest.approx(110.0)


def test_soil_overflow_above_fc():
    sm = np.array([195.0, 0, 0, 0])
    rech, et = np.zeros(NTAG), np.zeros(NTAG)
    soil_step(sm, np.array([50.0, 0, 0, 0]), 0.0, 200.0, 0.7, 1.0, rech, et, False)
    assert total(sm) <= 200.0 + 1e-9


def test_response_routine_mass_conservation():
    uz, lz, q = np.array([30.0, 0, 0, 0]), np.array([0, 50.0, 0, 0]), np.zeros(NTAG)
    before = total(uz) + total(lz) + 5.0
    response_step(uz, lz, np.array([0, 0, 5.0, 0]), 1.0, 20.0, 0.3, 0.1, 0.02, q)
    assert total(uz) + total(lz) + total(q) == pytest.approx(before)
    assert q[SNOW] > 0      # baseflow from lower zone carries its composition


# ---------------------------------------------------------------- routing
@pytest.mark.parametrize("maxbas", [1.0, 1.5, 2.0, 3.7, 6.0])
def test_maxbas_weights_sum_to_one(maxbas):
    w = maxbas_weights(maxbas)
    assert w.sum() == pytest.approx(1.0) and np.all(w >= 0)


def test_routing_delays_but_conserves():
    w = maxbas_weights(3.0)
    buf = np.zeros((len(w), NTAG))
    total_out = 0.0
    for d in range(10):
        q = np.zeros(NTAG)
        route_step(buf, np.array([10.0, 0, 0, 0]) if d == 0 else np.zeros(NTAG), w, q)
        if d == 0:
            assert q[RAIN] < 10.0           # not all water arrives the same day
        total_out += total(q)
    assert total_out == pytest.approx(10.0)
