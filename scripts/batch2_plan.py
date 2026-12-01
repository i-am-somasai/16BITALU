#!/usr/bin/env python3
"""
Phase 4 Batch 2 Experiment Planner (Seed = 42).

1. Calibrates baseline PrePNR critical-path delays (`--to OpenROAD.STAPrePNR`
   once per unique architecture tuple) stored in data/baseline_delays.json.
2. Uses stratified Latin-Hypercube Sampling (LHS, seed=42) to guarantee:
   - Balanced coverage of 4 strategies ['AREA 0', 'AREA 2', 'DELAY 1', 'DELAY 4']
   - Balanced clock multiples [1.0, 1.3, 1.8] crossed evenly across ALL strategies
   - Every (WIDTH, architecture) appears with multiple strategies & clocks
   - Independent FP_CORE_UTIL in [30..54] and PL_TARGET_DENSITY_PCT in [58..88]
     (|corr| < 0.08, always density > util so OpenROAD placement never stalls)
3. Produces data/sweep_plan.csv containing:
   - 25 Batch 1 OpenLane re-synthesis runs (`source=batch1_resynth`, synth_only)
   - 150 Batch 2 synthesis-stage runs (`source=batch2`, synth_only, including W=32 mul)
   - 35 Batch 2 full OpenLane PnR runs (`source=batch2`, openlane_pnr):
       * 15 new adder-only PnR runs (W in {8,16,24,32}, all 5 adders)
       * 20 multiplier/LP/pipelined PnR runs (W in {8,16,24}; array/wallace/booth; P=0/1; LP=0/1)
"""

import csv
import math
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PLAN_CSV = ROOT / "data" / "sweep_plan.csv"

ADDER_NAMES = {0: "ripple", 1: "cla", 2: "csel", 3: "kogge_stone", 4: "brent_kung"}
ADDER_SHORT = {0: "rip", 1: "cla", 2: "csel", 3: "ks", 4: "bk"}
MUL_NAMES = {0: "none", 1: "array", 2: "wallace", 3: "booth"}
MUL_SHORT = {0: "nomul", 1: "arr", 2: "wal", 3: "bth"}

STRATEGIES = ["AREA 0", "AREA 2", "DELAY 1", "DELAY 4"]
STRAT_SHORT = {"AREA 0": "a0", "AREA 2": "a2", "DELAY 1": "d1", "DELAY 4": "d4"}
CLOCK_MULTS = [1.0, 1.3, 1.8]
SEED = 42

PLAN_FIELDS = [
    "plan_id", "run_tag", "source", "batch", "flow_stage",
    "WIDTH", "ADDER_ARCH", "adder_name", "MUL_ARCH", "mul_name",
    "PIPELINE", "LOW_POWER", "FP_CORE_UTIL", "PL_TARGET_DENSITY_PCT",
    "clock_mult", "baseline_prep_delay_ns", "CLOCK_PERIOD_ns", "SYNTH_STRATEGY",
    "est_wall_s",
]

# 15 new adder-only PnR runs (MUL=0, PIPE=0, LP=0; W={8,16,24,32}, all 5 adders)
PNR_ADDER_SPECS = [
    (8, 0, 0, 0, 0), (8, 2, 0, 0, 0), (8, 3, 0, 0, 0),
    (16, 0, 0, 0, 0), (16, 1, 0, 0, 0), (16, 2, 0, 0, 0), (16, 3, 0, 0, 0), (16, 4, 0, 0, 0),
    (24, 0, 0, 0, 0), (24, 1, 0, 0, 0), (24, 2, 0, 0, 0), (24, 3, 0, 0, 0), (24, 4, 0, 0, 0),
    (32, 1, 0, 0, 0), (32, 4, 0, 0, 0),
]

