# Project Checkpoint

> Live status snapshot of the **16BITALU** RTL-to-GDS & ML-for-EDA project. Updated at every milestone.

## Current Status
- **Active Phase**: Phase 4 — Automated PPA Sweep Dataset Generation (Pending User Review of Phase 2 & 3)
- **Completed**: Phase 0 (`a90a135`, `c96acdb`), Phase 1 (`34c3a07`, `52df83d`), Phase 2 (`026730e`, `0f1241a`), Phase 3 (Current)

---

## Completed Phases
- **Phase 0**: Nix OpenLane `v2.3.10` + `sky130A` PDK verified; legacy synthetic artifacts moved to `legacy/`.
- **Phase 1**: Parameterized Verilog-2005 `alu_top` (`WIDTH` 8/16/24/32, 5 adders, 4 mul modes, 2-stage pipeline, ICG + operand isolation) + 8 wrappers + [ISA.md](ISA.md), [ARCHITECTURE.md](ARCHITECTURE.md), [block_diagram.svg](block_diagram.svg).
- **Phase 2**: Verilator `-Wall` lint (8 wrappers + 16 combos), SymbiYosys formal equivalence (`0.69s`), 8-bit exhaustive (`1,048,576` evals, `0 FAIL`), Verilator self-check (`13` configs, `1,302,057` vectors, `0 FAIL`), cocotb (`4` wrappers PASS), `make sim` + CI.
- **Phase 3**: Clean `sky130A` GDS, GLS (`1087`–`1088 PASS, 0 FAIL`), VCD OpenSTA power, KLayout renders, and [PHYSICAL_DESIGN.md](PHYSICAL_DESIGN.md) completed for all 6 target designs:
  - [x] `alu16_ripple_top`: `clk=6.13ns`, `WNS_tt=+1.258ns`, `fmax=205.25 MHz`, `cell_area=13,470.4 um²`, `cells=1,730`, `P_vcd=3,014.749 uW`, `DRC=0`, `LVS=0`, `Antenna=0`.
  - [x] `alu16_cla_top`: `clk=5.22ns`, `WNS_tt=+0.8065ns`, `fmax=226.58 MHz`, `cell_area=17,874.6 um²`, `cells=2,238`, `P_vcd=4,431.247 uW`, `DRC=0`, `LVS=0`, `Antenna=0`.
  - [x] `alu16_ks_top`: `clk=5.58ns`, `WNS_tt=+0.755ns`, `fmax=207.25 MHz`, `cell_area=22,628.0 um²`, `cells=3,813`, `P_vcd=4,786.359 uW`, `DRC=0`, `LVS=0`, `Antenna=0`.
  - [x] `alu16_lp_top`: `clk=7.87ns`, `WNS_tt=+0.2683ns`, `fmax=131.55 MHz`, `cell_area=51,380.5 um²`, `cells=8,135`, `P_vcd=5,230.134 uW`, `DRC=0`, `LVS=0`, `Antenna=0` (and `-27.0%` total / `-62.9%` seq / `-38.8%` clock vs `alu16_mul_top` at 100 MHz, 80% idle).
  - [x] `alu16_mul_top`: `clk=9.00ns`, `WNS_tt=+2.0712ns`, `fmax=144.32 MHz`, `cell_area=45,611.2 um²`, `cells=7,046`, `P_vcd=6,271.167 uW`, `DRC=0`, `LVS=0`, `Antenna=0`.
  - [x] `alu16_pipe_top`: `clk=5.45ns`, `WNS_tt=+1.229ns`, `fmax=236.91 MHz`, `cell_area=45,065.7 um²`, `cells=7,098`, `P_vcd=11,708.500 uW`, `DRC=0`, `LVS=0`, `Antenna=0` (`+64.2%` `fmax` vs `alu16_mul_top`).

---

## Upcoming Phases
- **Phase 4**: Automated sweep dataset (OpenLane `sky130A` synthesis/PnR sweep across `WIDTH x ADDER x MUL x PIPE x LP x UTIL x CLK`) -> `data/ppa_dataset.csv` & `docs/DATA_DICTIONARY.md`.
- **Phase 5**: Leak-free ML modeling + SHAP explainability + CLI predictor.
- **Phase 6**: Final `README.md`, `VERIFICATION.md`, `ML_REPORT.md`, `RESUME_BULLETS.md`, `LICENSE`.
