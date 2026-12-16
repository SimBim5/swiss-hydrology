# Progress

## Session 1 (2026-12-16/17)

### Done and executed on real data
- **Ingestion**: BFE ogd17 (weekly storage by region, 2000 →), ogd35 (monthly balance), ogd51 (Wednesday
  sample), CAMELS-CH v0.9 (247 MB), GLAMOS r2025, SLF GCOS SWE, MeteoSwiss SMN metadata. Provenance and
  revisions are recorded in `data/metadata/manifest.jsonl`.
- **National natural inflow reconstruction, monthly, 2000-01 → 2026-10** (BFE only, 322 months, 0 negative
  estimates). Hydrological years 2001–2026: mean 18.6 TWh. Lowest: 2006 (15.1), 2026 (15.1, 9 provisional
  months), 2022 (15.3). Highest: 2024 (24.0), 2001 (23.2). No significant trend in annual, winter-half or
  summer-half inflow (Hamed–Rao / TFPW). Pumping rises significantly (+1.3 TWh/decade).
- **Trends**: max SWE shows significant decreases at 5 of 11 SLF GCOS stations. 12 of 14 long GLAMOS series
  show significantly more negative mass balance. CAMELS-CH 1981–2020: Massa (60 % glacier) shows significant
  increases of annual and JJA discharge; Alpbach (22 % glacier) shows significant JJA decreases (change point
  2003); Berninabach and Reuss show significant DJF increases.
- **Model B calibrated on 12 catchments** (rule-based selection). Validation KGE 0.57–0.96 for 11 catchments.
  2139 (canal, −41 % volume bias) is excluded with 0 behavioural sets. 2630 uses an adaptive split (record
  starts in 2007).
- **Model comparison**: the statistical baseline (Model A, uses observed SWE) beats Model B in 3 of 11
  catchments on validation KGE. Model B is kept as the primary model because it is interpretable and can
  decompose sources. Its predictive skill is not uniformly better.
- **Source decomposition 1984–2020** (behavioural ensemble). Annual glacier ice-melt share: Alpbach 41 %
  (39–43), Massa 31 % (29–33), Berninabach 27 % (25–30). In August: 69 %, 45 % and 59 %.
- **Peak Water (historical only)**: Berninabach and Reuss are "likely after peak" (ice melt), Massa
  "insufficient evidence" for ice melt and "near peak" for total runoff. Alpbach is downgraded to
  insufficient evidence because model and observations conflict.
- **Sensitivity scenarios** with a reference run for 11 catchments.
- 75 tests pass. Ruff is clean.

### Not done (exact continuation steps)
1. **ENTSO-E**: put `ENTSOE_API_TOKEN` in `.env`, then run `python main.py download --source entsoe &&
   python main.py preprocess && python main.py reconstruct-inflows` → weekly inflows.
2. **Projections**: run `ingestion/climate.py::discover_scenario_collections()`, verify the CH2025 collection
   IDs and layout, write `ingestion/climate.py::download_scenarios` and a delta extractor per catchment, then
   wire `scenarios/engine.run_projection` into `step_scenarios`. Needs initial ice thickness (A-G2).
3. **GLAMOS as calibration constraint**: map SGI IDs (GLAMOS `glacier_id`) to CAMELS-CH catchments (via
   `glacier_data_original/area_evolution_single.dat` in the CAMELS-CH archive), then pass `glamos_mb` to
   `calibrate`.
4. **DEM-based hypsometry and glacier placement** (geo extra): CAMELS-CH catchment polygons × swissALTI3D or
   DHM25 × SGI2016 outlines.
5. **Grande Dixence**: glacier list → SGI IDs → hypsometry; transfer parameters from nearby calibrated
   glacier catchments; plausibility check against the published pumping volumes.
6. **Regional allocation**: download WASTA, build prior shares, run `regional_allocation.allocate` (output
   labelled estimated).
7. **React dashboard** (v0.8).
8. Re-verify the classic method references (KNOWN_ISSUES #5).
