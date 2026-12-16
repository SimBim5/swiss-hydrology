# Literature and data review

Status: v0.2 (2026-12-16). Every reference below was verified against the publisher, a repository record or
the provider's own page on the date given in `docs/data_sources.md`. Statements about the content of a
publication are short paraphrases. Where only the abstract was checked, this is marked **[abstract only]**.

## 1. Water-source decomposition in Swiss and Rhine catchments

- **Freudiger, Vis & Seibert (2020)**, *Quantifying the contributions to discharge of snow and glacier melt*,
  Hydro-CH2018 project report for FOEN, 49 pp. The project brief referred to this as "Freudiger, Vis and
  Seibert (2021)". The verified publication year is **2020**. It is the closest methodological precedent for
  Part 2: HBV-light with component tracking for rain, snowmelt and ice melt in Swiss catchments.
  **[summary page only]**
- **Stahl et al. (2016/2017)**, ASG-Rhine project (CHR report I-25). The project modelled daily fractions of
  rain, snowmelt and glacier ice melt in Rhine streamflow for 1901–2006 using HBV-light with snow
  redistribution and the Δh glacier parameterisation, with a component-tracking model chain. The final report
  notes declining July/August trends in several basins with small glacier cover. The authors suggest the
  ice-melt peak may already have passed there. **[summary page only]**
- **Stahl et al. (CHR report I-28)**, ASG-II: projections of the rain, snow and ice-melt components of the Rhine
  under climate change. **[cover page only]**
- **Seibert, Vis, Kohn, Weiler & Stahl (2018)**, *Technical note: Representing glacier geometry changes in a
  semi-distributed hydrological model*, HESS 22, 2211–2224, doi:10.5194/hess-22-2211-2018. Covers how Δh
  geometry updates are implemented in HBV-light. **[abstract only]**

**Implication for this project:** Model B follows the same model family (HBV-light structure, Δh glacier
retreat, tagged components). We add explicit store-level source tagging with a documented mixing assumption
and conservation tests, so that the decomposition is reproducible with public data (CAMELS-CH).

## 2. Hydrological model (HBV / HBV-light)

- **Seibert & Vis (2012)**, *Teaching hydrological modeling with a user-friendly catchment-runoff-model
  software package*, HESS 16, 3315–3325, doi:10.5194/hess-16-3315-2012. This is the HBV-light reference. It
  supports elevation bands, a glacier routine, GA/Monte Carlo calibration and batch runs.
- **Bergström (1976)**, *Development and application of a conceptual runoff model for Scandinavian
  catchments*, SMHI Report RHO 7. This is the original HBV. *Bibliographic entry not yet re-verified online;
  listed in KNOWN_ISSUES.*

## 3. Glacier retreat and Peak Water

- **Huss, Jouvet, Farinotti & Bauder (2010)**, *Future high-mountain hydrology: a new parameterization of
  glacier retreat*, HESS 14, 815–829, doi:10.5194/hess-14-815-2010. This is the Δh-parameterisation. The size-class
  coefficients used in `hydrology/glaciers.py` come from Fig. 3b of this paper. The constant c for large
  glaciers is not legible in the extracted text and was taken as 0 (see docs/assumptions.md A-G3).
- **Huss & Hock (2018)**, *Global-scale hydrological response to future glacier mass loss*, Nature Climate
  Change 8, 135–140, doi:10.1038/s41558-017-0049-x. About half of 56 large glacierised basins have already
  passed peak water, and peak water comes later in basins with larger glaciers and more ice cover. Glacier
  runoff tends to rise in early summer and fall in late summer. **[abstract only]**
- **Bahr, Meier & Peckham (1997)**: volume–area scaling (c = 0.034, γ = 1.375). Used only to start the ice
  volume where no thickness data exist. *Not yet re-verified online; see KNOWN_ISSUES.*

## 4. Glaciers and hydropower in Switzerland

- **Schaefli, Manso, Fischer, Huss & Farinotti (2019)**, *The role of glacier retreat for Swiss hydropower
  production*, Renewable Energy 132, 615–627, doi:10.1016/j.renene.2018.07.104. Since 1980, net glacier mass
  loss directly supplied roughly 3–4 % of Swiss hydropower production (about 1.0–1.4 TWh per year), according
  to this study. It is the main benchmark for the glacier-related inflow share in Part 3. **[abstract only]**

## 5. Swiss climate and hydrological scenarios

- **FOEN (ed.) (2021)**, *Effects of climate change on Swiss water bodies. Hydrology, water ecology and water
  management* (Hydro-CH2018 synthesis), Environmental Studies UW-2101-E, 134 pp. This is the reference for
  scenario framing (seasonal redistribution of runoff, more frequent low flows).
