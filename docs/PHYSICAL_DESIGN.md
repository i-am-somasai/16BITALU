# Physical Design (RTL-to-GDS, OpenLane 2 / `sky130A`)

This document details the open-source RTL-to-GDS physical implementation, signoff verification, gate-level simulation (GLS), activity-based power analysis, and physical design closure across six representative 16-bit ALU configurations on SkyWater `sky130A`.

---

## 1. Environment & Toolchain Versions

| Component | Version / Identifier | Notes |
|---|---|---|
| **Flow Orchestrator** | OpenLane `v2.3.10` (`openlane2` flake) | Classic flow (78 stages) |
| **PDK** | `sky130A` (`0fe599b2afb6708d281543108caf8310912f54af`, Volare `2024.08.17`) | `sky130_fd_sc_hd` standard cell library |
| **Synthesis / PnR** | Yosys `0.46`, OpenROAD `edf00dff99` | Delay optimization (`DELAY 1`) |
| **Signoff Timing / Power** | OpenSTA `2.6.0` | TT/SS/FF corner STA + VCD power (`-digits 6`) |
| **DRC / LVS / Layout** | Magic `8.3.489`, Netgen `1.5.278`, KLayout `0.29.4` | Full DRC + LVS + GDS XOR + PNG render |
| **GLS Simulation** | Icarus Verilog `14.0 (devel)` ([`tb/tb_gls.v`](../tb/tb_gls.v)) | Self-checking netlist sim + VCD dump |

---

## 2. Final Signoff PPA Summary (Closed TT GDS)

All six closed 16-bit designs in [`results/`](../results/) passed OpenLane physical verification (`Magic DRC = 0`, `KLayout DRC = 0`, `Netgen LVS = 0`, `Antenna = 0`, `TT WNS >= 0`, `TT Hold WNS >= +0.251 ns`, `TT Max Slew = 0`, `TT Max Cap = 0`) and passed Icarus Verilog gate-level simulation (`0 FAIL`). Clock sweep history across all 27 runs is logged in [`data/raw_runs.csv`](../data/raw_runs.csv) and [`results/fmax_sweep.csv`](../results/fmax_sweep.csv), with compact metadata/logs archived in [`results/run_archive/`](../results/run_archive/).

> **Timing Corner Scope (Important Limitation)**: Timing signoff is **closed at the Typical corner (`nom_tt_025C_1v80`, 25 C / 1.80 V) only**. At the worst Slow-Slow corner (`max_ss_100C_1v60`, 100 C / 1.60 V), all aggressive TT-closed runs carry negative setup WNS (**`-2.73 ns` to `-7.03 ns`**). Headline clock frequencies below report **actual closed frequency (`1000 / Target_Clk_ns`)** first; slack-implied TT frequency (`1000 / (T - WNS_tt)`) is shown in parentheses for reference only. Power values use **GLS VCD activity (`P_vcd`)** as the primary label rather than vectorless defaults.

| Design | Arch | Target Clk (ns) | Closed Freq TT (MHz) | Slack-Implied TT (MHz) | TT WNS (ns) | Max SS WNS (ns) | Cell Area (um^2) | Cells | Wire (um) | Worst IR (mV) | VCD Power @Clk (uW) | VCD Power @100MHz (uW) | Energy/Op @100MHz (pJ) | GLS Pass |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `alu16_ripple_top` | `ripple_none` | 6.13 | **163.13** | (205.25) | +1.2580 | -3.2106 | 13,470.4 | 1,730 | 43,914 | 2.14 | 3,014.749 | **1,848.193** | 18.482 | 12087 / 12087* |
| `alu16_cla_top` | `cla_none` | 5.22 | **191.57** | (226.58) | +0.8065 | -3.3420 | 17,874.6 | 2,238 | 61,403 | 0.90 | 4,431.247 | **2,313.403** | 23.134 | 1087 / 1087 |
| `alu16_ks_top` | `kogge_stone_none` | 5.58 | **179.21** | (207.25) | +0.7550 | -3.6608 | 22,628.0 | 3,813 | 77,673 | 1.08 | 4,786.359 | **2,671.091** | 26.711 | 1087 / 1087 |
| `alu16_lp_top` | `cla_wallace_lp` | 7.87 | **127.06** | (131.55) | +0.2683 | -7.0289 | 51,380.5 | 8,135 | 201,803 | 1.58 | 5,230.134 | **4,116.320** | 41.163 | 1087 / 1087 |
| `alu16_mul_top` | `kogge_stone_wallace` | 9.00 | **111.11** | (144.32) | +2.0712 | -4.3308 | 45,611.2 | 7,046 | 155,393 | 0.54 | 6,271.167 | **5,644.156** | 56.442 | 1087 / 1087 |
| `alu16_pipe_top` | `kogge_stone_wallace_pipe2` | 5.45 | **183.49** | (236.91) | +1.2290 | -2.7267 | 45,065.7 | 7,098 | 156,799 | 2.53 | 11,708.500 | **6,381.870** | 63.819 | 12088 / 12088* |

