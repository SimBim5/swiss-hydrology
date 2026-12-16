"""Automatic report generation. Every number comes from files in data/processed or outputs/.

If a result does not exist, the report says so and why (from data/metadata/step_status.json). No sentence in
this module contains a hardcoded research finding.
"""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd

from ..config import get_settings
from ..pipeline import load, read_status

SECTIONS = ["Abstract", "Executive summary", "Research objectives", "Literature review", "Data and methodology",
            "Historical river discharge analysis", "Natural reservoir inflow reconstruction",
            "Water-source decomposition", "Snow and glacier evolution", "Peak Water analysis",
            "Climate outlook towards 2035", "Hydropower implications", "Grande Dixence case study",
            "Model validation", "Uncertainty and limitations", "Conclusions", "References"]


def _missing(step: str) -> str:
    st = read_status("step_status.json").get(step, {})
    return (f"> **No result available.** Step `{step}`: {st.get('status', 'not run')}"
            f"{' – ' + st['detail'] if st.get('detail') else ''}.\n")


def _fmt(x, nd=1):
    return "–" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{x:,.{nd}f}"


def inflow_section() -> str:
    lines = []
    ind = load("inflow_indicators_annual")
    m = load("natural_inflows_monthly_ch")
    if m is None or ind is None:
        lines.append(_missing("reconstruct-inflows:monthly"))
    else:
        neg = int((m["I_mwh_central"] < 0).sum())
        sig = int((m["I_mwh_p95"] < 0).sum())
        lines += [
            "### National monthly reconstruction from BFE statistics (ogd17 storage + ogd35 generation/pumping)", "",
            f"Months reconstructed: {m['dS_mwh'].notna().sum()} "
            f"({pd.to_datetime(m['t0']).min():%Y-%m} – {pd.to_datetime(m['t0']).max():%Y-%m}). "
            f"Negative central estimates: {neg} (significant: {sig}); they would be reported, not clipped.", "",
            "![annual inflow](figures/inflow_annual.png)", "", "![monthly climatology](figures/inflow_monthly_climatology.png)", "",
            "| hydrological year | inflow [TWh] | 5–95 % [TWh] | winter half [TWh] | summer half [TWh] | pumping [TWh] | provisional months |",
            "|---|---|---|---|---|---|---|"]
        for _, r in ind.iterrows():
            lines.append(f"| {int(r.hydrological_year)} | {r.inflow_twh:.2f} | {r.inflow_twh_p05:.2f}–{r.inflow_twh_p95:.2f} | "
                         f"{r.winter_inflow_twh:.2f} | {r.summer_inflow_twh:.2f} | {r.pumping_twh:.2f} | {int(r.provisional_months)} |")
        lines.append("")
        lines.append(_trend_rows("natural_inflow_CH (BFE)"))
    w = load("natural_inflows_weekly_ch")
    lines.append("\n### Weekly reconstruction (ENTSO-E)\n")
    lines.append(_missing("reconstruct-inflows:weekly") if w is None else f"{len(w)} weeks reconstructed.")
    return "\n".join(lines) + "\n"


def _trend_rows(dataset: str, entity_label: str = "entity") -> str:
    t = load("trend_summary")
    if t is None:
        return _missing("trends")
    t = t[t["dataset"] == dataset]
    if t.empty:
        return "No series tested.\n"
    rows = [f"| {entity_label} | variable | years | n | Sen slope per decade (95 % CI) | p (Hamed–Rao / TFPW) | verdict |",
            "|---|---|---|---|---|---|---|"]
    for _, r in t.iterrows():
        rows.append(f"| {r.entity} | {r.variable} | {r.first_year}–{r.last_year} | {r.n_years} | "
                    f"{r.sen_slope_per_decade:.3g} ({r.slope_ci_low_per_decade:.3g} … {r.slope_ci_high_per_decade:.3g}) {r.unit} | "
                    f"{r.p_hamed_rao:.3f} / {r.p_tfpw:.3f} | {r.verdict} |")
    return "\n".join(rows) + "\n"


def snow_glacier_section() -> str:
    return ("### Snow (SLF GCOS, manual biweekly SWE)\n\n" + _trend_rows("SLF GCOS SWE", "station") +
            "\nTiming of maximum SWE has ±1 week resolution (biweekly measurements).\n\n"
            "### Glaciers (GLAMOS glacier-wide annual mass balance, glaciers with ≥ 30 years)\n\n" +
            _trend_rows("GLAMOS", "glacier"))


