# Scientific methodology

## 1. Definitions

| term | definition used in this repository |
|---|---|
| **rain-derived runoff** | water that fell as liquid precipitation, wherever it is later stored (soil, groundwater, snowpack liquid water, refrozen ice in the snowpack) |
| **snowmelt-derived runoff** | water that fell as solid precipitation (seasonal snow, including snow on glacier surfaces) |
| **glacier ice-melt runoff** | water released by melting of exposed glacier ice (the long-term ice body, including firn converted to ice) |
| **unclassified** | water present in model stores at the start of the simulation; reported, then excluded after spin-up |
| **origin vs. release mechanism** | The primary decomposition is by **origin** (above). The model also writes the **release mechanism** (daily snowpack outflow, ice melt production, rain reaching the ground) as separate diagnostic series. The two are not interchangeable: melt produced today reaches the outlet with delays of days to years. |
| **natural inflow energy** | energy-equivalent of water entering the Swiss storage-hydropower system (storage lakes plus water that passes storage plants without being stored), valued at the head where it is collected. Distinct from electricity generated, which depends on dispatch. |
| **hydrological year** | 1 Oct – 30 Sep, labelled by the calendar year in which it ends |
| **winter / summer half-year** | Oct–Mar / Apr–Sep (Swiss electricity-sector convention) |

