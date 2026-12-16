# Known issues

1. **ENTSO-E not tested end-to-end.** Needs `ENTSOE_API_TOKEN`. The parser is unit-tested on a synthetic
   document in the documented IEC format only.
2. **CH2018 / CH2025 scenario data not ingested.** The collection discovery is implemented, but collection IDs
   and the data layout are unverified. Projection scenarios cannot run until this is done.
3. **Hypsometry and glacier placement are approximations** (CAMELS-CH percentiles; glaciers fill the top
   bands). DEM + SGI-outline intersection is planned (`geo` extra).
4. **GLAMOS is not yet used as a calibration constraint per catchment.** A glacier → catchment mapping via SGI
   IDs is needed. The calibration supports the term already.
5. **References not re-verified online in session 1:** Bergström (1976), Bahr et al. (1997), Nash & Sutcliffe
   (1970), Gupta et al. (2009), Sen (1968), Hamed & Rao (1998), Yue et al. (2002), Pettitt (1979). These are
   standard method references; verify the bibliographic details before publication.
6. **HY2026 contains 9 provisional BFE months** (`Definitiv = 0`). Annual values for 2026 can be revised.
7. **The Δh large-glacier constant c** was taken as 0. It was not legible in the extracted paper text.
8. **BAFU discharge after 2020** is not available openly (data platform on a staging host).
9. **Behavioural threshold** KGE ≥ 0.6 may leave few or no behavioural sets in difficult catchments (lake
   outlets, canals). Such catchments are reported with `n_behavioural = 0` and excluded from decomposition.
10. **React dashboard not built.** `frontend/` is empty; the API serves a minimal HTML page.
11. **Model A beats Model B in 3 of 11 catchments** (validation KGE). Model A uses observed SWE as a predictor.
    Model B's added value is interpretability and source decomposition, not uniformly better prediction.
12. **Historical Peak Water** relies on one weather realisation, so peak-year spread reflects parameter
    uncertainty only. Alpbach (2299) shows a conflict between model and observations (simulated JJA increase
    vs. observed significant decrease) and is set to insufficient evidence. A likely cause is the prescribed,
    linearly interpolated glacier area and/or the approximate glacier placement (A-H5).
13. **CAMELS-CH SWE** is labelled "observed" in CAMELS-CH (source: SLF 2023). It is a gridded, catchment-mean
    product and is used as an independent constraint, not as point observations.
14. **Rule-based selection includes canal and lake-regulated gauges** (Werdenberger/Rheintaler Binnenkanal,
    Tresa). 2139 is excluded automatically (no behavioural sets). A water-body-name filter could be added.
