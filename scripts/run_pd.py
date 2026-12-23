#!/usr/bin/env python3
"""OpenLane 2 RTL-to-GDS, gradual fmax sweep, GLS, VCD power, and KLayout render driver."""
import argparse
import csv
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUNS_DIR = ROOT / "runs"
RESULTS_DIR = ROOT / "results"
DOCS_IMG_DIR = ROOT / "docs" / "img"
SIM_DIR = ROOT / "sim"

PDK_ROOT = Path.home() / ".volare/volare/sky130/versions/0fe599b2afb6708d281543108caf8310912f54af/sky130A"
SKY130_LIB = PDK_ROOT / "libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib"
SKY130_PRIMS = PDK_ROOT / "libs.ref/sky130_fd_sc_hd/verilog/primitives.v"
SKY130_STDCELL_V = PDK_ROOT / "libs.ref/sky130_fd_sc_hd/verilog/sky130_fd_sc_hd.v"
PDK_KLAYOUT = PDK_ROOT / "libs.tech/klayout/tech"
OL2_DIR = Path(os.environ.get("OPENLANE2_DIR", str(Path.home() / "openlane2")))

DESIGNS = {
    "alu16_ripple_top": {"has_mul": 0, "latency": 2, "probe_clk": 12.0},
    "alu16_cla_top":    {"has_mul": 0, "latency": 2, "probe_clk": 12.0},
    "alu16_ks_top":     {"has_mul": 0, "latency": 2, "probe_clk": 12.0},
    "alu16_lp_top":     {"has_mul": 1, "latency": 2, "probe_clk": 10.5},
    "alu16_mul_top":    {"has_mul": 1, "latency": 2, "probe_clk": 10.5},
    "alu16_pipe_top":   {"has_mul": 1, "latency": 3, "probe_clk": 8.5},
}


def nix_cmd(bash_cmd: str) -> list:
    return [
        "bash", "-lc",
        f'export PATH="/nix/var/nix/profiles/default/bin:$PATH"; '
        f'nix develop {OL2_DIR} --command bash -c {json.dumps(bash_cmd)}'
    ]


def check_mem_budget_mb() -> int:
    out = subprocess.check_output(["free", "-m"], text=True)
    for line in out.splitlines():
        if line.startswith("Mem:"):
            avail = int(line.split()[-1])
            return avail - 512
    return 0


def parse_ws_rpt(path: Path):
    if not path.exists():
        return None
    m = re.search(r":\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)", path.read_text())
    return float(m.group(1)) if m else None


def find_step_file(run_dir: Path, step_glob: str, rel_path: str):
    matches = sorted(run_dir.glob(step_glob))
    for d in matches:
        p = d / rel_path
        if p.exists():
            return p
    return None


def inspect_run(run_tag: str, clk_period: float):
    run_dir = RUNS_DIR / run_tag
    mpath = run_dir / "final" / "metrics.json"
    if not mpath.exists():
        return {"run_tag": run_tag, "clk": clk_period, "completed": False}
    m = json.loads(mpath.read_text())
    ws_tt = parse_ws_rpt(find_step_file(run_dir, "*-openroad-stapostpnr", "nom_tt_025C_1v80/ws.max.rpt") or Path("/nonexistent"))
    ws_ss = parse_ws_rpt(find_step_file(run_dir, "*-openroad-stapostpnr", "max_ss_100C_1v60/ws.max.rpt") or Path("/nonexistent"))
    hold_tt = m.get("timing__hold__wns__corner:nom_tt_025C_1v80", -1.0)
    drc_m = m.get("magic__drc_error__count", -1)
    drc_k = m.get("klayout__drc_error__count", -1)
    lvs = m.get("design__lvs_error__count", -1)
    ant = m.get("antenna__violating__nets", -1)
    slew_tt = m.get("design__max_slew_violation__count__corner:nom_tt_025C_1v80", -1)
    cap_tt = m.get("design__max_cap_violation__count__corner:nom_tt_025C_1v80", -1)
    clean_tt = (
        ws_tt is not None and ws_tt >= 0.0 and
        hold_tt >= 0.0 and drc_m == 0 and drc_k == 0 and
        lvs == 0 and ant == 0 and slew_tt == 0 and cap_tt == 0
    )
    return {
        "run_tag": run_tag,
        "clk": clk_period,
        "completed": True,
        "ws_tt": ws_tt,
        "ws_ss": ws_ss,
        "hold_tt": hold_tt,
        "drc": int(drc_m) + int(drc_k),
        "lvs": int(lvs),
        "ant": int(ant),
        "slew_tt": int(slew_tt),
        "cap_tt": int(cap_tt),
        "cell_area": m.get("design__instance__area__stdcell", 0.0),
        "core_area": m.get("design__core__area", 0.0),
        "cells": m.get("design__instance__count", 0),
        "power_tot_w": m.get("power__total", 0.0),
        "clean_tt": clean_tt,
    }


