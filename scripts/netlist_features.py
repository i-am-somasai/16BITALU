#!/usr/bin/env python3
"""
Extract synthesis, structural netlist topology, RTL submodule cell counts,
and VCD switching-activity statistics for the PPA dataset.
"""

import json
import os
import re
import subprocess
from collections import defaultdict, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE_STRUCT_PATH = ROOT / "data" / "struct_counts_cache.json"

RTL_SRCS = [
    "rtl/adders/adder_ripple.v",
    "rtl/adders/adder_cla4.v",
    "rtl/adders/adder_cla.v",
    "rtl/adders/adder_csel.v",
    "rtl/adders/adder_kogge_stone.v",
    "rtl/adders/adder_brent_kung.v",
    "rtl/adders/adder_unit.v",
    "rtl/multipliers/mul_array.v",
    "rtl/multipliers/mul_wallace.v",
    "rtl/multipliers/mul_booth.v",
    "rtl/multipliers/mul_unit.v",
    "rtl/alu_barrel_shifter.v",
    "rtl/alu_icg.v",
    "rtl/alu_result_mux.v",
    "rtl/alu_top.v",
    "rtl/wrappers/alu_sweep_top.v",
]


def host_nix_cmd(inner_cmd: str) -> list[str]:
    ol2_dir = os.environ.get("OPENLANE2_DIR", str(Path.home() / "openlane2"))
    cmd_str = f"cd {ROOT} && nix develop {ol2_dir} --command bash -c {json.dumps(inner_cmd)}"
    if Path("/.flatpak-info").exists():
        return ["flatpak-spawn", "--host", "bash", "-c", cmd_str]
    return ["bash", "-c", cmd_str]


