# Assumptions register

Each assumption has an ID that code comments and reports refer to. "Config" names the place where it can be
changed.

## Energy balance
| ID | assumption | rationale | config / code | sensitivity |
|---|---|---|---|---|
| A-E1 | BFE ogd17 storage = usable electrical energy; no turbine efficiency applied to ΔS | BFE collects the "energetischer Seeinhalt" from operators | `reservoir_balance.py` | structural |
| A-E2 | Round-trip efficiency η_rt ~ U(0.70, 0.80) | typical pumped-storage cycle efficiencies; the exact value differs by plant and head | `BalanceAssumptions.eta_rt` | Monte Carlo |
| A-E3 | Coverage factor κ ~ U(0.98, 1.02) monthly (BFE vs. BFE), U(0.95, 1.05) weekly (ENTSO-E vs. BFE) | definitions differ (lake set vs. plant set; ENTSO-E unit coverage) | same | Monte Carlo |
| A-E4 | Linear interpolation of weekly storage to month boundaries; error from leave-one-out | no daily public storage data | `storage_at`, `interpolation_error_mwh` | Monte Carlo |
| A-E5 | Spill, overflow, evaporation not estimated → inflow is a lower bound in spill months | not observable from public data | – | flagged |

## Hydrological model
| ID | assumption | rationale | config / code |
|---|---|---|---|
| A-H1 | Complete mixing in every store | standard tracer-mixing assumption; alternative `pass_through` available | `HBVModel(pass_through=…)` |
| A-H2 | Fixed lapse rate −0.0065 °C/m | standard atmosphere; reduces equifinality | `model_parameters.yaml` |
| A-H3 | Forcing refers to the catchment mean elevation (CAMELS-CH catchment means) | CAMELS-CH provides catchment-mean meteorology | `preprocessing/catchments.py` |
| A-H4 | Hypsometry is piecewise-linear between CAMELS-CH elevation percentiles | no DEM processing needed; error is largest in the tails | same |
| A-H5 | Glaciers occupy the highest bands (top-down filling to the observed area) | DEM × glacier-outline intersection not yet implemented | same; meta flag `top_bands_approx` |
| A-H6 | Glacier outflow bypasses the soil routine and enters the upper zone | no soil on ice | `hbv.py` |
| A-H7 | Seasonal snow left on a glacier at the end of the hydrological year becomes firn/ice | avoids "snow towers" and keeps the SNOW/ICE definitions | `hbv.py` |
| A-H8 | Initial stores: soil at 0.5·FC, lower zone 50 mm, tagged unclassified; 3 spin-up years excluded | standard warm-up | `settings.yaml` |

## Glaciers
| ID | assumption | source |
|---|---|---|
| A-G1 | Volume–area scaling c = 0.034, γ = 1.375 for initial ice volume | Bahr et al. (1997) |
| A-G2 | Band thickness ∝ sqrt(band glacier area), normalised to the total volume | transparent placeholder, to be replaced by measured thickness |
| A-G3 | Δh constant c = 0 for large glaciers (figure label not legible in the extracted text) | Huss et al. (2010), Fig. 3b |

## Scenarios
| ID | assumption |
|---|---|
| A-S1 | Delta change preserves observed day-to-day variability; changes in variability come only from the deltas |
| A-S2 | Transient deltas ramp linearly from the reference-period centre to the farthest horizon centre |
| A-S3 | Sensitivity scenarios are stress tests, not projections |
