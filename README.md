# Swiss Hydrology & Hydropower – research platform

**Where does the water used for Swiss hydropower come from, how has its composition changed, and how will it
change towards 2035 and beyond?**

A reproducible research platform built on public data only (BFE, BAFU via CAMELS-CH, MeteoSwiss, SLF, GLAMOS,
ENTSO-E). It contains:

- **Natural reservoir inflow reconstruction.** A national energy balance from BFE storage and BFE monthly
  generation/pumping statistics (2000 → present), with Monte Carlo uncertainty. A weekly version uses ENTSO-E.
- **Model B.** An HBV-inspired model with elevation bands and glaciers. It tags water by origin (rain,
  snowmelt, glacier ice melt) through all stores and checks water-balance closure every day.
- **Calibration and validation.** Differential evolution plus a behavioural ensemble, split-sample
  validation, and SWE/GLAMOS constraints.
- **Trends and Peak Water.** Autocorrelation-aware trend tests, and a Peak Water classifier based on ensemble
  probabilities.
- **Scenario engine.** Delta change with Δh glacier geometry, plus clearly separated sensitivity tests.
- **Interfaces.** FastAPI backend, a minimal dashboard and auto-generated reports.

Data are labelled throughout as `observed`, `reconstructed`, `estimated`, `simulated`, `projected` or
`synthetic` (tests only).

## Quick start (Windows PowerShell)

```powershell
git clone <your-repo-url> swiss-hydrology
cd swiss-hydrology
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env        # optional: add ENTSOE_API_TOKEN
python main.py run-all             # downloads ~250 MB (CAMELS-CH), then runs all steps
python main.py serve               # http://localhost:8000
```

Linux/macOS: use `python3 -m venv .venv && source .venv/bin/activate`, then the same commands.

Docker: `docker compose up --build` (runs `run-all` once, then serves on port 8000).

## Commands

| command | what it does |
|---|---|
| `python main.py download [--source …]` | download all or selected sources into `data/raw/` (immutable, provenance in `data/metadata/manifest.jsonl`) |
| `python main.py preprocess` | parse raw files, validate schemas, write Parquet to `data/processed/` and DuckDB views |
| `python main.py quality-check` | write `reports/data_quality_report.md` |
| `python main.py reconstruct-inflows` | monthly (BFE) and, with a token, weekly (ENTSO-E) natural inflow energy |
| `python main.py trends` | historical indicators and trend tests (inflows, SWE, glaciers, discharge) |
| `python main.py calibrate [--processes 2]` | calibrate Model B on rule-selected CAMELS-CH catchments |
| `python main.py validate` | print calibration/validation metrics |
| `python main.py simulate` | historical water-source decomposition (behavioural ensemble) |
| `python main.py scenarios` | sensitivity scenarios (projections once CH2018/CH2025 deltas are ingested) |
| `python main.py report` | regenerate all reports in `reports/` |
| `python main.py update` | incremental refresh: download (conditional requests) → preprocess → inflows → report |
| `python main.py serve` | API and dashboard on http://localhost:8000 |
| `python main.py run-all` | everything above in order |

## Credentials
Only ENTSO-E needs a token (free). See `.env.example`. `.env` is git-ignored. Tokens are removed from all
logged and stored URLs.

## Documentation
- `docs/research_questions.md` – questions and evidence status
- `docs/scientific_methodology.md` – definitions, equations, uncertainty
- `docs/data_sources.md` – every dataset with URL, coverage, units, licence, test status
- `docs/assumptions.md`, `docs/limitations.md`, `docs/literature_review.md`
- `ROADMAP.md`, `PROGRESS.md`, `DECISIONS.md`, `CHANGELOG.md`, `KNOWN_ISSUES.md`

## Scientific integrity
Public data only. No confidential operator, TSO or company data, internal models or forecasts. This repository
is independent of any operational reservoir forecasting system. Missing data stay missing, negative
reconstructed inflows are reported (not clipped), and reports state when a result does not exist.

## Licence
Code: MIT. Data: provider licences (see `docs/data_sources.md`). Cite the providers when reusing outputs.