*\*Note: All 6 designs passed default 1,087/1,088-vector GLS at both closed clock and 100 MHz (`results/ppa_summary.csv`); additionally, `alu16_ripple_top` (`12,087/12,087 PASS`) and `alu16_pipe_top` (`12,088/12,088 PASS`) passed extended 12,000-random-vector GLS (`results/long_gls_summary.json`).*

> **Register-to-Register & SS Hold Note**: Register-to-register hold (`timing__hold_r2r_vio__count`) is **`0` across all reported corners** (`timing__hold_r2r__ws >= +0.103 ns`), and `nom_tt_025C_1v80` (`+0.251` to `+0.418 ns`) / `min_ff_n40C_1v95` (`+0.103` to `+0.157 ns`) have `0` hold violations. On `alu16_lp_top` (`-0.078 ns`, 18 paths) and `alu16_pipe_top` (`-0.163 ns`, 24 paths), negative hold occurs solely on primary-input boundary paths at `max_ss_100C_1v60` due to deeper clock-tree latency (ICG branches / 5-level H-tree) against the fixed `20% * clk` SDC input delay. Note also that relaxed `12.0 ns` runs (`alu16_cla_top_clk12.0`, `alu16_ks_top_clk12.0`) closed even at `max_ss_100C_1v60` (`+0.851 ns` and `+0.259 ns` respectively).

---

## 3. Architectural Trade-Offs & Deep-Dive Root-Cause Analysis

### 3.1 Why `alu16_ripple_top` (205 MHz implied / 163.13 MHz closed) Nearly Tied `alu16_ks_top` (207 MHz implied / 179.21 MHz closed)

Neither `adder_ripple.v` nor `adder_kogge_stone.v` uses Verilog's `+` operator — both are purely structural (`gen_fa` full-adder chain vs. 4-stage parallel-prefix tree). When synthesized **standalone** via Yosys + `abc -D 1000`, the raw architectural speed hierarchy holds cleanly:

| Standalone 16-bit Adder | Cells | Area (um^2) | Yosys/OpenSTA Arrival (ns) | Ratio vs Kogge-Stone |
|---|---:|---:|---:|---:|
| `adder_kogge_stone` | 90 | 576.80 | **2.3754** | 1.00x (fastest) |
| `adder_brent_kung` | 82 | 515.49 | **2.7334** | 1.15x |
| `adder_csel` | 95 | 590.57 | **2.8053** | 1.18x |
| `adder_cla` | 67 | 474.20 | **4.4317** | 1.87x |
| `adder_ripple` | 48 | 440.42 | **6.1842** | 2.60x (slowest) |

Yet in full-ALU OpenLane PnR, `alu16_ripple_top` (`5.028 ns` post-PnR data arrival) nearly matched `alu16_ks_top` (`5.047 ns`), while `alu16_cla_top` closed fastest at `5.22 ns` (`191.57 MHz`, `4.562 ns` arrival). Post-synthesis and post-PnR path inspection revealed **three concrete causes**:

