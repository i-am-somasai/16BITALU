# Changelog

## Phase 0: Environment Setup & Repository Audit

### Environment Verified
- **OS (Sandbox / Host)**: Freedesktop SDK 26.08 (Flatpak runtime) on Linux `7.0.0-44-generic x86_64` / Host Ubuntu 26.04.1 LTS.
- **OpenLane 2 & PDK**: OpenLane `v2.3.10` via Determinate Nix `2.35.6` (`/home/somasai/openlane2`) with `sky130A` Volare PDK (`0fe599b2afb6708d281543108caf8310912f54af`, `2024.08.17`). Verified with `openlane --smoke-test` (Antenna, LVS, and DRC all passed).
- **EDA Tools in Nix OpenLane 2 Shell**: OpenROAD `edf00dff99`, Yosys `0.46`, Magic `8.3.489`, Netgen `1.5.278`, KLayout `0.29.4`, OpenSTA `2.6.0`, Icarus Verilog `12.0`, Verilator `5.018`, Python `3.11.9`.
- **Additional Local EDA Tools (`/home/somasai/oss-cad-suite/bin`)**: Verilator `5.055 devel`, Icarus Verilog `14.0 (devel)`, Yosys `0.71+77`, SymbiYosys `v0.71-7-gb21f778`.

### Audit Findings & Fixes in Legacy Repository
1. **Stray root files (`Code`, `testbenchALU`)**:
   - `Code` failed elaboration (undeclared `temp`, assigned `temp[4]` instead of `temp[16]` to `carry`, unguarded `a / b`). Moved to `legacy/Code` and `legacy/testbenchALU`.
2. **`README.md` vs. actual files inconsistency**:
   - README referenced `alu16_lowpower.v`, whereas the actual RTL file is `rtl/alu16_lp.v`.
   - README documented a `bitwidth` column in CSVs that does not exist in `data/*.csv`.
   - README described 10,000 samples per architecture; `data/*.csv` actually held 900 (ripple), 900 (CLA), and 98 (LP) rows.
3. **Carry polarity bug between `rtl/alu16_ripple.v` and `rtl/alu16_cla.v`**:
   - On `SUB` (`4'b0001`), `alu16_ripple` computed `temp = a - b` (32-bit unsigned/signed borrow in `temp[16]`, i.e., `1` when `a < b`), whereas `cla16_addsub` computed `a + ~b + 1` (`cout = 1` when `a >= b`, i.e., `~borrow`).
   - **Fix**: Updated `alu16_ripple.v` to compute `{1'b0, a} + {1'b0, ~b} + 17'd1`, unifying `carry` to two's-complement carry-out (`~borrow`) across both ALUs.
4. **Redundant hardware in `rtl/alu16_cla.v` & incomplete 2-level CLA in `rtl/cla16_addsub.v`**:
   - `alu16_cla.v` instantiated two separate 16-bit `cla16_addsub` units (one hardcoded `sub=0`, one `sub=1`). Replaced with a single shared `cla16_addsub` driven by `is_sub = (s == 4'b0001)`.
   - `cla16_addsub.v` rippled group carries (`c4 -> c8 -> c12 -> c16`) between 4-bit blocks despite computing `P`/`G`. Added true 2nd-level group lookahead carry equations.
   - Renamed `cla4.v` ports `P`/`G` to `grp_p`/`grp_g` and internal wires `p`/`g` to `p_bit`/`g_bit` to resolve Verilator `SIMILARNAME` warnings, and wired `unused_cout` in `cla16_addsub.v` to eliminate `PINCONNECTEMPTY` warnings.
