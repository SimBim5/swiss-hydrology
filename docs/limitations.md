# Limitations

1. **Regional reservoir inflows are not identifiable** from public data: generation is published only
   nationally. Any regional inflow number is a model estimate under stated constraints.
2. **Inflow lower bound in spill periods.** Spill and overflow are unobserved, so reconstructed inflow
   underestimates the true inflow in those weeks or months.
3. **Rising pumping volumes** (from about 2 TWh/yr around 2001 to more than 5 TWh/yr in recent years in BFE
   ogd35) make recent inflow estimates more sensitive to η_rt. The Monte Carlo band widens accordingly. A
   trend in reconstructed inflow could partly reflect a trend in η-weighted pumping.
4. **26 years of reservoir data** (2000 →) is short for climate-trend attribution. Trends are reported with
   autocorrelation-aware tests and are not claimed to be robust long-term climate signals.
5. **Snow vs. ice identifiability.** Discharge alone does not separate snowmelt from ice melt in glacierised
   catchments. Results are only as constrained as the SWE (CAMELS-CH from 1998) and GLAMOS data used in
   calibration.
6. **Approximate hypsometry and glacier placement** (A-H4, A-H5) bias band temperatures in the tails.
   Replacing them with DEM-based hypsometry and glacier outlines is planned.
7. **CAMELS-CH ends in 2020.** Discharge after 2020 requires the BAFU data platform (staging host only) or the
   FOEN data service.
8. **No dispatch model.** Changes in natural inflow are not translated into changes in actual generation.
   Prices, storage management and regulation are outside the scope.
9. **Grande Dixence**: no public intake or pumping time series and no collection-area polygon. Only
   physically constrained, unvalidated estimates are possible.
10. **Projection scenarios** are not yet ingested. All scenario results so far are sensitivity tests.
