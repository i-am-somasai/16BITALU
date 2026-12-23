# Changelog

## Initial Repository Cleanup & Baseline Environment
- Verified OpenLane `v2.3.10` via Determinate Nix (`sky130A` Volare PDK `0fe599b2afb6708d281543108caf8310912f54af`, `2024.08.17`), OpenROAD `edf00dff99`, Yosys `0.46`, Magic `8.3.489`, Netgen `1.5.278`, KLayout `0.29.4`, OpenSTA `2.6.0`, Verilator, Icarus Verilog, and SymbiYosys.
- Archived broken root snippets (`Code`, `testbenchALU`), v1 fixed-width modules (`legacy/rtl_v1/`), non-self-checking VCD/CSV testbenches (`legacy/tb/`), and the formula-based synthetic-power ML prototype (`legacy/ml/`, `legacy/data/`) with provenance notes (`legacy/README.md`, `legacy/ml/README.md`).
- Fixed carry polarity on `SUB` between ripple and CLA adders (unified to two's-complement `~borrow`), removed redundant dual `cla16_addsub` instances, added active-low reset (`rst_n`) and operand isolation (`alu_lp`), and cleared Verilator `-Wall` warnings.

## Parameterized RTL Microarchitecture
- Implemented parameterized Verilog-2005 `alu_top` (`WIDTH in {8,16,24,32}`, 5 structural adders, Array/Wallace/Radix-4 Booth multipliers, 1-stage/2-stage execution pipeline, `sky130_fd_sc_hd__dlclkp_1` ICG + operand isolation) and standalone wrappers (`rtl/wrappers/`).
- Added ISA reference (`docs/ISA.md`), microarchitecture guide (`docs/ARCHITECTURE.md`), and SVG block diagram (`docs/block_diagram.svg`).

## Verification, Formal Equivalence & CI
- Initialized CSA loop temporaries in `mul_wallace.v` and `mul_booth.v` for VPI/cocotb compatibility.
- Built multi-engine verification runner (`scripts/run_sim.py`), SymbiYosys k-induction proof (`tb/formal/equiv_adders.sby`), 8-bit exhaustive suite (`tb/tb_alu_exhaustive8.v`, 1,048,576 evaluations), Verilator self-checking regression (`tb/tb_alu_selfcheck.v`, 13 configs / 1,302,057 vectors), cocotb reference tests (`tb/cocotb/`), `Makefile`, and GitHub Actions workflow (`.github/workflows/ci.yml`).

## RTL-to-GDS Closure & VCD Power Analysis (`sky130A`)
- Implemented `scripts/run_pd.py`, gate-level self-checking testbench (`tb/tb_gls.v`), and report parser (`scripts/parse_ppa.py`), closing DRC/LVS/Antenna/GLS-clean TT signoff across six 16-bit configurations (`alu16_ripple_top`, `alu16_cla_top`, `alu16_ks_top`, `alu16_lp_top`, `alu16_mul_top`, `alu16_pipe_top`).
- Fixed multiplier high-fanout slew/cap (`SYNTH_MAX_FANOUT=8`, `MAX_FANOUT_CONSTRAINT=8`, `DESIGN_REPAIR_MAX_*_PCT=28`), `alu16_lp_top` antenna vs. heuristic diode bloat (`FP_CORE_UTIL=40`, `GPL/DPL_CELL_PADDING=1`, `HEURISTIC_ANTENNA_THRESHOLD=130`, `GRT_ANTENNA_MARGIN=65`), and `alu16_pipe_top` 198-sink CTS root-buffer `max_cap` (`CTS_DISTANCE_BETWEEN_BUFFERS=40`).
- Added fixed `100 MHz` identical-stimulus OpenSTA VCD power comparisons, extended 12,000-vector random GLS on `alu16_ripple_top` and `alu16_pipe_top`, archived all 27 baseline runs (`data/raw_runs.csv`, `results/run_archive/`), and documented findings in `docs/PHYSICAL_DESIGN.md`.

## Multi-Width Parameterized Dataset (`data/ppa_dataset.csv`)
- Added parameterized `alu_sweep_top` (`WIDTH in {8,16,24,32}`), calibrated 62 PrePNR critical-path delays (`data/baseline_delays.json`), and implemented OpenLane `steps 06+12` and netlist structural extraction (`scripts/netlist_features.py`, `scripts/batch2_plan.py`, `scripts/sweep_ppa.py`).
- Collected 267 rows across 85 columns (`67` full `openlane_pnr` across `43` unique designs + `200` `synth_only` rows), archived all 88 historical runs in `results/run_archive/`, decorrelated utilization and placement density (`r = 0.008` in Batch 2 PnR), and documented schema in `docs/DATA_DICTIONARY.md`.

## ML Post-Route PPA Modeling & Documentation
- Added `ml/prepare_data.py` -> `data/ml_table.csv` (`67` PnR rows with uniform OpenLane PrePNR synthesis features), `ml/common.py`, `ml/train.py`, `ml/evaluate.py`, `ml/predict.py`, and `ml/notebooks/ppa_modeling.ipynb` with strict `design_id` grouping across CV, holdout, LOFO, and clean-only sensitivity runs.
- Hedged `LOW_POWER=1` hold failures (10/11 negative TT hold slack, likely clock-gating skew under default sweep settings) and documented vectorless vs. VCD power gaps (`0.321` median ratio for `LOW_POWER=1`), alongside full verification/ML documentation and clean repository cleanup.

## `LOW_POWER=1` Hold Failure Root Cause & Sweep Config Fix
- Reproduced `b2_w8_rip_wal_p0lp1_u34d80_c14p82_d4` and confirmed the sweep runner omitted `USE_SKY130_ICG`, synthesizing `2` behavioral `sky130_fd_sc_hd__dlxtn_1` latch + AND clock gates instead of `sky130_fd_sc_hd__dlclkp_1` (`-0.0198 ns` TT hold, `12` hold violations across corners).
- Re-running the same config with `USE_SKY130_ICG` (with or without `LINTER_INCLUDE_PDK_MODELS: true`) instantiated `2 × sky130_fd_sc_hd__dlclkp_1` and closed all corners (`+0.3259 ns` TT hold, `0` hold violations, TT setup WS `+8.473` vs `+2.982 ns`, stdcell area `11,772.5` vs `11,893.9 um^2`).
- Updated `scripts/sweep_ppa.py` `build_ol_config()` to define `USE_SKY130_ICG` for `LOW_POWER=1` runs. The 10 recorded `LOW_POWER=1` sweep rows were not re-run.
