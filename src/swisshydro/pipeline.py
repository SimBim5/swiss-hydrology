"""Pipeline steps behind the CLI (main.py). Each step reads from and writes to data/ and outputs/.

Every step is safe to re-run (idempotent) and degrades explicitly: if an input is missing, the step records
the reason in data/metadata/step_status.json and the reports state it – nothing is fabricated.
"""

from __future__ import annotations

import json
import traceback
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from .config import get_settings
from .data_quality.checks import check, to_markdown
from .ingestion.base import SourceUnavailable
from .utils.logging import get_logger, log_ctx

log = get_logger("pipeline")


# --------------------------------------------------------------------------------------------- status files
def _status_path(name: str) -> Path:
    return get_settings().paths.metadata / name


def _update_status(name: str, key: str, status: str, detail: str = "") -> None:
    p = _status_path(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    d = json.loads(p.read_text()) if p.exists() else {}
    d[key] = {"status": status, "detail": detail, "at": datetime.now(UTC).isoformat(timespec="seconds")}
    p.write_text(json.dumps(d, indent=2, ensure_ascii=False))


def read_status(name: str) -> dict:
    p = _status_path(name)
    return json.loads(p.read_text()) if p.exists() else {}


def _processed(name: str) -> Path:
    return get_settings().paths.processed / f"{name}.parquet"


DERIVED_STATUS = {  # data-status label for derived tables that have no row-level label
    "model_performance": "simulated", "model_comparison": "simulated", "peak_water_historical": "simulated",
    "scenario_sensitivity": "simulated", "selected_catchments": "observed", "slf_gcos_stations": "observed",
    "trend_summary": "derived_statistics",
}


def _save(df: pd.DataFrame, name: str) -> Path:
    if "data_status" not in df.columns and name in DERIVED_STATUS:
        df = df.assign(data_status=DERIVED_STATUS[name])
    p = _processed(name)
    p.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(p, index=isinstance(df.index, pd.DatetimeIndex))
    return p


def load(name: str) -> pd.DataFrame | None:
    p = _processed(name)
    return pd.read_parquet(p) if p.exists() else None


# --------------------------------------------------------------------------------------------- download
def _download_jobs() -> dict[str, Callable[[], object]]:
    from .ingestion import bfe, camels_ch, glamos, meteoswiss, slf

    def entsoe_all():
        from .ingestion.entsoe import download_generation, yearly_chunks
        s = get_settings()
        paths = []
        for a, b in yearly_chunks("2015-01-01", pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d")):
            for psr in ("B10", "B11", "B12"):
                paths.append(download_generation(a, b, psr))
        del s
        return paths

    return {
        "bfe_ogd17": bfe.download_reservoir_storage,
        "bfe_ogd51": bfe.download_weekly_balance,
        "bfe_ogd35": bfe.download_monthly_balance,
        "bfe_wasta": bfe.download_wasta,
        "camels_ch": camels_ch.download_camels_ch,
        "glamos": glamos.download_massbalance,
        "slf_gcos_swe": slf.download_gcos_swe,
        "meteoswiss_meta": meteoswiss.download_metadata,
        "entsoe": entsoe_all,
    }


def step_download(sources: list[str] | None = None) -> dict:
    jobs = _download_jobs()
    results = {}
    for key, fn in jobs.items():
        if sources and key not in sources:
            continue
        try:
            out = fn()
            n = len(out) if isinstance(out, (list, dict)) else 1
            _update_status("source_status.json", key, "ok", f"{n} file(s)")
            results[key] = "ok"
        except SourceUnavailable as e:
            _update_status("source_status.json", key, "unavailable", str(e))
            results[key] = f"unavailable: {e}"
        except Exception as e:  # noqa: BLE001 – record any failure, continue with independent sources
            _update_status("source_status.json", key, "error", f"{type(e).__name__}: {e}")
            log_ctx(log, 40, "download failed", source=key, error=traceback.format_exc(limit=3))
            results[key] = f"error: {e}"
    return results


# --------------------------------------------------------------------------------------------- preprocess
def _latest_raw(source: str, pattern: str = "*") -> Path | None:
    from .ingestion.base import Manifest
    recs = [r for r in Manifest().records(source) if Path(r["local_path"]).match(pattern)]
    return Path(recs[-1]["local_path"]) if recs else None


def step_preprocess() -> dict:
    from .ingestion import bfe, entsoe, glamos, slf
    done = {}
    tasks = {
        "reservoir_storage": lambda: bfe.parse_reservoir_storage(_latest_raw("bfe_ogd17")),
        "weekly_balance_wednesday": lambda: bfe.parse_weekly_balance(_latest_raw("bfe_ogd51")),
        "monthly_balance": lambda: bfe.parse_monthly_balance(_latest_raw("bfe_ogd35")),
        "glamos_massbalance": lambda: glamos.parse_massbalance(_latest_raw("glamos", "*.zip")),
        "slf_gcos_swe": lambda: slf.parse_gcos_swe(_latest_raw("slf_gcos_swe", "*.csv")),
        "slf_gcos_stations": lambda: slf.parse_station_metadata(_latest_raw("slf_gcos_swe", "*.txt")),
    }

    def entsoe_task():
        from .ingestion.base import Manifest
        frames = [entsoe.parse_generation_xml(Path(r["local_path"]).read_bytes())
                  for r in Manifest().records("entsoe")]
        df = pd.concat(frames, ignore_index=True)
        dup = df.duplicated(["start_utc", "psr_type", "direction"], keep="last")
        return df[~dup]   # overlapping yearly chunks: later download = latest revision
    tasks["entsoe_hydro_hourly"] = entsoe_task

    for name, fn in tasks.items():
        try:
            df = fn()
            _save(df, name)
            _update_status("step_status.json", f"preprocess:{name}", "ok", f"{len(df)} rows")
            done[name] = len(df)
        except Exception as e:  # noqa: BLE001
            _update_status("step_status.json", f"preprocess:{name}", "skipped", f"{type(e).__name__}: {e}")
            done[name] = f"skipped: {e}"
    _register_duckdb()
    return done


def _register_duckdb() -> None:
    s = get_settings()
    con = duckdb.connect(str(s.paths.root / s.raw["paths"]["duckdb_file"]))
    for p in s.paths.processed.glob("*.parquet"):
        con.execute(f"CREATE OR REPLACE VIEW {p.stem} AS SELECT * FROM read_parquet('{p.as_posix()}')")
    con.close()


# --------------------------------------------------------------------------------------------- quality
def step_quality_check() -> Path:
    s = get_settings()
    reports = []
    specs = {"reservoir_storage": ("timestamp_utc", ["timestamp_utc", "region"]),
             "entsoe_hydro_hourly": ("start_utc", ["start_utc", "psr_type", "direction"]),
             "weekly_balance_wednesday": ("date_local", ["date_local"]),
             "glamos_massbalance": (None, None)}
    for name, (tcol, keys) in specs.items():
        df = load(name)
        if df is not None:
            reports.append(check(df, name, tcol, keys))
    out = s.paths.reports / "data_quality_report.md"
    out.write_text(to_markdown(reports, read_status("source_status.json")), encoding="utf-8")
    return out


# --------------------------------------------------------------------------------------------- inflows
def step_reconstruct_inflows() -> pd.DataFrame | None:
    """(a) monthly national inflows from BFE statistics only (ogd17 + ogd35, 2000 → present);
    (b) weekly national inflows with ENTSO-E hourly generation/pumping, if a token is configured."""
    from .hydropower.reservoir_balance import (
        aggregate_generation,
        reconstruct_inflows,
        reconstruct_monthly_bfe,
        weekly_intervals,
    )
    storage = load("reservoir_storage")
    monthly = load("monthly_balance")
    result = None
    if storage is not None and monthly is not None:
        result = reconstruct_monthly_bfe(storage, monthly)
        _save(result, "natural_inflows_monthly_ch")
        _update_status("step_status.json", "reconstruct-inflows:monthly", "ok",
                       f"{len(result)} months; {(result['I_mwh_central'] < 0).sum()} negative central estimates (not clipped)")
    else:
        _update_status("step_status.json", "reconstruct-inflows:monthly", "skipped", "needs BFE ogd17 + ogd35")
    gen = load("entsoe_hydro_hourly")
    if storage is None or gen is None:
        _update_status("step_status.json", "reconstruct-inflows:weekly", "skipped",
                       "needs ENTSO-E hourly generation (set ENTSOE_API_TOKEN in .env, then download/preprocess)")
        return result
    gen["resolution"] = pd.to_timedelta(gen["resolution"])
    iv = weekly_intervals(storage, "CH")
    iv = iv[(iv["t0"] >= gen["start_utc"].min()) & (iv["t1"] <= gen["start_utc"].max())].reset_index(drop=True)
    weekly = aggregate_generation(gen, iv)
    res = reconstruct_inflows(weekly)
    _save(res, "natural_inflows_weekly_ch")
    _update_status("step_status.json", "reconstruct-inflows:weekly", "ok", f"{len(res)} weeks; "
                   f"{(res['I_mwh_central'] < 0).sum()} negative central estimates (not clipped)")
    return res


# --------------------------------------------------------------------------------------------- hydrology
def selected_catchments() -> pd.DataFrame | None:
    """Rule-based selection from CAMELS-CH attributes (config/catchments.yaml)."""
    from .ingestion.camels_ch import read_attributes
    cfg = get_settings().catchments["selection"]
    try:
        topo = read_attributes("topographic")
        glac = read_attributes("glacier")
        hum = read_attributes("humaninfluence")
    except FileNotFoundError:
        return None
    df = topo.merge(glac, on="gauge_id", how="left").merge(hum, on="gauge_id", how="left")
    ga = df["glac_area"].fillna(0) + df.get("glac_area_neighbours", pd.Series(0, index=df.index)).fillna(0)
    df["glacier_fraction"] = ga / df["area"]
    if "min_area_km2" in cfg:
        df = df[df["area"] >= cfg["min_area_km2"]]
    if cfg.get("exclude_water_body_types") and "water_body_type" in df:
        df = df[~df["water_body_type"].isin(cfg["exclude_water_body_types"])]
    if cfg.get("require_inside_switzerland") and "country" in df:
        df = df[df["country"].astype(str).str.upper().isin(["CH", "SWITZERLAND"])]
    # Hydropower-influenced catchments (any hydropower plant in the catchment per CAMELS-CH human-influence
    # attributes) are excluded from calibration of natural processes.
    hp = pd.to_numeric(df.get("hp_count", 0), errors="coerce").fillna(0)
    hpp = pd.to_numeric(df.get("hp_max_power", 0), errors="coerce").fillna(0)
    df["influenced"] = (hp > 0) | (hpp > 0)
    picks = []
    for regime, rule in cfg["regimes"].items():
        m = pd.Series(True, index=df.index)
        if "glacier_fraction_min" in rule:
            m &= df["glacier_fraction"] >= rule["glacier_fraction_min"]
        if "glacier_fraction_max" in rule:
            m &= df["glacier_fraction"] <= rule["glacier_fraction_max"]
        if "mean_elevation_min" in rule:
            m &= df["elev_mean"] >= rule["mean_elevation_min"]
        if "mean_elevation_max" in rule:
            m &= df["elev_mean"] <= rule["mean_elevation_max"]
        cand = df[m & ~df["influenced"]].copy()
        if cand.empty:
            continue
        # spread: greedy farthest-point sampling on gauge coordinates if present
        xy = [c for c in ("gauge_easting", "gauge_northing", "gauge_lon", "gauge_lat") if c in cand]
        chosen = [cand.index[0]]
        if len(xy) >= 2:
            pts = cand[xy[:2]].to_numpy(float)
            while len(chosen) < min(cfg["per_regime"], len(cand)):
                d = np.min(np.linalg.norm(pts[:, None, :] - pts[[cand.index.get_loc(c) for c in chosen]][None], axis=2), axis=1)
                chosen.append(cand.index[int(np.argmax(d))])
        else:
            chosen = list(cand.index[: cfg["per_regime"]])
        picks.append(cand.loc[chosen].assign(regime=regime))
    sel = pd.concat(picks) if picks else pd.DataFrame()
    if not sel.empty:
        _save(sel.reset_index(drop=True), "selected_catchments")
    return sel


def _calibrate_one(args: tuple[str, str]) -> dict | None:
    """Calibrate one catchment (module-level so that it can run in a worker process)."""
    from .ingestion.camels_ch import read_annual, read_attributes, read_timeseries
    from .models.calibration import calibrate
    from .models.hbv import HBVModel
    from .preprocessing.catchments import from_camels_attributes
    gid, regime = args
    s = get_settings()
    topo = read_attributes("topographic").set_index("gauge_id")
    glac = read_attributes("glacier").set_index("gauge_id")
    ts = read_timeseries(gid)
    if "q_mm" not in ts:
        return None
    forcing = ts[["precip_mm", "t_mean_c"]].dropna()
    c = from_camels_attributes(gid, topo.loc[gid], glac.loc[gid] if gid in glac.index else None, annual=read_annual(gid))
    model = HBVModel(c, spinup_years=int(s.raw["periods"]["spinup_years"]))
    swe = ts["swe_mm"] if "swe_mm" in ts else None
    # Adaptive split: if the discharge record does not cover the default calibration window (≥ 8 complete
    # years), use the first 60 % of the available hydrological years for calibration and the rest for
    # validation. The split actually used is stored with the results.
    import copy
    cfg = copy.deepcopy(s.model)
    q = ts["q_mm"].dropna()
    cal_default = cfg["calibration"]["split"]["calibration"]
    n_cal = q.loc[cal_default[0]:cal_default[1]].index.year.nunique()
    split_type = "default"
    if n_cal < 8:
        start = q.index.min() + pd.DateOffset(years=int(s.raw["periods"]["spinup_years"]))
        hy0 = start.year + (1 if start.month >= 10 else 0)
        hy1 = q.index.max().year - (0 if q.index.max().month >= 9 else 1)
        n = hy1 - hy0 + 1
        cut = hy0 + int(round(0.6 * n)) - 1
        cfg["calibration"]["split"] = {"calibration": [f"{hy0 - 1}-10-01", f"{cut}-09-30"],
                                       "validation": [f"{cut}-10-01", f"{hy1}-09-30"]}
        split_type = "adaptive_60_40"
        forcing = forcing.loc[q.index.min() - pd.DateOffset(years=int(s.raw["periods"]["spinup_years"])):]
    res = calibrate(model, forcing, ts["q_mm"], cfg, swe_obs=swe)
    out_dir = s.paths.outputs / "calibration"
    out_dir.mkdir(parents=True, exist_ok=True)
    res.behavioural.to_parquet(out_dir / f"behavioural_{gid}.parquet")
    (out_dir / f"best_{gid}.json").write_text(json.dumps(res.best_params, indent=2))
    return {"gauge_id": gid, "regime": regime, "hypsometry": c.meta["hypsometry"],
            "glacier_area_series": c.meta["glacier_area_series"], "glacier_area_km2": c.glacier_area_km2,
            **{f"cal_{k}": v for k, v in res.metrics_cal.items()},
            **{f"val_{k}": v for k, v in res.metrics_val.items()},
            "n_behavioural": len(res.behavioural), "n_evaluations": len(res.all_evaluations),
            "split_type": split_type, "cal_window": "/".join(cfg["calibration"]["split"]["calibration"]),
            "val_window": "/".join(cfg["calibration"]["split"]["validation"])}


def step_calibrate(max_catchments: int | None = None, processes: int = 1,
                   gauges: list[str] | None = None) -> pd.DataFrame | None:
    sel = selected_catchments()
    if sel is None or sel.empty:
        _update_status("step_status.json", "calibrate", "skipped", "CAMELS-CH not available")
        return None
    if gauges:
        sel = sel[sel["gauge_id"].astype(str).isin([str(g) for g in gauges])]
    jobs = [(r["gauge_id"], r["regime"]) for _, r in sel.head(max_catchments or len(sel)).iterrows()]
    if processes > 1:
        import multiprocessing as mp
        with mp.get_context("spawn").Pool(processes) as pool:
            rows = pool.map(_calibrate_one, jobs)
    else:
        rows = [_calibrate_one(j) for j in jobs]
    perf = pd.DataFrame([r for r in rows if r])
    old = load("model_performance")
    if gauges and old is not None:      # partial re-calibration: merge into the existing table
        old = old[~old["gauge_id"].astype(str).isin(perf["gauge_id"].astype(str))]
        perf = pd.concat([old, perf], ignore_index=True)
    if "split_type" in perf:
        perf["split_type"] = perf["split_type"].fillna("default")
    _save(perf, "model_performance")
    _update_status("step_status.json", "calibrate", "ok", f"{len(perf)} catchments")
    return perf


def step_validate() -> pd.DataFrame | None:
    """Model comparison (A: statistical baseline vs. B: HBV) + dry/wet-year validation of Model B."""
    from .ingestion.camels_ch import read_annual, read_attributes, read_timeseries
    from .models.hbv import HBVModel
    from .models.statistical import build_features, fit_predict
    from .models.validation import dry_wet_years, evaluate_years
    from .preprocessing.catchments import from_camels_attributes
    s = get_settings()
    perf = load("model_performance")
    if perf is None:
        _update_status("step_status.json", "validate", "skipped", "run calibrate first")
        return None
    topo = read_attributes("topographic").set_index("gauge_id")
    glac = read_attributes("glacier").set_index("gauge_id")
    cal = tuple(s.model["calibration"]["split"]["calibration"])
    val = tuple(s.model["calibration"]["split"]["validation"])
    rows = []
    for _, pr in perf.iterrows():
        gid = pr["gauge_id"]
        if pr.get("n_behavioural", 0) == 0:
            continue
        # use the split actually used in calibration (default or adaptive)
        if isinstance(pr.get("cal_window"), str):
            cal = tuple(pr["cal_window"].split("/"))
            val = tuple(pr["val_window"].split("/"))
        ts = read_timeseries(gid)
        c = from_camels_attributes(gid, topo.loc[gid], glac.loc[gid] if gid in glac.index else None, annual=read_annual(gid))
        x = build_features(ts, c.glacier_area_km2 / c.area_km2)
        for method in ("ridge", "nnls"):
            try:
                _, mc, mv, _ = fit_predict(x, ts["q_mm"], cal, val, method=method)
                rows.append({"gauge_id": gid, "model": f"A_{method}", "period": "validation", **mv})
            except Exception as e:  # noqa: BLE001
                rows.append({"gauge_id": gid, "model": f"A_{method}", "period": "validation", "error": str(e)})
        rows.append({"gauge_id": gid, "model": "B_hbv", "period": "validation",
                     **{k[4:]: v for k, v in pr.items() if k.startswith("val_")}})
        best = json.loads((s.paths.outputs / "calibration" / f"best_{gid}.json").read_text())
        model = HBVModel(c, spinup_years=int(s.raw["periods"]["spinup_years"]))
        q = ts["q_mm"].loc[slice(*val)]
        dry, wet = dry_wet_years(q)
        forcing = ts[["precip_mm", "t_mean_c"]].dropna()
        rows.append({"gauge_id": gid, "model": "B_hbv", "period": "validation_dry_years",
                     **evaluate_years(model, forcing, ts["q_mm"], best, dry)})
        rows.append({"gauge_id": gid, "model": "B_hbv", "period": "validation_wet_years",
                     **evaluate_years(model, forcing, ts["q_mm"], best, wet)})
    res = pd.DataFrame(rows)
    _save(res, "model_comparison")
    _update_status("step_status.json", "validate", "ok", f"{res['gauge_id'].nunique()} catchments")
    return res


def step_simulate() -> pd.DataFrame | None:
    """Historical source decomposition with the behavioural ensemble (ranges, not single numbers)."""
    from .ingestion.camels_ch import read_annual, read_attributes, read_timeseries
    from .models.hbv import HBVModel
    from .preprocessing.catchments import from_camels_attributes
    s = get_settings()
    perf = load("model_performance")
    if perf is None:
        _update_status("step_status.json", "simulate", "skipped", "run calibrate first")
        return None
    topo = read_attributes("topographic").set_index("gauge_id")
    glac = read_attributes("glacier").set_index("gauge_id")
    out = []
    share_rows: list[dict] = []
    for gid in perf["gauge_id"]:
        beh = pd.read_parquet(s.paths.outputs / "calibration" / f"behavioural_{gid}.parquet")
        if beh.empty:
            continue
        ts = read_timeseries(gid)
        forcing = ts[["precip_mm", "t_mean_c"]].dropna()
        c = from_camels_attributes(gid, topo.loc[gid], glac.loc[gid] if gid in glac.index else None,
                                   annual=read_annual(gid))
        model = HBVModel(c, spinup_years=int(s.raw["periods"]["spinup_years"]))
        monthly = []
        for i, p in beh.drop(columns=["score", "kge_q"]).iterrows():
            r = model.run(forcing, p.to_dict())
            q = r.q_by_source[r.q_by_source.index >= r.spinup_end]
            monthly.append(q.resample("MS").sum().assign(member=i))
            m_ = q.index.month
            for period, mask in (("annual", np.ones(len(q), bool)), ("winter_half", (m_ >= 10) | (m_ <= 3)),
                                 ("summer_half", (m_ >= 4) & (m_ <= 9)), ("JJA", np.isin(m_, [6, 7, 8])),
                                 ("August", m_ == 8)):
                tot = q[mask].sum().sum()
                share_rows.append({"gauge_id": gid, "member": i, "period": period,
                                   **{f"share_{t}": q.loc[mask, t].sum() / tot for t in q.columns}})
        m = pd.concat(monthly)
        vals = m.drop(columns="member")
        stats = vals.groupby(level=0).quantile([0.05, 0.5, 0.95]).unstack()
        stats.columns = [f"{a}_q{int(round(b * 100)):02d}" for a, b in stats.columns]
        stats["gauge_id"] = gid
        stats["data_status"] = "simulated"
        out.append(stats.reset_index(names="month"))
    res = pd.concat(out, ignore_index=True) if out else pd.DataFrame()
    _save(res, "source_decomposition_monthly")
    if share_rows:
        sh = pd.DataFrame(share_rows)
        q = sh.drop(columns="member").groupby(["gauge_id", "period"]).quantile([0.05, 0.5, 0.95]).unstack()
        q.columns = [f"{a}_q{int(round(b * 100)):02d}" for a, b in q.columns]
        q = q.reset_index()
        q["data_status"] = "simulated"
        _save(q, "source_shares")
    _update_status("step_status.json", "simulate", "ok", f"{res['gauge_id'].nunique() if len(res) else 0} catchments")
    return res


def step_peak_water() -> pd.DataFrame | None:
    """Historical Peak Water assessment (1984–2020 simulations, behavioural ensemble).

    Only catchments with glaciers are assessed. Without projections a peak can only be identified if it lies
    inside the simulated period; an edge maximum at the end is classified as 'before peak' evidence, never as a
    peak year. Labelled 'historical_only' until projection scenarios are available.
    """
    from .analysis.peak_water import classify, peak_distribution
    from .ingestion.camels_ch import read_annual, read_attributes, read_timeseries
    from .models.hbv import HBVModel
    from .preprocessing.catchments import from_camels_attributes
    s = get_settings()
    perf = load("model_performance")
    if perf is None:
        _update_status("step_status.json", "peak-water", "skipped", "run calibrate first")
        return None
    topo = read_attributes("topographic").set_index("gauge_id")
    glac = read_attributes("glacier").set_index("gauge_id")
    rows, annual_rows = [], []
    for gid in perf.loc[perf["glacier_area_km2"] > 0, "gauge_id"]:
        beh = pd.read_parquet(s.paths.outputs / "calibration" / f"behavioural_{gid}.parquet")
        if beh.empty:
            continue
        ts = read_timeseries(gid)
        forcing = ts[["precip_mm", "t_mean_c"]].dropna()
        c = from_camels_attributes(gid, topo.loc[gid], glac.loc[gid] if gid in glac.index else None, annual=read_annual(gid))
        model = HBVModel(c, spinup_years=int(s.raw["periods"]["spinup_years"]))
        ice, glac_rt, tot, jja_members = {}, {}, {}, {}
        for i, p in beh.drop(columns=["score", "kge_q"]).iterrows():
            r = model.run(forcing, p.to_dict())
            keep = r.q_by_source.index >= r.spinup_end
            q = r.q_by_source[keep]
            hy = q.index.year + (q.index.month >= 10)
            qs = q.sum(axis=1)
            qs = qs[qs.index.month.isin([6, 7, 8])]
            jja_members[i] = qs.groupby(qs.index.year).sum(min_count=87)
            ice[i] = q["icemelt"].groupby(hy).sum(min_count=360)
            tot[i] = q.sum(axis=1).groupby(hy).sum(min_count=360)
            g = r.states.loc[keep, "glacier_area_outflow_mm"]
            glac_rt[i] = g.groupby(g.index.year + (g.index.month >= 10)).sum(min_count=360)
        ref_year = int(forcing.index.max().year) - 5
        # Model–observation consistency: direction of the JJA discharge trend, observed vs. simulated (median member)
        from .analysis.trends import trend_test
        q_obs = ts["q_mm"]
        jja_obs = q_obs[q_obs.index.month.isin([6, 7, 8])]
        jja_obs = jja_obs.groupby(jja_obs.index.year).sum(min_count=87)
        jja_sim = pd.DataFrame(jja_members).median(axis=1)
        t_obs, t_sim = trend_test(jja_obs.dropna().to_numpy()), trend_test(jja_sim.dropna().to_numpy())
        sig = ("significant_increase", "significant_decrease")
        conflict = (t_obs.verdict in sig and t_sim.verdict in sig and t_obs.verdict != t_sim.verdict) or \
                   (t_obs.verdict in sig and np.sign(t_obs.slope_per_step) != np.sign(t_sim.slope_per_step))
        for qty, dct in (("icemelt_runoff", ice), ("glacierised_area_runoff", glac_rt), ("total_runoff", tot)):
            ens = pd.DataFrame(dct).dropna()
            cl = classify(peak_distribution(ens), ref_year=ref_year)
            if conflict:
                cl["class_model"] = cl["class"]
                cl["class"] = "insufficient_evidence"
            rows.append({"gauge_id": gid, "quantity": qty, "ref_year": ref_year, "basis": "historical_only",
                         "glacier_area_km2": c.glacier_area_km2, "obs_jja_trend": t_obs.verdict,
                         "sim_jja_trend": t_sim.verdict, "model_obs_conflict": bool(conflict), **cl})
            annual_rows.append(ens.quantile([0.05, 0.5, 0.95], axis=1).T.add_prefix("q").assign(gauge_id=gid, quantity=qty)
                               .reset_index(names="hydrological_year"))
    res = pd.DataFrame(rows)
    _save(res, "peak_water_historical")
    if annual_rows:
        a = pd.concat(annual_rows, ignore_index=True)
        a.columns = [str(c) for c in a.columns]
        a["data_status"] = "simulated"
        _save(a, "glacier_runoff_annual")
    _update_status("step_status.json", "peak-water", "ok", f"{res['gauge_id'].nunique() if len(res) else 0} glacier catchments; historical only")
    return res


def step_scenarios() -> pd.DataFrame | None:
    from .ingestion.camels_ch import read_annual, read_attributes, read_timeseries
    from .preprocessing.catchments import from_camels_attributes
    from .scenarios.engine import run_sensitivity, summarise
    s = get_settings()
    perf = load("model_performance")
    if perf is None:
        _update_status("step_status.json", "scenarios", "skipped", "run calibrate first")
        return None
    topo = read_attributes("topographic").set_index("gauge_id")
    glac = read_attributes("glacier").set_index("gauge_id")
    ref = tuple(s.scenarios["reference_period"])
    rows = []
    for gid in perf["gauge_id"]:
        beh = pd.read_parquet(s.paths.outputs / "calibration" / f"behavioural_{gid}.parquet")
        if beh.empty:
            continue
        plist = [p.to_dict() for _, p in beh.drop(columns=["score", "kge_q"]).head(10).iterrows()]
        ts = read_timeseries(gid)
        forcing = ts[["precip_mm", "t_mean_c"]].dropna()
        c = from_camels_attributes(gid, topo.loc[gid], glac.loc[gid] if gid in glac.index else None,
                                   annual=read_annual(gid))
        win = (max(ref[0], str(forcing.index[0].date())), ref[1])
        for name, spec in {"reference": {}, **s.scenarios["sensitivity"]}.items():
            out = run_sensitivity(c, forcing, plist, spec, name, win)
            summ = summarise(out).assign(gauge_id=gid)
            if name == "reference":
                summ["scenario_class"] = "baseline"
            rows.append(summ)
    res = pd.concat(rows) if rows else pd.DataFrame()
    _save(res.reset_index(), "scenario_sensitivity")
    proj_status = read_status("source_status.json").get("climate_scenarios", {}).get("status", "not_ingested")
    _update_status("step_status.json", "scenarios", "ok",
                   f"sensitivity scenarios done; projection scenarios: {proj_status} (need CH2018/CH2025 deltas)")
    return res


def step_trends() -> pd.DataFrame | None:
    """Historical indicators + autocorrelation-aware trend tests on observed/reconstructed data."""
    from .analysis.historical import glacier_indicators, inflow_indicators, swe_indicators, trend_table
    monthly = load("natural_inflows_monthly_ch")
    swe = load("slf_gcos_swe")
    mb = load("glamos_massbalance")
    inflow = inflow_indicators(monthly) if monthly is not None else None
    swei = swe_indicators(swe) if swe is not None else None
    glac = glacier_indicators(mb) if mb is not None else None
    discharge = {}
    sel = load("selected_catchments")
    if sel is not None:
        from .ingestion.camels_ch import read_timeseries
        for gid in sel["gauge_id"]:
            discharge[str(gid)] = read_timeseries(gid)["q_mm"]
    if inflow is not None:
        _save(inflow.reset_index(names="hydrological_year"), "inflow_indicators_annual")
    if swei is not None:
        _save(swei, "swe_indicators_annual")
    tt = trend_table(inflow, swei, glac, discharge)
    _save(tt, "trend_summary")
    _update_status("step_status.json", "trends", "ok", f"{len(tt)} series tested")
    return tt


def step_report() -> list[Path]:
    from .reporting.report import write_all
    return write_all()


def step_run_all() -> dict:
    out = {"download": step_download(), "preprocess": step_preprocess()}
    out["quality"] = str(step_quality_check())
    for name, fn in (("reconstruct-inflows", step_reconstruct_inflows), ("trends", step_trends),
                     ("calibrate", step_calibrate), ("validate", step_validate),
                     ("simulate", step_simulate), ("peak-water", step_peak_water), ("scenarios", step_scenarios)):
        try:
            r = fn()
            out[name] = "ok" if r is not None else "skipped (see data/metadata/step_status.json)"
        except Exception as e:  # noqa: BLE001
            _update_status("step_status.json", name, "error", f"{type(e).__name__}: {e}")
            out[name] = f"error: {e}"
    out["report"] = [str(p) for p in step_report()]
    return out