def run_openlane(design: str, run_tag: str, clk_period: float, jobs: int = 8):
    if (RUNS_DIR / run_tag / "final" / "metrics.json").exists():
        print(f"==> Reusing completed OpenLane 2 run: {run_tag}", flush=True)
        info = inspect_run(run_tag, clk_period)
        info["elapsed_s"] = 0.0
        info["design"] = design
        return info

    # Wait if available RAM drops too low before starting next sweep point
    for _ in range(10):
        budget = check_mem_budget_mb()
        if budget >= 1500:
            break
        print(f"  Low RAM budget ({budget} MB < 1500 MB); waiting 60s...", flush=True)
        time.sleep(60)
    else:
        raise RuntimeError("Insufficient available RAM (<1500 MB budget) to launch next OpenLane run.")

    cfg = ROOT / "physical" / design / "config.json"
    print(f"==> Running OpenLane 2: design={design} clk={clk_period}ns tag={run_tag} (budget={budget}MB)", flush=True)
    t0 = time.time()
    cmd = nix_cmd(
        f"openlane --design-dir {ROOT} --run-tag {run_tag} --overwrite -j {jobs} "
        f"-c CLOCK_PERIOD={clk_period} {cfg}"
    )
    proc = subprocess.run(cmd, cwd=str(ROOT), text=True, capture_output=True)
    dt = time.time() - t0
    if proc.returncode != 0:
        print(proc.stdout[-1500:], flush=True)
        print(proc.stderr[-1500:], file=sys.stderr, flush=True)
        print(f"  WARN: OpenLane returned {proc.returncode} in {dt:.1f}s", flush=True)
    else:
        print(f"  Completed {run_tag} in {dt:.1f}s", flush=True)
    info = inspect_run(run_tag, clk_period)
    info["elapsed_s"] = round(dt, 1)
    info["design"] = design
    return info


def sweep_design_fmax(design: str, meta: dict, jobs: int = 8, tag_prefix: str = ""):
    records = []
    prefix = tag_prefix if tag_prefix else design
    probe_clk = meta["probe_clk"]
    probe_tag = f"{prefix}_clk{probe_clk:.2f}".replace(".", "p")
    base_info = run_openlane(design, probe_tag, probe_clk, jobs=jobs)
    records.append(base_info)
    print(f"  Result {probe_tag}: {base_info}", flush=True)

    if not base_info.get("completed") or base_info.get("ws_tt") is None:
        return None, records

    best_tag = probe_tag if base_info["clean_tt"] else None
    best_clk = probe_clk if base_info["clean_tt"] else 1e9

    # Gradual step-down toward critical path (+1.2ns step, then +0.45ns above crit_tt)
    crit_tt = probe_clk - base_info["ws_tt"]
    step1 = round(max(crit_tt + 1.1, probe_clk - 1.5), 2)
    step2 = round(max(4.0, crit_tt + 0.45), 2)
    step3 = round(max(3.5, crit_tt - 0.25), 2)

    candidates = []
    for c in (step1, step2, step3):
        if c < probe_clk - 0.2 and all(abs(c - prev) >= 0.25 for prev in candidates):
            candidates.append(c)

    for cand in candidates:
        tag = f"{prefix}_clk{cand:.2f}".replace(".", "p")
        info = run_openlane(design, tag, cand, jobs=jobs)
        records.append(info)
        print(f"  Result {tag}: {info}", flush=True)
        if info.get("clean_tt") and cand < best_clk:
            best_clk = cand
            best_tag = tag
        if not info.get("completed") or (info.get("ws_tt") is not None and info["ws_tt"] < 0.0):
            # Stop stepping down once setup timing fails
            break

    return best_tag, records


