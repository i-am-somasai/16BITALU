#!/usr/bin/env python3
"""Unified Verification Runner (lint, formal, exhaustive 8-bit, 100k+ per arch, cocotb)."""
import argparse
import os
import re
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SIM_DIR = ROOT / "sim"
OSS_BIN = Path(os.environ.get("OSS_PATH", str(Path.home() / "oss-cad-suite" / "bin")))
VENV_BIN = ROOT / ".venv" / "bin"


def build_env() -> dict:
    env = os.environ.copy()
    extra = []
    if VENV_BIN.exists():
        extra.append(str(VENV_BIN))
    if OSS_BIN.exists():
        extra.append(str(OSS_BIN))
    if extra:
        env["PATH"] = os.pathsep.join(extra) + os.pathsep + env.get("PATH", "")
    return env


def run_cmd(cmd, cwd=ROOT, env=None, capture=True):
    t0 = time.time()
    proc = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env or build_env(),
        text=True,
        capture_output=capture,
    )
    dt = time.time() - t0
    if proc.returncode != 0:
        if capture:
            print(proc.stdout)
            print(proc.stderr, file=sys.stderr)
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}")
    return proc.stdout + proc.stderr, dt


def rtl_sources():
    adders = sorted((ROOT / "rtl" / "adders").glob("*.v"))
    muls = sorted((ROOT / "rtl" / "multipliers").glob("*.v"))
    core = [
        ROOT / "rtl" / "alu_barrel_shifter.v",
        ROOT / "rtl" / "alu_icg.v",
        ROOT / "rtl" / "alu_result_mux.v",
        ROOT / "rtl" / "alu_top.v",
    ]
    return [str(p.relative_to(ROOT)) for p in (*adders, *muls, *core)]


def run_lint(env):
    print("[1/5] Running Verilator --lint-only -Wall across wrappers & parameter sweeps...")
    wrappers = sorted((ROOT / "rtl" / "wrappers").glob("*.v"))
    inc = ["-Irtl", "-Irtl/adders", "-Irtl/multipliers", "-y", "rtl", "-y", "rtl/adders", "-y", "rtl/multipliers"]
    for w in wrappers:
        run_cmd(["verilator", "--lint-only", "-Wall", *inc, str(w.relative_to(ROOT))], env=env)
    for width in (8, 16, 24, 32):
        for pipe in (0, 1):
            for lp in (0, 1):
                run_cmd(
                    ["verilator", "--lint-only", "-Wall", *inc, f"-GWIDTH={width}", f"-GPIPELINE={pipe}", f"-GLOW_POWER={lp}", "rtl/alu_top.v"],
                    env=env,
                )
    print(f"  PASS: {len(wrappers)} wrappers + 16 alu_top parameter combos lint-clean")
    return f"Lint: PASS ({len(wrappers)} wrappers + 16 parameter combos)"


def run_formal(env):
    print("[2/5] Running SymbiYosys formal equivalence across all 5 adders...")
    out, dt = run_cmd(["sby", "-f", "tb/formal/equiv_adders.sby", "-d", "sim/equiv_adders"], env=env)
    assert "DONE (PASS, rc=0)" in out, out
    print(f"  PASS: SymbiYosys k-induction proof passed in {dt:.2f}s")
    return f"Formal (equiv_adders): PASS ({dt:.2f}s)"


def run_exhaustive8(env):
    print("[3/5] Running 8-bit exhaustive simulation (5 adders + 3 multipliers signed/unsigned)...")
    srcs = [str(p.relative_to(ROOT)) for p in sorted((ROOT / "rtl" / "adders").glob("*.v"))]
    srcs += [str(p.relative_to(ROOT)) for p in sorted((ROOT / "rtl" / "multipliers").glob("*.v"))]
    run_cmd(["iverilog", "-g2005", "-Irtl", "-o", "sim/ex8.vvp", "tb/tb_alu_exhaustive8.v", *srcs], env=env)
    out, dt = run_cmd(["vvp", "sim/ex8.vvp"], env=env)
    m = re.search(r"EXHAUSTIVE 8-BIT CHECK:\s+(\d+)\s+unit evaluations PASS,\s+(\d+)\s+FAIL", out)
    if not m or int(m.group(2)) != 0:
        raise RuntimeError(f"Exhaustive 8-bit failed:\n{out}")
    cnt = int(m.group(1))
    print(f"  PASS: {cnt:,} exhaustive 8-bit evaluations in {dt:.2f}s")
    return cnt, f"Exhaustive 8-bit: PASS ({cnt:,} evals, 0 FAIL)"


