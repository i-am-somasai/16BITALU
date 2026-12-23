#!/usr/bin/env python3
"""
Automated & Resumable PPA Dataset Sweep Runner (Batch 1 & Batch 2).

Supports:
- Schema upgrade & backfill (Batch 1 standalone provenance, closed 16-bit baseline ingestion)
- OpenLane synthesis-stage (`--to OpenROAD.STAPrePNR`) baseline calibration & sweeps
- Full OpenLane 2 RTL-to-GDS + GLS + 100 MHz identical-stimulus VCD power + toggle stats
- Netlist structural & RTL submodule feature extraction
- Resumable execution with RAM guard, disk guard, 25-min run budget, 30-min step watchdog,
  10h max-wall safety stop, compact archiving under results/run_archive/, and runs/ pruning.
"""

import argparse
import csv
import json
import os
import re
import shutil
import signal
import subprocess
import time
from pathlib import Path

from archive_runs import extract_and_archive, RAW_FIELDS
from batch2_plan import (
    ADDER_NAMES,
    MUL_NAMES,
    PLAN_CSV,
    PLAN_FIELDS,
    build_batch2_plan,
    required_baseline_keys,
)
from netlist_features import (
    compute_rtl_struct_counts,
    extract_openlane_synth_features,
    host_nix_cmd,
    parse_vcd_toggles,
)

ROOT = Path(__file__).resolve().parent.parent
SIM_DIR = ROOT / "sim"
RUNS_DIR = ROOT / "runs"
TMP_CFG_DIR = ROOT / "physical" / "_sweep_tmp"
DATA_CSV = ROOT / "data" / "ppa_dataset.csv"
RAW_RUNS_CSV = ROOT / "data" / "raw_runs.csv"
BASELINE_JSON = ROOT / "data" / "baseline_delays.json"
STATUS_MD = ROOT / "logs" / "sweep_status.md"

FLOW_VERSION = "ol2_v1"

PDK_ROOT = Path.home() / ".volare/volare/sky130/versions/0fe599b2afb6708d281543108caf8310912f54af/sky130A"
SKY130_LIB = str(PDK_ROOT / "libs.ref/sky130_fd_sc_hd/lib/sky130_fd_sc_hd__tt_025C_1v80.lib")
SKY130_PRIMS = str(PDK_ROOT / "libs.ref/sky130_fd_sc_hd/verilog/primitives.v")
SKY130_STDCELL_V = str(PDK_ROOT / "libs.ref/sky130_fd_sc_hd/verilog/sky130_fd_sc_hd.v")
OSS_BIN = Path(os.environ.get("OSS_PATH", str(Path.home() / "oss-cad-suite" / "bin")))
IVERILOG_BIN = str(OSS_BIN / "iverilog") if (OSS_BIN / "iverilog").exists() else "iverilog"
VVP_BIN = str(OSS_BIN / "vvp") if (OSS_BIN / "vvp").exists() else "vvp"

VERILOG_FILES = [
    "dir::rtl/adders/adder_ripple.v",
    "dir::rtl/adders/adder_cla4.v",
    "dir::rtl/adders/adder_cla.v",
    "dir::rtl/adders/adder_csel.v",
    "dir::rtl/adders/adder_kogge_stone.v",
    "dir::rtl/adders/adder_brent_kung.v",
    "dir::rtl/adders/adder_unit.v",
    "dir::rtl/multipliers/mul_array.v",
    "dir::rtl/multipliers/mul_wallace.v",
    "dir::rtl/multipliers/mul_booth.v",
    "dir::rtl/multipliers/mul_unit.v",
    "dir::rtl/alu_barrel_shifter.v",
    "dir::rtl/alu_icg.v",
    "dir::rtl/alu_result_mux.v",
    "dir::rtl/alu_top.v",
    "dir::rtl/wrappers/alu_sweep_top.v",
]

RTL_REL = [p.replace("dir::", "") for p in VERILOG_FILES]

DATASET_FIELDS = [
    "run_tag", "batch", "source", "synth_source", "flow_version", "flow_stage", "design",
    "WIDTH", "ADDER_ARCH", "adder_name", "MUL_ARCH", "mul_name",
    "PIPELINE", "LOW_POWER", "FP_CORE_UTIL", "PL_TARGET_DENSITY_PCT",
    "clock_mult", "baseline_prep_delay_ns", "CLOCK_PERIOD_ns", "SYNTH_STRATEGY",
    "synth_cells", "synth_area_um2", "synth_crit_delay_ns", "synth_wns_tt_ns", "synth_wns_ss_ns",
    "synth_slew_vios", "synth_cap_vios", "synth_fanout_vios",
    "synth_power_vec_uw", "synth_power_dyn_uw",
    "nl_wire_bits", "nl_flops", "nl_latches", "nl_conb_cells", "nl_comb_cells",
    "nl_buf_inv_cells", "nl_aoi_oai_cells", "nl_xor_xnor_cells", "nl_mux_cells",
    "nl_simple_gate_cells", "nl_arith_fa_ha_cells", "nl_drive_ge4_cells",
    "nl_pre_cells", "nl_pre_xor_xnor", "nl_pre_mux",
    "nl_fanout_mean", "nl_fanout_max", "nl_logic_depth_est",
    "struct_adder_cells", "struct_mul_cells", "struct_shifter_cells",
    "utilization_pct", "core_area_um2", "stdcell_area_um2", "cell_count",
    "wirelength_um", "vias_count",
    "WNS_tt_ns", "crit_path_delay_tt_ns", "WNS_ss_ns", "hold_tt_ns", "hold_r2r_ws_ns",
    "closed_frequency_mhz",
    "pwr_vec_uw", "pwr_vcd_clk_dyn_uw", "pwr_vcd_clk_tot_uw",
    "pwr_100mhz_vcd_dyn_uw", "pwr_100mhz_vcd_leak_uw", "pwr_100mhz_vcd_tot_uw",
    "energy_per_op_100mhz_pj",
    "vcd_nets_tracked", "vcd_sim_time_ns", "vcd_toggle_count", "vcd_toggle_rate_per_ns", "vcd_activity_factor",
    "gls_pass", "gls_fail", "drc_errors", "lvs_errors", "antenna_violations",
    "slew_tt_vios", "cap_tt_vios", "elapsed_s", "status", "failure_reason",
]

