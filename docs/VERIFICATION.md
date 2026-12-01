# Functional, Formal, & Gate-Level Verification (`make sim`)

All verification suites are automated by [`scripts/run_sim.py`](../scripts/run_sim.py) (`make lint` and `make sim`) and [`tb/tb_gls.v`](../tb/tb_gls.v) for post-route gate-level netlists.

---

## 1. Summary Matrix (Verified Clean Pass)

| Stage | Tool / Testbench | Scope Covered | Result | Runtime |
|---|---|---|---|---:|
| **Static Lint** | Verilator `5.055 devel` (`--lint-only -Wall`) | 9 wrappers (`rtl/wrappers/*.v`) + 16 `alu_top` parameter combos | **PASS** (0 errors) | < 2 s |
| **Formal Equivalence** | SymbiYosys (`tb/formal/equiv_adders.sby`) | All 5 structural adders (`ripple`, `cla`, `csel`, `kogge_stone`, `brent_kung`) vs `{1'b0, a} + {1'b0, b} + cin` | **PASS** (`k`-induction) | 0.75 s |
| **8-bit Exhaustive** | Icarus Verilog (`tb/tb_alu_exhaustive8.v`) | All `256 x 256 x 2 x 8` input/opcode combinations across 5 adders + 3 signed/unsigned multipliers | **1,048,576 PASS, 0 FAIL** | 65.20 s |
| **Self-Checking Regression** | Verilator (`tb/tb_alu_selfcheck.v`) | 13 parameterized configs (`WIDTH` 8, 16, 24, 32; all adders, Array/Wallace/Booth multipliers, `PIPELINE`, `LOW_POWER`) | **1,302,057 PASS, 0 FAIL** | ~1.4 s |
| **Golden Model (`cocotb`)** | `cocotb 2.1.0` + Python reference (`tb/cocotb/`) | 4 promoted top-level wrappers (`alu16_ripple_top`, `alu16_mul_top`, `alu16_lp_top`, `alu16_pipe_top`) | **4/4 PASS** | 85.05 s |
| **Gate-Level Simulation** | Icarus Verilog (`tb/tb_gls.v`) + `sky130_fd_sc_hd` cells | 6 Phase 3 promoted designs (1,087/1,088 vectors each) + 53 Batch 1/2 routed sweeps | **59/59 routed PASS (`0 FAIL`)** | — |
| **Extended Random GLS** | Icarus Verilog (`tb/tb_gls.v`, `NUM_RAND=12000`) | `alu16_ripple_top` (`12,087 PASS`) & `alu16_pipe_top` (`12,088 PASS`) | **24,175 PASS, 0 FAIL** | — |

---

## 2. Self-Checking Parameter Configurations (`[4/5]`)

| Config Name | Parameters (`WIDTH` / Adder / Mul / Pipe / LP) | Vectors Checked | Failures |
|---|---|---:|---:|
| `ripple_16` | `16` / `ripple` / `none` / `0` / `0` | 100,158 | 0 |
| `cla_16` | `16` / `cla` / `none` / `0` / `0` | 100,158 | 0 |
| `csel_16` | `16` / `csel` / `none` / `0` / `0` | 100,158 | 0 |
| `ks_16` | `16` / `kogge_stone` / `none` / `0` / `0` | 100,158 | 0 |
| `bk_16` | `16` / `brent_kung` / `none` / `0` / `0` | 100,158 | 0 |
| `mul_array_16` | `16` / `cla` / `array` / `0` / `0` | 100,158 | 0 |
| `mul_wal_16` | `16` / `kogge_stone` / `wallace` / `0` / `0` | 100,158 | 0 |
| `mul_booth_16` | `16` / `brent_kung` / `booth` / `0` / `0` | 100,158 | 0 |
| `lp_16` | `16` / `cla` / `wallace` / `0` / `1` | 100,158 | 0 |
| `pipe_16` | `16` / `kogge_stone` / `wallace` / `1` / `0` | 100,159 | 0 |
| `pipe_lp_8` | `8` / `cla` / `booth` / `1` / `1` | 100,159 | 0 |
| `pipe_24` | `24` / `brent_kung` / `wallace` / `1` / `0` | 100,159 | 0 |
| `ks_booth_32` | `32` / `kogge_stone` / `booth` / `0` / `0` | 100,158 | 0 |

---

## 3. Reproducing Locally

```bash
make lint      # Verilator -Wall across all 9 wrappers
make formal    # SymbiYosys k-induction adder proof
make cocotb    # cocotb golden testbench
make sim       # Full 5-stage suite -> writes sim/verification_report.txt
```
