# Data sources

Machine-readable registry: `config/sources.yaml`. "Tested" means a successful end-to-end download and parse
in this repository on the given date.

| source | provider | access | coverage | resolution | units | licence | tested |
|---|---|---|---|---|---|---|---|
| Reservoir storage ogd17 – `https://www.bfe-ogd.ch/ogd17/ogd17_fuellungsgrad_speicherseen.csv` | BFE | HTTP CSV | 2000-01-03 → present | weekly (Monday 00:00 local = Sunday 24h), CH + 4 regions | GWh energy content, max content | opendata.swiss terms_by (attribution) | ✅ 2026-12-16 |
| Monthly electricity balance ogd35 – `https://www.bfe-ogd.ch/ogd35/ogd35_schweizerische_elektrizitaetsbilanz_monatswerte.csv` | BFE | HTTP CSV | 2000-01 → present (`Definitiv`=0: provisional) | monthly sums | GWh | terms_by | ✅ 2026-12-16 |
| Weekly balance ogd51 – `https://www.bfe-ogd.ch/ogd51/ogd51_wochenstatistik_elektrizitaetsbilanz.csv` | BFE | HTTP CSV | 2003 → present | **one Wednesday per week** (sample day, not a weekly sum) | GWh/day | terms_by | ✅ 2026-12-16 |
| WASTA hydropower plants – `data.geo.admin.ch/ch.bfe.statistik-wasserkraftanlagen/...csv.zip` | BFE | HTTP | annual | plant level, EPSG:2056 | MW, GWh | terms_by | ❌ not yet |
| CAMELS-CH v0.9 – Zenodo 7784632 → 15025258 | Höge et al. | Zenodo API | 1981–2020 (SWE from 1998-09-02) | daily, 331 catchments | m³/s, mm/d, °C, mm | CC BY 4.0 | ✅ 2026-12-16 |
| GLAMOS mass balance r2025 – `doi.glamos.ch/data/massbalance/massbalance_2025_r2025.zip` | GLAMOS | HTTP | 1914 → 2025 (glacier-dependent) | annual/seasonal, glacier-wide and elevation bins | mm w.e. | DOI page: CC BY 4.0; file header: free with source indication for scientific and non-commercial use (both statements kept) | ✅ 2026-12-16 |
| SLF GCOS SWE – EnviDat S3 `envidat-doi/10.16904_15/data/GCOS/` | SLF/WSL (Marty 2020) | S3 listing | 1947 → 2025 | biweekly manual, 11 stations 1200–2540 m | SWE mm, HS cm | ODbL + DbCL | ✅ 2026-12-16 |
| MeteoSwiss SwissMetNet (OGD) – STAC `ch.meteoschweiz.ogd-smn` | MeteoSwiss | STAC | station-dependent | 10 min / h / d / m / y | °C, mm, cm | OGD, cite "Source: MeteoSwiss" | metadata ✅, station data ❌ not yet needed |
| ENTSO-E A75/A16 (B10, B11, B12) – `web-api.tp.entsoe.eu/api` | ENTSO-E | REST, **token** | 2015 → present | 15 min / hourly, UTC | MW | ENTSO-E T&C | ❌ token required |
| BAFU station locations – `data.geo.admin.ch/ch.bafu.hydrologie-hydromessstationen/data.zip` | BAFU | HTTP | current | points | – | OGD | ❌ not yet |
| BAFU data platform (hydrological observations) | BAFU | csv.gz / GraphQL | – | 10 min → yearly | – | see platform | ❌ staging host only |
| Climate scenarios CH2025 / CH2018 | MeteoSwiss / NCCS | STAC discovery | – | daily gridded | °C, mm | OGD | ❌ to be ingested |

## Known source-specific caveats
- **BFE moved its OGD files** from `www.bfe.admin.ch/ogdNN` (now HTTP 404) and `uvek-gis.admin.ch` to
  `www.bfe-ogd.ch`. The CKAN package names changed to `enstat-…`. The registry stores the verified URLs and
  the new CKAN names for re-discovery.
- **opendata.swiss CKAN and Zenodo reject some default HTTP user agents** (HTTP 403). The pipeline sends an
  explicit user agent (`config/settings.yaml`).
- **Historical BAFU discharge** is not openly downloadable beyond CAMELS-CH (1981–2020). The FOEN Hydrological
  Data Service delivers it on order. Discharge after 2020 needs the BAFU data platform once it has a
  production host.
- **ogd17 maximum capacities change over time** (e.g. Wallis 3770 → 4070 GWh). Fill percentages are therefore
  not comparable across capacity changes, and the balance uses absolute energy content.
