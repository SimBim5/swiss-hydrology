# Roadmap

| version | scope | status |
|---|---|---|
| v0.1 | research & architecture: literature/data review, repository architecture, risks | ✅ done |
| v0.2 | data pipelines: BFE ogd17/ogd35/ogd51, CAMELS-CH, GLAMOS, SLF GCOS SWE, MeteoSwiss metadata; provenance, revisions, schema checks | ✅ done (ENTSO-E, WASTA, MeteoSwiss station data: implemented, not yet run) |
| v0.3 | historical hydrology: trends for discharge, SWE, glaciers, inflows; statistical baseline | ✅ (Model A vs. B comparison on 11 catchments) |
| v0.4 | reservoir energy balance: national monthly (BFE) ✅, weekly (ENTSO-E) 🟡 needs token, regional estimates 🟡 implemented, not run | 🟡 |
| v0.5 | snow & glaciers: degree-day snow, ice melt, Δh geometry, GLAMOS comparison | 🟡 implemented; GLAMOS-in-calibration wiring per catchment pending (glacier ↔ catchment mapping) |
| v0.6 | full model: soil, groundwater, routing, source tagging, calibration/validation | ✅ 12 catchments calibrated, decomposition with behavioural ranges |
| v0.7 | climate & Peak Water: ingest CH2018/CH2025, transient projections, Peak Water classification | 🟡 historical Peak Water + sensitivity tests done; projections pending (scenario data not ingested) |
| v0.8 | dashboard: React/TypeScript, 9 pages, filters, exports | ⬜ minimal HTML dashboard only |
| v0.9 | synthesis: regional analyses, Grande Dixence, uncertainty/sensitivity reports | ⬜ |
| v1.0 | validated release | ⬜ |