5. **Verilator `-Wall` width/unused signal warnings**:
   - Replaced 32-bit `temp` in `alu16_ripple.v` with sized `addsub_tmp [16:0]` and `mul_tmp [31:0]`, and explicitly sized operands `{16'd0, a} * {16'd0, b}` in both `alu16_ripple.v` and `alu16_cla.v`. Added `` `timescale 1ns/1ps `` to all `rtl/*.v` files.
6. **Reset & operand isolation missing in `rtl/alu16_lp.v`**:
   - `alu16_lp.v` lacked a reset (`yout`/`carry` initialized to `X`) and left inputs toggling through the combinational core when `en == 0`. Added active-low synchronous `rst_n` and `en`-gated operand isolation (`a_iso`, `b_iso`, `s_iso`).
7. **Synthetic ML labels & duplicated script**:
   - `ml/16bitalu_power_prediction.py` contained a duplicated copy of the entire script (lines 1–315 and 316–589), hardcoded `/content` paths, and generated synthetic power labels (`alu_scale * (0.8*y_toggles + 0.1*a_hw + 0.1*b_hw) * en + noise`). Moved old `tb/*_csv_tb.v`, `data/*.csv`, `ml/*` into `legacy/`.

## Phase 1: Parameterized RTL Architecture
- Moved Phase 0 fixed v1 4-bit-opcode baseline files to `legacy/rtl_v1/` to keep `rtl/` dedicated to the new parameterized architecture.
- Implemented parameterized Verilog-2005 `alu_top` (`WIDTH in {8,16,24,32}`, 5 adder architectures, 4 multiplier modes, 1-stage/2-stage execution pipeline, low-power ICG + operation-aware operand isolation) and 8 standalone top-level wrappers (`rtl/wrappers/`).
- Documented complete 5-bit opcode ISA (`docs/ISA.md`), microarchitecture & lint waivers (`docs/ARCHITECTURE.md`), and SVG block diagram (`docs/block_diagram.svg`).

## Phase 2: Verification, Coverage & Formal Equivalence
- Initialized local CSA loop temporaries (`groups`, `rem`, `nxt_cnt`, `sum_vec`, `carry_vec`) in `mul_wallace.v` and `mul_booth.v` after Verilator `--vpi --public-flat-rw` (cocotb) flagged potential latch paths when constant loop unrolling is disabled.
- Built self-checking Verilog regression (`tb/tb_alu_selfcheck.v`), 8-bit exhaustive suite (`tb/tb_alu_exhaustive8.v`), cocotb Python golden testbench (`tb/cocotb/`), SymbiYosys formal equivalence (`tb/formal/equiv_adders.sby`), unified runner (`scripts/run_sim.py`), `Makefile`, and GitHub Actions CI (`.github/workflows/ci.yml`).

## Phase 3: RTL-to-GDS, Gate-Level Simulation & Activity-Based Power
- Added OpenLane 2 `sky130A` configurations (`physical/*/config.json`), automated `fmax` sweep / GLS / VCD-power / KLayout runner (`scripts/run_pd.py`), gate-level self-checking testbench (`tb/tb_gls.v`), and PPA parser (`scripts/parse_ppa.py`).
- Closed clean signoff (`Magic DRC=0`, `KLayout DRC=0`, `Netgen LVS=0`, `Antenna=0`, `WNS_tt>=0`, `GLS 0 FAIL`) across all six primary architectures (`alu16_ripple_top`, `alu16_cla_top`, `alu16_ks_top`, `alu16_lp_top`, `alu16_mul_top`, `alu16_pipe_top`), saving GDS/LEF/DEF/NL/SPEF/SDC/reports to `results/` and renders to `docs/img/`.
- Diagnosed and resolved multiplier high-fanout `max_cap` (`SYNTH_MAX_FANOUT=8`, `MAX_FANOUT_CONSTRAINT=8`, `DESIGN_REPAIR_MAX_*_PCT=28`), `alu16_lp_top` antenna vs. heuristic diode bloat (`FP_CORE_UTIL=40`, `GPL/DPL_CELL_PADDING=1`, `HEURISTIC_ANTENNA_THRESHOLD=130`, `GRT_ANTENNA_MARGIN=65`), and `alu16_pipe_top` 198-sink CTS root-buffer `max_cap` (`CTS_DISTANCE_BETWEEN_BUFFERS=40`).
- Unified 6-digit OpenSTA `report_power` outputs across all six promoted designs, conducted iso-frequency (`100 MHz`) active/idle VCD power benchmarking (`alu16_lp_top` vs `alu16_mul_top`), and documented full physical design findings in `docs/PHYSICAL_DESIGN.md`.

## Phase 4: Stratified Multi-Width & Multiplier EDA Dataset
- Added parameterized `alu_sweep_top` (`WIDTH in {8,16,24,32}`, all adder/multiplier/pipeline/LP combinations), calibrated PrePNR critical-path baselines across 62 configs (`data/baseline_delays.json`), and implemented OpenLane `steps 06+12` + `.nl.v.json` netlist structural extraction (`scripts/netlist_features.py`, `scripts/batch2_plan.py`, `scripts/sweep_ppa.py`).
- Collected `267` rows × `85` columns in `data/ppa_dataset.csv` (`67` `openlane_pnr` across `43` unique `design_id`s + `200` `synth_only`: `25` standalone + `175` OpenLane synthesis), plus `88` archived runs in `results/run_archive/` (`data/raw_runs.csv`), with `runs/` pruned to `2.0 GB`.
- Decorrelated utilization and placement density (`r = 0.008` in Batch 2 PnR vs `r = 1.0` in Batch 1), documented OpenLane vs. standalone synthesis area tightening (`1.16x` vs `2.22x`), and verified `100 MHz` VCD power + `0 FAIL` GLS on `59/67` PnR runs.

## Phases 5 & 6: Leak-Free ML Modeling, Explainability, & Documentation Polish
- Created `ml/prepare_data.py` -> `data/ml_table.csv` (`67` PnR rows, `43` `design_id`s, all Batch 1 rows backfilled from `_olsyn` OpenLane synthesis so `synth_source_used=openlane` uniformly), documented in `docs/DATA_DICTIONARY.md`.
- Implemented `ml/common.py`, `ml/train.py`, `ml/evaluate.py`, `ml/predict.py`, and `ml/notebooks/ppa_modeling.ipynb` enforcing `design_id` grouping across `5x5` repeated CV, 20% holdout, Leave-One-Family-Out, clean-only sensitivity, SHAP/permutation explainability, and out-of-domain CLI warnings (`24/32-bit` multipliers, `LOW_POWER=1` hold note).
- Quantified Set B wins (`Lasso` `4.63%` area MAPE, `Ridge` `6.07%` cells, `Lasso` `7.23%` 100 MHz power, `Lasso` `9.01%` delay, `MLP` `7.27%` `delay/synth_delay`) alongside honest non-wins (`Set A` config-only and tree models losing to synthesis ratio baseline) and the `LOW_POWER=1` TT hold-skew / vectorless-power bias (`10/11` negative hold, `0.321` vec/VCD ratio).
- Rewrote `README.md`, added `docs/ML_REPORT.md`, `docs/VERIFICATION.md`, `RESUME_BULLETS.md`, `LICENSE` (MIT), `legacy/ml/README.md`, wired `make dataset` / `make ml` in `Makefile`, and ran fresh-clone verification (`make setup`, `make lint`, `make sim`, `make ml`).
