"""GLAMOS glacier mass balance (glacier-wide, seasonal; release 2025).

Mass balances are an INDEPENDENT validation target for the glacier module. They are not runoff: annual
glacier-wide balance B_a = accumulation − ablation, while glacier ice-melt runoff only includes melt of ice
(after the seasonal snow has gone), see docs/scientific_methodology.md §2.4.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from ..config import get_settings
from .base import download
from .tabular import iter_zip_csv, match_columns

# Column names as published in release 2025 (header line + two unit/description lines), plus older variants.
ALIASES = {
    "glacier": [r"glacier_name", r"glacier"],
    "glacier_id": [r"glacier_id", r"sgi_?id"],
    "date_start": [r"start_date_of_observation", r"date_?start"],
    "date_end_winter": [r"end_date_of_winter_observation", r"date_end_winter"],
    "date_end": [r"end_date_of_observation", r"date_?end"],
    "winter_mb_mmwe": [r"winter_mass_balance", r"bw"],
    "summer_mb_mmwe": [r"summer_mass_balance", r"bs"],
    "annual_mb_mmwe": [r"annual_mass_balance", r"ba"],
    "ela_m": [r"equilibrium_line_altitude", r"ela"],
    "aar_pct": [r"accumulation_area_ratio", r"aar"],
    "area_km2": [r"glacier_area", r"area"],
    "h_min_m": [r"minimum_elevation_of_glacier", r"h_min"],
    "h_max_m": [r"maximum_elevation_of_glacier", r"h_max"],
}


def download_massbalance() -> Path:
    src = get_settings().sources["glamos_massbalance"]
    return download("glamos", src["url"], licence=src["licence"])


def _read_glamos_csv(raw: bytes) -> pd.DataFrame:
    """GLAMOS files: free-text preamble, a header line, then unit/description lines, then data."""
    import io
    text = raw.decode("utf-8", errors="replace").splitlines()
    start = next(i for i, ln in enumerate(text) if ln.count(",") >= 6 or ln.count(";") >= 6)
    sep = ";" if text[start].count(";") > text[start].count(",") else ","
    body = [text[start]]
    for ln in text[start + 1:]:
        first = ln.split(sep)[0].strip()
        if not body[1:] and (first == "" or first.startswith("(")):
            continue            # unit / description lines directly below the header
        body.append(ln)
    # The trailing free-text columns (observer, references) may contain the separator: parse with the csv
    # module and fold surplus fields into the last column instead of dropping rows.
    import csv
    rows = list(csv.reader(io.StringIO("\n".join(body)), delimiter=sep, skipinitialspace=True))
    header = [h.strip() for h in rows[0]]
    n = len(header)
    fixed = [r[:n - 1] + [sep.join(r[n - 1:])] if len(r) > n else r + [""] * (n - len(r)) for r in rows[1:] if r]
    return pd.DataFrame(fixed, columns=header)


def parse_massbalance(zip_path: Path, which: str = "fixdate") -> pd.DataFrame:
    """Glacier-wide balances for the hydrological year ('fixdate') or observation period ('observation')."""
    frames = []
    for name, raw in iter_zip_csv(zip_path):
        if which not in name.lower() or "elevationbins" in name.lower().replace("_", ""):
            continue
        df = _read_glamos_csv(raw)
        m = match_columns(df.columns, ALIASES, ["glacier", "annual_mb_mmwe"])
        part = df[list(m.values())].rename(columns={v: k for k, v in m.items()})
        for c in part.columns:
            if c.endswith(("_mmwe", "_m", "_km2", "_pct")):
                part[c] = pd.to_numeric(part[c], errors="coerce")
        part["file"] = name
        frames.append(part)
    if not frames:
        raise FileNotFoundError(f"no '{which}' glacier-wide file in {zip_path}")
    out = pd.concat(frames, ignore_index=True)
    for c in ("date_start", "date_end_winter", "date_end"):
        if c in out:
            out[c] = pd.to_datetime(out[c], errors="coerce")
    out["hydrological_year"] = out["date_end"].dt.year
    out["data_status"] = "observed"
    return out
