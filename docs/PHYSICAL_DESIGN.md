# Phase 3: Physical Design (RTL-to-GDS, OpenLane 2 / `sky130A`)

This document details the open-source RTL-to-GDS physical implementation, signoff verification, gate-level simulation (GLS), activity-based power analysis, and physical design closure across six representative 16-bit ALU configurations on SkyWater `sky130A`.

---

## 1. Environment & Toolchain Versions

| Component | Version / Identifier | Notes |
|---|---|---|
| **Flow Orchestrator** | OpenLane `v2.3.10` (`openlane2` flake) | Classic flow (78 stages) |
| **PDK** | `sky130A` (`0fe599b2afb6708d281543108caf8310912f54af`, Volare `2024.08.17`) | `sky130_fd_sc_hd` standard cell library |
| **Synthesis / PnR** | Yosys `0.46`, OpenROAD `edf00dff99` | Delay optimization (`DELAY 1`) |
| **Signoff Timing / Power** | OpenSTA `2.6.0` | Multi-corner STA + VCD power (`-digits 6`) |
| **DRC / LVS / Layout** | Magic `8.3.489`, Netgen `1.5.278`, KLayout `0.29.4` | Full DRC + LVS + GDS XOR + PNG render |
| **GLS Simulation** | Icarus Verilog `14.0 (devel)` (`tb/tb_gls.v`) | Self-checking netlist sim + VCD dump |

---

## 2. Final Signoff PPA Summary (Promoted Clean GDS)

All six designs in [`results/`](../results/) passed OpenLane signoff (`Magic DRC = 0`, `KLayout DRC = 0`, `Netgen LVS = 0`, `Antenna = 0`, `TT WNS >= 0`, `TT Hold WNS = 0`, `TT Max Slew = 0`, `TT Max Cap = 0`) and post-layout Icarus Verilog gate-level simulation (`0 FAIL`). Clock period was stepped down gradually per design until TT setup slack went negative or routing/slew saturation was reached (sweep history recorded in [`results/fmax_sweep.csv`](../results/fmax_sweep.csv)).

| Design | Arch (`ADDER_MUL`) | Target Clk (ns) | TT WNS (ns) | Max Freq TT (MHz) | Cell Area (um^2) | Cells | Util (%) | Wire (um) | Vias | Worst IR (mV) | Vec Power (uW) | VCD Power (uW) | GLS Pass |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| `alu16_ripple_top` | `ripple_none` | 6.13 | +1.2580 | **205.25** | 13,470.4 | 1,730 | 59.86 | 43,914 | 11,311 | 2.14 | 2,146.007 | 3,014.749 | 1087 / 1087 |
| `alu16_cla_top` | `cla_none` | 5.22 | +0.8065 | **226.58** | 17,874.6 | 2,238 | 61.94 | 61,403 | 14,926 | 0.90 | 3,097.380 | 4,431.247 | 1087 / 1087 |
| `alu16_ks_top` | `kogge_stone_none` | 5.58 | +0.7550 | **207.25** | 22,628.0 | 3,813 | 63.77 | 77,673 | 19,083 | 1.08 | 3,330.522 | 4,786.359 | 1087 / 1087 |
| `alu16_lp_top` | `cla_wallace_lp` | 7.87 | +0.2683 | **131.55** | 51,380.5 | 8,135 | 53.21 | 201,803 | 45,779 | 1.58 | 1,660.042 | 5,230.134 | 1087 / 1087 |
| `alu16_mul_top` | `kogge_stone_wallace` | 9.00 | +2.0712 | **144.32** | 45,611.2 | 7,046 | 51.93 | 155,393 | 37,927 | 0.54 | 3,836.297 | 6,271.167 | 1087 / 1087 |
| `alu16_pipe_top` | `kogge_stone_wallace_pipe2` | 5.45 | +1.2290 | **236.91** | 45,065.7 | 7,098 | 51.87 | 156,799 | 37,703 | 2.53 | 6,759.260 | 11,708.500 | 1088 / 1088 |

> **Notes on Timing Corners**:
> - `WNS_tt` is measured at `nom_tt_025C_1v80` (`max_frequency_mhz = 1000 / (CLOCK_PERIOD - WNS_tt)`). Slow corner (`nom_ss_100C_1v60`) WNS is also recorded in [`results/ppa_summary.csv`](../results/ppa_summary.csv) and [`results/fmax_sweep.csv`](../results/fmax_sweep.csv) (e.g., `alu16_cla_top` clears `+0.851 ns` at `12.0 ns` in SS corner).
> - **Hold Timing**: All 6 designs have **`0` register-to-register hold violations (`timing__hold_r2r_vio__count = 0`, `timing__hold_r2r__ws >= +0.103 ns`)** across all PVT corners, and **`0` hold violations** at `nom_tt_025C_1v80` (`+0.251` to `+0.418 ns`) and `min_ff_n40C_1v95` (`+0.103` to `+0.157 ns`). On `alu16_lp_top` (`-0.078 ns`, 18 paths) and `alu16_pipe_top` (`-0.163 ns`, 24 paths), negative hold appears only on primary-input-to-flop boundary paths in `max_ss_100C_1v60` due to deeper clock insertion delay (ICG branches / 5-level buffered H-tree) beating OpenLane's generic `base.sdc` `20% * clk` input delay constraint.