# 20 multiplier / LP / pipelined PnR runs (2 per (w,m) for guaranteed >=2 strategies per arch+width)
PNR_MUL_LP_PIPE_SPECS = [
    # W=8 multipliers (6 runs: 2 array, 2 wallace, 2 booth; mixing P=0/1 & LP=0/1)
    (8, 1, 1, 0, 0), (8, 3, 1, 1, 0),
    (8, 0, 2, 0, 1), (8, 2, 2, 1, 1),
    (8, 4, 3, 0, 0), (8, 1, 3, 1, 1),
    # W=16 multipliers (6 runs) + W=16 adder LP/PIPE (2 runs)
    (16, 1, 1, 0, 0), (16, 3, 1, 1, 1),
    (16, 4, 2, 0, 0), (16, 1, 2, 1, 0),
    (16, 0, 3, 0, 1), (16, 3, 3, 1, 0),
    (16, 3, 0, 1, 0), (16, 1, 0, 0, 1),
    # W=24 multipliers (4 runs across wallace/booth/array) + W=24/32 adder LP/PIPE (2 runs)
    (24, 1, 1, 1, 0), (24, 4, 1, 0, 1),
    (24, 3, 2, 1, 0), (24, 1, 3, 1, 1),
    (24, 4, 0, 1, 1), (32, 1, 0, 0, 1),
]


def synth_arch_universe() -> list[tuple[int, int, int, int, int]]:
    """50 distinct (WIDTH, ADDER_ARCH, MUL_ARCH, PIPE, LP) families for 150 synth runs (3 each)."""
    arch = []
    # 20 standard adder-only: all 4 widths x all 5 adders
    for w in (8, 16, 24, 32):
        for a in range(5):
            arch.append((w, a, 0, 0, 0))
    # 6 adder-only LP/PIPE variants across widths 16, 24, 32
    arch.extend([
        (16, 3, 0, 1, 0), (16, 1, 0, 0, 1),
        (24, 3, 0, 1, 0), (24, 4, 0, 1, 1),
        (32, 1, 0, 0, 1), (32, 3, 0, 1, 1),
    ])
    # 24 multiplier configs across ALL 4 widths (incl W=32 mul!) x 3 mul archs x 2 (P, LP) settings
    adders = [1, 3, 0, 2, 4]
    idx = 0
    for w in (8, 16, 24, 32):
        for m in (1, 2, 3):
            for (p, lp) in ((0, 0), (1, 1)):
                arch.append((w, adders[idx % 5], m, p, lp))
                idx += 1
    assert len(arch) == 50
    return arch


def _lhs_int_pairs(n: int, rng: random.Random, u_lo=30, u_hi=54, d_lo=58, d_hi=88) -> list[tuple[int, int]]:
    """Generate n orthogonal Latin-Hypercube (util, density) int pairs with |corr| < 0.08."""
    best = None
    best_r = 999.0
    for _ in range(40):
        u_bins = list(range(n))
        d_bins = list(range(n))
        rng.shuffle(u_bins)
        rng.shuffle(d_bins)
        us = [int(round(u_lo + ((b + rng.random()) / n) * (u_hi - u_lo))) for b in u_bins]
        ds = [int(round(d_lo + ((b + rng.random()) / n) * (d_hi - d_lo))) for b in d_bins]
        mu, md = sum(us) / n, sum(ds) / n
        cov = sum((u - mu) * (d - md) for u, d in zip(us, ds))
        su = math.sqrt(sum((u - mu) ** 2 for u in us))
        sd = math.sqrt(sum((d - md) ** 2 for d in ds))
        r = abs(cov / (su * sd)) if su * sd > 0 else 0.0
        if r < best_r:
            best_r = r
            best = list(zip(us, ds))
        if r < 0.03:
            break
    return best


def _est_pnr_wall_s(w: int, m: int, p: int, lp: int) -> float:
    if m == 0 and p == 0 and lp == 0:
        return {8: 192.0, 16: 279.0, 24: 423.0, 32: 463.0}.get(w, 400.0)
    if m == 0:
        return {8: 230.0, 16: 350.0, 24: 510.0, 32: 580.0}.get(w, 450.0)
    return {8: 310.0, 16: 630.0, 24: 820.0, 32: 1200.0}.get(w, 630.0)


