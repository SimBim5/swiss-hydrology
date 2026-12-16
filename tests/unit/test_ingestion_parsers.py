"""Parser tests on small SYNTHETIC files that reproduce the verified provider layouts (2026-12-16)."""

import zipfile

import numpy as np
import pandas as pd
import pytest

from swisshydro.ingestion.base import redact_url
from swisshydro.ingestion.bfe import parse_monthly_balance, parse_reservoir_storage
from swisshydro.ingestion.entsoe import parse_generation_xml
from swisshydro.ingestion.glamos import parse_massbalance
from swisshydro.ingestion.slf import parse_gcos_swe
from swisshydro.ingestion.tabular import SchemaError, check_duplicates


def test_bfe_ogd17_layout(tmp_path):
    p = tmp_path / "ogd17.csv"
    p.write_text(
        "Datum,Wallis_speicherinhalt_gwh,Graubuenden_speicherinhalt_gwh,Tessin_speicherinhalt_gwh,UebrigCH_speicherinhalt_gwh,"
        "TotalCH_speicherinhalt_gwh,Wallis_max_speicherinhalt_gwh,Graubuenden_max_speicherinhalt_gwh,Tessin_max_speicherinhalt_gwh,"
        "UebrigCH_max_speicherinhalt_gwh,TotalCH_max_speicherinhalt_gwh\n"
        "2000-01-03,2037,1226,758,904,4925,3770,1905,1225,1600,8500\n"
        "2000-01-10,1945,1175,720,868,4708,3770,1905,1225,1600,8500\n")
    df = parse_reservoir_storage(p)
    assert set(df["region"]) == {"VS", "GR", "TI", "OTHER", "CH"}
    ch = df[df.region == "CH"]
    assert ch["storage_gwh"].tolist() == [4925, 4708]
    assert ch["storage_max_gwh"].iloc[0] == 8500
    # Monday 00:00 Europe/Zurich (winter) = Sunday 23:00 UTC
    assert ch["timestamp_utc"].iloc[0] == pd.Timestamp("2000-01-02 23:00", tz="UTC")


def test_bfe_ogd17_wrong_layout_raises(tmp_path):
    p = tmp_path / "x.csv"
    p.write_text("Datum,foo\n2000-01-03,1\n")
    with pytest.raises(SchemaError):
        parse_reservoir_storage(p)


def test_bfe_monthly_balance_consistency(tmp_path):
    p = tmp_path / "ogd35.csv"
    p.write_text("Jahr,Monat,Definitiv,Erzeugung_Laufwerk_GWh,Erzeugung_Speicherwerk_GWh,Erzeugung_Kernkraftwerk_GWh,"
                 "Erzeugung_andere_GWh,Landeserzeugung_GWh,Verbrauch_Speicherpumpen_GWh,Erzeugung_netto_GWh\n"
                 "2000,1,1,891,2004,2354,238,5487,72,5415\n2026,10,0,816,1467,2160,NULL,4443,275,4168\n")
    df = parse_monthly_balance(p)
    assert df["check_sum_generation"].abs().max() == 0
    assert df["check_net"].abs().max() == 0
    assert df["provisional"].tolist() == [False, True]


def test_glamos_layout_with_units_rows_and_commas_in_observer(tmp_path):
    csv = ("preamble line\n\nSWISS GLACIER MASS BALANCE\n\n"
           "glacier name,glacier id,start date of observation,end date of winter observation,end date of observation,"
           "winter mass balance,summer mass balance,annual mass balance,equilibrium line altitude,accumulation area ratio,"
           "glacier area,minimum elevation of glacier,maximum elevation of glacier,observer\n"
           ",(according to Swiss Glacier Inventory),date_start,date_end_winter,date_end,Bw,Bs,Ba,ELA,AAR,area,h_min,h_max,\n"
           ",,yyyy-mm-dd,yyyy-mm-dd,yyyy-mm-dd,mm w.e.,mm w.e.,mm w.e.,m asl.,%,km2,m asl.,m asl.,\n"
           "Silvrettagletscher,A10g-05,1914-10-01,1915-04-30,1915-09-30,1503,-1918,-415,2795,45,4.06687,2406,3185, GLAMOS (2025), Huss 2015\n")
    z = tmp_path / "mb.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("massbalance_fixdate_2025_r2025.csv", csv)
        zf.writestr("massbalance_fixdate_elevationbins_2025_r2025.csv", "ignored")
    df = parse_massbalance(z)
    assert len(df) == 1 and df["annual_mb_mmwe"].iloc[0] == -415 and df["hydrological_year"].iloc[0] == 1915


def test_slf_gcos_layout(tmp_path):
    p = tmp_path / "swe.csv"
    p.write_text("STAT_ABK;DATUM;HS(cm);SWE(mm)\n1MR;1949-02-01;65;162\n1MR;1949-02-15;63;166\n")
    df = parse_gcos_swe(p)
    assert df["swe_mm"].tolist() == [162, 166] and df["hs_cm"].tolist() == [65, 63]


ENTSOE_XML = b"""<?xml version="1.0" encoding="UTF-8"?>
<GL_MarketDocument xmlns="urn:iec62325.351:tc57wg16:451-6:generationloaddocument:3:0">
 <TimeSeries><mRID>1</mRID><inBiddingZone_Domain.mRID codingScheme="A01">10YCH-SWISSGRIDZ</inBiddingZone_Domain.mRID>
  <curveType>A03</curveType><MktPSRType><psrType>B12</psrType></MktPSRType>
  <Period><timeInterval><start>2024-01-01T00:00Z</start><end>2024-01-01T04:00Z</end></timeInterval>
   <resolution>PT60M</resolution><Point><position>1</position><quantity>100</quantity></Point>
   <Point><position>3</position><quantity>300</quantity></Point></Period></TimeSeries>
 <TimeSeries><mRID>2</mRID><outBiddingZone_Domain.mRID codingScheme="A01">10YCH-SWISSGRIDZ</outBiddingZone_Domain.mRID>
  <curveType>A01</curveType><MktPSRType><psrType>B10</psrType></MktPSRType>
  <Period><timeInterval><start>2024-01-01T00:00Z</start><end>2024-01-01T01:00Z</end></timeInterval>
   <resolution>PT15M</resolution><Point><position>1</position><quantity>40</quantity></Point>
   <Point><position>2</position><quantity>40</quantity></Point><Point><position>4</position><quantity>40</quantity></Point></Period></TimeSeries>
</GL_MarketDocument>"""


def test_entsoe_parser_curve_types_and_direction():
    df = parse_generation_xml(ENTSOE_XML)
    gen = df[(df.psr_type == "B12")]
    assert gen["mw"].tolist() == [100, 100, 300, 300]          # A03: omitted positions repeat
    pump = df[(df.psr_type == "B10")]
    assert (pump["direction"] == "consumption").all()
    assert np.isnan(pump["mw"].iloc[2])                         # A01: missing stays missing
    assert pump["mwh"].iloc[0] == pytest.approx(10.0)           # 40 MW × 0.25 h


def test_redact_url_removes_tokens():
    u = redact_url("https://web-api.tp.entsoe.eu/api?documentType=A75&securityToken=abc123")
    assert "abc123" not in u and "REDACTED" in u


def test_duplicates_reported_not_dropped():
    df = pd.DataFrame({"t": [1, 1, 2], "v": [1, 2, 3]})
    dup = check_duplicates(df, ["t"], "test")
    assert len(dup) == 2 and len(df) == 3
