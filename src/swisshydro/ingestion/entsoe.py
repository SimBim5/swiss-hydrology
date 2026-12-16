"""ENTSO-E Transparency Platform: actual generation per production type for Switzerland (A75/A16).

Parses the IEC 62325 ``GL_MarketDocument`` XML, including curve type A03 (omitted positions repeat the
previous value) and both PT15M / PT60M resolutions. Pumping consumption of B10 is returned as separate
series (TimeSeries with ``outBiddingZone_Domain``), which keeps generation and pump consumption mutually
exclusive.
"""

from __future__ import annotations

import os
import xml.etree.ElementTree as ET
from pathlib import Path

import pandas as pd

from ..config import get_settings
from .base import SourceUnavailable, download

PSR = {"B10": "hydro_pumped_storage", "B11": "hydro_run_of_river", "B12": "hydro_reservoir"}


def _res_to_offset(res: str) -> pd.Timedelta:
    return pd.Timedelta(res.replace("PT", "").lower().replace("m", "min").replace("h", "h"))


def parse_generation_xml(xml_bytes: bytes) -> pd.DataFrame:
    root = ET.fromstring(xml_bytes)
    ns = {"ns": root.tag.split("}")[0].strip("{")} if root.tag.startswith("{") else {}
    p = "ns:" if ns else ""
    if root.tag.endswith("Acknowledgement_MarketDocument"):
        reason = root.find(f".//{p}Reason/{p}text", ns)
        raise SourceUnavailable(f"ENTSO-E: {reason.text if reason is not None else 'no data'}")

    rows = []
    for ts in root.findall(f"{p}TimeSeries", ns):
        psr_el = ts.find(f"{p}MktPSRType/{p}psrType", ns)
        psr = psr_el.text if psr_el is not None else None
        direction = "consumption" if ts.find(f"{p}outBiddingZone_Domain.mRID", ns) is not None else "generation"
        curve = ts.find(f"{p}curveType", ns)
        curve_type = curve.text if curve is not None else "A01"
        for period in ts.findall(f"{p}Period", ns):
            start = pd.Timestamp(period.find(f"{p}timeInterval/{p}start", ns).text)
            end = pd.Timestamp(period.find(f"{p}timeInterval/{p}end", ns).text)
            step = _res_to_offset(period.find(f"{p}resolution", ns).text)
            n = int((end - start) / step)
            pts = {int(pt.find(f"{p}position", ns).text): float(pt.find(f"{p}quantity", ns).text)
                   for pt in period.findall(f"{p}Point", ns)}
            last = None
            for pos in range(1, n + 1):
                if pos in pts:
                    last = pts[pos]
                    val = last
                elif curve_type == "A03" and last is not None:
                    val = last
                else:
                    val = float("nan")     # genuinely missing – never fabricated
                rows.append((start + (pos - 1) * step, step, psr, direction, val))
    df = pd.DataFrame(rows, columns=["start_utc", "resolution", "psr_type", "direction", "mw"])
    df["start_utc"] = pd.to_datetime(df["start_utc"], utc=True)
    df["mwh"] = df["mw"] * df["resolution"].dt.total_seconds() / 3600.0
    df["category"] = df["psr_type"].map(PSR)
    df["data_status"] = "observed"
    return df


def download_generation(start: pd.Timestamp, end: pd.Timestamp, psr_type: str) -> Path:
    token = os.environ.get("ENTSOE_API_TOKEN")
    if not token:
        raise SourceUnavailable("ENTSOE_API_TOKEN not set (see .env.example)")
    src = get_settings().sources["entsoe_generation_per_type"]
    params = dict(src["params"], psrType=psr_type, securityToken=token,
                  periodStart=start.strftime("%Y%m%d%H%M"), periodEnd=end.strftime("%Y%m%d%H%M"))
    fname = f"A75_{psr_type}_{start:%Y%m%d}_{end:%Y%m%d}.xml"
    # The security token must not be written to the manifest: the stored URL is the redirected URL from
    # httpx; we therefore strip it before writing provenance (see base.download).
    return download("entsoe", src["base_url"], filename=fname, params=params)


def yearly_chunks(start: str, end: str):
    """ENTSO-E limits a request to one year; yield UTC chunks."""
    s = pd.Timestamp(start, tz="UTC")
    e = pd.Timestamp(end, tz="UTC")
    while s < e:
        n = min(s + pd.DateOffset(years=1), e)
        yield s, n
        s = n
