# Data quality report

Generated automatically by `python main.py quality-check`.

## Source availability

| source | status | detail |
|---|---|---|
| bfe_ogd17 | ok | 1 file(s) |
| bfe_ogd35 | ok | 1 file(s) |
| bfe_ogd51 | ok | 1 file(s) |
| camels_ch | ok | 2 file(s) |
| glamos | ok | 1 file(s) |
| meteoswiss_meta | ok | 3 file(s) |
| slf_gcos_swe | ok | 2 file(s) |

## Datasets

| dataset | rows | start | end | largest gap [d] | duplicates | incomplete years | out of range |
|---|---|---|---|---|---|---|---|
| reservoir_storage | 7035 | 2000-01-02 23:00:00+00:00 | 2026-12-13 23:00:00+00:00 | 7.041666666666667 | 0 |  | {} |
| weekly_balance_wednesday | 1231 | 2003-01-01 00:00:00 | 2026-08-26 00:00:00 | 35.0 | 0 |  | {} |
| glamos_massbalance | 1239 | None | None | None | 0 |  | {} |

Missing values are reported, never filled. Out-of-range values are flagged, never altered.
