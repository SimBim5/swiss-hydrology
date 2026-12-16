import numpy as np
import pandas as pd
import pytest

from swisshydro.models.hbv import Catchment, HBVModel


def test_water_balance_closes_every_day(glacier_catchment, synthetic_forcing, params):
    r = HBVModel(glacier_catchment).run(synthetic_forcing, params)
    assert np.abs(r.states["wb_error_mm"]).max() < 1e-8


def test_source_tags_sum_to_total(glacier_catchment, synthetic_forcing, params):
    r = HBVModel(glacier_catchment).run(synthetic_forcing, params)
    assert np.all(r.q_by_source.to_numpy() >= -1e-12)
    np.testing.assert_allclose(r.q_by_source.sum(axis=1), r.q_total)


def test_zero_glacier_means_zero_icemelt(rain_catchment, synthetic_forcing, params):
    r = HBVModel(rain_catchment).run(synthetic_forcing, params)
    assert r.q_by_source["icemelt"].sum() == 0.0
    assert r.states["icemelt_prod_mm"].sum() == 0.0


def test_zero_precipitation_only_initial_water(glacier_catchment, synthetic_forcing, params):
    f = synthetic_forcing.assign(precip_mm=0.0, t_mean_c=-10.0)   # cold & dry: no melt, no rain
    r = HBVModel(glacier_catchment).run(f, params)
    q = r.q_by_source
    assert q["rain"].sum() == 0 and q["snowmelt"].sum() == 0 and q["icemelt"].sum() == 0
    assert q["unclassified"].sum() > 0                            # initial storage drains


def test_unclassified_share_decays_after_spinup(glacier_catchment, synthetic_forcing, params):
    r = HBVModel(glacier_catchment).run(synthetic_forcing, params)
    q = r.q_by_source
    early = q["unclassified"].iloc[:60].sum() / q.iloc[:60].sum().sum()
    late = q["unclassified"].iloc[-365:].sum() / q.iloc[-365:].sum().sum()
    assert late < early and late < 0.05


def test_permanently_warm_wet_is_all_rain(rain_catchment, params):
    idx = pd.date_range("2001-10-01", "2005-09-30")
    f = pd.DataFrame({"precip_mm": 5.0, "t_mean_c": 15.0}, index=idx)
    r = HBVModel(rain_catchment).run(f, params)
    q = r.q_by_source.loc["2004"]
    assert q["snowmelt"].sum() == 0.0
    assert q["rain"].sum() / q.sum().sum() > 0.99


def test_nan_forcing_rejected(rain_catchment, synthetic_forcing, params):
    f = synthetic_forcing.copy()
    f.iloc[10, 0] = np.nan
    with pytest.raises(ValueError):
        HBVModel(rain_catchment).run(f, params)


def test_prescribed_glacier_retreat_conserves_mass(synthetic_forcing, params):
    gy = pd.DataFrame([[0, 0, 0.2, 0.6, 0.9], [0, 0, 0.1, 0.5, 0.9], [0, 0, 0.0, 0.4, 0.8]],
                      index=[2001, 2004, 2006])
    c = Catchment("retreat", 100, 1500, 46.5, [1500, 2000, 2500, 3000, 3500], [0.2, 0.25, 0.25, 0.2, 0.1],
                  [0, 0, 0.2, 0.6, 0.9], glacier_frac_by_year=gy)
    r = HBVModel(c).run(synthetic_forcing, params)
    assert np.abs(r.states["wb_error_mm"]).max() < 1e-8
    assert r.glacier_frac.loc[2007].iloc[2] == 0.0


def test_dynamic_glacier_shrinks_under_warming(glacier_catchment, synthetic_forcing, params):
    c = glacier_catchment
    c.ice_thickness_m = np.array([0, 0, 20.0, 60.0, 120.0])
    warm = synthetic_forcing.assign(t_mean_c=synthetic_forcing["t_mean_c"] + 4)
    r = HBVModel(c, dynamic_glacier=True).run(warm, params)
    gf = (r.glacier_frac.to_numpy() * c.area_frac[None]).sum(axis=1)
    assert gf[-1] < gf[0]
    assert np.abs(r.states["wb_error_mm"]).max() < 1e-8


def test_extreme_precipitation_and_long_drought(glacier_catchment, synthetic_forcing, params):
    f = synthetic_forcing.copy()
    f.loc["2003-06-01":"2003-06-03", "precip_mm"] = 300.0        # extreme event
    f.loc["2005-01-01":"2005-12-31", "precip_mm"] = 0.0          # long drought
    r = HBVModel(glacier_catchment).run(f, params)
    assert np.abs(r.states["wb_error_mm"]).max() < 1e-7
    assert r.q_total.loc["2003-06-01":"2003-06-10"].max() > r.q_total.loc["2003-05-01":"2003-05-31"].max()
    # during the drought summer, ice melt sustains a larger share of runoff than in normal summers
    def share(y):
        q = r.q_by_source.loc[f"{y}-07":f"{y}-08"]
        return q["icemelt"].sum() / q.sum().sum()

    assert share(2005) > np.mean([share(y) for y in (2002, 2004, 2006)])


def test_catchment_validation():
    with pytest.raises(ValueError):
        Catchment("bad", 1, 0, 46, [1, 2], [0.5, 0.6], [0, 0])
    with pytest.raises(ValueError):
        Catchment("bad", 1, 0, 46, [1, 2], [0.5, 0.5], [0, 1.2])