No double counting: snow that melts on a glacier is SNOW. Only melt of exposed ice (after the seasonal
snowpack on that elevation band has gone) is ICE. Snow that survives a whole hydrological year on a glacier
leaves the water cycle as firn/ice storage, and its later melt is ICE (it is part of the glacier's mass).

## 2. Model B – HBV-inspired, glacier-enabled, source-tagged

### 2.1 Structure
- Daily time step. Elevation bands of 200 m from catchment hypsometry, built from the CAMELS-CH elevation
  percentiles (min, p10, p25, p50, p75, p90, max) as a piecewise-linear cumulative distribution.
- Each band has an ice-free part and a glacier part. The glacier fraction per band and hydrological year is
  prescribed from the CAMELS-CH annual glacier areas in historical mode. In projection mode it evolves with
  Δh geometry.
- Forcing: catchment-mean precipitation and temperature at the catchment mean elevation (CAMELS-CH), adjusted
  per band with a fixed lapse rate (−0.0065 °C m⁻¹) and a calibrated precipitation gradient (PCALT).
- Rain/snow partitioning: linear transition of width TTI around TT. Snowfall correction SFCF.
- Snow: degree-day melt (CFMAX), refreezing (CFR·CFMAX), liquid water holding capacity (CWH).
- Glacier: ice melt = CFGLAC·CFMAX·(T−TT) multiplied by the fraction of the day's melt energy not used to
  melt snow. Ice melt happens only when the glacier part of the band is snow-free.
- Soil: HBV soil routine (FC, LP, BETA). Oudin et al. (2005) PET computed per band.
- Response: upper zone (quick flow above UZL with K0, interflow K1), percolation PERC, lower zone (baseflow
  K2). Triangular MAXBAS routing.
- Glacier-part outflow goes directly to the upper zone (no soil on ice).

### 2.2 Water balance
For every day the model computes
`P_in + IceMelt − Q − ET − Firnification − ΔStorage`, where storage includes snow (solid + liquid), soil,
upper/lower zone and the routing buffer. Tests require |error| < 1e-8 mm/day on synthetic forcing,
including extreme precipitation, long droughts, prescribed glacier retreat and dynamic glacier geometry.
Storage on glacier/ice-free parts is transferred mass-conservingly when glacier area changes.

### 2.3 Source tagging
All stores hold a 4-vector (rain, snow, ice, unclassified). Assumption: **complete mixing** within each
store. Outflows carry the store's current composition. As a sensitivity option, soil recharge can carry
the composition of the day's input (`pass_through=True`), which represents preferential flow. The choice
affects how quickly snowmelt "appears" as discharge, not the annual totals. Instantaneous melt production is
never equated with same-day discharge.

### 2.4 Glacier geometry (projections)
Initial ice volume comes from volume–area scaling (Bahr et al., 1997), distributed over bands (assumption
A-G2). It should be replaced by measured thickness where available. Annual Δh update (Huss et al., 2010)
uses the modelled glacier-surface mass balance per band. Bands with zero thickness lose their glacier area.
Simulated glacier-wide mass balance is compared with GLAMOS, but GLAMOS is never used as runoff.

## 3. Natural reservoir inflow reconstruction

### 3.1 Monthly, BFE statistics only (2000 → present)
```
I_m = ΔS_m + κ·G_m − η_rt·P_m
ΔS_m = S(t1) − S(t0)   BFE ogd17 national storage energy content, interpolated linearly from the weekly
                        Sunday-24h values to 00:00 local time at the month boundaries
G_m  = BFE ogd35 Erzeugung_Speicherwerk (full monthly sum, includes pumped-storage generation)
P_m  = BFE ogd35 Verbrauch_Speicherpumpen
```
- The storage energy content is treated as **usable electrical energy**, as BFE collects it from operators
  as energetic lake content. Storage changes are therefore not multiplied by a turbine efficiency.
- **Pumping**: pumping P [MWh_el] stores η_pump·η_turb·P of turbinable energy, so −η_rt·P removes pumped
  water from the natural inflow. Pure pumped-storage cycles cancel if η_rt is right (unit test).
- **Category consistency (verified on the data):** Landeserzeugung = Σ Erzeugung_* and Erzeugung_netto =
  Landeserzeugung − Verbrauch_Speicherpumpen hold exactly for all months. Run-of-river and storage-plant
  generation are therefore mutually exclusive. Pumped-storage generation is contained in "Speicherwerk".
- **Uncertainty (Monte Carlo, 2000 samples):** η_rt ~ U(0.70, 0.80); κ ~ U(0.98, 1.02); storage noise at both
  ends from the empirical leave-one-out interpolation error of the weekly series (σ ≈ 76 GWh for the
  national total, a conservative upper bound). Outputs are the 5/50/95 % quantiles plus a central estimate.
- **Unobserved terms:** spill, overflow, evaporation and unmetered releases are not estimated. In those months
  I_m is a lower bound. Negative values are reported and flagged, never clipped.
- Monthly energy is converted to mean MW with the exact number of hours (DST-aware).

### 3.2 Weekly, with ENTSO-E (requires a free API token)
Same balance per BFE week (Monday 00:00 → Monday 00:00 local time, exact UTC duration: 167/168/169 h).
G = B12 + B10 generation, P = B10 consumption (separate TimeSeries direction, so the categories are mutually
exclusive). κ prior U(0.95, 1.05) reflects coverage differences between ENTSO-E units and the BFE lake set.
`coverage_ratio_vs_bfe` compares ENTSO-E daily energy with BFE's Wednesday sample day to inform κ.

### 3.3 Regions (Wallis, Graubünden, Tessin, Übrige Schweiz)
Regional storage is observed. Regional generation is not published at weekly or monthly resolution.
**Regional inflows are therefore not identifiable from public data.** `regional_allocation.py` produces
`estimated` values under three explicit constraints:
1. Conservation of national net turbined energy.
2. Lower bound G_r ≥ −ΔS_r.
3. Least deviation from WASTA-based prior shares, Dirichlet-perturbed.

These values are always labelled as model estimates. They are not produced by default.

## 4. Calibration and validation
- Objective: KGE on daily discharge (calibration 1984-10-01 to 2004-09-30). Optional additional terms are a
  KGE on catchment-mean SWE (CAMELS-CH SWE, from 1998) and a glacier-wide mass balance term (GLAMOS), so that
  the snow/ice split is constrained by independent data.
- Optimiser: differential evolution, plus a 1000-member Latin hypercube. All evaluations are kept. The
  behavioural set (KGE ≥ 0.6 in calibration) gives the uncertainty ranges of the source fractions
  (equifinality).
- Validation: split sample 2004-10-01 to 2020-09-30 (no temporal leakage), rolling origin, dry/wet years,
  and one-at-a-time parameter sensitivity of KGE and of the source shares.
- **Identifiability:** discharge alone does not identify snow vs. ice contributions in glacierised catchments,
  because CFMAX/CFGLAC/SFCF trade off. Ranges across the behavioural set are reported, not single values.
  Where SWE or GLAMOS constraints are missing, the report says so.

## 5. From hydrology to energy
- Natural potential: energy of runoff at a given head (`runoff_energy_mwh`).
- Technically usable: run-of-river generation saturates at design discharge. The saturating curve is fitted
  on capacity-normalised generation.
- Actual generation: observed, dispatch-dependent. Changes in inflow are not translated 1:1 into changes in
  generation.

## 6. Trends and Peak Water
- Trends: Mann–Kendall with Hamed–Rao variance correction and TFPW. A trend is "significant" only if both
  corrected tests reject (α = 0.05) and n ≥ 20. Sen's slope with confidence interval. Pettitt change point.
- Peak Water: four distinct quantities (ice-melt runoff, runoff from the glacierised area, total discharge,
  glacier-related inflow energy). The peak year is the maximum of the 11-year centred moving mean, computed
  per ensemble member. Classification uses probability thresholds (0.66) relative to a reference year. Peaks
  at the series edge are counted as "still rising" or "already declining", never as an identified peak year.

## 7. Scenarios
- Projections: delta change (monthly ΔT additive, ΔP multiplicative), **computed from ingested CH2018 /
  CH2025 data**. No projection numbers are typed into the code or config. Transient forcing comes from a
  block bootstrap of observed hydrological years (1991–2020) with deltas ramped linearly in time. Glacier
  geometry is dynamic. Results are summarised over 30-year windows (e.g. "2035" = 2021–2050), never for
  single calendar years.
- Sensitivity tests (warm-dry, warm-wet, low/high-snow winter, extreme summer drought) are manual
  perturbations of the reference period with static glaciers. They are labelled `sensitivity` everywhere.
