#!/usr/bin/env python3
"""
Extract metrics from OpenLane 2 run directories into data/raw_runs.csv and
archive compact metadata (resolved config, metrics.json, log tails) under
results/run_archive/<run>/.
"""

import argparse
import csv
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"
ARCHIVE_DIR = ROOT / "results" / "run_archive"
RAW_RUNS_CSV = ROOT / "data" / "raw_runs.csv"
FMAX_SWEEP_CSV = ROOT / "results" / "fmax_sweep.csv"

ARCH_MAP = {
    "alu16_ripple_top": ("ripple_none", 16),
    "alu16_cla_top": ("cla_none", 16),
    "alu16_ks_top": ("kogge_stone_none", 16),
    "alu16_lp_top": ("cla_wallace_lp", 16),
    "alu16_mul_top": ("kogge_stone_wallace", 16),
    "alu16_pipe_top": ("kogge_stone_wallace_pipe2", 16),
    "alu16_csel_top": ("csel_none", 16),
    "alu16_bk_top": ("brent_kung_none", 16),
}

PROMOTED_RUNS = {
    "alu16_ripple_top_clk6p13",
    "alu16_cla_top_clk5p22",
    "alu16_ks_top_clk5p58",
    "v2_alu16_lp_top_clk7p87",
    "v2_alu16_mul_top_clk9p00",
    "v4_alu16_pipe_top_clk5p45",
}

RAW_FIELDS = [
    "run_tag",
    "design",
    "arch",
    "WIDTH",
    "clock_period_ns",
    "utilization_pct",
    "core_area_um2",
    "cell_area_um2",
    "cells",
    "WNS_tt_ns",
    "WNS_ss_ns",
    "hold_tt_ns",
    "hold_r2r_ws_ns",
    "drc_errors",
    "lvs_errors",
    "antenna_violations",
    "slew_tt_vios",
    "cap_tt_vios",
    "power_tot_uw",
    "elapsed_s",
    "completed_final",
    "status",
    "failure_reason",
]


def _load_sweep_elapsed() -> dict[str, float]:
    out = {}
    if not FMAX_SWEEP_CSV.exists():
        return out
    with FMAX_SWEEP_CSV.open() as f:
        for row in csv.DictReader(f):
            tag = row.get("run_tag", "")
            el = row.get("elapsed_s", "")
            if tag and el:
                try:
                    out[tag] = float(el)
                except ValueError:
                    pass
    return out


def _estimate_elapsed_from_logs(run_dir: Path) -> float | None:
    """Estimate wall-clock elapsed seconds from OpenLane step dir mtimes or flow.log."""
    step_dirs = sorted([d for d in run_dir.iterdir() if d.is_dir() and re.match(r"^\d+-", d.name)])
    if len(step_dirs) >= 2:
        t0 = step_dirs[0].stat().st_mtime
        t1 = (run_dir / "final").stat().st_mtime if (run_dir / "final").exists() else step_dirs[-1].stat().st_mtime
        if t1 >= t0:
            return round(t1 - t0, 1)
    flow_log = run_dir / "flow.log"
    if flow_log.exists():
        ts = re.findall(r"\[(\d{2}:\d{2}:\d{2})\]", flow_log.read_text(errors="ignore"))
        if len(ts) >= 2:
            t_start = datetime.strptime(ts[0], "%H:%M:%S")
            t_end = datetime.strptime(ts[-1], "%H:%M:%S")
            dt = (t_end - t_start).total_seconds()
            if dt < 0:
                dt += 86400
            return round(dt, 1)
    return None


def _latest_metrics_file(run_dir: Path) -> Path | None:
    final_m = run_dir / "final" / "metrics.json"
    if final_m.exists():
        return final_m
    step_dirs = sorted(
        [d for d in run_dir.iterdir() if d.is_dir() and re.match(r"^\d+-", d.name)],
        key=lambda p: int(p.name.split("-", 1)[0]),
        reverse=True,
    )
    for d in step_dirs:
        so = d / "state_out.json"
        if so.exists():
            return so
    return None


def _read_metrics(path: Path | None) -> dict:
    if path is None or not path.exists():
        return {}
    data = json.loads(path.read_text())
    if "metrics" in data and isinstance(data["metrics"], dict):
        return data["metrics"]
    return data


