# Project Checkpoint

> Live status snapshot of the **16BITALU** RTL-to-GDS & ML-for-EDA project. Updated at every milestone.

## Current Status
- **Active Phase**: Phase 4 Setup — Multi-Width Verification (`WIDTH` 8/16/24/32) & Sweep Budget Estimation
- **Completed**: Phase 0 (`a90a135`, `c96acdb`), Phase 1 (`34c3a07`, `52df83d`), Phase 2 (`026730e`, `0f1241a`), Phase 3 (`ee75efb` + post-review updates)

---

## Completed Phases
- **Phase 0**: Nix OpenLane `v2.3.10` + `sky130A` PDK verified; legacy synthetic artifacts moved to `legacy/`.
- **Phase 1**: Parameterized Verilog-2005 `alu_top` (`WIDTH` 8/16/24/32, 5 adders, 4 mul modes, 2-stage pipeline, ICG + operand isolation) + 8 wrappers + [ISA.md](ISA.md), [ARCHITECTURE.md](ARCHITECTURE.md), [block_diagram.svg](block_diagram.svg).
- **Phase 2**: Verilator `-Wall` lint (8 wrappers + 16 combos), SymbiYosys formal equivalence (`0.69s`), 8-bit exhaustive (`1,048,576` evals, `0 FAIL`), Verilator self-check (`13` configs, `1,302,057` vectors, `0 FAIL`), cocotb (`4` wrappers PASS), `make sim` + CI.
- **Phase 3**: Clean `sky130A` TT signoff GDS (`DRC=0, LVS=0, Antenna=0, WNS_tt>=0`), GLS (including 12,000-random-vector `12,087/12,088` PASS on `ripple` and `pipe`), unified 100 MHz identical-stimulus OpenSTA VCD power + Energy/Op, archive of all 27 runs (`data/raw_runs.csv` + `results/run_archive/`), and [PHYSICAL_DESIGN.md](PHYSICAL_DESIGN.md):
  - [x] `alu16_ripple_top`: Closed **163.13 MHz** (`6.13ns`, `WNS_tt=+1.258ns`, `WNS_ss=-3.211ns`), `13,470.4 um²`, `1,848.19 uW` @ 100 MHz (`18.48 pJ/op`).
  - [x] `alu16_cla_top`: Closed **191.57 MHz** (`5.22ns`, `WNS_tt=+0.807ns`, `WNS_ss=-3.342ns`), `17,874.6 um²`, `2,313.40 uW` @ 100 MHz (`23.13 pJ/op`).
  - [x] `alu16_ks_top`: Closed **179.21 MHz** (`5.58ns`, `WNS_tt=+0.755ns`, `WNS_ss=-3.661ns`), `22,628.0 um²`, `2,671.09 uW` @ 100 MHz (`26.71 pJ/op`).
  - [x] `alu16_lp_top`: Closed **127.06 MHz** (`7.87ns`, `WNS_tt=+0.268ns`, `WNS_ss=-7.029ns`), `51,380.5 um²`, `4,116.32 uW` @ 100 MHz (`41.16 pJ/op`; `-27.1%` vs `mul_top`).
  - [x] `alu16_mul_top`: Closed **111.11 MHz** (`9.00ns`, `WNS_tt=+2.071ns`, `WNS_ss=-4.331ns`), `45,611.2 um²`, `5,644.16 uW` @ 100 MHz (`56.44 pJ/op`).
  - [x] `alu16_pipe_top`: Closed **183.49 MHz** (`5.45ns`, `WNS_tt=+1.229ns`, `WNS_ss=-2.727ns`), `45,065.7 um²`, `6,381.87 uW` @ 100 MHz (`63.82 pJ/op`; `+65.1%` closed fmax vs `mul_top`).

---

## Upcoming Phases
- **Phase 4**: Verify `WIDTH in {8, 24, 32}` lint/sim PASS -> run 60–100 full OpenLane `sky130A` PnR + GLS VCD runs + Yosys synthesis sweep -> `data/ppa_dataset.csv` & `docs/DATA_DICTIONARY.md`.
- **Phase 5**: Leak-free ML modeling + SHAP explainability + CLI predictor.
- **Phase 6**: Final `VERIFICATION.md`, `ML_REPORT.md`, `RESUME_BULLETS.md`, `LICENSE`.
