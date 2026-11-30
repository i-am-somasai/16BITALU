# Parameterized ALU RTL-to-GDS & ML PPA Estimation (`sky130A`)

End-to-end ASIC implementation and machine-learning PPA modeling flow for a parameterized Verilog-2005 ALU (`WIDTH` 8/16/24/32, 5 adder architectures, 4 multiplier modes, optional 2-stage pipeline, and ICG + operand-isolation low-power gating) implemented in SkyWater `sky130A` using OpenLane 2.

> **Note**: The original synthetic power regression artifacts from the earlier repository have been preserved under [`legacy/`](legacy/). All results below come directly from open-source EDA runs (Yosys, OpenROAD, OpenSTA VCD analysis, Magic DRC, KLayout DRC, Netgen LVS, and Icarus Verilog / Verilator / SymbiYosys / cocotb).

---

## Repository Highlights

- **Parameterized RTL ([`rtl/`](rtl/))**:
  - **28 operations (`5`-bit opcode)**: `ADD`, `SUB`, `ADC`, `SBC`, `INC`, `DEC`, `NEG`, `CMP`, bitwise logic, unsigned/signed `MIN`/`MAX`, 5-mode logarithmic barrel shifter (`SLL`, `SRL`, `SRA`, `ROL`, `ROR`), and unsigned/signed multiplication (`MUL`, `MULS`). See [`docs/ISA.md`](docs/ISA.md), [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md), and [`docs/block_diagram.svg`](docs/block_diagram.svg).
  - **Adders**: Ripple-Carry, 2-level Hierarchical CLA, Carry-Select, Kogge-Stone, Brent-Kung.
  - **Multipliers**: Combinational Array, Wallace-Tree CSA, Radix-4 Modified Booth, or `NONE`.
  - **Low-Power & Pipeline**: Explicit `sky130_fd_sc_hd__dlclkp_1`-backed ICG module + operation-aware operand isolation (`LOW_POWER=1`) and optional 2-stage execution pipeline (`PIPELINE=1`).
- **Verification (`make sim`)**:
  - `verilator --lint-only -Wall` clean across 8 wrappers and parameter combinations.
  - **Formal equivalence**: SymbiYosys (`bitwuzla`) proof that all 5 adders match `a + b + cin`.
  - **8-bit exhaustive**: All `1,048,576` input/op/cin combinations (`0 FAIL`).
  - **Self-checking regression**: `1,302,057` directed + constrained-random vectors across 13 parameter configs (`0 FAIL`), plus `cocotb` tests and GitHub Actions CI.

---

## Phase 3 Physical Design Results (`sky130A`, TT Closed Signoff)

All six promoted designs in [`results/`](results/) passed `Magic DRC = 0`, `KLayout DRC = 0`, `Netgen LVS = 0`, `Antenna = 0`, `TT WNS >= 0`, `TT Hold WNS >= +0.251 ns`, `TT Max Slew = 0`, `TT Max Cap = 0`, and gate-level netlist simulation (`0 FAIL`). Full methodology and critical-path analysis live in [`docs/PHYSICAL_DESIGN.md`](docs/PHYSICAL_DESIGN.md).

> **Timing Corner Limitation**: Timing signoff is **closed at the TT corner (`nom_tt_025C_1v80`) only**. Worst Slow-Slow corner (`max_ss_100C_1v60`) WNS ranges from **`-2.73 ns` to `-7.03 ns`** at these aggressive TT clock targets. Headline frequencies use **actual closed target clock (`1000 / Target_Clk_ns`)**; slack-implied TT frequencies (`1000 / (T - WNS_tt)`) are listed for reference only. Power values use **GLS VCD OpenSTA (`P_vcd`)** rather than vectorless defaults.

| Design | Arch | Target Clk (ns) | Closed Freq TT (MHz) | Max SS WNS (ns) | Cell Area (um^2) | Cells | VCD Power @100MHz (uW) | Energy/Op (pJ) | GLS |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|
| `alu16_ripple_top` | `ripple_none` | 6.13 | **163.13** | -3.211 | 13,470.4 | 1,730 | **1,848.19** | 18.48 | 12,087 PASS |
| `alu16_cla_top` | `cla_none` | 5.22 | **191.57** | -3.342 | 17,874.6 | 2,238 | **2,313.40** | 23.13 | 1,087 PASS |
| `alu16_ks_top` | `kogge_stone_none` | 5.58 | **179.21** | -3.661 | 22,628.0 | 3,813 | **2,671.09** | 26.71 | 1,087 PASS |
| `alu16_lp_top` | `cla_wallace_lp` | 7.87 | **127.06** | -7.029 | 51,380.5 | 8,135 | **4,116.32** | 41.16 | 1,087 PASS |
| `alu16_mul_top` | `kogge_stone_wallace` | 9.00 | **111.11** | -4.331 | 45,611.2 | 7,046 | **5,644.16** | 56.44 | 1,087 PASS |
| `alu16_pipe_top` | `kogge_stone_wallace_pipe2` | 5.45 | **183.49** | -2.727 | 45,065.7 | 7,098 | **6,381.87** | 63.82 | 12,088 PASS |

- **Pipelining gain (closed clocks)**: `alu16_pipe_top` reaches **`183.49 MHz` vs `111.11 MHz`** on `alu16_mul_top` (**`+65.1%`**) at `13.1%` higher energy/op (`63.82` vs `56.44 pJ/op` at 100 MHz).
- **Low-power gating (`100 MHz`, `80%` idle with toggling inputs)**: `alu16_lp_top` reduces sequential power by **`-62.9%`**, clock power by **`-38.8%`**, and total power by **`-27.0%`** vs `alu16_mul_top` (`1,723.87` vs `2,360.80 uW`).

---

## Project Status

- [x] **Phase 0**: Environment, PDK setup, audit, legacy cleanup
- [x] **Phase 1**: Parameterized Verilog-2005 RTL & documentation
- [x] **Phase 2**: Self-checking, exhaustive, formal & cocotb verification (`make sim`)
- [x] **Phase 3**: OpenLane 2 RTL-to-GDS, GLS & VCD power closure across 6 designs
- [ ] **Phase 4**: Multi-width/architecture PPA dataset generation (`data/ppa_dataset.csv`)
- [ ] **Phase 5**: Leak-free ML modeling, SHAP explainability & CLI predictor
- [ ] **Phase 6**: Final documentation & resume polish