- **CH2018 / CH2025**: the MeteoSwiss climate scenarios. The CH2025 daily gridded scenarios are distributed as
  OGD on the FSDI STAC API, per the MeteoSwiss OGD page. The repository discovers the collection at runtime
  (`ingestion/climate.py`). Collection IDs and the scenario definitions are still to be verified on the first
  ingestion (KNOWN_ISSUES #3).

## 6. Data sets used as primary inputs

- **Höge et al. (2023)**, *CAMELS-CH: hydro-meteorological time series and landscape attributes for 331
  catchments in hydrologic Switzerland*, ESSD 15, 5755–5784, doi:10.5194/essd-15-5755-2023. Data:
  doi:10.5281/zenodo.7784632 (latest version v0.9, 2025-03-14, CC BY 4.0). It provides daily discharge,
  catchment-mean meteorology (1981–2020), SWE from 1998, and annual glacier evolution per catchment.
- **GLAMOS (2025)**, *Swiss Glacier Mass Balance, release 2025*, doi:10.18750/massbalance.2025.r2025.
- **Marty (2020)**, *GCOS SWE data from 11 stations in Switzerland*, EnviDat, doi:10.16904/15 (biweekly
  manual SWE and HS since 1947). Related: Marty, Tilg & Jonas (2017), J. Hydrometeorology 18(4), 1021–1031.
- **Kauzlaric et al. (2023)**, HydroCH hourly discharge database, Zenodo record 7691294 (not yet ingested).

## 7. Methods (statistics, evaluation)

These classic references are cited for methods that are implemented and unit-tested. Their bibliographic
details are standard but have not been re-verified online in this session (see KNOWN_ISSUES):
Nash & Sutcliffe (1970, J. Hydrol. 10); Gupta, Kling, Yilmaz & Martinez (2009, J. Hydrol. 377), the KGE;
Sen (1968, JASA 63); Hamed & Rao (1998, J. Hydrol. 204); Yue, Pilon, Phinney & Cavadias (2002, Hydrol.
Process. 16); Pettitt (1979, Appl. Stat. 28).

- **Oudin et al. (2005)**, *Which potential evapotranspiration input for a lumped rainfall–runoff model?*,
  J. Hydrol. 303(1–4), 290–306, doi:10.1016/j.jhydrol.2004.08.026. Its PET formula is used in Model B.

## 8. Grande Dixence (case study sources)

Grande Dixence SA technical documentation (EN brochure) and the grande-dixence.ch pages on the pumping
stations. Dam and pumping-station figures are from Alpiq's asset page. See `config/grande_dixence.yaml` for
each figure with its source, including the sources' disagreement on glacier cover.

## 9. Gaps identified

1. No public weekly generation data exist at the level of the BFE reservoir regions, so regional inflows are
   not identifiable from data alone.
2. Historical BAFU discharge beyond CAMELS-CH (after 2020) is either ordered from the FOEN data service or
   taken from the new BAFU data platform, which is still on a staging host.
3. No public time series exist for the Grande Dixence intakes or pumping.

## References

- Bahr, D. B., Meier, M. F., Peckham, S. D. (1997). The physical basis of glacier volume–area scaling. JGR 102(B9).
- Bergström, S. (1976). Development and application of a conceptual runoff model for Scandinavian catchments. SMHI RHO 7.
- FOEN (ed.) (2021). Effects of climate change on Swiss water bodies. Environmental Studies UW-2101-E. https://www.bafu.admin.ch/uw-2101-e
- Freudiger, D., Vis, M., Seibert, J. (2020). Quantifying the contributions to discharge of snow and glacier melt. Hydro-CH2018 project, FOEN.
- GLAMOS (2025). Swiss Glacier Mass Balance, release 2025. doi:10.18750/massbalance.2025.r2025
- Gupta, H. V., Kling, H., Yilmaz, K. K., Martinez, G. F. (2009). Decomposition of the mean squared error and NSE performance criteria. J. Hydrol. 377.
- Hamed, K. H., Rao, A. R. (1998). A modified Mann–Kendall trend test for autocorrelated data. J. Hydrol. 204.
- Höge, M., et al. (2023). CAMELS-CH. ESSD 15, 5755–5784. doi:10.5194/essd-15-5755-2023
- Huss, M., Hock, R. (2018). Global-scale hydrological response to future glacier mass loss. Nat. Clim. Change 8, 135–140. doi:10.1038/s41558-017-0049-x
- Huss, M., Jouvet, G., Farinotti, D., Bauder, A. (2010). Future high-mountain hydrology: a new parameterization of glacier retreat. HESS 14, 815–829. doi:10.5194/hess-14-815-2010
- Marty, C. (2020). GCOS SWE data from 11 stations in Switzerland. EnviDat. doi:10.16904/15
- Marty, C., Tilg, A.-M., Jonas, T. (2017). Recent evidence of large-scale receding snow water equivalents in the European Alps. J. Hydrometeorol. 18(4), 1021–1031.
- Nash, J. E., Sutcliffe, J. V. (1970). River flow forecasting through conceptual models part I. J. Hydrol. 10.
- Oudin, L., et al. (2005). Which potential evapotranspiration input for a lumped rainfall–runoff model? J. Hydrol. 303, 290–306. doi:10.1016/j.jhydrol.2004.08.026
- Pettitt, A. N. (1979). A non-parametric approach to the change-point problem. Appl. Stat. 28.
- Schaefli, B., Manso, P., Fischer, M., Huss, M., Farinotti, D. (2019). The role of glacier retreat for Swiss hydropower production. Renew. Energy 132, 615–627. doi:10.1016/j.renene.2018.07.104
- Seibert, J., Vis, M. J. P. (2012). Teaching hydrological modeling with a user-friendly catchment-runoff-model software package. HESS 16, 3315–3325. doi:10.5194/hess-16-3315-2012
- Seibert, J., Vis, M. J. P., Kohn, I., Weiler, M., Stahl, K. (2018). Technical note: Representing glacier geometry changes in a semi-distributed hydrological model. HESS 22, 2211–2224. doi:10.5194/hess-22-2211-2018
- Sen, P. K. (1968). Estimates of the regression coefficient based on Kendall's tau. JASA 63.
- Stahl, K., Weiler, M., Freudiger, D., Kohn, I., Seibert, J., Vis, M., Gerlinger, K., Böhm, M. (2016). The snow and glacier melt components of the streamflow of the river Rhine and its tributaries considering the influence of climate change. CHR report I-25.
- Yue, S., Pilon, P., Phinney, B., Cavadias, G. (2002). The influence of autocorrelation on the ability to detect trend in hydrological series. Hydrol. Process. 16.