---

## 3. Architectural Trade-Off Insights (Silicon Data)

### 3.1 Adder Architecture Comparison (`WIDTH=16`, No Multiplier)
- **`alu16_cla_top` achieves the highest non-pipelined frequency (`226.58 MHz`)** while using **21% less cell area** (`17,874.6` vs `22,628.0 um^2`) and **21% shorter routed wirelength** (`61,403` vs `77,673 um`) than `alu16_ks_top`.
- At 16 bits, Kogge-Stone's dense prefix wiring causes higher routing congestion (`3,813` cells vs `2,238`) and wire capacitance, offsetting its logarithmic gate-depth advantage (`207.25` vs `226.58 MHz`) while increasing VCD power from `4.43 mW` to `4.79 mW`.
- `alu16_ripple_top` delivers the smallest footprint (`13,470.4 um^2`, `1,730` cells) and lowest active power (`3.01 mW`) while still closing TT at `205.25 MHz`.

### 3.2 Pipelining vs. Non-Pipelined Multiplier (`alu16_mul_top` vs `alu16_pipe_top`)
- Adding the Stage-1 / Stage-2 pipeline cut inside `alu16_pipe_top` increases TT `fmax` from **`144.32 MHz` to `236.91 MHz` (+64.2%)** with nearly identical cell area (`45,065.7` vs `45,611.2 um^2`) — slightly smaller area because the timing closure engine needs fewer oversized buffers to meet `5.45 ns` once the critical path is split across registers.
- Higher toggle rate (`198` vs `77` sequential sinks) plus `1.65x` faster operating clock increases VCD power from `6.27 mW` (`9.0 ns`) to `11.71 mW` (`5.45 ns`).

### 3.3 Vectorless vs. Activity-Based (GLS VCD) Power & Low-Power Gating Study
- Comparing vectorless OpenSTA (uniform default `0.2` toggle factor) against GLS VCD power (`75%` active mixed ALU+MUL, `25%` idle `en=0`) reveals **1.40x–3.15x higher real switching power** under mixed arithmetic/multiplier activity. Noticeably, OpenSTA's vectorless model severely underestimates `alu16_lp_top` (`1.66 mW` vs `5.23 mW` VCD) because static probability propagation over-propagates `en`/ICG gating probabilities.
- To isolate clock-gating (`sky130_fd_sc_hd__dlclkp_1`) and operand-isolation efficiency on identical silicon workloads at **iso-frequency (`100 MHz`, `CLOCK_PERIOD = 10.0 ns`)**, we ran two controlled GLS + OpenSTA VCD sweeps (`1,087/1,087` PASS each, results in [`results/lp_power_comparison.csv`](../results/lp_power_comparison.csv)):

| Design (`100 MHz`) | Workload | Sequential (uW) | Combinational (uW) | Clock (uW) | Total Power (uW) | LP Savings vs `alu16_mul_top` |
|---|---|---:|---:|---:|---:|---:|
| `alu16_mul_top` | 75% Active / 25% Idle | 436.947 | 4,960.670 | 333.080 | **5,730.699** | baseline |
| `alu16_lp_top` | 75% Active / 25% Idle | 355.166 | 3,357.363 | 449.659 | **4,162.187** | **-27.4% total** |
| `alu16_mul_top` | 20% Active / 80% Idle | 353.260 | 1,674.452 | 333.084 | **2,360.795** | baseline |
| `alu16_lp_top` | 20% Active / 80% Idle | **131.117** | 1,388.766 | **203.986** | **1,723.868** | **-27.0% total (-62.9% seq, -38.8% clk)** |

Even while inputs `a`, `b`, and `opcode` continue toggling on idle (`en=0`) cycles, `alu16_mul_top`'s clock network remains locked at `333.1 uW`, whereas `alu16_lp_top` drops clock power by `54.6%` (from `449.7` to `204.0 uW`, `-38.8%` below `mul_top`) and sequential power by `62.9%` (`131.1` vs `353.3 uW`), plus cuts active switching via operation-aware operand isolation (`-27.4%` at 75% active).

---

## 4. Physical Design Issues Encountered & Resolved

1. **Multiplier High-Fanout `max_cap` & Slew Violations (`alu16_mul_top`, `alu16_lp_top`, `alu16_pipe_top`)**:
   - *Symptom*: High-fanout operand-isolation / multiplier broadcast nets caused resizer `max_cap` and `max_slew` violations at tighter clock targets.
   - *Fix*: Bounded fanout early in Yosys & SDC (`SYNTH_MAX_FANOUT: 8`, `MAX_FANOUT_CONSTRAINT: 8`) and tightened resizer targets (`DESIGN_REPAIR_MAX_CAP_PCT: 28`, `DESIGN_REPAIR_MAX_SLEW_PCT: 28`, `GRT_DESIGN_REPAIR_MAX_*_PCT: 28`), driving both TT cap and slew violations to `0`.
