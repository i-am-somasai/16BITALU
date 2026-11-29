# ALU Microarchitecture & RTL Design

![ALU Block Diagram](block_diagram.svg)

## 1. Parameter Space (`rtl/alu_top.v`)

| Parameter | Values | Default | Description |
|---|---|---|---|
| `WIDTH` | `8, 16, 24, 32` | `16` | Operand and result bitwidth (even, divisible by 4) |
| `ADDER_ARCH` | `0`: Ripple, `1`: CLA, `2`: Carry-Select, `3`: Kogge-Stone, `4`: Brent-Kung | `1` | Shared adder/subtractor architecture |
| `MUL_ARCH` | `0`: None, `1`: Array, `2`: Wallace Tree, `3`: Radix-4 Booth | `2` | `WIDTH x WIDTH -> 2*WIDTH` multiplier architecture |
| `PIPELINE` | `0`: 1-stage execution (2-cycle pin-to-pin), `1`: 2-stage execution (3-cycle) | `0` | Execution pipeline depth |
| `LOW_POWER` | `0`: Standard, `1`: ICG clock gating + operand isolation | `0` | Dynamic power suppression mode |

### Standalone Top-Level Wrappers (`rtl/wrappers/`)

| Wrapper | `ADDER_ARCH` | `MUL_ARCH` | `PIPELINE` | `LOW_POWER` | Purpose |
|---|---|---|---|---|---|
| `alu16_ripple_top` | Ripple (`0`) | None (`0`) | `0` | `0` | Area-minimal baseline ALU |
| `alu16_cla_top` | 2-Level CLA (`1`) | None (`0`) | `0` | `0` | Hierarchical lookahead ALU |
| `alu16_csel_top` | Carry-Select (`2`) | None (`0`) | `0` | `0` | Speculative block-carry trade-off |
| `alu16_ks_top` | Kogge-Stone (`3`) | None (`0`) | `0` | `0` | Minimum-depth prefix ALU |
| `alu16_bk_top` | Brent-Kung (`4`) | None (`0`) | `0` | `0` | Lower-wiring prefix ALU |
| `alu16_lp_top` | 2-Level CLA (`1`) | Wallace (`2`) | `0` | `1` | Low-power ICG + operand-isolated ALU |
| `alu16_mul_top` | Kogge-Stone (`3`) | Wallace (`2`) | `0` | `0` | Full 16-bit ALU with 32-bit multiplier |
| `alu16_pipe_top` | Kogge-Stone (`3`) | Wallace (`2`) | `1` | `0` | 2-stage pipelined full ALU for higher Fmax |

---

## 2. Sub-Block Implementations

### 2.1 Adder Family (`rtl/adders/`)
All five adders implement `{cout, sum} = a + b + cin` and are wrapped by `adder_unit.v`:
- **`adder_ripple`**: Structural 1-bit full-adder chain (`O(W)` carry delay, minimal cell count).
- **`adder_cla`**: Hierarchical 4-bit `adder_cla4` blocks with 2nd-level super-group lookahead carry logic (`O(log W)` delay).
- **`adder_csel`**: 4-bit blocks where blocks `1..NBLK-1` compute two speculative ripple sums (`cin=0` and `cin=1`) in parallel and select via `blk_c[i]`.
- **`adder_kogge_stone`**: Logarithmic parallel-prefix graph (`ceil(log2 W)` stages, fanout-2 per cell, highest routing/area cost, lowest logic depth).
- **`adder_brent_kung`**: Up-sweep reduction tree + down-sweep inverse tree padded internally to the next power of 2 (`W_PAD <= 32`) so `WIDTH=24` works identically with ~half the prefix nodes of Kogge-Stone.

### 2.2 Multiplier Family (`rtl/multipliers/`)
All multipliers support both unsigned (`MUL`, `is_signed=0`) and signed (`MULS`, `is_signed=1`) and expose `(sum_vec, carry_vec)` prior to the final `2*WIDTH`-bit carry-propagate adder:
- **`mul_array`**: Baugh-Wooley partial-product matrix reduced by `WIDTH - 1` linear carry-save stages (`O(W)` CSA depth).
- **`mul_wallace`**: Baugh-Wooley partial-product matrix reduced by parallel 3:2 CSA groups (`O(log W)` CSA depth).
- **`mul_booth`**: Radix-4 Booth recoder on `(WIDTH+2)`-bit sign/zero-extended operands producing `WIDTH/2 + 1` partial products plus one packed hot-1 correction row, reduced via a 3:2 CSA tree.