# Batch 1: 25 adder-only points (kept intact for resumability and Batch 1 OpenLane re-synth)
BATCH1_POINTS = [
    {"run_tag": "b1_w8_ripple_u50_c6p0_d1",  "w": 8,  "a": 0, "m": 0, "p": 0, "lp": 0, "util": 50, "clk": 6.0,  "strat": "DELAY 1"},
    {"run_tag": "b1_w8_cla_u40_c5p0_a0",     "w": 8,  "a": 1, "m": 0, "p": 0, "lp": 0, "util": 40, "clk": 5.0,  "strat": "AREA 0"},
    {"run_tag": "b1_w8_csel_u50_c4p5_d1",    "w": 8,  "a": 2, "m": 0, "p": 0, "lp": 0, "util": 50, "clk": 4.5,  "strat": "DELAY 1"},
    {"run_tag": "b1_w8_ks_u60_c4p2_d4",      "w": 8,  "a": 3, "m": 0, "p": 0, "lp": 0, "util": 60, "clk": 4.2,  "strat": "DELAY 4"},
    {"run_tag": "b1_w8_bk_u50_c5p0_d1",      "w": 8,  "a": 4, "m": 0, "p": 0, "lp": 0, "util": 50, "clk": 5.0,  "strat": "DELAY 1"},
    {"run_tag": "b1_w16_ripple_u35_c10p0_a0","w": 16, "a": 0, "m": 0, "p": 0, "lp": 0, "util": 35, "clk": 10.0, "strat": "AREA 0"},
    {"run_tag": "b1_w16_cla_u65_c6p0_d4",    "w": 16, "a": 1, "m": 0, "p": 0, "lp": 0, "util": 65, "clk": 6.0,  "strat": "DELAY 4"},
    {"run_tag": "b1_w16_csel_u45_c8p0_d1",   "w": 16, "a": 2, "m": 0, "p": 0, "lp": 0, "util": 45, "clk": 8.0,  "strat": "DELAY 1"},
    {"run_tag": "b1_w16_csel_u55_c5p5_d4",   "w": 16, "a": 2, "m": 0, "p": 0, "lp": 0, "util": 55, "clk": 5.5,  "strat": "DELAY 4"},
    {"run_tag": "b1_w16_ks_u40_c6p5_d1",     "w": 16, "a": 3, "m": 0, "p": 0, "lp": 0, "util": 40, "clk": 6.5,  "strat": "DELAY 1"},
    {"run_tag": "b1_w16_ks_u40_c5p2_d4",     "w": 16, "a": 3, "m": 0, "p": 0, "lp": 0, "util": 40, "clk": 5.2,  "strat": "DELAY 4"},
    {"run_tag": "b1_w16_bk_u45_c8p0_d1",     "w": 16, "a": 4, "m": 0, "p": 0, "lp": 0, "util": 45, "clk": 8.0,  "strat": "DELAY 1"},
    {"run_tag": "b1_w16_bk_u55_c5p5_d4",     "w": 16, "a": 4, "m": 0, "p": 0, "lp": 0, "util": 55, "clk": 5.5,  "strat": "DELAY 4"},
    {"run_tag": "b1_w24_ripple_u45_c10p0_d1","w": 24, "a": 0, "m": 0, "p": 0, "lp": 0, "util": 45, "clk": 10.0, "strat": "DELAY 1"},
    {"run_tag": "b1_w24_cla_u45_c8p5_d1",    "w": 24, "a": 1, "m": 0, "p": 0, "lp": 0, "util": 45, "clk": 8.5,  "strat": "DELAY 1"},
    {"run_tag": "b1_w24_cla_u55_c6p8_d4",    "w": 24, "a": 1, "m": 0, "p": 0, "lp": 0, "util": 55, "clk": 6.8,  "strat": "DELAY 4"},
    {"run_tag": "b1_w24_csel_u45_c8p5_d1",   "w": 24, "a": 2, "m": 0, "p": 0, "lp": 0, "util": 45, "clk": 8.5,  "strat": "DELAY 1"},
    {"run_tag": "b1_w24_ks_u40_c7p5_d1",     "w": 24, "a": 3, "m": 0, "p": 0, "lp": 0, "util": 40, "clk": 7.5,  "strat": "DELAY 1"},
    {"run_tag": "b1_w24_bk_u50_c8p0_a0",     "w": 24, "a": 4, "m": 0, "p": 0, "lp": 0, "util": 50, "clk": 8.0,  "strat": "AREA 0"},
    {"run_tag": "b1_w32_ripple_u40_c12p0_d1","w": 32, "a": 0, "m": 0, "p": 0, "lp": 0, "util": 40, "clk": 12.0, "strat": "DELAY 1"},
    {"run_tag": "b1_w32_cla_u40_c10p0_d1",   "w": 32, "a": 1, "m": 0, "p": 0, "lp": 0, "util": 40, "clk": 10.0, "strat": "DELAY 1"},
    {"run_tag": "b1_w32_cla_u50_c7p8_d4",    "w": 32, "a": 1, "m": 0, "p": 0, "lp": 0, "util": 50, "clk": 7.8,  "strat": "DELAY 4"},
    {"run_tag": "b1_w32_csel_u40_c10p0_d1",  "w": 32, "a": 2, "m": 0, "p": 0, "lp": 0, "util": 40, "clk": 10.0, "strat": "DELAY 1"},
    {"run_tag": "b1_w32_ks_u35_c8p5_d1",     "w": 32, "a": 3, "m": 0, "p": 0, "lp": 0, "util": 35, "clk": 8.5,  "strat": "DELAY 1"},
    {"run_tag": "b1_w32_bk_u45_c9p5_a0",     "w": 32, "a": 4, "m": 0, "p": 0, "lp": 0, "util": 45, "clk": 9.5,  "strat": "AREA 0"},
]

PHASE3_PROMOTED = [
    {"run_tag": "alu16_ripple_top_clk6p13", "design": "alu16_ripple_top", "w": 16, "a": 0, "m": 0, "p": 0, "lp": 0},
    {"run_tag": "alu16_cla_top_clk5p22",    "design": "alu16_cla_top",    "w": 16, "a": 1, "m": 0, "p": 0, "lp": 0},
    {"run_tag": "alu16_ks_top_clk5p58",     "design": "alu16_ks_top",     "w": 16, "a": 3, "m": 0, "p": 0, "lp": 0},
    {"run_tag": "v2_alu16_lp_top_clk7p87",  "design": "alu16_lp_top",     "w": 16, "a": 1, "m": 2, "p": 0, "lp": 1},
    {"run_tag": "v2_alu16_mul_top_clk9p00", "design": "alu16_mul_top",    "w": 16, "a": 3, "m": 2, "p": 0, "lp": 0},
    {"run_tag": "v4_alu16_pipe_top_clk5p45","design": "alu16_pipe_top",   "w": 16, "a": 3, "m": 2, "p": 1, "lp": 0},
]


def avail_ram_mb() -> int:
    for line in Path("/proc/meminfo").read_text().splitlines():
        if line.startswith("MemAvailable:"):
            return int(line.split()[1]) // 1024
    return 4096


def disk_free_gb() -> float:
    st = os.statvfs(str(ROOT))
    return (st.f_bavail * st.f_frsize) / (1024 ** 3)


def wait_for_ram(min_avail_mb: int = 1200):
    while True:
        avail = avail_ram_mb()
        if avail >= min_avail_mb:
            return avail
        print(f"  [MEM GUARD] MemAvailable={avail}MB < {min_avail_mb}MB; waiting 60s...", flush=True)
        time.sleep(60)


def check_disk_safe(min_free_gb: float = 3.0) -> bool:
    free_gb = disk_free_gb()
    if free_gb < min_free_gb:
        print(f"  [DISK STOP] Free disk {free_gb:.2f} GB < {min_free_gb:.1f} GB", flush=True)
        return False
    return True


def load_done_keys() -> set[tuple[str, str]]:
    done = set()
    if not DATA_CSV.exists():
        return done
    with DATA_CSV.open() as f:
        for row in csv.DictReader(f):
            tag = row["run_tag"].removesuffix("_relaxed")
            done.add((tag, row["flow_stage"]))
    return done