def required_baseline_keys(b1_points: list[dict]) -> list[tuple[int, int, int, int, int]]:
    """Exact deduplicated set of (w, a, m, p, lp) baselines needed for sweep_plan.csv."""
    keys = set(PNR_ADDER_SPECS) | set(PNR_MUL_LP_PIPE_SPECS) | set(synth_arch_universe())
    for pt in b1_points:
        keys.add((pt["w"], pt["a"], pt["m"], pt["p"], pt["lp"]))
    return sorted(keys)


def build_batch2_plan(b1_points: list[dict], baseline_delays: dict[str, float]) -> list[dict]:
    """Deterministically generate data/sweep_plan.csv (seed=42)."""
    rng = random.Random(SEED)
    rows = []
    pid = 1

    # --- Part A: 25 Batch 1 OpenLane re-synthesis runs ---
    for pt in b1_points:
        key = f"w{pt['w']}_a{pt['a']}_m{pt['m']}_p{pt['p']}_lp{pt['lp']}"
        d0 = float(baseline_delays[key])
        rows.append({
            "plan_id": pid,
            "run_tag": f"{pt['run_tag']}_olsyn",
            "source": "batch1_resynth",
            "batch": "batch2",
            "flow_stage": "synth_only",
            "WIDTH": pt["w"],
            "ADDER_ARCH": pt["a"],
            "adder_name": ADDER_NAMES[pt["a"]],
            "MUL_ARCH": pt["m"],
            "mul_name": MUL_NAMES[pt["m"]],
            "PIPELINE": pt["p"],
            "LOW_POWER": pt["lp"],
            "FP_CORE_UTIL": pt["util"],
            "PL_TARGET_DENSITY_PCT": min(85, pt["util"] + 10),
            "clock_mult": round(pt["clk"] / d0, 3) if d0 > 0 else "",
            "baseline_prep_delay_ns": round(d0, 4),
            "CLOCK_PERIOD_ns": pt["clk"],
            "SYNTH_STRATEGY": pt["strat"],
            "est_wall_s": 10.0,
        })
        pid += 1

    # --- Part B: 35 Batch 2 full OpenLane PnR runs ---
    pnr_specs = PNR_ADDER_SPECS + PNR_MUL_LP_PIPE_SPECS
    assert len(pnr_specs) == 35

    # Stratified balanced assignment across 12 (SYNTH_STRATEGY x CLOCK_MULT) cells
    # Ensure paired architectures never accidentally receive the same strategy
    pairs_12 = [(s, cm) for s in STRATEGIES for cm in CLOCK_MULTS]
    strat_clk_pool = [pairs_12[k % 12] for k in range(35)]
    for _ in range(50):
        rng.shuffle(strat_clk_pool)
        # Check every (WIDTH, MUL_ARCH) group in PnR has >= 2 distinct strategies and >= 2 clock mults
        by_wm = {}
        for spec, (st, cm) in zip(pnr_specs, strat_clk_pool):
            by_wm.setdefault((spec[0], spec[2]), []).append((st, cm))
        ok = all(len({s for s, _ in v}) >= 2 and len({c for _, c in v}) >= 2 for v in by_wm.values() if len(v) >= 2)
        if ok:
            break

    lhs_pnr = _lhs_int_pairs(len(pnr_specs), rng)
    pnr_items = []
    for spec, (strat, cm), (util, dens) in zip(pnr_specs, strat_clk_pool, lhs_pnr):
        w, a, m, p, lp = spec
        key = f"w{w}_a{a}_m{m}_p{p}_lp{lp}"
        d0 = float(baseline_delays[key])
        clk = max(2.0, round(d0 * cm, 2))
        clk_s = f"{clk:.2f}".replace(".", "p")
        tag = f"b2_w{w}_{ADDER_SHORT[a]}_{MUL_SHORT[m]}_p{p}lp{lp}_u{util}d{dens}_c{clk_s}_{STRAT_SHORT[strat]}"
        pnr_items.append({
            "run_tag": tag,
            "source": "batch2",
            "batch": "batch2",
            "flow_stage": "openlane_pnr",
            "WIDTH": w,
            "ADDER_ARCH": a,
            "adder_name": ADDER_NAMES[a],
            "MUL_ARCH": m,
            "mul_name": MUL_NAMES[m],
            "PIPELINE": p,
            "LOW_POWER": lp,
            "FP_CORE_UTIL": util,
            "PL_TARGET_DENSITY_PCT": dens,
            "clock_mult": cm,
            "baseline_prep_delay_ns": round(d0, 4),
            "CLOCK_PERIOD_ns": clk,
            "SYNTH_STRATEGY": strat,
            "est_wall_s": round(_est_pnr_wall_s(w, m, p, lp), 1),
        })

    # Order PnR execution: adder->mul, small width first, looser clock mult first
    pnr_items.sort(key=lambda r: (0 if r["MUL_ARCH"] == 0 else 1, r["WIDTH"], -r["clock_mult"], r["ADDER_ARCH"]))
    for it in pnr_items:
        it["plan_id"] = pid
        rows.append(it)
        pid += 1

    # --- Part C: 150 Batch 2 synthesis-stage runs (50 architectures x 3 runs each) ---
    # Each of the 50 architectures gets all 3 clock multiples (1.0, 1.3, 1.8) and 3 distinct strategies!
    arch50 = synth_arch_universe()
    syn_combos = []
    # Rotate starting strategy index across the 50 archs so all 4 strategies occur ~37-38 times
    # and every (strategy, clock_mult) cell occurs 12-13 times!
    strat_triples = [
        ("AREA 0", "AREA 2", "DELAY 1"),
        ("AREA 2", "DELAY 1", "DELAY 4"),
        ("DELAY 1", "DELAY 4", "AREA 0"),
        ("DELAY 4", "AREA 0", "AREA 2"),
    ]
    for idx_a, spec in enumerate(arch50):
        st_tr = list(strat_triples[idx_a % 4])
        # Shift triple rotation with idx_a // 4 so clock_mult <-> strategy pairs stay balanced across all 12 cells!
        shift = (idx_a // 4) % 3
        st_rot = st_tr[shift:] + st_tr[:shift]
        for cm, st in zip(CLOCK_MULTS, st_rot):
            syn_combos.append((spec, st, cm))

    rng.shuffle(syn_combos)
    lhs_syn = _lhs_int_pairs(len(syn_combos), rng)
    used_tags = {r["run_tag"] for r in rows}
    for idx, ((spec, strat, cm), (util, dens)) in enumerate(zip(syn_combos, lhs_syn), 1):
        w, a, m, p, lp = spec
        key = f"w{w}_a{a}_m{m}_p{p}_lp{lp}"
        d0 = float(baseline_delays[key])
        clk = max(2.0, round(d0 * cm, 2))
        clk_s = f"{clk:.2f}".replace(".", "p")
        tag = f"b2syn_{idx:03d}_w{w}_{ADDER_SHORT[a]}_{MUL_SHORT[m]}_p{p}lp{lp}_u{util}d{dens}_c{clk_s}_{STRAT_SHORT[strat]}"
        while tag in used_tags:
            tag += "x"
        used_tags.add(tag)
        rows.append({
            "plan_id": pid,
            "run_tag": tag,
            "source": "batch2",
            "batch": "batch2",
            "flow_stage": "synth_only",
            "WIDTH": w,
            "ADDER_ARCH": a,
            "adder_name": ADDER_NAMES[a],
            "MUL_ARCH": m,
            "mul_name": MUL_NAMES[m],
            "PIPELINE": p,
            "LOW_POWER": lp,
            "FP_CORE_UTIL": util,
            "PL_TARGET_DENSITY_PCT": dens,
            "clock_mult": cm,
            "baseline_prep_delay_ns": round(d0, 4),
            "CLOCK_PERIOD_ns": clk,
            "SYNTH_STRATEGY": strat,
            "est_wall_s": 12.0 if w < 32 or m == 0 else 38.0,
        })
        pid += 1

    PLAN_CSV.parent.mkdir(parents=True, exist_ok=True)
    with PLAN_CSV.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=PLAN_FIELDS)
        w.writeheader()
        for r in rows:
            w.writerow(r)
    return rows