def figures() -> list[Path]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    out = []
    fdir = get_settings().paths.reports / "figures"
    fdir.mkdir(parents=True, exist_ok=True)
    ind = load("inflow_indicators_annual")
    m = load("natural_inflows_monthly_ch")
    if ind is not None:
        fig, ax = plt.subplots(figsize=(9, 4))
        ax.fill_between(ind.hydrological_year, ind.inflow_twh_p05, ind.inflow_twh_p95, color="#1f6fd1", alpha=0.2,
                        label="5–95 % (Monte Carlo)")
        ax.plot(ind.hydrological_year, ind.inflow_twh, color="#1f6fd1", marker="o", label="central estimate")
        ax.plot(ind.hydrological_year, ind.winter_inflow_twh, color="#9aa1a9", ls="--", label="winter half (Oct–Mar)")
        prov = ind[ind.provisional_months > 0]
        ax.scatter(prov.hydrological_year, prov.inflow_twh, facecolor="white", edgecolor="#c07a00", zorder=5,
                   label="contains provisional BFE months")
        ax.set_ylabel("TWh per hydrological year")
        ax.set_title("Reconstructed natural inflow energy into Swiss storage hydropower (BFE ogd17 + ogd35)")
        ax.set_ylim(0, None)
        ax.legend(fontsize=8, frameon=False, loc="lower left", ncol=2)
        ax.grid(alpha=0.3)
        p = fdir / "inflow_annual.png"
        fig.tight_layout()
        fig.savefig(p, dpi=150)
        plt.close(fig)
        out.append(p)
    if m is not None:
        mm = m.copy()
        ref = mm[(mm.year >= 2001) & (mm.year <= 2020)]
        g = ref.groupby("month")["I_mw_central"]
        order = [10, 11, 12, 1, 2, 3, 4, 5, 6, 7, 8, 9]
        q = g.quantile([0.1, 0.5, 0.9]).unstack().loc[order]
        fig, ax = plt.subplots(figsize=(9, 4))
        x = range(12)
        ax.fill_between(x, q[0.1], q[0.9], color="#1f6fd1", alpha=0.2, label="10–90 % of years 2001–2020")
        ax.plot(x, q[0.5], color="#1f6fd1", marker="o", label="median 2001–2020")
        for yr, col in ((2022, "#c0392b"), (2024, "#1fb5a8")):
            y = mm[(mm.year + (mm.month >= 10)) == yr].set_index("month").loc[order, "I_mw_central"]
            ax.plot(x, y.to_numpy(), color=col, lw=1.2, label=f"hydrological year {yr}")
        ax.set_xticks(list(x), ["Oct", "Nov", "Dec", "Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep"])
        ax.set_ylabel("mean MW")
        ax.set_title("Monthly natural inflow (reconstructed), Switzerland")
        ax.legend(fontsize=8, frameon=False)
        ax.grid(alpha=0.3)
        p = fdir / "inflow_monthly_climatology.png"
        fig.tight_layout()
        fig.savefig(p, dpi=150)
        plt.close(fig)
        out.append(p)
    return out


def performance_section() -> str:
    perf = load("model_performance")
    if perf is None:
        return _missing("calibrate")
    cols = ["gauge_id", "regime", "hypsometry", "cal_kge", "val_kge", "val_nse", "val_pbias", "n_behavioural"]
    cols = [c for c in cols if c in perf]
    t = perf[cols].copy()
    for c in ("cal_kge", "val_kge", "val_nse", "val_pbias"):
        if c in t:
            t[c] = t[c].map(lambda v: _fmt(v, 2))
    out = t.to_markdown(index=False) + "\n\nSplit-sample: calibration 1984-10 – 2004-09, validation 2004-10 – 2020-09 " \
        "(config/model_parameters.yaml); spin-up excluded.\n"
    comp = load("model_comparison")
    if comp is not None:
        piv = comp.pivot_table(index="gauge_id", columns=["model", "period"], values="kge")
        piv.columns = [f"KGE {a} {b}" for a, b in piv.columns]
        out += "\n### Model comparison (KGE, validation period)\n\n" + piv.round(2).to_markdown() + \
            "\n\nModel A coefficients are predictive weights and are not interpreted as water-source fractions.\n"
    return out


def decomposition_section() -> str:
    sh = load("source_shares")
    if sh is None or sh.empty:
        return _missing("simulate")
    sel = load("selected_catchments")
    names = dict(zip(sel["gauge_id"], sel["water_body_name"], strict=True)) if sel is not None else {}
    lines = ["Share of discharge by **origin** (Model B, behavioural ensemble: median and 5–95 % range of the "
             "per-member shares; spin-up excluded; data status: simulated). Shares are computed per ensemble member "
             "and then summarised.", ""]
    for period in ("annual", "winter_half", "summer_half", "August"):
        p = sh[sh["period"] == period]
        if p.empty:
            continue
        lines += [f"**{period.replace('_', ' ')}**", "", "| catchment | rain | snowmelt | glacier ice melt | unclassified |",
                  "|---|---|---|---|---|"]
        for _, r in p.iterrows():
            cells = [f"{100 * r[f'share_{t}_q50']:.0f} % ({100 * r[f'share_{t}_q05']:.0f}–{100 * r[f'share_{t}_q95']:.0f})"
                     for t in ("rain", "snowmelt", "icemelt", "unclassified")]
            lines.append(f"| {r.gauge_id} {names.get(r.gauge_id, '')} | " + " | ".join(cells) + " |")
        lines.append("")
    lines.append("Ranges reflect parameter uncertainty (equifinality) only, not forcing or structural uncertainty.")
    lines.append("Origin ≠ release time: a winter 'ice melt' share is summer ice melt released with delay from "
                 "groundwater storage (complete-mixing assumption A-H1), not ice melting in winter.")
    return "\n".join(lines) + "\n"