def append_dataset_row(row: dict):
    DATA_CSV.parent.mkdir(parents=True, exist_ok=True)
    exists = DATA_CSV.exists() and DATA_CSV.stat().st_size > 0
    clean = {k: row.get(k, "") for k in DATASET_FIELDS}
    with DATA_CSV.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=DATASET_FIELDS)
        if not exists:
            w.writeheader()
        w.writerow(clean)
        f.flush()


def append_raw_run_row(raw_row: dict):
    RAW_RUNS_CSV.parent.mkdir(parents=True, exist_ok=True)
    exists = RAW_RUNS_CSV.exists() and RAW_RUNS_CSV.stat().st_size > 0
    with RAW_RUNS_CSV.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=RAW_FIELDS)
        if not exists:
            w.writeheader()
        w.writerow(raw_row)
        f.flush()


def upgrade_dataset_schema(struct_cache: dict[str, dict]):
    """Upgrade data/ppa_dataset.csv cleanly to DATASET_FIELDS without losing rows."""
    if not DATA_CSV.exists() or DATA_CSV.stat().st_size == 0:
        return
    with DATA_CSV.open() as f:
        reader = csv.DictReader(f)
        cur_cols = reader.fieldnames or []
        rows = list(reader)

    changed = (cur_cols != DATASET_FIELDS)
    upgraded = []
    for r in rows:
        if not r.get("source"):
            r["source"] = "batch1" if str(r.get("batch", "")).startswith("batch1") else str(r.get("batch", ""))
            changed = True
        if not r.get("synth_source"):
            r["synth_source"] = "standalone" if r["source"] == "batch1" else "openlane"
            changed = True
        if not r.get("flow_version"):
            r["flow_version"] = FLOW_VERSION
            changed = True
        # Populate struct_* counts if missing
        w = int(r.get("WIDTH", 16))
        a = int(r.get("ADDER_ARCH", 0))
        m = int(r.get("MUL_ARCH", 0))
        p = int(r.get("PIPELINE", 0))
        lp = int(r.get("LOW_POWER", 0))
        key = f"w{w}_a{a}_m{m}_p{p}_lp{lp}"
        sc = struct_cache.get(key, {})
        for k in ("struct_adder_cells", "struct_mul_cells", "struct_shifter_cells"):
            if not r.get(k) and k in sc:
                r[k] = sc[k]
                changed = True
        upgraded.append({k: r.get(k, "") for k in DATASET_FIELDS})

    if changed:
        tmp = DATA_CSV.with_suffix(".csv.tmp")
        with tmp.open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=DATASET_FIELDS)
            w.writeheader()
            w.writerows(upgraded)
        tmp.replace(DATA_CSV)
        print(f"Upgraded {DATA_CSV.name} schema ({len(upgraded)} rows preserved).", flush=True)


def parse_power_rpt(path: Path):
    if not path.exists():
        return None, None, None
    for line in path.read_text().splitlines():
        if line.strip().startswith("Total"):
            nums = re.findall(r"[-+]?\d+\.\d+(?:[eE][-+]?\d+)?", line)
            if len(nums) >= 4:
                dyn = (float(nums[0]) + float(nums[1])) * 1e6
                leak = float(nums[2]) * 1e6
                tot = float(nums[3]) * 1e6
                return round(dyn, 3), round(leak, 5), round(tot, 3)
    return None, None, None


def run_openlane_with_watchdog(
    cfg_path: Path,
    run_tag: str,
    jobs: int,
    run_budget_s: int = 1500,
    step_watchdog_s: int = 1800,
    to_step: str | None = None,
) -> tuple[bool, float, str]:
    to_flag = f"--to {to_step} " if to_step else ""
    cmd = host_nix_cmd(f"openlane --design-dir {ROOT} {to_flag}--run-tag {run_tag} --overwrite -j {jobs} {cfg_path}")
    log_path = ROOT / "logs" / "ol_current.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    log_f = log_path.open("w")
    proc = subprocess.Popen(cmd, cwd=str(ROOT), stdout=log_f, stderr=subprocess.STDOUT, text=True, start_new_session=True)
    run_dir = ROOT / "runs" / run_tag
    last_step_name = ""
    last_step_t = t0

    def _kill_tree():
        try:
            pg = os.getpgid(proc.pid)
            os.killpg(pg, signal.SIGTERM)
            proc.wait(timeout=10)
        except Exception:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except Exception:
                proc.kill()

    while proc.poll() is None:
        now = time.time()
        if now - t0 > run_budget_s:
            _kill_tree()
            log_f.close()
            return False, round(now - t0, 1), f"timeout_budget_{run_budget_s}s at {last_step_name or 'init'}"
        if run_dir.exists():
            steps = sorted([d.name for d in run_dir.iterdir() if d.is_dir() and re.match(r"^\d+-", d.name)])
            cur_step = steps[-1] if steps else ""
            if cur_step != last_step_name:
                last_step_name = cur_step
                last_step_t = now
            elif now - last_step_t > step_watchdog_s:
                _kill_tree()
                log_f.close()
                return False, round(now - t0, 1), f"step_stall_{step_watchdog_s}s at {cur_step}"
        time.sleep(2 if to_step else 10)

    log_f.close()
    elapsed = round(time.time() - t0, 1)
    if proc.returncode != 0:
        out = log_path.read_text(errors="ignore") if log_path.exists() else ""
        tail = " | ".join(out.strip().splitlines()[-3:]) if out else "nonzero_exit"
        return False, elapsed, tail[:240]
    return True, elapsed, "none"


def _first_existing(candidates: list[Path]) -> Path | None:
    for p in candidates:
        if p.exists():
            return p
    return None


