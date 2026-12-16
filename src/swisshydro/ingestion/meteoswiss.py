"""MeteoSwiss Open Government Data via the FSDI STAC API (data.geo.admin.ch).

Station files are STAC item assets. Daily parameters used (MeteoSwiss parameter short names):
  tre200d0  air temperature 2 m, daily mean       [°C]
  tre200dn  air temperature 2 m, daily minimum    [°C]
  tre200dx  air temperature 2 m, daily maximum    [°C]
  rre150d0  precipitation, daily total 06–06 UTC  [mm]
  htoautd0  snow depth (automatic), daily         [cm]   (snow DEPTH – never used as SWE)
The parameter inventory is downloaded with the collection metadata and checked at runtime; if a parameter is
missing for a station it stays missing.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from ..config import get_settings
from .base import download, stac_collection_assets, stac_items
from .tabular import sniff_read_csv

PARAMS = {
    "tre200d0": "t_mean_c",
    "tre200dn": "t_min_c",
    "tre200dx": "t_max_c",
    "rre150d0": "precip_mm",
    "htoautd0": "snow_depth_cm",
}


def download_metadata(collection_key: str = "meteoswiss_smn") -> dict[str, Path]:
    url = get_settings().sources[collection_key]["stac_collection"]
    out = {}
    for name, asset in stac_collection_assets(url).items():
        if name.endswith(".csv"):
            out[name] = download(collection_key, asset["href"], filename=name, licence="MeteoSwiss OGD")
    return out


def download_station_daily(station_abbr: str, collection_key: str = "meteoswiss_smn",
                           slices: tuple[str, ...] = ("historical", "recent")) -> list[Path]:
    """Download daily ('_d_') files of one station for the requested time slices."""
    url = get_settings().sources[collection_key]["stac_collection"]
    item = next((it for it in stac_items(url) if it["id"].lower() == station_abbr.lower()), None)
    if item is None:
        raise KeyError(f"station {station_abbr} not in {collection_key}")
    paths = []
    for name, asset in item["assets"].items():
        if re.search(r"_d_(" + "|".join(slices) + r")", name):
            paths.append(download(collection_key, asset["href"], filename=name, licence="MeteoSwiss OGD"))
    return paths


def parse_station_daily(paths: list[Path]) -> pd.DataFrame:
    frames = []
    for p in paths:
        df = sniff_read_csv(p)
        ts_col = next(c for c in df.columns if "reference_timestamp" in c.lower())
        df["date"] = pd.to_datetime(df[ts_col], format="%d.%m.%Y %H:%M").dt.normalize()
        keep = {k: v for k, v in PARAMS.items() if k in df.columns}
        part = df[["date", *keep]].rename(columns=keep)
        sta = next((c for c in df.columns if c.lower() == "station_abbr"), None)
        part["station"] = df[sta] if sta else Path(p).name.split("_")[2].upper()
        frames.append(part)
    out = pd.concat(frames, ignore_index=True)
    # 'historical' and 'recent' slices may overlap at the boundary; keep the later slice (most recent revision)
    out = out.drop_duplicates(["station", "date"], keep="last").sort_values(["station", "date"])
    out["data_status"] = "observed"
    return out.reset_index(drop=True)
