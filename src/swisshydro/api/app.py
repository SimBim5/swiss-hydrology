"""FastAPI backend. Serves processed datasets, status and reports; the dashboard reads only from here.

Endpoints
  GET /api/health
  GET /api/status                      source + step status (what is available and why not)
  GET /api/datasets                    processed datasets with row counts and data_status labels
  GET /api/data/{name}?start=&end=&gauge_id=&region=&format=json|csv|parquet&limit=
  GET /api/reports                     list of generated reports
  GET /api/reports/{name}              markdown report
  GET /                                minimal dashboard (static/index.html) or the built React app
"""

from __future__ import annotations

import io
from pathlib import Path

import pandas as pd
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, HTMLResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles

from ..config import get_settings
from ..pipeline import read_status

app = FastAPI(title="Swiss Hydrology & Hydropower API", version="0.2.0")
STATIC = Path(__file__).parent / "static"
REACT_DIST = get_settings().paths.root / "frontend" / "dist"

TIME_COLS = ("timestamp_utc", "t0", "start_utc", "month", "date", "date_local")


def _dataset_path(name: str) -> Path:
    if not name.replace("_", "").isalnum():
        raise HTTPException(400, "invalid dataset name")
    p = get_settings().paths.processed / f"{name}.parquet"
    if not p.exists():
        raise HTTPException(404, f"dataset '{name}' not available – see /api/status")
    return p


@app.get("/api/health")
def health() -> dict:
    return {"ok": True}


@app.get("/api/status")
def status() -> dict:
    return {"sources": read_status("source_status.json"), "steps": read_status("step_status.json")}


@app.get("/api/datasets")
def datasets() -> list[dict]:
    out = []
    for p in sorted(get_settings().paths.processed.glob("*.parquet")):
        df = pd.read_parquet(p)
        out.append({"name": p.stem, "rows": len(df), "columns": list(df.columns),
                    "data_status": sorted(df["data_status"].dropna().unique().tolist()) if "data_status" in df else None,
                    "modified": pd.Timestamp(p.stat().st_mtime, unit="s", tz="UTC").isoformat()})
    return out


@app.get("/api/data/{name}")
def data(name: str, start: str | None = None, end: str | None = None, gauge_id: str | None = None,
         region: str | None = None, format: str = Query("json", pattern="^(json|csv|parquet)$"),
         limit: int = Query(200_000, le=2_000_000)):
    df = pd.read_parquet(_dataset_path(name))
    if isinstance(df.index, pd.DatetimeIndex):
        df = df.reset_index(names="date")
    tcol = next((c for c in TIME_COLS if c in df.columns), None)
    if tcol and (start or end):
        t = pd.to_datetime(df[tcol], utc=True)
        mask = pd.Series(True, index=df.index)
        if start:
            mask &= t >= pd.Timestamp(start, tz="UTC")
        if end:
            mask &= t <= pd.Timestamp(end, tz="UTC")
        df = df[mask]
    if gauge_id and "gauge_id" in df:
        df = df[df["gauge_id"].astype(str) == gauge_id]
    if region and "region" in df:
        df = df[df["region"] == region]
    df = df.head(limit)
    if format == "csv":
        return PlainTextResponse(df.to_csv(index=False), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="{name}.csv"'})
    if format == "parquet":
        buf = io.BytesIO()
        df.to_parquet(buf, index=False)
        return Response(buf.getvalue(), media_type="application/octet-stream",
                        headers={"Content-Disposition": f'attachment; filename="{name}.parquet"'})
    for c in df.columns:
        if pd.api.types.is_datetime64_any_dtype(df[c]) or isinstance(df[c].dtype, pd.DatetimeTZDtype):
            df[c] = df[c].astype(str)
        elif pd.api.types.is_timedelta64_dtype(df[c]):
            df[c] = df[c].dt.total_seconds()
    return {"name": name, "rows": len(df), "data": df.where(pd.notna(df), None).to_dict(orient="records")}


@app.get("/api/reports")
def reports() -> list[str]:
    return sorted(p.name for p in get_settings().paths.reports.glob("*.md"))


@app.get("/api/reports/{name}")
def report(name: str):
    p = get_settings().paths.reports / name
    if p.suffix != ".md" or not p.exists() or p.parent != get_settings().paths.reports:
        raise HTTPException(404, "report not found")
    return PlainTextResponse(p.read_text(encoding="utf-8"), media_type="text/markdown")


if REACT_DIST.exists():
    app.mount("/", StaticFiles(directory=REACT_DIST, html=True), name="frontend")
else:
    @app.get("/", response_class=HTMLResponse)
    def index():
        return FileResponse(STATIC / "index.html")