def _classify_run(
    completed_final: bool,
    metrics: dict,
    run_dir: Path,
    ws_tt,
    hold_tt,
    drc,
    lvs,
    ant,
    slew_tt,
    cap_tt,
) -> tuple[str, str]:
    reasons = []
    if drc not in (None, 0):
        reasons.append(f"drc={drc}")
    if lvs not in (None, 0):
        reasons.append(f"lvs={lvs}")
    if ant not in (None, 0):
        reasons.append(f"antenna={ant}")
    if slew_tt not in (None, 0):
        reasons.append(f"slew_tt={slew_tt}")
    if cap_tt not in (None, 0):
        reasons.append(f"cap_tt={cap_tt}")
    if ws_tt is not None and ws_tt < 0:
        reasons.append(f"setup_tt_wns={ws_tt:.3f}ns")
    if hold_tt is not None and hold_tt < 0:
        reasons.append(f"hold_tt_wns={hold_tt:.3f}ns")

    if completed_final:
        if not reasons:
            return "clean", "none"
        if ws_tt is not None and ws_tt < 0:
            return "timing_fail", "; ".join(reasons)
        if drc not in (None, 0):
            return "drc_fail", "; ".join(reasons)
        if lvs not in (None, 0):
            return "lvs_fail", "; ".join(reasons)
        if ant not in (None, 0):
            return "antenna_fail", "; ".join(reasons)
        if cap_tt not in (None, 0):
            return "cap_fail", "; ".join(reasons)
        if slew_tt not in (None, 0):
            return "slew_fail", "; ".join(reasons)
        return "check_fail", "; ".join(reasons)

    # Not finalized in final/
    flow_txt = (run_dir / "flow.log").read_text(errors="ignore") if (run_dir / "flow.log").exists() else ""
    err_txt = (run_dir / "error.log").read_text(errors="ignore") if (run_dir / "error.log").exists() else ""
    warn_txt = (run_dir / "warning.log").read_text(errors="ignore") if (run_dir / "warning.log").exists() else ""
    step_dirs = sorted(
        [d.name for d in run_dir.iterdir() if d.is_dir() and re.match(r"^\d+-", d.name)],
        key=lambda s: int(s.split("-", 1)[0]),
    )
    last_step = step_dirs[-1] if step_dirs else "unknown"

    if "OOM" in err_txt or "Killed" in err_txt:
        return "OOM", f"stopped at {last_step}: OOM/Killed"
    if reasons:
        return "timing_fail" if any("setup" in r for r in reasons) else "partial_fail", f"no final/ (last={last_step}); " + "; ".join(reasons)
    if "Setup violations" in warn_txt or "Max Slew" in warn_txt or "Hold violations" in warn_txt:
        return "timing_fail", f"checker abort after {last_step}: " + warn_txt.strip().splitlines()[0]
    if last_step.startswith("06-"):
        return "killed", f"interrupted manually at {last_step}"
    return "partial", f"stopped at {last_step}"


