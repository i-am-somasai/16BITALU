#!/usr/bin/env python3
"""Parse promoted OpenLane 2 signoff & OpenSTA reports into results/ppa_summary.csv."""
import csv
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RESULTS_DIR = ROOT / "results"

DESIGN_META = {
    "alu16_ripple_top": ("ripple_none", 16),
    "alu16_cla_top":    ("cla_none", 16),
    "alu16_ks_top":     ("kogge_stone_none", 16),
    "alu16_lp_top":     ("cla_wallace_lp", 16),
    "alu16_mul_top":    ("kogge_stone_wallace", 16),
    "alu16_pipe_top":   ("kogge_stone_wallace_pipe2", 16),
}


def parse_ws_rpt(path: Path):
    if not path.exists():
        return None
    text = path.read_text()
    m = re.search(r":\s*([-+]?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?)", text)
    return float(m.group(1)) if m else None


def parse_power_rpt(path: Path):
    """Return (internal_W, switching_W, leakage_W, total_W) from OpenSTA report_power."""
    if not path.exists():
        return None, None, None, None
    for line in path.read_text().splitlines():
        if line.strip().startswith("Total"):
            nums = re.findall(r"[-+]?\d+\.\d+(?:[eE][-+]?\d+)?", line)
            if len(nums) >= 4:
                return float(nums[0]), float(nums[1]), float(nums[2]), float(nums[3])
    return None, None, None, None


def main():
    rows = []
    for design, (arch, width) in DESIGN_META.items():
        ddir = RESULTS_DIR / design
        mpath = ddir / "reports" / "metrics.json"
        if not mpath.exists():
            continue
        m = json.loads(mpath.read_text())
        clk_period = None
        sdc_path = ddir / f"{design}.sdc"
        if sdc_path.exists():
            mc = re.search(r"-period\s+([\d.]+)", sdc_path.read_text())
            if mc:
                clk_period = float(mc.group(1))

        ws_tt = parse_ws_rpt(ddir / "reports" / "sta_nom_tt_ws.rpt")
        ws_ss = parse_ws_rpt(ddir / "reports" / "sta_max_ss_ws.rpt")
        v_int, v_sw, v_leak, v_tot = parse_power_rpt(ddir / "reports" / "sta_nom_tt_power_vectorless.rpt")
        a_int, a_sw, a_leak, a_tot = parse_power_rpt(ddir / "reports" / "sta_nom_tt_power_vcd.rpt")

        # Max frequency computed from true critical path (clk_period - worst_slack_tt)
        crit_tt = (clk_period - ws_tt) if (clk_period is not None and ws_tt is not None) else None
        fmax_mhz = (1000.0 / crit_tt) if (crit_tt and crit_tt > 0) else None

        dyn_vec_uw = ((v_int or 0.0) + (v_sw or 0.0)) * 1e6 if v_tot is not None else None
        leak_vec_uw = (v_leak * 1e6) if v_leak is not None else None
        tot_vec_uw = (v_tot * 1e6) if v_tot is not None else None

        dyn_act_uw = ((a_int or 0.0) + (a_sw or 0.0)) * 1e6 if a_tot is not None else None
        leak_act_uw = (a_leak * 1e6) if a_leak is not None else None
        tot_act_uw = (a_tot * 1e6) if a_tot is not None else None

        gls_info = {}
        gls_path = ddir / "reports" / "gls_summary.json"
        if gls_path.exists():
            gls_info = json.loads(gls_path.read_text())

        rows.append({
            "design": design,
            "architecture": arch,
            "WIDTH": width,
            "clock_period_ns": round(clk_period, 4) if clk_period is not None else "",
            "utilization_pct": round(m.get("design__instance__utilization", 0.0) * 100.0, 2),
            "core_area_um2": round(m.get("design__core__area", 0.0), 2),
            "cell_area_um2": round(m.get("design__instance__area__stdcell", 0.0), 2),
            "cell_count": int(m.get("design__instance__count", 0)),
            "WNS_tt_ns": round(ws_tt, 4) if ws_tt is not None else "",
            "TNS_tt_ns": round(m.get("timing__setup__tns__corner:nom_tt_025C_1v80", 0.0), 4),
            "WNS_ss_ns": round(ws_ss, 4) if ws_ss is not None else "",
            "dynamic_power_uw": round(dyn_vec_uw, 3) if dyn_vec_uw is not None else "",
            "leakage_power_uw": round(leak_vec_uw, 5) if leak_vec_uw is not None else "",
            "total_power_uw": round(tot_vec_uw, 3) if tot_vec_uw is not None else "",
            "activity_dynamic_uw": round(dyn_act_uw, 3) if dyn_act_uw is not None else "",
            "activity_leakage_uw": round(leak_act_uw, 5) if leak_act_uw is not None else "",
            "activity_total_uw": round(tot_act_uw, 3) if tot_act_uw is not None else "",
            "max_frequency_mhz": round(fmax_mhz, 2) if fmax_mhz is not None else "",
            "drc_errors": int(m.get("magic__drc_error__count", -1)) + int(m.get("klayout__drc_error__count", 0)),
            "lvs_errors": int(m.get("design__lvs_error__count", -1)),
            "antenna_violations": int(m.get("antenna__violating__nets", -1)),
            "gls_pass": gls_info.get("pass", ""),
            "gls_fail": gls_info.get("fail", ""),
        })

    out_csv = RESULTS_DIR / "ppa_summary.csv"
    if rows:
        with open(out_csv, "w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)
        print(f"Wrote {len(rows)} rows to {out_csv}")
        for r in rows:
            print(
                f"  {r['design']:18s} clk={r['clock_period_ns']}ns "
                f"area={r['cell_area_um2']}um2 cells={r['cell_count']} "
                f"WNS_tt={r['WNS_tt_ns']}ns fmax={r['max_frequency_mhz']}MHz "
                f"P_vec={r['total_power_uw']}uW P_vcd={r['activity_total_uw']}uW "
                f"DRC={r['drc_errors']} LVS={r['lvs_errors']}"
            )
    else:
        print("No completed design reports found under results/.")


if __name__ == "__main__":
    main()