1. **Cross-Boundary AIG Restructuring During OpenLane Flattening (`SYNTH_STRATEGY = DELAY 1`)**: OpenLane flattens the hierarchy (`06-yosys-synthesis`) before running `abc -D`. Flattening allows ABC's AIG balancing/rewriting to collapse `adder_ripple`'s explicit `g_i | (p_i & c_i)` ripple carry chain across surrounding ALU muxes into shallow AOI/OAI tree stages — bringing pre-PnR `alu16_ripple_base` (`4.851 ns` at `12.0 ns`) far below standalone unflattened `adder_ripple` (`6.184 ns`).
2. **Shared Decode -> Result MUX -> Parity Critical Path Inside `alu_top`**: Across all three adder-only ALUs (`sta_nom_tt_max.rpt`), the worst critical path does **not** terminate on an adder sum bit alone — it runs from registered `op_q` (`u_core.gen_pipe0.u_mux.opcode[*]`: `_1901_` in Ripple, `_2489_` in CLA, `_2724_` in KS) through operand prep, the 28-opcode result multiplexer, and the 16-bit XOR reduction tree driving **`flags[4]` (Parity, `~^result`)** (`_1863_` in Ripple, `_2455_` in CLA, `_2689_` in KS). That shared control/mux/parity floor (`~3.5–4.0 ns`) compresses architectural differences at 16 bits.
3. **Kogge-Stone Aggressive Heuristic Diode Bloat & Conservative Clock Stop**: `alu16_ks_top_clk5p58` had `RUN_HEURISTIC_DIODE_INSERTION = true` without raising `HEURISTIC_ANTENNA_THRESHOLD` (default `90`), injecting **`1,430` antenna diodes** (`3,813` cells vs `2,142` at `12.0 ns`, compared to only `2` diodes in CLA and `0` in Ripple). This grew KS wirelength to `77,673 um` (`+26.5%` over CLA's `61,403 um`), increased `clkbuf_0_clk` load (`0.157 pF` vs `0.097 pF`), and inserted a `+0.226 ns` `rebuffer173` delay cell on the critical path. Moreover, `alu16_ks_top` stopped sweeping at `5.58 ns` with `+0.755 ns` TT slack (`179.21 MHz` closed vs Ripple's `163.13 MHz`). For sweep runs, `HEURISTIC_ANTENNA_THRESHOLD: 130` with `GPL/DPL_CELL_PADDING: 1` is standardized across all configs so diode bloat does not mask true architectural PPA trends.

### 3.2 Pipelining Gain (`alu16_mul_top` vs `alu16_pipe_top`, Closed Clocks)
- Using **actual closed clock frequencies**, inserting the Stage-1/Stage-2 register boundary increases frequency from **`111.11 MHz` (`9.00 ns`) to `183.49 MHz` (`5.45 ns`) — a `+65.1%` throughput gain** (`+64.2%` on slack-implied fmax), at slightly smaller stdcell area (`45,065.7` vs `45,611.2 um^2`) because buffers can be downsized once paths are split.
- At fixed `100 MHz` (`10.0 ns`) under identical GLS stimulus, adding the pipeline registers raises energy per operation from `56.442 pJ` to `63.819 pJ` (`+13.1%`) due to `198` vs `77` clocked flip-flops.

### 3.3 Vectorless vs. GLS VCD Power & Iso-Frequency Low-Power Study
OpenSTA vectorless estimation (`0.2` uniform toggle assumption) severely misjudges dynamic power across architectures — predicting `1,660.0 uW` for `alu16_lp_top` (`3.15x` below its closed-clock VCD power of `5,230.1 uW` and **falsely** appearing lower than un-gated `alu16_ripple_top`!). Accordingly, **GLS VCD OpenSTA power (`P_vcd`) is used as the primary power label throughout this project**.

Evaluating all six closed layouts at a **fixed `100 MHz` (`10.0 ns`)** using identical `tb/tb_gls.v` mixed stimulus (`75%` active, `25%` idle):
- Multiplier-less ALUs range from **`1,848.19 uW` (`18.48 pJ/op`, Ripple)** to **`2,671.09 uW` (`26.71 pJ/op`, KS)** (`+44.5%` switching/cell cost for prefix wiring & diodes).
- At `100 MHz`, `alu16_lp_top` (`cla + wallace + lp`) shows `-27.1%` lower total power than `alu16_mul_top` (`kogge_stone + wallace`, no gating) (`4,116.32 uW` / `41.16 pJ/op` vs `5,644.16 uW` / `56.44 pJ/op`) at `+12.6%` higher stdcell area (`51,380.5` vs `45,611.2 um^2`); note that this comparison mixes the CLA vs. Kogge-Stone adder change with clock gating.

Under an additional active-vs-idle `100 MHz` comparison (`results/lp_power_comparison.csv`, toggling `a, b, opcode` even when `en=0`):