def extract_openlane_synth_features(run_dir: Path, top_name: str, clk_period: float) -> dict:
    """
    Extract OpenLane PrePNR STA metrics (step 12) and Yosys synthesized netlist
    structural/topology features (step 06) from an OpenLane run directory.
    """
    out = {}
    sta_p = run_dir / "12-openroad-staprepnr" / "state_out.json"
    if not sta_p.exists():
        # Match step number flexibly
        cands = sorted(run_dir.glob("*-openroad-staprepnr/state_out.json"))
        sta_p = cands[-1] if cands else sta_p

    if sta_p.exists():
        m = json.loads(sta_p.read_text()).get("metrics", {})
        ws_tt = m.get("timing__setup__ws__corner:nom_tt_025C_1v80")
        ws_ss = m.get("timing__setup__ws__corner:nom_ss_100C_1v60")
        if ws_ss is None:
            ws_ss = m.get("timing__setup__ws__corner:max_ss_100C_1v60")
        p_tot = m.get("power__total")
        p_int = m.get("power__internal__total")
        p_sw = m.get("power__switching__total")
        p_dyn = (p_int + p_sw) * 1e6 if (p_int is not None and p_sw is not None) else None

        out.update({
            "synth_cells": m.get("design__instance__count", ""),
            "synth_area_um2": round(float(m["design__instance__area"]), 2) if m.get("design__instance__area") is not None else "",
            "synth_wns_tt_ns": round(float(ws_tt), 4) if ws_tt is not None else "",
            "synth_wns_ss_ns": round(float(ws_ss), 4) if ws_ss is not None else "",
            "synth_crit_delay_ns": round(float(clk_period) - float(ws_tt), 4) if ws_tt is not None else "",
            "synth_slew_vios": m.get("design__max_slew_violation__count__corner:nom_tt_025C_1v80", ""),
            "synth_cap_vios": m.get("design__max_cap_violation__count__corner:nom_tt_025C_1v80", ""),
            "synth_fanout_vios": m.get("design__max_fanout_violation__count__corner:nom_tt_025C_1v80", ""),
            "synth_power_vec_uw": round(float(p_tot) * 1e6, 3) if p_tot is not None else "",
            "synth_power_dyn_uw": round(float(p_dyn), 3) if p_dyn is not None else "",
        })

    yosys_dirs = sorted(run_dir.glob("*-yosys-synthesis"))
    y_dir = yosys_dirs[-1] if yosys_dirs else (run_dir / "06-yosys-synthesis")
    stat_p = y_dir / "reports" / "stat.json"
    pre_p = y_dir / "reports" / "pre_techmap.json"
    nl_p = y_dir / f"{top_name}.nl.v.json"

    if stat_p.exists():
        sd = json.loads(stat_p.read_text()).get("design", {})
        by_type = sd.get("num_cells_by_type", {})
        out["nl_wire_bits"] = sd.get("num_wire_bits", "")
        flops = latches = buf_inv = aoi_oai = xor_xnor = mux = simple = arith = drive_ge4 = conb = 0
        for ct, cnt in by_type.items():
            short = ct.split("__")[-1]
            fam = short.rsplit("_", 1)[0] if "_" in short else short
            drv = short.rsplit("_", 1)[1] if "_" in short and short.rsplit("_", 1)[1].isdigit() else "1"
            if int(drv) >= 4:
                drive_ge4 += cnt
            if fam.startswith("df"):
                flops += cnt
            elif fam.startswith("dl"):
                latches += cnt
            elif fam == "conb":
                conb += cnt
            elif fam.startswith(("buf", "inv", "clkbuf", "clkinv", "dly")):
                buf_inv += cnt
            elif fam.startswith(("mux",)):
                mux += cnt
            elif fam.startswith(("xor", "xnor")):
                xor_xnor += cnt
            elif fam.startswith(("fa", "ha", "maj")):
                arith += cnt
            elif fam.startswith(("a2", "a3", "a4", "o2", "o3", "o4")):
                aoi_oai += cnt
            elif fam.startswith(("and", "or", "nand", "nor")):
                simple += cnt
        total_cells = sd.get("num_cells", 0)
        out.update({
            "nl_flops": flops,
            "nl_latches": latches,
            "nl_conb_cells": conb,
            "nl_comb_cells": total_cells - flops - latches - conb,
            "nl_buf_inv_cells": buf_inv,
            "nl_aoi_oai_cells": aoi_oai,
            "nl_xor_xnor_cells": xor_xnor,
            "nl_mux_cells": mux,
            "nl_simple_gate_cells": simple,
            "nl_arith_fa_ha_cells": arith,
            "nl_drive_ge4_cells": drive_ge4,
        })

    if pre_p.exists():
        pd_pre = json.loads(pre_p.read_text()).get("design", {})
        bt = pd_pre.get("num_cells_by_type", {})
        out["nl_pre_cells"] = pd_pre.get("num_cells", 0)
        out["nl_pre_xor_xnor"] = bt.get("$_XOR_", 0) + bt.get("$_XNOR_", 0)
        out["nl_pre_mux"] = bt.get("$_MUX_", 0)

    if nl_p.exists():
        nd = json.loads(nl_p.read_text()).get("modules", {})
        mod = nd.get(top_name) or next(iter(nd.values()), None)
        if mod:
            ports = mod.get("ports", {})
            clk_bits = set()
            for pname, pinfo in ports.items():
                if pinfo.get("direction") == "input" and pname in ("clk", "rst_n"):
                    for b in pinfo.get("bits", []):
                        if isinstance(b, int):
                            clk_bits.add(b)
            bit_driver = {}
            bit_sinks = defaultdict(list)
            cells = mod.get("cells", {})
            comb_cells = []
            for cname, cinfo in cells.items():
                short = cinfo.get("type", "").split("__")[-1]
                is_seq_or_const = short.startswith(("df", "dl", "conb"))
                pdir = cinfo.get("port_directions", {})
                conns = cinfo.get("connections", {})
                in_bits = []
                for pn, blist in conns.items():
                    d = pdir.get(pn, "input")
                    for b in blist:
                        if not isinstance(b, int):
                            continue
                        if d == "output":
                            bit_driver[b] = cname
                        elif pn not in ("CLK", "CLK_N", "GATE", "GATE_N", "RESET_B", "SET_B"):
                            in_bits.append(b)
                            bit_sinks[b].append(cname)
                if not is_seq_or_const:
                    comb_cells.append((cname, in_bits))

            fanouts = [len(sinks) for b, sinks in bit_sinks.items() if b not in clk_bits and len(sinks) > 0]
            out["nl_fanout_mean"] = round(sum(fanouts) / len(fanouts), 3) if fanouts else 0.0
            out["nl_fanout_max"] = max(fanouts) if fanouts else 0

            comb_set = {c for c, _ in comb_cells}
            indeg = {}
            adj = defaultdict(list)
            for c, ins in comb_cells:
                deps = {bit_driver[b] for b in ins if b in bit_driver and bit_driver[b] in comb_set and bit_driver[b] != c}
                indeg[c] = len(deps)
                for dc in deps:
                    adj[dc].append(c)
            q = deque([c for c, d in indeg.items() if d == 0])
            depth = {c: 1 for c in q}
            while q:
                u = q.popleft()
                du = depth[u]
                for v in adj[u]:
                    if depth.get(v, 0) < du + 1:
                        depth[v] = du + 1
                    indeg[v] -= 1
                    if indeg[v] == 0:
                        q.append(v)
            out["nl_logic_depth_est"] = max(depth.values()) if depth else 0

    return out