def run_gls_and_sta_power(design: str, run_tag: str, meta: dict, clk_period: float):
    run_dir = RUNS_DIR / run_tag
    final_dir = run_dir / "final"
    nl_v = final_dir / "nl" / f"{design}.nl.v"
    spef = final_dir / "spef" / "nom" / f"{design}.nom.spef"
    sdc = final_dir / "sdc" / f"{design}.sdc"
    vvp_out = SIM_DIR / f"gls_{design}.vvp"
    vcd_out = SIM_DIR / f"{design}_gls.vcd"
    half_p = clk_period / 2.0

    oss_bin = Path(os.environ.get("OSS_PATH", str(Path.home() / "oss-cad-suite" / "bin")))
    iverilog_bin = str(oss_bin / "iverilog")
    vvp_bin = str(oss_bin / "vvp")
    if not Path(iverilog_bin).exists():
        iverilog_bin = "iverilog"
        vvp_bin = "vvp"

    subprocess.run(
        [
            iverilog_bin, "-g2005", "-DFUNCTIONAL", "-DUNIT_DELAY=#1", "-Irtl",
            f"-DTOP_MODULE={design}", f'-DTOP_NAME="{design}"',
            f"-DHAS_MUL={meta['has_mul']}", f"-DLATENCY={meta['latency']}",
            f"-DCLK_HALF_PERIOD={half_p:.4f}", f'-DVCD_FILE="{vcd_out.relative_to(ROOT)}"',
            "-o", str(vvp_out),
            str(SKY130_PRIMS), str(SKY130_STDCELL_V), str(nl_v), str(ROOT / "tb" / "tb_gls.v"),
        ],
        cwd=str(ROOT), check=True,
    )
    gls_proc = subprocess.run([vvp_bin, str(vvp_out)], cwd=str(ROOT), text=True, capture_output=True, check=True)
    m_gls = re.search(r"GLS\s+\S+:\s+(\d+)\s+PASS,\s+(\d+)\s+FAIL", gls_proc.stdout)
    gls_pass = int(m_gls.group(1)) if m_gls else 0
    gls_fail = int(m_gls.group(2)) if m_gls else -1
    if gls_fail != 0:
        raise RuntimeError(f"GLS failed for {design}:\n{gls_proc.stdout}")
    print(f"  GLS {design}: {gls_pass} PASS, {gls_fail} FAIL", flush=True)

    ddir = RESULTS_DIR / design
    rpt_dir = ddir / "reports"
    rpt_dir.mkdir(parents=True, exist_ok=True)
    vcd_pwr_rpt = rpt_dir / "sta_nom_tt_power_vcd.rpt"

    sta_tcl = SIM_DIR / f"sta_power_{design}.tcl"
    sta_tcl.write_text(
        f"read_liberty {SKY130_LIB}\n"
        f"read_verilog {nl_v}\n"
        f"link_design {design}\n"
        f"read_spef {spef}\n"
        f"read_sdc {sdc}\n"
        f"read_vcd -scope tb_gls/dut {vcd_out}\n"
        f"report_power -digits 6 > {vcd_pwr_rpt}\n"
        f"exit\n"
    )
    subprocess.run(nix_cmd(f"sta -exit {sta_tcl}"), cwd=str(ROOT), check=True)
    (rpt_dir / "gls_summary.json").write_text(json.dumps({"pass": gls_pass, "fail": gls_fail, "vcd_cycles": 1000}, indent=2))


