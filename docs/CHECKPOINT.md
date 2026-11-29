# Project Checkpoint

> Live status snapshot of the **16BITALU** RTL-to-GDS & ML-for-EDA project. Updated at the end of every phase.

## Current Status
- **Active Phase**: Phase 3 — RTL-to-GDS with OpenLane 2 (`sky130A`) (Starting)
- **Last Completed Phase**: Phase 2 — Verification, Coverage & Formal Equivalence (PASS)

---

## Completed Phases

### Phase 0: Environment Setup & Repository Audit (`a90a135`, `c96acdb`)
- OpenLane `v2.3.10` via Nix + `sky130A` (`0fe599b2afb6708d281543108caf8310912f54af`), `openlane --smoke-test` **PASS** (78/78 stages, DRC/LVS/Antenna clean).
- Legacy stray/synthetic files archived to `legacy/`; v1 RTL fixed and archived in `legacy/rtl_v1/`.

### Phase 1: Parameterized RTL Design (`34c3a07`, `52df83d`)
- Built parameterized `alu_top` (`WIDTH` 8/16/24/32, 5 adders, 4 mul modes, 2-stage pipeline, ICG + operand isolation) and 8 standalone wrappers (`rtl/wrappers/`).
- Yosys `0.46` `sky130_fd_sc_hd` synthesis verified across all 8 wrappers (`alu16_lp_top` maps 2 `sky130_fd_sc_hd__dlclkp_1` ICG cells).
- Docs: [ISA.md](ISA.md), [ARCHITECTURE.md](ARCHITECTURE.md), [block_diagram.svg](block_diagram.svg).

### Phase 2: Verification, Coverage & Formal Equivalence
- **Verilator `--lint-only -Wall`**: **PASS** (8 wrappers + 16 `alu_top` parameter combos).
- **SymbiYosys (`bitwuzla` k-induction)**: **PASS** (`0.69s`) — formally proved all 5 16-bit adders (`adder_ripple`, `adder_cla`, `adder_csel`, `adder_kogge_stone`, `adder_brent_kung`) equal `a + b + cin`.
- **Exhaustive 8-bit (`tb/tb_alu_exhaustive8.v`, Icarus)**: **PASS** — **1,048,576** unit evaluations, `0 FAIL` (all 5 adders `x2` cin + all 3 multipliers signed/unsigned across all `256 x 256` pairs).
- **Self-Checking Matrix (`tb/tb_alu_selfcheck.v`, Verilator)**: **PASS** — **13 configurations** x 100,000+ vectors (**1,302,057** total vectors, `0 FAIL`), 28/28 active opcodes, 5/5 flags (`Z, N, C, V, P`) both `0` and `1`, all corner classes covered.
- **Cocotb Golden Verification (`tb/cocotb/test_alu.py`)**: **PASS** on `alu16_ripple_top`, `alu16_mul_top`, `alu16_lp_top`, and `alu16_pipe_top`.
- **Automation & CI**: `make sim` ([scripts/run_sim.py](../scripts/run_sim.py), [Makefile](../Makefile)) and [.github/workflows/ci.yml](../.github/workflows/ci.yml).

---

## Upcoming Phases
- **Phase 3 (In Progress)**: OpenLane 2 RTL-to-GDS (`sky130A`) for key designs (`ripple`, `cla`, `ks`, `lp`, `mul`, `pipe`), `fmax` clock sweep, VCD/SAIF activity-based vs. vectorless power, gate-level netlist sim, KLayout layout images, `results/ppa_summary.csv`.
- **Phase 4**: Automated sweep dataset (150–300+ runs) -> `data/ppa_dataset.csv` & `docs/DATA_DICTIONARY.md`.
- **Phase 5**: Leak-free ML modeling + SHAP explainability + CLI predictor.
- **Phase 6**: Final `README.md`, `VERIFICATION.md`, `PHYSICAL_DESIGN.md`, `ML_REPORT.md`, `RESUME_BULLETS.md`, `LICENSE`.
