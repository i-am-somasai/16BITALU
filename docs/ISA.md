# 16-Bit Parameterized ALU Instruction Set Architecture (ISA)

## 1. Top-Level Interface (`alu_top`)

| Port | Direction | Width | Description |
|---|---|---|---|
| `clk` | Input | 1 | System clock (rising-edge triggered) |
| `rst_n` | Input | 1 | Active-low **synchronous** reset (`result=0`, `result_hi=0`, `flags=0`, `valid_out=0`) |
| `en` | Input | 1 | Input valid / clock-gating enable (`1` accepts operand tuple on `posedge clk`) |
| `test_mode` | Input | 1 | DFT ICG bypass (`0` for normal operation; `1` forces gated clocks active) |
| `a` | Input | `WIDTH` | Primary operand `A` (default `WIDTH = 16`; supports `8, 16, 24, 32`) |
| `b` | Input | `WIDTH` | Secondary operand `B` or shift/rotate count |
| `opcode` | Input | 5 | 5-bit operation selector (`5'h00`–`5'h1B`) |
| `carry_in` | Input | 1 | Carry-in bit for `ADC` and `SBC` |
| `result` | Output | `WIDTH` | Primary ALU output (low `WIDTH` bits for `MUL`/`MULS`) |
| `result_hi` | Output | `WIDTH` | Upper `WIDTH` bits of `2*WIDTH` product for `MUL`/`MULS` (`0` otherwise) |
| `flags` | Output | 5 | Status vector `{P, V, C, N, Z}` (`flags[4:0]`) |
| `valid_out` | Output | 1 | Asserted high for 1 cycle when output corresponds to an `en=1` transaction |

### Timing & Latency Policy
- **Synchronous Reset**: Sampled on `posedge clk` when `rst_n == 0`. When `LOW_POWER == 1`, the ICG enable expression (`en | ~rst_n`) guarantees gated clock edges occur during reset.
- **`PIPELINE = 0` (Registered I/O, 1-Stage Execution)**: Pin-to-pin latency is **2 clock cycles** (`in_reg` -> combinational datapath -> `out_reg`).
- **`PIPELINE = 1` (2-Stage Execution Pipeline)**: Pin-to-pin latency is **3 clock cycles** (`in_reg` -> Stage 1 -> `pipe_reg` -> Stage 2 -> `out_reg`).
- **Output Hold**: When `en == 0`, `valid_out` deasserts after pipeline drain and `(result, result_hi, flags)` hold their last valid values.

---

## 2. Status Flag Definitions (`flags[4:0]`)

| Bit | Name | Mnemonic | General Definition |
|---|---|---|---|
| `flags[0]` | `Z` | Zero | `1` if output is zero (`{result_hi, result} == 0` for `MUL`/`MULS`; `add_sum == 0` for `CMP`; `result == 0` otherwise) |
| `flags[1]` | `N` | Negative | Sign bit of active result (`result_hi[W-1]` for `MUL`/`MULS`; `add_sum[W-1]` for `CMP`; `result[W-1]` otherwise) |
| `flags[2]` | `C` | Carry / ~Borrow | Unsigned carry-out (`~borrow` on subtraction: `1` when `a >= b`), or last bit shifted/wrapped out on shifts/rotates, or `|result_hi` for `MUL` |
| `flags[3]` | `V` | Overflow | Two's-complement signed overflow `(op_a[W-1] == op_b[W-1]) && (sum[W-1] != op_a[W-1])` for adder ops; product fits-in-`WIDTH` check for `MUL`/`MULS`; `0` otherwise |
| `flags[4]` | `P` | Even Parity | `~^result` (1 when `result` has an even number of `1` bits; `~^add_sum` for `CMP`) |

---

## 3. Complete 5-Bit Opcode Table

Let `W = WIDTH`, `SHAMT_W = ceil(log2(W))`, and `M = (1 << W) - 1`.