### 2.3 Barrel Shifter (`rtl/alu_barrel_shifter.v`)
Logarithmic `ceil(log2 W)`-stage mux tree supporting `SLL`, `SRL`, `SRA`, `ROL`, and `ROR`, with deterministic `b >= WIDTH` saturation and exact `shift_carry` computation.

### 2.4 Two-Stage Execution Pipeline (`PIPELINE = 1`)
To balance Stage 1 and Stage 2 delays across both arithmetic and multiply paths:
- **Stage 1 (`in_reg -> pipe_reg`)**: Low `WIDTH/2` adder slice, multiplier CSA reduction tree -> `(mul_sum_vec, mul_carry_vec)`, full barrel shifter, and logic/min-max unit.
- **Stage 2 (`pipe_reg -> out_reg`)**: High `WIDTH/2` adder slice fed by `add_lo_cout_q`, final `2*WIDTH`-bit multiplier carry-propagate add (`mul_sum_q + mul_carry_q`), and `alu_result_mux`.

---

## 3. Low-Power Implementation (`LOW_POWER = 1`) & Limits

1. **Glitch-Free Integrated Clock Gating (`rtl/alu_icg.v`)**:
   - Uses a negative-level-sensitive enable latch (`always @(*) if (!clk) en_lat = en | te;`) feeding `gclk = clk & en_lat` for portable RTL simulation, and instantiates `sky130_fd_sc_hd__dlclkp_1` when `USE_SKY130_ICG` is defined in physical synthesis.
   - Clock enables incorporate `~rst_n` (`en | ~rst_n`) so synchronous reset always receives a clock edge.
   - Control validity flip-flops (`valid_s1`, `valid_s2`, `valid_out`) remain on the ungated `clk` so `valid_out` deasserts cleanly when `en == 0`.
2. **Operation-Aware Operand Isolation**:
   - When `valid_s1 == 0`, all functional-unit inputs clamp to `0` / `OP_NOP`.
   - Even when `valid_s1 == 1`, multiplier inputs (`mul_a_in, mul_b_in`) clamp to `0` on non-multiply opcodes, shifter inputs clamp to `0` on non-shift opcodes, and adder inputs clamp to `0` on non-adder opcodes, preventing speculative combinational toggling in idle datapaths.
3. **Documented Limits**:
   - Isolation AND/mux gates add minor area and setup delay on operand paths.
   - Static leakage power is unaffected (no power-gating / MTCMOS sleep switches).
   - `en = 1` continuous streams only benefit from **intra-cycle** unit isolation (e.g., multiplier silenced during `ADD`), whereas bursty `en` patterns benefit from both ICG clock tree savings and idle isolation.

---

## 4. Verilator `-Wall` Lint Policy & Waivers

All RTL modules pass `verilator --lint-only -Wall` across `WIDTH in {8, 16, 24, 32}` and all `ADDER_ARCH`, `MUL_ARCH`, `PIPELINE`, and `LOW_POWER` combinations. Only four narrow, intentional waivers exist:
1. `alu_icg.v` (`LATCH`): Intentional negative-level-sensitive ICG latch when `USE_SKY130_ICG` is undefined.
2. `adder_brent_kung.v` (`UNUSEDSIGNAL`), `adder_cla.v` (`UNUSEDSIGNAL`): Power-of-2 prefix padding wires above `WIDTH-1` (e.g., `WIDTH=24` padded to `32`) and final super-group carry wire `sup_c[NSUP]`.
3. `mul_unit.v` (`UNUSEDSIGNAL`), `alu_result_mux.v` (`UNUSEDSIGNAL`), `alu_top.v` (`UNUSEDSIGNAL`): Unused multiplier/test_mode/split-stage signals tied off in disabled `generate` branches (`MUL_ARCH == 0`, `PIPELINE == 0/1`, `LOW_POWER == 0`).
4. `alu_barrel_shifter.v` (`UNUSEDSIGNAL`): Unused bits of `{1'b0, a} << shamt_eff` and `{a, 1'b0} >> shamt_eff` used solely to extract `shift_carry` without width-mismatch arithmetic.