def promote_and_render(design: str, run_tag: str, meta: dict):
    run_dir = RUNS_DIR / run_tag
    final_dir = run_dir / "final"
    ddir = RESULTS_DIR / design
    rpt_dir = ddir / "reports"
    ddir.mkdir(parents=True, exist_ok=True)
    rpt_dir.mkdir(parents=True, exist_ok=True)
    DOCS_IMG_DIR.mkdir(parents=True, exist_ok=True)

    shutil.copy2(final_dir / "gds" / f"{design}.gds", ddir / f"{design}.gds")
    shutil.copy2(final_dir / "lef" / f"{design}.lef", ddir / f"{design}.lef")
    shutil.copy2(final_dir / "def" / f"{design}.def", ddir / f"{design}.def")
    shutil.copy2(final_dir / "nl" / f"{design}.nl.v", ddir / f"{design}.nl.v")
    shutil.copy2(final_dir / "sdc" / f"{design}.sdc", ddir / f"{design}.sdc")
    shutil.copy2(final_dir / "spef" / "nom" / f"{design}.nom.spef", ddir / f"{design}.nom.spef")
    shutil.copy2(final_dir / "metrics.json", rpt_dir / "metrics.json")

    copies = [
        ("*-openroad-stapostpnr", "nom_tt_025C_1v80/ws.max.rpt", "sta_nom_tt_ws.rpt"),
        ("*-openroad-stapostpnr", "nom_tt_025C_1v80/max.rpt", "sta_nom_tt_max.rpt"),
        ("*-openroad-stapostpnr", "nom_tt_025C_1v80/power.rpt", "sta_nom_tt_power_vectorless.rpt"),
        ("*-openroad-stapostpnr", "max_ss_100C_1v60/ws.max.rpt", "sta_max_ss_ws.rpt"),
        ("*-magic-drc", "reports/drc_violations.magic.rpt", "magic_drc.rpt"),
        ("*-netgen-lvs", "reports/lvs.netgen.rpt", "netgen_lvs.rpt"),
        ("*-openroad-checkantennas*", "reports/antenna.rpt", "antenna.rpt"),
    ]
    for glob_pat, src_rel, dst_name in copies:
        matches = sorted(run_dir.glob(glob_pat))
        for d in reversed(matches):
            p = d / src_rel
            if p.exists():
                shutil.copy2(p, rpt_dir / dst_name)
                break

    mc = re.search(r"-period\s+([\d.]+)", (ddir / f"{design}.sdc").read_text())
    clk_period = float(mc.group(1)) if mc else meta["probe_clk"]
    run_gls_and_sta_power(design, run_tag, meta, clk_period)

    png_res = ddir / "layout.png"
    png_doc = DOCS_IMG_DIR / f"{design}_layout.png"
    subprocess.run(
        nix_cmd(
            f"python3 {OL2_DIR}/openlane/scripts/klayout/render.py "
            f"-T {PDK_KLAYOUT}/sky130A.lyt -P {PDK_KLAYOUT}/sky130A.lyp -M {PDK_KLAYOUT}/sky130A.map "
            f"-o {png_res} {ddir}/{design}.gds"
        ),
        cwd=str(ROOT), check=True,
    )
    shutil.copy2(png_res, png_doc)
    print(f"  Promoted {design} ({run_tag}) -> {ddir.relative_to(ROOT)} & {png_doc.relative_to(ROOT)}", flush=True)


def update_sweep_csv(all_sweep: list):
    sweep_csv = RESULTS_DIR / "fmax_sweep.csv"
    seen_tags = {r["run_tag"] for r in all_sweep if r.get("run_tag")}
    for rdir in sorted(RUNS_DIR.iterdir()):
        if not rdir.is_dir() or rdir.name in seen_tags:
            continue
        if not (rdir / "final" / "metrics.json").exists():
            continue
        for dname in DESIGNS:
            prefix = dname.replace("_top", "")
            if (dname in rdir.name) or rdir.name.startswith(prefix):
                sdc_files = list((rdir / "final" / "sdc").glob("*.sdc"))
                clk_val = DESIGNS[dname]["probe_clk"]
                if sdc_files:
                    mc = re.search(r"-period\s+([\d.]+)", sdc_files[0].read_text())
                    if mc:
                        clk_val = float(mc.group(1))
                rec = inspect_run(rdir.name, clk_val)
                rec["design"] = dname
                rec["elapsed_s"] = ""
                all_sweep.append(rec)
                seen_tags.add(rdir.name)
                break

    if all_sweep:
        keys = ["design", "run_tag", "clk", "ws_tt", "ws_ss", "hold_tt", "drc", "lvs", "ant", "slew_tt", "cap_tt", "cell_area", "core_area", "cells", "power_tot_w", "clean_tt", "elapsed_s"]
        with open(sweep_csv, "w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            w.writeheader()
            w.writerows(all_sweep)
        print(f"Saved fmax sweep log to {sweep_csv.relative_to(ROOT)}", flush=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--designs", nargs="+", default=list(DESIGNS.keys()))
    parser.add_argument("--jobs", type=int, default=8)
    parser.add_argument("--tag-prefix", default="")
    args = parser.parse_args()

    RESULTS_DIR.mkdir(exist_ok=True)
    SIM_DIR.mkdir(exist_ok=True)
    DOCS_IMG_DIR.mkdir(parents=True, exist_ok=True)

    all_sweep = []
    for design in args.designs:
        meta = DESIGNS[design]
        pfx = f"{args.tag_prefix}_{design}" if args.tag_prefix else ""
        best_tag, recs = sweep_design_fmax(design, meta, jobs=args.jobs, tag_prefix=pfx)
        all_sweep.extend(recs)
        update_sweep_csv(all_sweep)
        if best_tag is None:
            raise RuntimeError(f"No clean run found for {design}: {recs}")
        promote_and_render(design, best_tag, meta)
        subprocess.run([sys.executable, str(ROOT / "scripts" / "parse_ppa.py")], check=True)


if __name__ == "__main__":
    main()
