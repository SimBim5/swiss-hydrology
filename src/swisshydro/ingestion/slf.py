"""SLF snow observations: long-term manual SWE (GCOS, 11 stations; Marty, 2020) via EnviDat.

The CSV lives in the EnviDat S3 bucket (listed through the public S3 ListObjects API). SWE [mm] and snow
depth [cm] are kept as separate variables and are never interchanged. Measurements are biweekly and manual.
"""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

from ..config import get_settings
from .base import client, download
from .tabular import match_columns, sniff_read_csv


def download_gcos_swe() -> list[Path]:
    src = get_settings().sources["slf_gcos_swe"]
    r = client().request("GET", src["s3_bucket"], params={"prefix": src["s3_prefix"]})
    root = ET.fromstring(r.content)
    ns = {"s3": root.tag.split("}")[0].strip("{")}
    keys = [c.find("s3:Key", ns).text for c in root.findall("s3:Contents", ns)]
    paths = []
    for k in keys:
        if k.endswith(("SWE_GCOS.csv", "metadata.txt")):
            paths.append(download("slf_gcos_swe", src["s3_bucket"] + k, licence=src.get("licence")))
    return paths


def parse_gcos_swe(path: Path) -> pd.DataFrame:
    df = sniff_read_csv(path)
    m = match_columns(df.columns, {
        "station": [r"stat_abk", r"stn.*", r"station.*"],
        "date": [r"datum", r"date.*"],
        "swe_mm": [r"swe"],
        "hs_cm": [r"hs"],
    }, ["station", "date", "swe_mm"])
    out = df[list(m.values())].rename(columns={v: k for k, v in m.items()})
    out["date"] = pd.to_datetime(out["date"], errors="raise")
    out["swe_mm"] = pd.to_numeric(out["swe_mm"], errors="coerce")
    if "hs_cm" in out:
        out["hs_cm"] = pd.to_numeric(out["hs_cm"], errors="coerce")
    out["data_status"] = "observed"
    return out


def parse_station_metadata(path: Path) -> pd.DataFrame:
    rows = []
    for ln in Path(path).read_text(encoding="utf-8", errors="replace").splitlines()[1:]:
        parts = ln.split()
        if len(parts) < 5:
            continue
        abk = parts[0]
        start_year = int(parts[-1])
        lat = float(parts[-2])
        lon = float(parts[-3])
        elev = next((int(p) for p in parts if p.isdigit() and len(p) == 4 and p != str(start_year)), None)
        label = " ".join(parts[1:-3])
        rows.append({"station": abk, "label": label, "elevation_m": elev, "lon": lon, "lat": lat, "start_year": start_year})
    return pd.DataFrame(rows)