def extract_and_archive(run_dir: Path, sweep_elapsed: dict[str, float], do_archive: bool = True) -> dict:
    run_tag = run_dir.name
    resolved_path = run_dir / "resolved.json"
    cfg = json.loads(resolved_path.read_text()) if resolved_path.exists() else {}

    design = cfg.get("DESIGN_NAME")
    if not design:
        for cand in ARCH_MAP:
            if cand in run_tag:
                design = cand
                break
        design = design or "unknown"

    arch, default_width = ARCH_MAP.get(design, ("unknown", 16))
    width = cfg.get("WIDTH", default_width)
    clk = cfg.get("CLOCK_PERIOD")

    metrics_file = _latest_metrics_file(run_dir)
    m = _read_metrics(metrics_file)
    completed_final = (run_dir / "final" / "metrics.json").exists()

    core_area = m.get("floorplan__design__core__area")
    if not core_area:
        die_bbox = m.get("design__die__bbox")
        core_bbox = m.get("design__core__bbox")
        if isinstance(core_bbox, str):
            parts = [float(x) for x in core_bbox.split()]
            if len(parts) == 4:
                core_area = round((parts[2] - parts[0]) * (parts[3] - parts[1]), 2)

    cell_area = m.get("design__instance__area")
    util = m.get("design__instance__utilization")
    if util is not None:
        util = round(float(util) * 100.0, 2) if float(util) <= 1.0 else round(float(util), 2)

    cells = m.get("design__instance__count")
    ws_tt = m.get("timing__setup__ws__corner:nom_tt_025C_1v80")
    if ws_tt is None:
        ws_tt = m.get("timing__setup__ws")
    ws_ss = m.get("timing__setup__ws__corner:max_ss_100C_1v60")
    if ws_ss is None:
        ws_ss = m.get("timing__setup__ws__corner:nom_ss_100C_1v60")
    hold_tt = m.get("timing__hold__wns__corner:nom_tt_025C_1v80")
    hold_r2r = m.get("timing__hold_r2r__ws")
    drc_m = m.get("magic__drc_error__count")
    drc_k = m.get("klayout__drc_error__count")
    drc = (drc_m or 0) + (drc_k or 0) if (drc_m is not None or drc_k is not None) else None
    lvs = m.get("design__lvs_error__count")
    ant = m.get("antenna__violating__nets")
    slew_tt = m.get("design__max_slew_violation__count__corner:nom_tt_025C_1v80")
    cap_tt = m.get("design__max_cap_violation__count__corner:nom_tt_025C_1v80")
    pwr_w = m.get("power__total")
    pwr_uw = round(float(pwr_w) * 1e6, 3) if pwr_w is not None else None

    elapsed = sweep_elapsed.get(run_tag) or _estimate_elapsed_from_logs(run_dir)
    status, reason = _classify_run(completed_final, m, run_dir, ws_tt, hold_tt, drc, lvs, ant, slew_tt, cap_tt)

    if do_archive:
        arc = ARCHIVE_DIR / run_tag
        arc.mkdir(parents=True, exist_ok=True)
        if resolved_path.exists():
            shutil.copy2(resolved_path, arc / "resolved.json")
        if metrics_file and metrics_file.exists():
            shutil.copy2(metrics_file, arc / "metrics.json")
        if (run_dir / "flow.log").exists():
            lines = (run_dir / "flow.log").read_text(errors="ignore").splitlines()
            (arc / "flow_tail.log").write_text("\n".join(lines[-120:]) + ("\n" if lines else ""))
        err_warn = []
        for fn in ["error.log", "warning.log"]:
            p = run_dir / fn
            if p.exists() and p.stat().st_size > 0:
                txt = p.read_text(errors="ignore").splitlines()
                err_warn.append(f"=== {fn} ===")
                err_warn.extend(txt[-80:])
        if err_warn:
            (arc / "error_warning.log").write_text("\n".join(err_warn) + "\n")
        step_dirs = sorted(
            [d for d in run_dir.iterdir() if d.is_dir() and re.match(r"^\d+-", d.name)],
            key=lambda p: int(p.name.split("-", 1)[0]),
        )
        if step_dirs:
            logs = sorted(step_dirs[-1].glob("*.log"))
            if logs:
                tail = logs[0].read_text(errors="ignore").splitlines()[-80:]
                (arc / "last_step_tail.log").write_text(f"=== {step_dirs[-1].name}/{logs[0].name} ===\n" + "\n".join(tail) + "\n")

    return {
        "run_tag": run_tag,
        "design": design,
        "arch": arch,
        "WIDTH": width,
        "clock_period_ns": clk,
        "utilization_pct": util,
        "core_area_um2": round(float(core_area), 2) if core_area is not None else None,
        "cell_area_um2": round(float(cell_area), 2) if cell_area is not None else None,
        "cells": cells,
        "WNS_tt_ns": round(float(ws_tt), 4) if ws_tt is not None else None,
        "WNS_ss_ns": round(float(ws_ss), 4) if ws_ss is not None else None,
        "hold_tt_ns": round(float(hold_tt), 4) if hold_tt is not None else None,
        "hold_r2r_ws_ns": round(float(hold_r2r), 4) if hold_r2r is not None else None,
        "drc_errors": drc,
        "lvs_errors": lvs,
        "antenna_violations": ant,
        "slew_tt_vios": slew_tt,
        "cap_tt_vios": cap_tt,
        "power_tot_uw": pwr_uw,
        "elapsed_s": elapsed,
        "completed_final": completed_final,
        "status": status,
        "failure_reason": reason,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prune-non-promoted", action="store_true", help="Delete runs/ dirs except PROMOTED_RUNS after archiving")
    args = ap.parse_args()

    sweep_elapsed = _load_sweep_elapsed()
    run_dirs = sorted([d for d in RUNS_DIR.iterdir() if d.is_dir()]) if RUNS_DIR.exists() else []
    rows = [extract_and_archive(d, sweep_elapsed, do_archive=True) for d in run_dirs]

    RAW_RUNS_CSV.parent.mkdir(parents=True, exist_ok=True)
    with RAW_RUNS_CSV.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=RAW_FIELDS)
        w.writeheader()
        w.writerows(rows)
    print(f"Wrote {len(rows)} rows to {RAW_RUNS_CSV.relative_to(ROOT)} and archived into {ARCHIVE_DIR.relative_to(ROOT)}/")

    to_delete = [d for d in run_dirs if d.name not in PROMOTED_RUNS]
    print(f"\nPromoted runs kept ({len(PROMOTED_RUNS)}):")
    for r in sorted(PROMOTED_RUNS):
        print(f"  KEEP   runs/{r}")
    print(f"\nNon-promoted runs eligible for deletion ({len(to_delete)}):")
    for d in to_delete:
        print(f"  DELETE runs/{d.name}")

    if args.prune_non_promoted:
        for d in to_delete:
            shutil.rmtree(d)
        print(f"\nPruned {len(to_delete)} directories from runs/.")


if __name__ == "__main__":
    main()