def run_gls_and_vcd_power(pt: dict, run_tag: str, top_name: str = "alu_sweep_top") -> dict:
    run_dir = RUNS_DIR / run_tag
    final_dir = run_dir / "final"
    nl_v = _first_existing([
        final_dir / "nl" / f"{top_name}.nl.v",
        *sorted(run_dir.glob(f"*-openroad-fillinsertion/{top_name}.nl.v")),
        *sorted(run_dir.glob(f"*-openroad-detailedrouting/{top_name}.nl.v")),
    ])
    spef = _first_existing([
        final_dir / "spef" / "nom" / f"{top_name}.nom.spef",
        *sorted(run_dir.glob(f"*-openroad-rcx/nom/{top_name}.nom.spef")),
    ])
    sdc = _first_existing([
        final_dir / "sdc" / f"{top_name}.sdc",
        *sorted(run_dir.glob(f"*-openroad-fillinsertion/{top_name}.sdc")),
        *sorted(run_dir.glob(f"*-openroad-detailedrouting/{top_name}.sdc")),
        *sorted(run_dir.glob(f"*-openroad-stapostpnr/{top_name}.sdc")),
    ])
    if not (nl_v and spef and sdc):
        return {}

    vvp = SIM_DIR / f"sw_{run_tag}.vvp"
    vcd_clk = SIM_DIR / f"sw_{run_tag}_clk.vcd"
    vcd_100 = SIM_DIR / f"sw_{run_tag}_100m.vcd"
    sdc_100 = SIM_DIR / f"sw_{run_tag}_100m.sdc"
    tcl_clk = SIM_DIR / f"sw_{run_tag}_clk.tcl"
    tcl_100 = SIM_DIR / f"sw_{run_tag}_100m.tcl"
    rpt_clk = SIM_DIR / f"sw_{run_tag}_clk_pwr.rpt"
    rpt_100 = SIM_DIR / f"sw_{run_tag}_100m_pwr.rpt"

    has_mul = 1 if int(pt["m"]) != 0 else 0
    lat = 3 if int(pt["p"]) != 0 else 2
    half_clk = float(pt["clk"]) / 2.0

    res = {}
    try:
        # 1. GLS + VCD at target clock
        subprocess.run([
            IVERILOG_BIN, "-g2005", "-DFUNCTIONAL", "-DUNIT_DELAY=#1", "-Irtl",
            f"-DTOP_MODULE={top_name}", f'-DTOP_NAME="{run_tag}"',
            f"-DWIDTH={pt['w']}", f"-DHAS_MUL={has_mul}", f"-DLATENCY={lat}",
            f"-DCLK_HALF_PERIOD={half_clk:.4f}", f'-DVCD_FILE="{vcd_clk.relative_to(ROOT)}"',
            "-o", str(vvp), SKY130_PRIMS, SKY130_STDCELL_V, str(nl_v), str(ROOT / "tb" / "tb_gls.v")
        ], cwd=str(ROOT), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        p_clk = subprocess.run([VVP_BIN, str(vvp)], cwd=str(ROOT), text=True, capture_output=True)
        mg = re.search(r"GLS\s+\S+:\s+(\d+)\s+PASS,\s+(\d+)\s+FAIL", p_clk.stdout)
        res["gls_pass"] = int(mg.group(1)) if mg else 0
        res["gls_fail"] = int(mg.group(2)) if mg else -1

        # 2. VCD at fixed 100 MHz (10.0 ns) + toggle statistics
        subprocess.run([
            IVERILOG_BIN, "-g2005", "-DFUNCTIONAL", "-DUNIT_DELAY=#1", "-Irtl",
            f"-DTOP_MODULE={top_name}", f'-DTOP_NAME="{run_tag}"',
            f"-DWIDTH={pt['w']}", f"-DHAS_MUL={has_mul}", f"-DLATENCY={lat}",
            "-DCLK_HALF_PERIOD=5.0", f'-DVCD_FILE="{vcd_100.relative_to(ROOT)}"',
            "-o", str(vvp), SKY130_PRIMS, SKY130_STDCELL_V, str(nl_v), str(ROOT / "tb" / "tb_gls.v")
        ], cwd=str(ROOT), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        subprocess.run([VVP_BIN, str(vvp)], cwd=str(ROOT), text=True, capture_output=True, check=True)

        res.update(parse_vcd_toggles(vcd_100, clk_period_ns=10.0))

        sdc_txt = sdc.read_text()
        sdc_100.write_text(re.sub(r"create_clock .*?-period\s+[\d.]+", lambda m: re.sub(r"-period\s+[\d.]+", "-period 10.0", m.group(0)), sdc_txt))

        for tcl, sc, vcd, rpt in [(tcl_clk, sdc, vcd_clk, rpt_clk), (tcl_100, sdc_100, vcd_100, rpt_100)]:
            tcl.write_text(
                f"read_liberty {SKY130_LIB}\nread_verilog {nl_v}\nlink_design {top_name}\n"
                f"read_spef {spef}\nread_sdc {sc}\n"
                f"read_vcd -scope tb_gls/dut {vcd}\nreport_power -digits 6 > {rpt}\nexit\n"
            )
        subprocess.run(host_nix_cmd(f"sta -exit {tcl_clk} && sta -exit {tcl_100}"), cwd=str(ROOT), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

        d_clk, _, t_clk = parse_power_rpt(rpt_clk)
        d_100, l_100, t_100 = parse_power_rpt(rpt_100)
        res["pwr_vcd_clk_dyn_uw"] = d_clk
        res["pwr_vcd_clk_tot_uw"] = t_clk
        res["pwr_100mhz_vcd_dyn_uw"] = d_100
        res["pwr_100mhz_vcd_leak_uw"] = l_100
        res["pwr_100mhz_vcd_tot_uw"] = t_100
        res["energy_per_op_100mhz_pj"] = round(t_100 * 0.01, 3) if t_100 is not None else ""
    except Exception as exc:
        res["gls_fail"] = res.get("gls_fail", -1)
        res["gls_err"] = str(exc)[:120]
    finally:
        for f in (vvp, vcd_clk, vcd_100, sdc_100, tcl_clk, tcl_100, rpt_clk, rpt_100):
            f.unlink(missing_ok=True)
    return res


def build_ol_config(pt: dict, dens_pct: int | None = None) -> Path:
    TMP_CFG_DIR.mkdir(parents=True, exist_ok=True)
    util = int(pt["util"])
    dens = int(dens_pct) if dens_pct is not None else int(pt.get("dens", min(85, util + 10)))
    cfg = {
        "DESIGN_NAME": "alu_sweep_top",
        "VERILOG_FILES": VERILOG_FILES,
        "VERILOG_INCLUDE_DIRS": ["dir::rtl"],
        "VERILOG_DEFINES": [
            f"SWEEP_WIDTH={pt['w']}",
            f"SWEEP_ADDER={pt['a']}",
            f"SWEEP_MUL={pt['m']}",
            f"SWEEP_PIPE={pt['p']}",
            f"SWEEP_LP={pt['lp']}",
        ],
        "CLOCK_PORT": "clk",
        "CLOCK_PERIOD": float(pt["clk"]),
        "FP_CORE_UTIL": util,
        "PL_TARGET_DENSITY_PCT": dens,
        "SYNTH_STRATEGY": pt["strat"],
        "MAX_FANOUT_CONSTRAINT": 8,
        "SYNTH_MAX_FANOUT": 8,
        "GPL_CELL_PADDING": 1,
        "DPL_CELL_PADDING": 1,
        "RUN_HEURISTIC_DIODE_INSERTION": True,
        "HEURISTIC_ANTENNA_THRESHOLD": 130,
        "GRT_ANTENNA_ITERS": 15,
        "GRT_ANTENNA_MARGIN": 65,
        "DESIGN_REPAIR_MAX_CAP_PCT": 28,
        "DESIGN_REPAIR_MAX_SLEW_PCT": 28,
        "GRT_DESIGN_REPAIR_MAX_CAP_PCT": 28,
        "GRT_DESIGN_REPAIR_MAX_SLEW_PCT": 28,
    }
    if int(pt["p"]) != 0 or int(pt["w"]) >= 24:
        cfg["CTS_DISTANCE_BETWEEN_BUFFERS"] = 40
    if int(pt["lp"]) == 1:
        # Instantiate sky130_fd_sc_hd__dlclkp_1 instead of the behavioral latch + AND gate.
        cfg["VERILOG_DEFINES"].append("USE_SKY130_ICG")
        cfg["LINTER_INCLUDE_PDK_MODELS"] = True
    p = TMP_CFG_DIR / f"{pt['run_tag']}.json"
    p.write_text(json.dumps(cfg, indent=2))
    return p


def write_status_md(
    phase_label: str,
    done_n: int,
    total_n: int,
    fail_n: int,
    elapsed_s: float,
    est_rem_s: float,
    cur_step: str = "idle",
    state: str = "RUNNING",
    final_marker: str | None = None,
):
    lines = [
        f"# OpenLane Sweep Status ({phase_label})",
        "",
        f"- **State**: {state}",
        f"- **Progress**: {done_n} / {total_n} scheduled runs processed",
        f"- **Failed / Non-clean PnR runs**: {fail_n}",
        f"- **Elapsed Wall Time**: {elapsed_s/60.0:.1f} min ({elapsed_s/3600.0:.2f} hr)",
        f"- **Estimated Remaining**: {max(0.0, est_rem_s)/60.0:.1f} min ({max(0.0, est_rem_s)/3600.0:.2f} hr)",
        f"- **Current Step**: {cur_step}",
        f"- **Updated At**: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        "",
    ]
    if final_marker:
        lines.append(final_marker)
    STATUS_MD.parent.mkdir(parents=True, exist_ok=True)
    STATUS_MD.write_text("\n".join(lines) + "\n")


def ingest_phase3_rows(done_keys: set[tuple[str, str]], struct_cache: dict[str, dict]):
    """Ingest the 6 closed 16-bit baseline designs cleanly into data/ppa_dataset.csv."""
    # Map elapsed_s from raw_runs.csv if available
    raw_elapsed = {}
    if RAW_RUNS_CSV.exists():
        with RAW_RUNS_CSV.open() as f:
            for r in csv.DictReader(f):
                if r.get("run_tag") and r.get("elapsed_s"):
                    raw_elapsed[r["run_tag"]] = r["elapsed_s"]

    added = 0
    for item in PHASE3_PROMOTED:
        tag = item["run_tag"]
        design = item["design"]
        if (tag, "openlane_pnr") in done_keys:
            continue
        run_dir = RUNS_DIR / tag
        res_dir = ROOT / "results" / design
        if not run_dir.exists() or not res_dir.exists():
            print(f"  [WARN] Missing Phase 3 dir for {tag}", flush=True)
            continue

        cfg = json.loads((run_dir / "resolved.json").read_text())
        clk = float(cfg.get("CLOCK_PERIOD", 10.0))
        util = int(cfg.get("FP_CORE_UTIL", 40))
        dens = int(cfg.get("PL_TARGET_DENSITY_PCT", util + 10))
        strat = cfg.get("SYNTH_STRATEGY", "DELAY 1")

        syn_feats = extract_openlane_synth_features(run_dir, design, clk)
        raw = extract_and_archive(run_dir, {}, do_archive=False)
        mjson = json.loads((run_dir / "final" / "metrics.json").read_text())

        rpts = res_dir / "reports"
        d_clk, _, t_clk = parse_power_rpt(rpts / "sta_nom_tt_power_vcd.rpt")
        d_100, l_100, t_100 = parse_power_rpt(rpts / "sta_nom_tt_power_100mhz_vcd.rpt")
        gls_j = json.loads((rpts / "gls_summary.json").read_text()) if (rpts / "gls_summary.json").exists() else {}

        # Compute identical-stimulus 100 MHz VCD toggle statistics quickly using results/<design>/<design>.nl.v
        nl_v = res_dir / f"{design}.nl.v"
        vvp_t = SIM_DIR / f"tmp_p3_{tag}.vvp"
        vcd_t = SIM_DIR / f"tmp_p3_{tag}_100m.vcd"
        vcd_stats = {}
        try:
            has_mul = 1 if item["m"] != 0 else 0
            lat = 3 if item["p"] != 0 else 2
            subprocess.run([
                IVERILOG_BIN, "-g2005", "-DFUNCTIONAL", "-DUNIT_DELAY=#1", "-Irtl",
                f"-DTOP_MODULE={design}", f'-DTOP_NAME="{design}"',
                f"-DWIDTH={item['w']}", f"-DHAS_MUL={has_mul}", f"-DLATENCY={lat}",
                "-DCLK_HALF_PERIOD=5.0", f'-DVCD_FILE="{vcd_t.relative_to(ROOT)}"',
                "-o", str(vvp_t), SKY130_PRIMS, SKY130_STDCELL_V, str(nl_v), str(ROOT / "tb" / "tb_gls.v")
            ], cwd=str(ROOT), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            subprocess.run([VVP_BIN, str(vvp_t)], cwd=str(ROOT), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            vcd_stats = parse_vcd_toggles(vcd_t, clk_period_ns=10.0)
        finally:
            vvp_t.unlink(missing_ok=True)
            vcd_t.unlink(missing_ok=True)

        key = f"w{item['w']}_a{item['a']}_m{item['m']}_p{item['p']}_lp{item['lp']}"
        sc = struct_cache.get(key, {})
        ws_tt = raw.get("WNS_tt_ns")
        crit_delay = round(clk - ws_tt, 4) if ws_tt is not None else ""
        closed_mhz = round(1000.0 / clk, 2) if raw.get("status") == "clean" else ""
        prep_d = syn_feats.get("synth_crit_delay_ns")
        c_mult = round(clk / float(prep_d), 3) if prep_d else ""

        row = {
            "run_tag": tag,
            "batch": "phase3",
            "source": "phase3",
            "synth_source": "openlane",
            "flow_version": FLOW_VERSION,
            "flow_stage": "openlane_pnr",
            "design": design,
            "WIDTH": item["w"],
            "ADDER_ARCH": item["a"],
            "adder_name": ADDER_NAMES[item["a"]],
            "MUL_ARCH": item["m"],
            "mul_name": MUL_NAMES[item["m"]],
            "PIPELINE": item["p"],
            "LOW_POWER": item["lp"],
            "FP_CORE_UTIL": util,
            "PL_TARGET_DENSITY_PCT": dens,
            "clock_mult": c_mult,
            "baseline_prep_delay_ns": prep_d or "",
            "CLOCK_PERIOD_ns": clk,
            "SYNTH_STRATEGY": strat,
            **syn_feats,
            **sc,
            "utilization_pct": raw.get("utilization_pct", ""),
            "core_area_um2": raw.get("core_area_um2", ""),
            "stdcell_area_um2": raw.get("cell_area_um2", ""),
            "cell_count": raw.get("cells", ""),
            "wirelength_um": mjson.get("route__wirelength", ""),
            "vias_count": mjson.get("route__vias", ""),
            "WNS_tt_ns": ws_tt if ws_tt is not None else "",
            "crit_path_delay_tt_ns": crit_delay,
            "WNS_ss_ns": raw.get("WNS_ss_ns", ""),
            "hold_tt_ns": raw.get("hold_tt_ns", ""),
            "hold_r2r_ws_ns": raw.get("hold_r2r_ws_ns", ""),
            "closed_frequency_mhz": closed_mhz,
            "pwr_vec_uw": raw.get("power_tot_uw", ""),
            "pwr_vcd_clk_dyn_uw": d_clk,
            "pwr_vcd_clk_tot_uw": t_clk,
            "pwr_100mhz_vcd_dyn_uw": d_100,
            "pwr_100mhz_vcd_leak_uw": l_100,
            "pwr_100mhz_vcd_tot_uw": t_100,
            "energy_per_op_100mhz_pj": round(t_100 * 0.01, 3) if t_100 is not None else "",
            **vcd_stats,
            "gls_pass": gls_j.get("pass", ""),
            "gls_fail": gls_j.get("fail", ""),
            "drc_errors": raw.get("drc_errors", ""),
            "lvs_errors": raw.get("lvs_errors", ""),
            "antenna_violations": raw.get("antenna_violations", ""),
            "slew_tt_vios": raw.get("slew_tt_vios", ""),
            "cap_tt_vios": raw.get("cap_tt_vios", ""),
            "elapsed_s": raw_elapsed.get(tag, raw.get("elapsed_s", "")),
            "status": raw.get("status", "clean"),
            "failure_reason": raw.get("failure_reason", "none"),
        }
        append_dataset_row(row)
        done_keys.add((tag, "openlane_pnr"))
        added += 1
        print(f"  [PHASE3 INGEST] {tag}: status={row['status']} area={row['stdcell_area_um2']} P100={row['pwr_100mhz_vcd_tot_uw']} act={row.get('vcd_activity_factor')}", flush=True)
    if added:
        print(f"Ingested {added} closed baseline designs into {DATA_CSV.name}.", flush=True)


def calibrate_baselines(jobs: int) -> dict[str, float]:
    """Run `--to OpenROAD.STAPrePNR` once per unique architecture tuple to obtain baseline PrePNR critical delay."""
    cache = json.loads(BASELINE_JSON.read_text()) if BASELINE_JSON.exists() else {}
    req = required_baseline_keys(BATCH1_POINTS)
    todo = []
    for w, a, m, p, lp in req:
        key = f"w{w}_a{a}_m{m}_p{p}_lp{lp}"
        if key not in cache:
            todo.append((key, w, a, m, p, lp))

    if not todo:
        print(f"All {len(req)} baseline PrePNR delays already cached in {BASELINE_JSON.name}.", flush=True)
        return cache

    print(f"Calibrating {len(todo)}/{len(req)} unique baseline PrePNR critical delays (--to OpenROAD.STAPrePNR)...", flush=True)
    for idx, (key, w, a, m, p, lp) in enumerate(todo, 1):
        wait_for_ram(1200)
        cal_tag = f"_cal_{key}"
        pt = {"run_tag": cal_tag, "w": w, "a": a, "m": m, "p": p, "lp": lp, "util": 45, "dens": 60, "clk": 20.0, "strat": "DELAY 1"}
        cfg_p = build_ol_config(pt, dens_pct=60)
        ok, elapsed, err = run_openlane_with_watchdog(cfg_p, cal_tag, jobs=jobs, run_budget_s=600, step_watchdog_s=600, to_step="OpenROAD.STAPrePNR")
        run_dir = RUNS_DIR / cal_tag
        feats = extract_openlane_synth_features(run_dir, "alu_sweep_top", 20.0) if run_dir.exists() else {}
        cd = feats.get("synth_crit_delay_ns")
        if ok and cd:
            cache[key] = float(cd)
            BASELINE_JSON.parent.mkdir(parents=True, exist_ok=True)
            BASELINE_JSON.write_text(json.dumps(cache, indent=2, sort_keys=True))
            print(f"  [CAL {idx}/{len(todo)}] {key}: crit_delay_prep={cd}ns ({elapsed}s)", flush=True)
        else:
            raise RuntimeError(f"Baseline calibration failed for {key}: ok={ok} err={err}")
        if run_dir.exists():
            shutil.rmtree(run_dir)
        cfg_p.unlink(missing_ok=True)
    return cache


def load_or_build_plan(baseline_delays: dict[str, float]) -> list[dict]:
    if PLAN_CSV.exists() and PLAN_CSV.stat().st_size > 0:
        with PLAN_CSV.open() as f:
            rows = list(csv.DictReader(f))
        if len(rows) >= 210:
            return rows
    print("Generating stratified LHS Batch 2 experiment plan (seed=42)...", flush=True)
    return build_batch2_plan(BATCH1_POINTS, baseline_delays)


def run_openlane_synth_point(
    pt_row: dict,
    jobs: int,
    struct_cache: dict[str, dict],
) -> dict:
    tag = pt_row["run_tag"]
    w = int(pt_row["WIDTH"])
    a = int(pt_row["ADDER_ARCH"])
    m = int(pt_row["MUL_ARCH"])
    p = int(pt_row["PIPELINE"])
    lp = int(pt_row["LOW_POWER"])
    util = int(pt_row["FP_CORE_UTIL"])
    dens = int(pt_row["PL_TARGET_DENSITY_PCT"])
    clk = float(pt_row["CLOCK_PERIOD_ns"])
    strat = pt_row["SYNTH_STRATEGY"]

    pt = {"run_tag": tag, "w": w, "a": a, "m": m, "p": p, "lp": lp, "util": util, "dens": dens, "clk": clk, "strat": strat}
    cfg_p = build_ol_config(pt, dens_pct=dens)
    ok, elapsed, err = run_openlane_with_watchdog(cfg_p, tag, jobs=jobs, run_budget_s=600, step_watchdog_s=600, to_step="OpenROAD.STAPrePNR")
    run_dir = RUNS_DIR / tag
    feats = extract_openlane_synth_features(run_dir, "alu_sweep_top", clk) if run_dir.exists() else {}
    if run_dir.exists():
        shutil.rmtree(run_dir)
    cfg_p.unlink(missing_ok=True)

    key = f"w{w}_a{a}_m{m}_p{p}_lp{lp}"
    sc = struct_cache.get(key, {})
    return {
        "run_tag": tag,
        "batch": pt_row["batch"],
        "source": pt_row["source"],
        "synth_source": "openlane",
        "flow_version": FLOW_VERSION,
        "flow_stage": "synth_only",
        "design": "alu_sweep_top",
        "WIDTH": w,
        "ADDER_ARCH": a,
        "adder_name": ADDER_NAMES[a],
        "MUL_ARCH": m,
        "mul_name": MUL_NAMES[m],
        "PIPELINE": p,
        "LOW_POWER": lp,
        "FP_CORE_UTIL": util,
        "PL_TARGET_DENSITY_PCT": dens,
        "clock_mult": pt_row.get("clock_mult", ""),
        "baseline_prep_delay_ns": pt_row.get("baseline_prep_delay_ns", ""),
        "CLOCK_PERIOD_ns": clk,
        "SYNTH_STRATEGY": strat,
        **feats,
        **sc,
        "elapsed_s": elapsed,
        "status": "synth_ok" if (ok and feats.get("synth_cells")) else "synth_fail",
        "failure_reason": "none" if ok else err,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch", choices=["batch1", "batch2"], default="batch2")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--budget-s", type=int, default=1500, help="Per-PnR run wall timeout (default 25 min = 1500s)")
    ap.add_argument("--max-wall-s", type=int, default=35400, help="Campaign max wall time safety stop (default 9h50m < 10h)")
    ap.add_argument("--prepare-only", action="store_true", help="Upgrade CSV, ingest baseline runs, calibrate delays & generate sweep_plan.csv then exit")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    t_campaign_start = time.time()
    all_keys = required_baseline_keys(BATCH1_POINTS) + [(x["w"], x["a"], x["m"], x["p"], x["lp"]) for x in PHASE3_PROMOTED]
    struct_cache = compute_rtl_struct_counts(all_keys)
    upgrade_dataset_schema(struct_cache)
    done_keys = load_done_keys()

    ingest_phase3_rows(done_keys, struct_cache)

    if args.batch == "batch1":
        print(f"Batch 1 already complete/done rows={len(done_keys)}. Nothing to do.", flush=True)
        return

    baseline_delays = calibrate_baselines(jobs=args.jobs)
    plan_rows = load_or_build_plan(baseline_delays)
    syn_plan = [r for r in plan_rows if r["flow_stage"] == "synth_only"]
    pnr_plan = [r for r in plan_rows if r["flow_stage"] == "openlane_pnr"]

    todo_syn = [r for r in syn_plan if (r["run_tag"], "synth_only") not in done_keys]
    todo_pnr = [r for r in pnr_plan if (r["run_tag"], "openlane_pnr") not in done_keys]
    est_rem_tot = sum(float(r.get("est_wall_s", 12.0)) for r in todo_syn) + sum(float(r.get("est_wall_s", 450.0)) for r in todo_pnr)

    print(
        f"Batch 2 plan: {len(syn_plan)} OpenLane synth_only ({len(todo_syn)} remaining) + "
        f"{len(pnr_plan)} OpenLane PnR ({len(todo_pnr)} remaining); "
        f"est_remaining={est_rem_tot/60:.1f} min ({est_rem_tot/3600:.2f} hr)",
        flush=True,
    )
    if args.prepare_only or args.dry_run:
        return

    total_b2 = len(syn_plan) + len(pnr_plan)
    done_b2 = (len(syn_plan) - len(todo_syn)) + (len(pnr_plan) - len(todo_pnr))
    fail_cnt = 0
    if DATA_CSV.exists():
        with DATA_CSV.open() as f:
            for r in csv.DictReader(f):
                if r.get("batch") == "batch2" and r.get("flow_stage") == "openlane_pnr" and r.get("status") != "clean":
                    fail_cnt += 1

    time_capped = False
    write_status_md("BATCH 2", done_b2, total_b2, fail_cnt, 0.0, est_rem_tot, cur_step="starting synthesis-stage batch", state="RUNNING")

    # 1. Execute remaining OpenLane synthesis-stage points (--to OpenROAD.STAPrePNR)
    for idx, r in enumerate(syn_plan, 1):
        tag = r["run_tag"]
        if (tag, "synth_only") in done_keys:
            continue
        elapsed_total = time.time() - t_campaign_start
        if elapsed_total > args.max_wall_s:
            time_capped = True
            print(f"[TIME CAP] Reached {elapsed_total:.1f}s > {args.max_wall_s}s during synth loop; stopping gracefully.", flush=True)
            break
        if not check_disk_safe(3.0):
            raise RuntimeError("Disk space < 3.0 GB free")
        wait_for_ram(1024)

        ds_row = run_openlane_synth_point(r, jobs=args.jobs, struct_cache=struct_cache)
        append_dataset_row(ds_row)
        done_keys.add((tag, "synth_only"))
        done_b2 += 1
        est_rem_tot = max(0.0, est_rem_tot - float(r.get("est_wall_s", 12.0)))
        if ds_row["status"] != "synth_ok":
            fail_cnt += 1
        print(
            f"[SYN {idx}/{len(syn_plan)}] {tag}: {ds_row['status']} elapsed={ds_row['elapsed_s']}s "
            f"cells={ds_row.get('synth_cells')} delay={ds_row.get('synth_crit_delay_ns')}ns d={ds_row.get('nl_logic_depth_est')}",
            flush=True,
        )
        if done_b2 % 10 == 0 or done_b2 == len(syn_plan):
            write_status_md("BATCH 2", done_b2, total_b2, fail_cnt, time.time() - t_campaign_start, est_rem_tot, cur_step=f"synth {idx}/{len(syn_plan)}: {tag}", state="RUNNING")

    # 2. Execute remaining Batch 2 full OpenLane PnR runs (one at a time)
    if not time_capped:
        for idx, r in enumerate(pnr_plan, 1):
            tag = r["run_tag"]
            if (tag, "openlane_pnr") in done_keys:
                print(f"[PNR {idx}/{len(pnr_plan)}] SKIP {tag} (already in dataset)", flush=True)
                continue
            elapsed_total = time.time() - t_campaign_start
            if elapsed_total > args.max_wall_s:
                time_capped = True
                print(f"[TIME CAP] Reached {elapsed_total:.1f}s > {args.max_wall_s}s before PNR {tag}; stopping gracefully.", flush=True)
                break
            if not check_disk_safe(3.0):
                raise RuntimeError("Disk space < 3.0 GB free")
            wait_for_ram(1200)

            cur_pt = {
                "run_tag": tag,
                "w": int(r["WIDTH"]),
                "a": int(r["ADDER_ARCH"]),
                "m": int(r["MUL_ARCH"]),
                "p": int(r["PIPELINE"]),
                "lp": int(r["LOW_POWER"]),
                "util": int(r["FP_CORE_UTIL"]),
                "dens": int(r["PL_TARGET_DENSITY_PCT"]),
                "clk": float(r["CLOCK_PERIOD_ns"]),
                "strat": r["SYNTH_STRATEGY"],
            }
            retried = False
            while True:
                cur_tag = tag if not retried else f"{tag}_relaxed"
                cur_pt["run_tag"] = cur_tag
                cfg_path = build_ol_config(cur_pt, dens_pct=cur_pt["dens"])
                print(
                    f"[PNR {idx}/{len(pnr_plan)}] RUN {cur_tag} (w={cur_pt['w']} {ADDER_NAMES[cur_pt['a']]}+{MUL_NAMES[cur_pt['m']]} "
                    f"p={cur_pt['p']} lp={cur_pt['lp']} u={cur_pt['util']} d={cur_pt['dens']} clk={cur_pt['clk']} {cur_pt['strat']})",
                    flush=True,
                )
                write_status_md("BATCH 2", done_b2, total_b2, fail_cnt, time.time() - t_campaign_start, est_rem_tot, cur_step=f"pnr {idx}/{len(pnr_plan)}: {cur_tag}", state="RUNNING")

                ok, elapsed, err_msg = run_openlane_with_watchdog(cfg_path, cur_tag, jobs=args.jobs, run_budget_s=args.budget_s, step_watchdog_s=1800)
                run_dir = RUNS_DIR / cur_tag
                stalled_or_crashed = (not ok) and ("timeout_budget" in err_msg or "step_stall" in err_msg or "OOM" in err_msg or "Killed" in err_msg)

                syn_feats = extract_openlane_synth_features(run_dir, "alu_sweep_top", cur_pt["clk"]) if run_dir.exists() else {}
                raw = extract_and_archive(run_dir, {cur_tag: elapsed}, do_archive=True) if run_dir.exists() else {
                    "run_tag": cur_tag, "design": "alu_sweep_top", "WIDTH": cur_pt["w"],
                    "clock_period_ns": cur_pt["clk"], "elapsed_s": elapsed,
                    "completed_final": False, "status": "crashed", "failure_reason": err_msg,
                }
                if raw.get("status") in ("killed", "OOM", "partial") and err_msg != "none":
                    raw["failure_reason"] = f"{raw.get('failure_reason')}; {err_msg}"

                can_gls = run_dir.exists() and (raw.get("completed_final") or bool(list(run_dir.glob("*-openroad-rcx/nom/*.spef"))))
                gls_info = run_gls_and_vcd_power(cur_pt, cur_tag) if can_gls else {}

                arc_metrics = ROOT / "results" / "run_archive" / cur_tag / "metrics.json"
                mjson = json.loads(arc_metrics.read_text()).get("metrics", {}) if arc_metrics.exists() else {}
                if not mjson and arc_metrics.exists():
                    mjson = json.loads(arc_metrics.read_text())

                key = f"w{cur_pt['w']}_a{cur_pt['a']}_m{cur_pt['m']}_p{cur_pt['p']}_lp{cur_pt['lp']}"
                sc = struct_cache.get(key, {})
                ws_tt = raw.get("WNS_tt_ns")
                crit_delay = round(cur_pt["clk"] - ws_tt, 4) if ws_tt is not None else ""
                closed_mhz = round(1000.0 / cur_pt["clk"], 2) if raw.get("status") == "clean" else ""
                base_d = r.get("baseline_prep_delay_ns", "")
                c_mult = round(cur_pt["clk"] / float(base_d), 3) if base_d else r.get("clock_mult", "")

                ds_row = {
                    "run_tag": cur_tag,
                    "batch": "batch2",
                    "source": "batch2",
                    "synth_source": "openlane",
                    "flow_version": FLOW_VERSION,
                    "flow_stage": "openlane_pnr",
                    "design": "alu_sweep_top",
                    "WIDTH": cur_pt["w"],
                    "ADDER_ARCH": cur_pt["a"],
                    "adder_name": ADDER_NAMES[cur_pt["a"]],
                    "MUL_ARCH": cur_pt["m"],
                    "mul_name": MUL_NAMES[cur_pt["m"]],
                    "PIPELINE": cur_pt["p"],
                    "LOW_POWER": cur_pt["lp"],
                    "FP_CORE_UTIL": cur_pt["util"],
                    "PL_TARGET_DENSITY_PCT": cur_pt["dens"],
                    "clock_mult": c_mult,
                    "baseline_prep_delay_ns": base_d,
                    "CLOCK_PERIOD_ns": cur_pt["clk"],
                    "SYNTH_STRATEGY": cur_pt["strat"],
                    **syn_feats,
                    **sc,
                    "utilization_pct": raw.get("utilization_pct", ""),
                    "core_area_um2": raw.get("core_area_um2", ""),
                    "stdcell_area_um2": raw.get("cell_area_um2", ""),
                    "cell_count": raw.get("cells", ""),
                    "wirelength_um": mjson.get("route__wirelength", ""),
                    "vias_count": mjson.get("route__vias", ""),
                    "WNS_tt_ns": ws_tt if ws_tt is not None else "",
                    "crit_path_delay_tt_ns": crit_delay,
                    "WNS_ss_ns": raw.get("WNS_ss_ns", ""),
                    "hold_tt_ns": raw.get("hold_tt_ns", ""),
                    "hold_r2r_ws_ns": raw.get("hold_r2r_ws_ns", ""),
                    "closed_frequency_mhz": closed_mhz,
                    "pwr_vec_uw": raw.get("power_tot_uw", ""),
                    "pwr_vcd_clk_dyn_uw": gls_info.get("pwr_vcd_clk_dyn_uw", ""),
                    "pwr_vcd_clk_tot_uw": gls_info.get("pwr_vcd_clk_tot_uw", ""),
                    "pwr_100mhz_vcd_dyn_uw": gls_info.get("pwr_100mhz_vcd_dyn_uw", ""),
                    "pwr_100mhz_vcd_leak_uw": gls_info.get("pwr_100mhz_vcd_leak_uw", ""),
                    "pwr_100mhz_vcd_tot_uw": gls_info.get("pwr_100mhz_vcd_tot_uw", ""),
                    "energy_per_op_100mhz_pj": gls_info.get("energy_per_op_100mhz_pj", ""),
                    "vcd_nets_tracked": gls_info.get("vcd_nets_tracked", ""),
                    "vcd_sim_time_ns": gls_info.get("vcd_sim_time_ns", ""),
                    "vcd_toggle_count": gls_info.get("vcd_toggle_count", ""),
                    "vcd_toggle_rate_per_ns": gls_info.get("vcd_toggle_rate_per_ns", ""),
                    "vcd_activity_factor": gls_info.get("vcd_activity_factor", ""),
                    "gls_pass": gls_info.get("gls_pass", ""),
                    "gls_fail": gls_info.get("gls_fail", ""),
                    "drc_errors": raw.get("drc_errors", ""),
                    "lvs_errors": raw.get("lvs_errors", ""),
                    "antenna_violations": raw.get("antenna_violations", ""),
                    "slew_tt_vios": raw.get("slew_tt_vios", ""),
                    "cap_tt_vios": raw.get("cap_tt_vios", ""),
                    "elapsed_s": elapsed,
                    "status": raw.get("status", "failed"),
                    "failure_reason": raw.get("failure_reason", err_msg),
                }

                append_raw_run_row(raw)
                append_dataset_row(ds_row)

                if run_dir.exists():
                    shutil.rmtree(run_dir)
                cfg_path.unlink(missing_ok=True)

                if raw.get("status") != "clean":
                    fail_cnt += 1

                print(
                    f"  -> {cur_tag}: status={ds_row['status']} elapsed={elapsed}s "
                    f"area={ds_row['stdcell_area_um2']} WNS_tt={ds_row['WNS_tt_ns']} "
                    f"P100={ds_row['pwr_100mhz_vcd_tot_uw']} reason={ds_row['failure_reason']}",
                    flush=True,
                )

                if stalled_or_crashed and not retried:
                    retried = True
                    cur_pt["clk"] = round(cur_pt["clk"] * 1.25, 2)
                    cur_pt["util"] = max(30, cur_pt["util"] - 10)
                    print(f"  [RETRY RELAXED] Retrying {tag} with clk={cur_pt['clk']}ns util={cur_pt['util']}%", flush=True)
                    continue
                break

            done_keys.add((tag, "openlane_pnr"))
            done_b2 += 1
            est_rem_tot = max(0.0, est_rem_tot - float(r.get("est_wall_s", 450.0)))
            if idx % 5 == 0 or idx == len(pnr_plan):
                write_status_md("BATCH 2", done_b2, total_b2, fail_cnt, time.time() - t_campaign_start, est_rem_tot, cur_step=f"pnr {idx}/{len(pnr_plan)}: {cur_tag}", state="RUNNING")

    marker = "SWEEP COMPLETE (TIME CAP)" if time_capped else "SWEEP COMPLETE"
    write_status_md("BATCH 2", done_b2, total_b2, fail_cnt, time.time() - t_campaign_start, 0.0, cur_step="finished", state=marker, final_marker=marker)
    print(f"{marker}: {done_b2}/{total_b2} Batch 2 jobs processed, non-clean PnR={fail_cnt}, wall={time.time()-t_campaign_start:.1f}s", flush=True)


if __name__ == "__main__":
    main()