| Opcode | Mnemonic | Operation | `result` | `result_hi` | `Z` | `N` | `C` | `V` | `P` |
|---|---|---|---|---|---|---|---|---|---|
| `5'h00` | `NOP` | No-op / Zero | `0` | `0` | `1` | `0` | `0` | `0` | `~^0` |
| `5'h01` | `ADD` | Unsigned/Signed Add | `(a + b)[W-1:0]` | `0` | `sum==0` | `sum[W-1]` | `cout` | `ovf_add` | `~^sum` |
| `5'h02` | `SUB` | Subtract (`a - b`) | `(a + ~b + 1)[W-1:0]` | `0` | `diff==0` | `diff[W-1]` | `~borrow` (`a>=b`) | `ovf_sub` | `~^diff` |
| `5'h03` | `ADC` | Add with Carry | `(a + b + carry_in)[W-1:0]` | `0` | `sum==0` | `sum[W-1]` | `cout` | `ovf_adc` | `~^sum` |
| `5'h04` | `SBC` | Subtract with Carry (`a + ~b + carry_in`) | `(a + ~b + carry_in)[W-1:0]` | `0` | `diff==0` | `diff[W-1]` | `cout` (`~borrow`) | `ovf_sbc` | `~^diff` |
| `5'h05` | `INC` | Increment `A` (`a + 1`) | `(a + 1)[W-1:0]` | `0` | `sum==0` | `sum[W-1]` | `cout` (`a==M`) | `ovf_inc` | `~^sum` |
| `5'h06` | `DEC` | Decrement `A` (`a + ~1 + 1`) | `(a - 1)[W-1:0]` | `0` | `diff==0` | `diff[W-1]` | `a >= 1` | `a == 2^(W-1)` | `~^diff` |
| `5'h07` | `NEG` | Two's-Complement Negate (`0 - a`) | `(~a + 1)[W-1:0]` | `0` | `a==0` | `res[W-1]` | `a==0` | `a == 2^(W-1)` | `~^res` |
| `5'h08` | `AND` | Bitwise AND | `a & b` | `0` | `res==0` | `res[W-1]` | `0` | `0` | `~^res` |
| `5'h09` | `OR` | Bitwise OR | `a | b` | `0` | `res==0` | `res[W-1]` | `0` | `0` | `~^res` |
| `5'h0A` | `XOR` | Bitwise XOR | `a ^ b` | `0` | `res==0` | `res[W-1]` | `0` | `0` | `~^res` |
| `5'h0B` | `NOT` | Bitwise NOT `A` | `~a` | `0` | `res==0` | `res[W-1]` | `0` | `0` | `~^res` |
| `5'h0C` | `NAND` | Bitwise NAND | `~(a & b)` | `0` | `res==0` | `res[W-1]` | `0` | `0` | `~^res` |
| `5'h0D` | `NOR` | Bitwise NOR | `~(a | b)` | `0` | `res==0` | `res[W-1]` | `0` | `0` | `~^res` |
| `5'h0E` | `XNOR` | Bitwise XNOR | `~(a ^ b)` | `0` | `res==0` | `res[W-1]` | `0` | `0` | `~^res` |
| `5'h0F` | `PASSB` | Pass Operand `B` | `b` | `0` | `res==0` | `res[W-1]` | `0` | `0` | `~^res` |
| `5'h10` | `SLL` | Logical Shift Left | `(b>=W) ? 0 : (a << b)` | `0` | `res==0` | `res[W-1]` | last shifted-out bit | `0` | `~^res` |
| `5'h11` | `SRL` | Logical Shift Right | `(b>=W) ? 0 : (a >> b)` | `0` | `res==0` | `res[W-1]` | last shifted-out bit | `0` | `~^res` |
| `5'h12` | `SRA` | Arithmetic Shift Right | `(b>=W) ? {W{a[W-1]}} : ($signed(a) >>> b)` | `0` | `res==0` | `res[W-1]` | last shifted-out bit | `0` | `~^res` |
| `5'h13` | `ROL` | Rotate Left (`rot = b mod W`) | `(a <<< rot)` | `0` | `res==0` | `res[W-1]` | `rot==0 ? 0 : res[0]` | `0` | `~^res` |
| `5'h14` | `ROR` | Rotate Right (`rot = b mod W`) | `(a >>> rot)` | `0` | `res==0` | `res[W-1]` | `rot==0 ? 0 : res[W-1]` | `0` | `~^res` |
| `5'h15` | `CMP` | Compare (`a - b`, flags only) | `0` | `0` | `a==b` | `diff[W-1]` | `a >= b` | `ovf_sub` | `~^diff` |
| `5'h16` | `MINU` | Unsigned Minimum | `(a < b) ? a : b` | `0` | `res==0` | `res[W-1]` | `0` | `0` | `~^res` |
| `5'h17` | `MAXU` | Unsigned Maximum | `(a > b) ? a : b` | `0` | `res==0` | `res[W-1]` | `0` | `0` | `~^res` |
| `5'h18` | `MINS` | Signed Minimum | `($signed(a) < $signed(b)) ? a : b` | `0` | `res==0` | `res[W-1]` | `0` | `0` | `~^res` |
| `5'h19` | `MAXS` | Signed Maximum | `($signed(a) > $signed(b)) ? a : b` | `0` | `res==0` | `res[W-1]` | `0` | `0` | `~^res` |
| `5'h1A` | `MUL` | Unsigned Multiply (`MUL_ARCH != 0`) | `(a * b)[W-1:0]` | `(a * b)[2W-1:W]` | `prod==0` | `prod[2W-1]` | `|result_hi` | `|result_hi` | `~^result` |
| `5'h1B` | `MULS` | Signed Multiply (`MUL_ARCH != 0`) | `($signed(a) * $signed(b))[W-1:0]` | `($signed(a) * $signed(b))[2W-1:W]` | `prod==0` | `prod[2W-1]` | `0` | `result_hi != {W{result[W-1]}}` | `~^result` |
| `5'h1C`–`5'h1F` | Reserved | Safe Default | `0` | `0` | `1` | `0` | `0` | `0` | `~^0` |

*Notes*:
- When `MUL_ARCH == 0` (`MUL_NONE`), `MUL` and `MULS` return `result = 0`, `result_hi = 0`, `flags = {~^0, 0, 0, 0, 1}`.
- For `SLL`/`SRL`: if `b == 0`, `C = 0`; if `0 < b < W`, `C = a[W - b]` (`SLL`) or `a[b - 1]` (`SRL`); if `b == W`, `C = a[0]` (`SLL`) or `a[W-1]` (`SRL`); if `b > W`, `C = 0`.
- For `SRA`: if `b == 0`, `C = 0`; if `0 < b < W`, `C = a[b - 1]`; if `b >= W`, `C = a[W-1]`.
- For `ROL`/`ROR`: rotation distance uses `b[SHAMT_W-1:0]` (exact `b mod W` for `W in {8, 16, 32}`; for `W = 24`, `b[4:0] >= 24 ? b[4:0] - 24 : b[4:0]`).