def run_selfcheck_matrix(env, num_random=100000):
    print(f"[4/5] Running Verilator self-checking regression ({num_random:,} random vectors/config)...")
    configs = [
        ("ripple_16",    16, 0, 0, 0, 0),
        ("cla_16",       16, 1, 0, 0, 0),
        ("csel_16",      16, 2, 0, 0, 0),
        ("ks_16",        16, 3, 0, 0, 0),
        ("bk_16",        16, 4, 0, 0, 0),
        ("mul_array_16", 16, 1, 1, 0, 0),
        ("mul_wal_16",   16, 3, 2, 0, 0),
        ("mul_booth_16", 16, 3, 3, 0, 0),
        ("lp_16",        16, 1, 2, 0, 1),
        ("pipe_16",      16, 3, 2, 1, 0),
        ("pipe_lp_8",     8, 4, 3, 1, 1),
        ("pipe_24",      24, 1, 2, 1, 0),
        ("ks_booth_32",  32, 3, 3, 0, 0),
    ]
    srcs = rtl_sources()
    total_pass = 0
    total_fail = 0
    summaries = []

    for name, w, add_a, mul_a, pipe, lp in configs:
        mdir = f"sim/obj_{name}"
        run_cmd(
            [
                "verilator", "--binary", "-j", "4", "-Wno-fatal", "-Irtl",
                "--top-module", "tb_alu_selfcheck", "--Mdir", mdir,
                f"-GWIDTH={w}", f"-GADDER_ARCH={add_a}", f"-GMUL_ARCH={mul_a}",
                f"-GPIPELINE={pipe}", f"-GLOW_POWER={lp}", f"-GNUM_RANDOM={num_random}",
                "tb/tb_alu_selfcheck.v", *srcs,
            ],
            env=env,
        )
        out, dt = run_cmd([str(ROOT / mdir / "Vtb_alu_selfcheck")], env=env)
        m = re.search(r"Vectors Checked\s*:\s*(\d+)\s+PASS,\s*(\d+)\s+FAIL", out)
        if not m or int(m.group(2)) != 0 or "STATUS: PASS" not in out:
            raise RuntimeError(f"Config {name} failed:\n{out}")
        p_cnt = int(m.group(1))
        total_pass += p_cnt
        total_fail += int(m.group(2))
        print(f"  PASS {name:14s}: {p_cnt:,} vectors, 0 FAIL ({dt:.2f}s)")
        summaries.append((name, p_cnt, out))

    return total_pass, total_fail, summaries


def run_cocotb(env):
    print("[5/5] Running cocotb golden-model verification on wrappers...")
    cocotb_cases = [
        ("alu16_ripple_top", "0", "2"),
        ("alu16_mul_top",    "1", "2"),
        ("alu16_lp_top",     "1", "2"),
        ("alu16_pipe_top",   "1", "3"),
    ]
    lines = []
    for top, has_mul, lat in cocotb_cases:
        cenv = env.copy()
        cenv["ALU_HAS_MUL"] = has_mul
        cenv["ALU_LATENCY"] = lat
        run_cmd(["make", "-C", "tb/cocotb", "clean", f"TOPLEVEL={top}"], env=cenv)
        out, dt = run_cmd(["make", "-C", "tb/cocotb", f"TOPLEVEL={top}"], env=cenv)
        if "PASS=1 FAIL=0" not in out:
            raise RuntimeError(f"cocotb {top} failed:\n{out}")
        print(f"  PASS cocotb {top:18s} ({dt:.2f}s)")
        lines.append(f"cocotb {top}: PASS ({dt:.2f}s)")
    return lines


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--num-random", type=int, default=100000)
    parser.add_argument("--skip-cocotb", action="store_true")
    args = parser.parse_args()

    SIM_DIR.mkdir(exist_ok=True)
    env = build_env()

    t_start = time.time()
    lint_msg = run_lint(env)
    formal_msg = run_formal(env)
    ex8_cnt, ex8_msg = run_exhaustive8(env)
    total_pass, total_fail, summaries = run_selfcheck_matrix(env, num_random=args.num_random)
    cocotb_msgs = [] if args.skip_cocotb else run_cocotb(env)
    elapsed = time.time() - t_start

    report_path = SIM_DIR / "verification_report.txt"
    with open(report_path, "w") as f:
        f.write("16BITALU Functional Verification Summary\n")
        f.write("=====================================\n")
        f.write(f"{lint_msg}\n{formal_msg}\n{ex8_msg}\n")
        for line in cocotb_msgs:
            f.write(f"{line}\n")
        f.write(f"\nSelf-check matrix: {len(summaries)} configs, {total_pass:,} PASS, {total_fail} FAIL\n")
        f.write(f"Total elapsed: {elapsed:.2f}s\n\n")
        f.write("Sample detailed coverage (mul_wal_16):\n")
        for name, _, out in summaries:
            if name == "mul_wal_16":
                f.write(out + "\n")

    print("\n================================================================")
    print(f"VERIFICATION COMPLETE in {elapsed:.2f}s")
    print(f"  Lint           : PASS")
    print(f"  Formal (SBY)   : PASS")
    print(f"  Exhaustive 8b  : {ex8_cnt:,} evaluations PASS, 0 FAIL")
    print(f"  Self-Check     : {len(summaries)} configs, {total_pass:,} vectors PASS, {total_fail} FAIL")
    print(f"  Cocotb         : {len(cocotb_msgs)} wrappers PASS")
    print(f"  Report saved   : {report_path.relative_to(ROOT)}")
    print("  OVERALL STATUS : PASS")
    print("================================================================")


if __name__ == "__main__":
    main()