2. **Antenna Violations vs. Heuristic Diode Bloat (`alu16_lp_top`, `alu16_mul_top`)**:
   - *Symptom*: Early `alu16_lp_base` (45% core util, `GPL_CELL_PADDING=0`, heuristic diodes disabled) hit `7` post-route antenna violations because adjacent sites were too crowded for GRT repair diodes. Conversely, blindly enabling `RUN_HEURISTIC_DIODE_INSERTION: true` with OpenLane's aggressive default threshold (`90`/`105`) injected `~2,966` diodes, bloating runtime and causing slew violations.
   - *Fix*: Lowered core density (`FP_CORE_UTIL: 40`, `PL_TARGET_DENSITY_PCT: 50`), opened 1-site cell padding (`GPL_CELL_PADDING: 1`, `DPL_CELL_PADDING: 1`), and tuned balanced diode insertion (`RUN_HEURISTIC_DIODE_INSERTION: true`, `HEURISTIC_ANTENNA_THRESHOLD: 130`, `GRT_ANTENNA_ITERS: 15`, `GRT_ANTENNA_MARGIN: 65`), achieving `Antenna = 0`, `DRC = 0`, `LVS = 0` cleanly.
3. **CTS Root-Buffer `max_capacitance` Violation on 198-Sink Pipelined Clock Tree (`alu16_pipe_top`)**:
   - *Symptom*: On `v2_alu16_pipe_top` across `8.5`, `7.0`, `5.46`, and `4.76 ns`, every check (`DRC=0`, `LVS=0`, `Antenna=0`, `slew_tt=0`) passed except a single `max_cap` violation on CTS root buffer `clkbuf_0_clk/X` (`0.234–0.258 pF > 0.200 pF` PDK constraint).
   - *Root Cause*: TritonCTS built a 4-level H-tree (`17` buffers) where all `16` Level-4 `clkbuf_8` leaves were driven directly by `clkbuf_0_clk`. Right after CTS (`35-openroad-stamidpnr-1`), `clknet_0_clk` cap was `0.139 pF` (`16` fanouts), but antenna repair added `17` diodes on `clknet_0_clk` (`33` fanouts), pushing routed capacitance past `0.200 pF`. Raising `CTS_SINK_CLUSTERING_SIZE` alone had no effect because H-tree subdivision already stopped at `<= 15` sinks/leaf.
   - *Fix*: Added `"CTS_DISTANCE_BETWEEN_BUFFERS": 40` to [`physical/alu16_pipe_top/config.json`](../physical/alu16_pipe_top/config.json), inserting intermediate H-tree buffers (`31` buffers, uniform 5-level tree, `8` leaf load cells) and shortening clock segments so `clknet_0_clk` capacitance stays well under `0.200 pF` (`cap_tt = 0`, `slew_tt = 0`, `ant = 0`).
4. **OpenSTA Power Formatting Consistency**:
   - *Fix*: Re-ran `sta -exit` with `report_power -digits 6` on `alu16_ripple_top` and `alu16_cla_top` so all six VCD power reports share 6-significant-digit precision.

---

## 5. Layout Gallery & Artifacts

Promoted GDS/LEF/DEF/netlist/SPEF/SDC/signoff reports live in [`results/<design>/`](../results/), and KLayout renders are saved in [`docs/img/`](img/):

| Design | Layout Render | GDS Artifact |
|---|---|---|
| `alu16_ripple_top` | ![alu16_ripple_top layout](img/alu16_ripple_top_layout.png) | [`results/alu16_ripple_top/alu16_ripple_top.gds`](../results/alu16_ripple_top/alu16_ripple_top.gds) |
| `alu16_cla_top` | ![alu16_cla_top layout](img/alu16_cla_top_layout.png) | [`results/alu16_cla_top/alu16_cla_top.gds`](../results/alu16_cla_top/alu16_cla_top.gds) |
| `alu16_ks_top` | ![alu16_ks_top layout](img/alu16_ks_top_layout.png) | [`results/alu16_ks_top/alu16_ks_top.gds`](../results/alu16_ks_top/alu16_ks_top.gds) |
| `alu16_lp_top` | ![alu16_lp_top layout](img/alu16_lp_top_layout.png) | [`results/alu16_lp_top/alu16_lp_top.gds`](../results/alu16_lp_top/alu16_lp_top.gds) |
| `alu16_mul_top` | ![alu16_mul_top layout](img/alu16_mul_top_layout.png) | [`results/alu16_mul_top/alu16_mul_top.gds`](../results/alu16_mul_top/alu16_mul_top.gds) |
| `alu16_pipe_top` | ![alu16_pipe_top layout](img/alu16_pipe_top_layout.png) | [`results/alu16_pipe_top/alu16_pipe_top.gds`](../results/alu16_pipe_top/alu16_pipe_top.gds) |

---

## 6. Reproducibility

```bash
# Run full fmax sweep, GLS, VCD OpenSTA power, KLayout render & promotion for one design
python3 scripts/run_pd.py --designs alu16_pipe_top --jobs 8

# Regenerate consolidated CSV from promoted reports/
.venv/bin/python scripts/parse_ppa.py
make pd
```
