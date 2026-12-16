# Decisions

| # | date | decision | reason |
|---|---|---|---|
| D1 | 2026-12-16 | Package lives in `src/swisshydro/` (src layout) instead of top-level `src/<module>` | installable package, clean imports, no `sys.path` hacks in library code |
| D2 | 2026-12-16 | CAMELS-CH is the primary discharge + forcing source for Model B | only public, quality-controlled, long daily discharge set for Switzerland, with matching catchment-mean meteorology, SWE and glacier evolution |
| D3 | 2026-12-16 | Monthly inflow reconstruction from BFE only (ogd17 + ogd35) as the primary inflow product; weekly ENTSO-E version secondary | official, consistent definitions, 2000 → present, no credentials; ogd35 categories verified to be mutually exclusive |
| D4 | 2026-12-16 | ogd51 (Wednesday sample) used only for plausibility checks | it is a single day per week and must not be scaled to weekly energy |
| D5 | 2026-12-16 | Origin-based decomposition (rain/snow/ice) as primary; release mechanism as diagnostics | answers "where does the water come from"; avoids equating melt production with discharge |
| D6 | 2026-12-16 | Numba-compiled kernel; process functions in separate modules | ~35 ms per 40-year run, enough for DE calibration plus behavioural ensembles on two cores |
| D7 | 2026-12-16 | Rule-based catchment selection from CAMELS-CH attributes; hydropower-influenced catchments excluded | no hand-typed station IDs to verify; natural process calibration |
| D8 | 2026-12-16 | Scope of session 1: scientific core first, React dashboard later; a static HTML dashboard reads only from the API | agreed with the project owner |
| D9 | 2026-12-16 | No projection deltas typed into the config; they are computed from ingested scenario data | avoid unverifiable numbers |
| D10 | 2026-12-16 | Explicit User-Agent for all HTTP requests | opendata.swiss CKAN and Zenodo return 403 for default client UAs |