def compute_rtl_struct_counts(configs: list[tuple[int, int, int, int, int]]) -> dict[str, dict]:
    """
    Run unflattened Yosys structural stat once per unique (WIDTH, ADDER_ARCH,
    MUL_ARCH, PIPELINE, LOW_POWER) to record elaborated adder & multiplier
    submodule cell counts before ABC flattening. Cached in data/struct_counts_cache.json.
    """
    cache = json.loads(CACHE_STRUCT_PATH.read_text()) if CACHE_STRUCT_PATH.exists() else {}
    todo = []
    for cfg in sorted(set(configs)):
        key = f"w{cfg[0]}_a{cfg[1]}_m{cfg[2]}_p{cfg[3]}_lp{cfg[4]}"
        if key not in cache:
            todo.append((key, cfg))

    if todo:
        tmp_dir = ROOT / "physical" / "_sweep_tmp"
        tmp_dir.mkdir(parents=True, exist_ok=True)
        srcs = " ".join(RTL_SRCS)
        helper_py = tmp_dir / "struct_helper.py"
        spec = []
        for key, (w, a, m, p, lp) in todo:
            sjson = tmp_dir / f"st_{key}.json"
            defs = f"-DSWEEP_WIDTH={w} -DSWEEP_ADDER={a} -DSWEEP_MUL={m} -DSWEEP_PIPE={p} -DSWEEP_LP={lp}"
            ys = (
                f"read_verilog -Irtl {defs} {srcs}; "
                f"hierarchy -top alu_sweep_top; proc; opt -fast; techmap; opt -fast; "
                f"tee -q -o {sjson} stat -json"
            )
            spec.append({"key": key, "ys": ys, "sjson": str(sjson)})

        helper_py.write_text(
            "import json, subprocess\n"
            f"spec = {json.dumps(spec)}\n"
            "for it in spec:\n"
            "    subprocess.run(['yosys', '-q', '-p', it['ys']], check=True)\n"
        )
        subprocess.run(host_nix_cmd(f"python3 {helper_py}"), cwd=str(ROOT), check=True)
        helper_py.unlink(missing_ok=True)

        for item in spec:
            key = item["key"]
            sp = Path(item["sjson"])
            adder_cells = 0
            mul_cells = 0
            shifter_cells = 0
            if sp.exists():
                mods = json.loads(sp.read_text()).get("modules", {})
                # hierarchy count from alu_top -> submodules: count cells per module type * instances
                # Notice alu_top lists module cell types referencing submodule names!
                inst_mults = defaultdict(int)
                for mname, minfo in mods.items():
                    if "alu_top" in mname:
                        for ct, cnt in minfo.get("num_cells_by_type", {}).items():
                            inst_mults[ct] += cnt
                for mname, minfo in mods.items():
                    nc = int(minfo.get("num_cells", 0))
                    # Clean name e.g. \adder_cla or $paramod...\mul_wallace
                    mult = max(1, inst_mults.get(mname, 1)) if ("$" in mname or "\\" in mname) else 1
                    low = mname.lower()
                    if any(k in low for k in ("adder_ripple", "adder_cla", "adder_csel", "adder_kogge", "adder_brent")):
                        adder_cells += nc * mult
                    elif any(k in low for k in ("mul_array", "mul_wallace", "mul_booth")):
                        mul_cells += nc * mult
                    elif "alu_barrel_shifter" in low:
                        shifter_cells += nc * mult
                sp.unlink(missing_ok=True)
            cache[key] = {
                "struct_adder_cells": adder_cells,
                "struct_mul_cells": mul_cells,
                "struct_shifter_cells": shifter_cells,
            }

        CACHE_STRUCT_PATH.parent.mkdir(parents=True, exist_ok=True)
        CACHE_STRUCT_PATH.write_text(json.dumps(cache, indent=2, sort_keys=True))

    return cache


def parse_vcd_toggles(vcd_path: Path, clk_period_ns: float = 10.0) -> dict:
    """Count total bit transitions inside VCD and normalized activity statistics."""
    if not vcd_path.exists():
        return {}
    n_vars = 0
    in_defs = True
    sim_time = 0
    toggles = 0
    val_map = {}
    with vcd_path.open("r", errors="ignore") as f:
        for line in f:
            s = line.strip()
            if not s:
                continue
            if in_defs:
                if s.startswith("$var"):
                    if len(s.split()) >= 4:
                        n_vars += 1
                elif s.startswith("$enddefinitions"):
                    in_defs = False
                continue
            c = s[0]
            if c == "#":
                sim_time = int(s[1:])
            elif c in ("0", "1", "x", "X", "z", "Z"):
                sym = s[1:]
                prev = val_map.get(sym)
                if prev is not None and prev != c:
                    toggles += 1
                val_map[sym] = c
            elif c in ("b", "B"):
                sp = s.find(" ")
                if sp > 1:
                    val = s[1:sp]
                    sym = s[sp + 1:]
                    prev = val_map.get(sym)
                    if prev is not None and prev != val:
                        if len(prev) == len(val):
                            toggles += sum(a != b for a, b in zip(prev, val))
                        else:
                            toggles += 1
                    val_map[sym] = val

    sim_ns = round(sim_time / 1000.0, 3) if sim_time else 0.0
    cycles = (sim_ns / clk_period_ns) if (sim_ns > 0 and clk_period_ns > 0) else 0.0
    rate = round(toggles / sim_ns, 3) if sim_ns > 0 else 0.0
    act_factor = round(toggles / (n_vars * cycles), 5) if (n_vars > 0 and cycles > 0) else 0.0
    return {
        "vcd_nets_tracked": n_vars,
        "vcd_sim_time_ns": sim_ns,
        "vcd_toggle_count": toggles,
        "vcd_toggle_rate_per_ns": rate,
        "vcd_activity_factor": act_factor,
    }