def peak_section() -> str:
    pw = load("peak_water_historical")
    if pw is None or pw.empty:
        return _missing("peak-water")
    cols = ["gauge_id", "glacier_area_km2", "quantity", "class", "class_model", "obs_jja_trend", "sim_jja_trend",
            "p_before", "p_near", "p_after", "peak_year_median", "n_valid", "edge_fraction"]
    cols = [c for c in cols if c in pw]
    return ("**Basis: historical simulations only (1984–2020, behavioural ensemble).** Without projections, a peak "
            "can only be identified inside this window; edge maxima count as 'still rising' / 'already declining' "
            "evidence, never as a peak year. Reference year = last simulated year − 5.\n\n"
            "Caveats: (1) all ensemble members share one historical weather sequence, so the identical peak years "
            "reflect parameter uncertainty only, and individual years (e.g. the 2003 heat summer) can dominate an "
            "11-year window; (2) glacier area is prescribed from CAMELS-CH, which interpolates between inventories. "
            "If simulated and observed JJA discharge trends contradict each other, the class is set to "
            "insufficient_evidence (column class_model keeps the model-only class).\n\n" +
            pw[cols].round(2).to_markdown(index=False) + "\n")


def scenario_section() -> str:
    d = load("scenario_sensitivity")
    lines = []
    if d is None or d.empty:
        lines.append(_missing("scenarios"))
    else:
        lines.append("**Sensitivity tests** – manually defined perturbations of the observed 1991–2020 forcing with "
                     "static (present-day) glaciers. They are stress tests, **not projections**. Values: change of the "
                     "mean annual runoff by origin relative to the unperturbed reference run [%] (median member).\n")
        rows = ["| catchment | scenario | total | rain | snowmelt | ice melt | winter half total | summer half total |",
                "|---|---|---|---|---|---|---|---|"]
        for gid, g in d.groupby("gauge_id"):
            g = g.set_index("scenario")
            if "reference" not in g.index:
                continue
            ref = g.loc["reference"]

            def tot(r, half):
                return sum(r.get(f"{half}_{t}_mm_q50", 0) for t in ("rain", "snowmelt", "icemelt", "unclassified"))

            base_total = tot(ref, "annual")

            def rel(a, b, base_total=base_total):
                # relative changes of a component that is < 1 % of total runoff are not meaningful
                if not b or b < 0.01 * base_total:
                    return "n/a"
                return f"{100 * (a - b) / b:+.0f}"
            for sc, r in g.drop(index="reference").iterrows():
                rows.append(f"| {gid} | {sc} | {rel(tot(r, 'annual'), tot(ref, 'annual'))} | "
                            f"{rel(r['annual_rain_mm_q50'], ref['annual_rain_mm_q50'])} | "
                            f"{rel(r['annual_snowmelt_mm_q50'], ref['annual_snowmelt_mm_q50'])} | "
                            f"{rel(r['annual_icemelt_mm_q50'], ref['annual_icemelt_mm_q50'])} | "
                            f"{rel(tot(r, 'winter'), tot(ref, 'winter'))} | {rel(tot(r, 'summer'), tot(ref, 'summer'))} |")
        lines.append("\n".join(rows))
        lines.append("\nn/a: component is absent or < 1 % of reference runoff (relative change not meaningful). "
                     "With static glaciers, warming increases ice melt by construction; the loss of glacier area "
                     "(the dominant long-term effect) is only represented in the transient projection runs.")
    st = read_status("step_status.json").get("scenarios", {})
    lines.append(f"\n**Projection status:** {st.get('detail', 'not run')}. No statement about 2035 is made "
                 "until projection deltas from CH2018/CH2025 are ingested.")
    return "\n".join(lines) + "\n"


def references() -> str:
    p = get_settings().paths.root / "docs" / "literature_review.md"
    if not p.exists():
        return "See docs/literature_review.md.\n"
    txt = p.read_text(encoding="utf-8")
    return txt[txt.find("## References"):] if "## References" in txt else "See docs/literature_review.md.\n"


