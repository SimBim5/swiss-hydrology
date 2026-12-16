"""Command-line entry point.

    python main.py download [--source bfe_ogd17 ...]
    python main.py preprocess
    python main.py quality-check
    python main.py reconstruct-inflows
    python main.py trends
    python main.py calibrate [--max-catchments N]
    python main.py validate
    python main.py simulate
    python main.py scenarios
    python main.py report
    python main.py update          (= download + preprocess + quality-check + reconstruct-inflows + report)
    python main.py serve [--port 8000]
    python main.py run-all
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from swisshydro import pipeline  # noqa: E402
from swisshydro.config import get_settings  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="swiss-hydrology")
    sub = ap.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("download")
    d.add_argument("--source", nargs="*", default=None)
    for name in ("preprocess", "quality-check", "reconstruct-inflows", "trends", "validate", "simulate", "peak-water", "scenarios",
                 "report", "update", "run-all"):
        sub.add_parser(name)
    c = sub.add_parser("calibrate")
    c.add_argument("--max-catchments", type=int, default=None)
    c.add_argument("--processes", type=int, default=1)
    c.add_argument("--gauges", nargs="*", default=None, help="re-calibrate only these gauge IDs (merged)")
    s = sub.add_parser("serve")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    a = ap.parse_args(argv)
    get_settings().paths.ensure()

    if a.cmd == "download":
        out = pipeline.step_download(a.source)
    elif a.cmd == "preprocess":
        out = pipeline.step_preprocess()
    elif a.cmd == "quality-check":
        out = str(pipeline.step_quality_check())
    elif a.cmd == "reconstruct-inflows":
        r = pipeline.step_reconstruct_inflows()
        out = pipeline.read_status("step_status.json")
    elif a.cmd == "trends":
        r = pipeline.step_trends()
        out = "skipped" if r is None else r[["dataset", "entity", "variable", "n_years", "sen_slope_per_decade", "verdict"]].to_dict(orient="records")
    elif a.cmd == "calibrate":
        r = pipeline.step_calibrate(a.max_catchments, a.processes, a.gauges)
        out = "skipped" if r is None else r.to_dict(orient="records")
    elif a.cmd == "validate":
        r = pipeline.step_validate()
        out = "run calibrate first" if r is None else r[["gauge_id", "model", "period", "kge", "nse", "pbias"]].to_dict(orient="records")
    elif a.cmd == "simulate":
        r = pipeline.step_simulate()
        out = "skipped" if r is None else f"{len(r)} rows"
    elif a.cmd == "peak-water":
        r = pipeline.step_peak_water()
        out = "skipped" if r is None else r.to_dict(orient="records")
    elif a.cmd == "scenarios":
        r = pipeline.step_scenarios()
        out = "skipped" if r is None else f"{len(r)} rows"
    elif a.cmd == "report":
        out = [str(p) for p in pipeline.step_report()]
    elif a.cmd == "update":
        out = {"download": pipeline.step_download(), "preprocess": pipeline.step_preprocess(),
               "quality": str(pipeline.step_quality_check())}
        r = pipeline.step_reconstruct_inflows()
        out["reconstruct-inflows"] = "skipped" if r is None else f"{len(r)} weeks"
        out["report"] = [str(p) for p in pipeline.step_report()]
    elif a.cmd == "run-all":
        out = pipeline.step_run_all()
    elif a.cmd == "serve":
        import uvicorn
        uvicorn.run("swisshydro.api.app:app", host=a.host, port=a.port)
        return 0
    else:
        ap.error(a.cmd)
    print(json.dumps(out, indent=2, default=str, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