| Design (`100 MHz`) | Workload | Sequential (uW) | Combinational (uW) | Clock (uW) | Total Power (uW) | LP Savings vs `alu16_mul_top` |
|---|---|---:|---:|---:|---:|---:|
| `alu16_mul_top` | 75% Active / 25% Idle | 436.947 | 4,960.670 | 333.080 | **5,730.699** | baseline |
| `alu16_lp_top` | 75% Active / 25% Idle | 355.166 | 3,357.363 | 449.659 | **4,162.187** | **-27.4% total** |
| `alu16_mul_top` | 20% Active / 80% Idle | 353.260 | 1,674.452 | 333.084 | **2,360.795** | baseline |
| `alu16_lp_top` | 20% Active / 80% Idle | **131.117** | 1,388.766 | **203.986** | **1,723.868** | **-27.0% total (-62.9% seq, -38.8% clk)** |

*(Single `sky130_fd_sc_hd__dlclkp_1` ICG clock power drops `-54.6%` between 75% and 20% active workloads, whereas ungated `alu16_mul_top` clock power stays fixed at `333.1 uW`.)*

---

## 4. Physical Design Issues Encountered & Resolved

1. **Multiplier High-Fanout `max_cap` & Slew (`alu16_lp_top`, `alu16_mul_top`, `alu16_pipe_top`)**: Fixed via `SYNTH_MAX_FANOUT: 8`, `MAX_FANOUT_CONSTRAINT: 8`, `DESIGN_REPAIR_MAX_CAP_PCT: 28`, and `DESIGN_REPAIR_MAX_SLEW_PCT: 28`.
2. **Antenna Violations vs. Diode Bloat (`alu16_lp_top`)**: `alu16_lp_top_clk10.5` hit `5` antennas without heuristic diodes, while default threshold (`90`/`105`) spammed `~2,966` diodes. Setting `FP_CORE_UTIL: 40`, `PL_TARGET_DENSITY_PCT: 50`, `GPL/DPL_CELL_PADDING: 1`, `HEURISTIC_ANTENNA_THRESHOLD: 130`, `GRT_ANTENNA_ITERS: 15`, `GRT_ANTENNA_MARGIN: 65` cleared `Antenna=0, DRC=0, LVS=0` cleanly.
3. **CTS Root-Buffer `max_capacitance` on 198-Sink Pipeline (`alu16_pipe_top`)**: On `v2_alu16_pipe_top`, `clkbuf_0_clk/X` violated `0.200 pF` (`0.234–0.258 pF`) because all `16` Level-4 `clkbuf_8` leaves plus `17` antenna diodes hung directly on `clknet_0_clk`. Adding `"CTS_DISTANCE_BETWEEN_BUFFERS": 40` in [`physical/alu16_pipe_top/config.json`](../physical/alu16_pipe_top/config.json) inserted intermediate H-tree buffers (`31` total buffers, 5-level balanced tree), driving `cap_tt = 0`.
4. **Power Precision Unification**: Re-ran `sta -exit` with `-digits 6` on `alu16_ripple_top` and `alu16_cla_top` and added uniform 100 MHz identical-stimulus VCD reports for all 6 closed designs.

---

## 5. Layout Gallery & Reproducibility

| Design | Layout Render | GDS Artifact |
|---|---|---|
| `alu16_ripple_top` | ![alu16_ripple_top layout](img/alu16_ripple_top_layout.png) | [`results/alu16_ripple_top/alu16_ripple_top.gds`](../results/alu16_ripple_top/alu16_ripple_top.gds) |
| `alu16_cla_top` | ![alu16_cla_top layout](img/alu16_cla_top_layout.png) | [`results/alu16_cla_top/alu16_cla_top.gds`](../results/alu16_cla_top/alu16_cla_top.gds) |
| `alu16_ks_top` | ![alu16_ks_top layout](img/alu16_ks_top_layout.png) | [`results/alu16_ks_top/alu16_ks_top.gds`](../results/alu16_ks_top/alu16_ks_top.gds) |
| `alu16_lp_top` | ![alu16_lp_top layout](img/alu16_lp_top_layout.png) | [`results/alu16_lp_top/alu16_lp_top.gds`](../results/alu16_lp_top/alu16_lp_top.gds) |
| `alu16_mul_top` | ![alu16_mul_top layout](img/alu16_mul_top_layout.png) | [`results/alu16_mul_top/alu16_mul_top.gds`](../results/alu16_mul_top/alu16_mul_top.gds) |
| `alu16_pipe_top` | ![alu16_pipe_top layout](img/alu16_pipe_top_layout.png) | [`results/alu16_pipe_top/alu16_pipe_top.gds`](../results/alu16_pipe_top/alu16_pipe_top.gds) |