def research_report() -> str:
    now = datetime.now(UTC).strftime("%Y-%m-%d %H:%M UTC")
    body = {
        "Abstract": "Automatically generated from pipeline outputs. Sections without results state why.\n",
        "Executive summary": _exec_summary(),
        "Research objectives": "See docs/research_questions.md.\n",
        "Literature review": "See docs/literature_review.md.\n",
        "Data and methodology": "See docs/data_sources.md and docs/scientific_methodology.md.\n",
        "Historical river discharge analysis": _trend_section(),
        "Natural reservoir inflow reconstruction": inflow_section(),
        "Water-source decomposition": decomposition_section(),
        "Snow and glacier evolution": snow_glacier_section(),
        "Peak Water analysis": peak_section(),
        "Climate outlook towards 2035": scenario_section(),
        "Hydropower implications": "Natural inflow changes are not translated 1:1 into generation; "
                                   "see docs/scientific_methodology.md §5.\n",
        "Grande Dixence case study": "See reports/grande_dixence_case_study.md.\n",
        "Model validation": performance_section(),
        "Uncertainty and limitations": "See docs/limitations.md and KNOWN_ISSUES.md.\n",
        "Conclusions": "Conclusions are only drawn from sections with results above. Where a section reports "
                       "no result, no conclusion is drawn.\n",
        "References": references(),
    }
    parts = [f"# Swiss hydrology & hydropower – research report\n\n_Generated {now}._\n"]
    for i, sec in enumerate(SECTIONS, 1):
        parts.append(f"## {i}. {sec}\n\n{body[sec]}")
    return "\n".join(parts)


def _exec_summary() -> str:
    st = read_status("step_status.json")
    src = read_status("source_status.json")
    lines = ["| item | status |", "|---|---|"]
    for k, v in sorted(src.items()):
        lines.append(f"| source: {k} | {v['status']} |")
    for k, v in sorted(st.items()):
        lines.append(f"| step: {k} | {v['status']} |")
    if len(lines) == 2:
        lines.append("| pipeline | not run yet |")
    return "\n".join(lines) + "\n"


def _trend_section() -> str:
    sel = load("selected_catchments")
    head = ""
    if sel is not None:
        head = "Catchments (rule-based selection from CAMELS-CH, hydropower-influenced catchments excluded):\n\n" + \
            sel[["gauge_id", "gauge_name", "water_body_name", "regime", "area", "elev_mean", "glacier_fraction"]] \
            .round(2).to_markdown(index=False) + "\n\n"
    return head + _trend_rows("CAMELS-CH discharge", "gauge") + \
        "\nTrends: Mann–Kendall with Hamed–Rao and TFPW corrections; significant only if both corrected tests " \
        "reject at α = 0.05 and n ≥ 20. Period 1981–2020 (CAMELS-CH).\n"


def grande_dixence() -> str:
    import yaml
    cfg = yaml.safe_load((get_settings().paths.root / "config" / "grande_dixence.yaml").read_text(encoding="utf-8"))
    f = cfg["facts"]
    lines = ["# Grande Dixence – case study", "", "## Publicly documented system", ""]
    for k, v in f.items():
        if isinstance(v, dict) and "value" in v:
            lines.append(f"- **{k}**: {v['value']} (source: {v['source']})")
        elif isinstance(v, dict) and "values" in v:
            lines.append(f"- **{k}**: {' vs. '.join(v['values'])} – {v['note']}")
        elif k == "pumping_stations":
            lines.append("- **pumping stations**:")
            for ps in v:
                extra = ", ".join(f"{kk}={vv}" for kk, vv in ps.items() if kk not in ("name", "source"))
                lines.append(f"  - {ps['name']}: {extra} (source: {ps['source']})")
        else:
            lines.append(f"- **{k}**: {v}")
    lines += ["", "## Data availability", ""] + [f"- {m}" for m in cfg["missing_public_data"]]
    lines += ["", "## Approach", "", cfg["approach"], "", "## Results", "", _missing("grande-dixence")]
    return "\n".join(lines) + "\n"


def write_all() -> list[Path]:
    s = get_settings()
    s.paths.reports.mkdir(parents=True, exist_ok=True)
    figures()
    outputs = {
        "research_report.md": research_report(),
        "executive_summary.md": "# Executive summary\n\n" + _exec_summary(),
        "model_validation.md": "# Model validation\n\n" + performance_section(),
        "climate_outlook_2035.md": "# Climate outlook towards 2035\n\n" + scenario_section(),
        "grande_dixence_case_study.md": grande_dixence(),
    }
    paths = []
    for name, txt in outputs.items():
        p = s.paths.reports / name
        p.write_text(txt, encoding="utf-8")
        paths.append(p)
    dq = s.paths.reports / "data_quality_report.md"
    if not dq.exists():
        from ..pipeline import step_quality_check
        step_quality_check()
    paths.append(dq)
    return paths
