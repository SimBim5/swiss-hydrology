# Changelog

## 0.2.0 – 2026-12-16
### Added
- Data pipelines with provenance, revision detection, conditional requests, credential redaction:
  BFE ogd17/ogd35/ogd51/WASTA, CAMELS-CH (Zenodo), GLAMOS, SLF GCOS SWE (EnviDat S3), MeteoSwiss STAC
  metadata, ENTSO-E A75 (token).
- National monthly natural inflow reconstruction 2000 → present (BFE only) with Monte Carlo uncertainty;
  weekly ENTSO-E variant; constrained regional allocation (estimates only).
- Model B (HBV-inspired, elevation bands, glaciers, origin tagging, daily water-balance check), Δh glacier
  geometry, Oudin PET.
- Calibration (DE + LHS behavioural ensemble), validation designs, metrics, statistical baseline (Model A).
- Trend analysis (MK, Hamed–Rao, TFPW, Sen, Pettitt), historical indicators, Peak Water classifier.
- Scenario engine (delta change, block bootstrap, sensitivity tests).
- FastAPI backend, minimal dashboard, report generator, test suite.