```bash
python3 scripts/run_pd.py --designs alu16_pipe_top --jobs 8
.venv/bin/python scripts/parse_ppa.py
.venv/bin/python scripts/archive_runs.py
```

---

## 6. Parameterized Multi-Width & Architecture Sweep Findings (`data/ppa_dataset.csv`)

Expanding beyond the six closed 16-bit baselines, [`scripts/sweep_ppa.py`](../scripts/sweep_ppa.py) collected **`267` rows across `85` columns** (`67` full `openlane_pnr` runs spanning `43` distinct `(WIDTH, adder, mul, PIPELINE, LOW_POWER)` configurations plus `200` `synth_only` rows), archiving metadata/log tails for all `88` PnR trials in [`results/run_archive/`](../results/run_archive/) and [`data/raw_runs.csv`](../data/raw_runs.csv) while keeping [`runs/`](../runs/) pruned under `5 GB` (`2.0 GB`).

1. **OpenLane PrePNR Synthesis vs. Standalone Yosys (`Batch 1` -> `Batch 2`)**: Standalone Yosys+STA (`synth_source=standalone`) yielded `post-PnR / synth` area ratios of **`2.225 ± 0.382`** (`1.64–2.91x`) and ignored strategy/clock constraints across identical `(WIDTH, arch)` pairs. Re-running synthesis directly inside OpenLane (`steps 06 + 12`, `synth_source=openlane`, `175` runs incl. `25` Batch 1 re-runs + `150` LHS runs) separated all `50 / 50` multi-run groups by strategy/clock and tightened the `stdcell_area_um2 / synth_area_um2` ratio to **`1.162 ± 0.115`** (`0.98–1.58x`).
2. **Stratified LHS Design (`Batch 2`, `SEED=42`)**: Decoupled `FP_CORE_UTIL` and `PL_TARGET_DENSITY_PCT` (`r = 0.0080` across the `35` planned Batch 2 PnR rows and `r = 0.0039` across `150` `synth_only` rows, vs `r = 1.000` fixed `+10%` offset in Batch 1) and balanced `SYNTH_STRATEGY` across `~1.0x / 1.3x / 1.8x` calibrated baseline PrePNR delays ([`data/baseline_delays.json`](../data/baseline_delays.json)).
3. **Status Breakdown & `LOW_POWER=1` Hold Failures**: Out of `67` total `openlane_pnr` rows, `38` are `clean`, `13` `partial_fail`, `8` `antenna_fail`, `6` `timing_fail`, and `2` `slew_fail`. Notably, **`0 / 56` `LOW_POWER=0`** runs experienced negative TT hold slack, whereas **`10 / 11` `LOW_POWER=1`** runs failed step `75-misc-reportmanufacturability` with **`-0.002` to `-0.020 ns`** TT hold violations. The sweep runs omitted `USE_SKY130_ICG`, so they synthesized the behavioral latch + AND clock gate (`sky130_fd_sc_hd__dlxtn_1`) instead of `sky130_fd_sc_hd__dlclkp_1`; one re-run of `b2_w8_rip_wal_p0lp1_u34d80_c14p82_d4` with `USE_SKY130_ICG` closed TT hold (`+0.3259 ns` vs `-0.0198 ns`, `0` hold violations across all corners). The 10 recorded `LOW_POWER=1` rows were not re-run.
4. **Vectorless Power Under-Reporting Confirmed at Scale**: Across `10` routed `LOW_POWER=1` designs (`Batch 2 + baseline`; `1` `dlclkp_1` `alu16_lp_top` + `9` behavioral latch + AND `b2_*`), vectorless OpenSTA power (`med 627.8 uW`) under-estimated fixed-`100 MHz` VCD power (`med 2,903.6 uW`) by `~3.1x` (`med vec/VCD = 0.321`), compared to `0.968` on `LOW_POWER=0` (`n=49`), confirming representative VCD power extraction is mandatory whenever clock gating is present.
