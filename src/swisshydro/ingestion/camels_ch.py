"""CAMELS-CH (Höge et al., 2023): daily discharge, catchment-mean meteorology, SWE, glacier evolution.

CAMELS-CH is the primary *public* source of long, quality-controlled daily discharge for Swiss catchments
(1981–2020). The FOEN discharge in CAMELS-CH is provided by FOEN for the dataset; historical BAFU records are
otherwise only available on order from the FOEN Hydrological Data Service.
"""

from __future__ import annotations

import re
import zipfile
from pathlib import Path  # noqa: F401

import pandas as pd

from ..config import get_settings
from .base import download, zenodo_files
from .tabular import SchemaError, match_columns, normalise, sniff_read_csv

TS_ALIASES = {
    "date": [r"date"],
    "q_m3s": [r"discharge_vol"],
    "q_mm": [r"discharge_spec"],
    "precip_mm": [r"precipitation"],
    "t_min_c": [r"temperature_min"],
    "t_mean_c": [r"temperature_mean"],
    "t_max_c": [r"temperature_max"],
    "swe_mm": [r"swe"],
    "rel_sun": [r"rel_sun_dur"],
}


def download_camels_ch() -> list[Path]:
    src = get_settings().sources["camels_ch"]
    rec, files = zenodo_files(src["zenodo_record"], latest=True)
    paths = []
    wanted = set(src.get("zenodo_files", []))
    for f in files:
        if wanted and f["key"] not in wanted:
            continue
        href = f.get("links", {}).get("self") or f.get("links", {}).get("download")
        paths.append(download("camels_ch", href, filename=f["key"], licence=src["licence"]))
    return paths


def _archive() -> Path:
    s = get_settings()
    cands = sorted((s.paths.raw / "camels_ch").glob("*.zip"), key=lambda p: p.stat().st_size, reverse=True)
    if not cands:
        raise FileNotFoundError("CAMELS-CH archive not downloaded; run `python main.py download --source camels_ch`")
    return cands[0]


def read_attributes(kind: str) -> pd.DataFrame:
    """kind ∈ {topographic, glacier, humaninfluence, climate, hydrology, ...} (CAMELS_CH_<kind>_attributes.csv)."""
    with zipfile.ZipFile(_archive()) as zf:
        name = next((n for n in zf.namelist()
                     if re.search(rf"static_attributes/CAMELS_CH_{kind}_attributes(_obs)?\.csv$", n)), None)
        if name is None:
            raise SchemaError(f"no {kind} attributes in archive; members: {zf.namelist()[:50]}")
        df = sniff_read_csv(zf.open(name), comment="#")
    df.columns = [normalise(c) for c in df.columns]
    return df


def read_timeseries(gauge_id: str | int, kind: str = "obs_based") -> pd.DataFrame:
    with zipfile.ZipFile(_archive()) as zf:
        name = next((n for n in zf.namelist() if re.search(rf"{kind}.*_{gauge_id}\.csv$", n)), None)
        if name is None:
            raise KeyError(f"gauge {gauge_id} ({kind}) not in CAMELS-CH archive")
        df = sniff_read_csv(zf.open(name))
    m = match_columns(df.columns, TS_ALIASES, ["date", "q_m3s", "precip_mm", "t_mean_c"])
    out = df[list(m.values())].rename(columns={v: k for k, v in m.items()})
    out["date"] = pd.to_datetime(out["date"])
    out = out.set_index("date").sort_index()
    out["gauge_id"] = str(gauge_id)
    out["data_status"] = "observed"
    return out


def read_annual(gauge_id: str | int) -> pd.DataFrame:
    """Annual land cover and glacier evolution of one catchment (glacier area in CH + neighbouring countries)."""
    with zipfile.ZipFile(_archive()) as zf:
        name = next((n for n in zf.namelist() if n.endswith(f"annual_timeseries/CAMELS_CH_annual_data_{gauge_id}.csv")), None)
        if name is None:
            raise KeyError(f"no annual data for gauge {gauge_id}")
        df = sniff_read_csv(zf.open(name), comment="#")
    df.columns = [normalise(c) for c in df.columns]
    df = df.set_index("year")
    df["glacier_area_km2"] = df.get("glac_area_ch", 0).fillna(0) + df.get("glac_area_neighbour", 0).fillna(0)
    return df
