"""Data quality checks: completeness, gaps, duplicates, physical ranges, revisions."""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

RANGES = {  # plausible physical ranges (outside → flagged, never altered)
    "q_m3s": (0, 5000), "q_mm": (0, 400), "precip_mm": (0, 500), "t_mean_c": (-45, 40),
    "t_min_c": (-50, 40), "t_max_c": (-40, 45), "swe_mm": (0, 5000), "storage_gwh": (0, 10000),
    "fill_pct": (0, 105), "mw": (-500, 10000),
}


@dataclass
class QualityReport:
    dataset: str
    n_rows: int
    start: str | None
    end: str | None
    missing: dict
    out_of_range: dict
    duplicates: int
    largest_gap_days: float | None
    incomplete_years: list

    def as_dict(self) -> dict:
        return asdict(self)


def check(df: pd.DataFrame, name: str, time_col: str | None = None, keys: list[str] | None = None) -> QualityReport:
    t = pd.DatetimeIndex(df[time_col]) if time_col else (pd.DatetimeIndex(df.index) if isinstance(df.index, pd.DatetimeIndex) else None)
    missing = {c: int(df[c].isna().sum()) for c in df.columns if df[c].isna().any()}
    oor = {}
    for c, (lo, hi) in RANGES.items():
        if c in df:
            v = pd.to_numeric(df[c], errors="coerce")
            n = int(((v < lo) | (v > hi)).sum())
            if n:
                oor[c] = n
    dups = int(df.duplicated(keys).sum()) if keys else (int(pd.Index(t).duplicated().sum()) if t is not None else 0)
    gap = None
    incomplete = []
    if t is not None and len(t) > 1:
        ts = pd.Series(t.sort_values().unique())
        gap = float(ts.diff().max() / pd.Timedelta(days=1))
        years = pd.Series(1, index=ts).groupby(ts.dt.year).size()
        expected = {y: (366 if pd.Timestamp(y, 12, 31).dayofyear == 366 else 365) for y in years.index}
        step_days = float(np.median(ts.diff().dropna() / pd.Timedelta(days=1)))
        if step_days <= 1.01:
            incomplete = [int(y) for y, n in years.items() if n < 0.95 * expected[y]]
    return QualityReport(name, len(df), str(t.min()) if t is not None and len(t) else None,
                         str(t.max()) if t is not None and len(t) else None, missing, oor, dups, gap, incomplete)


def to_markdown(reports: list[QualityReport], source_status: dict) -> str:
    lines = ["# Data quality report", "", "Generated automatically by `python main.py quality-check`.", "",
             "## Source availability", "", "| source | status | detail |", "|---|---|---|"]
    for k, v in sorted(source_status.items()):
        lines.append(f"| {k} | {v.get('status')} | {str(v.get('detail', ''))[:160]} |")
    lines += ["", "## Datasets", "", "| dataset | rows | start | end | largest gap [d] | duplicates | incomplete years | out of range |",
              "|---|---|---|---|---|---|---|---|"]
    for r in reports:
        lines.append(f"| {r.dataset} | {r.n_rows} | {r.start} | {r.end} | {r.largest_gap_days} | {r.duplicates} | "
                     f"{', '.join(map(str, r.incomplete_years[:10]))}{'…' if len(r.incomplete_years) > 10 else ''} | {r.out_of_range} |")
    if not reports:
        lines.append("| – | no processed datasets yet | | | | | | |")
    lines += ["", "Missing values are reported, never filled. Out-of-range values are flagged, never altered."]
    return "\n".join(lines) + "\n"
