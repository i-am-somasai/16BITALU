# Parameterized ALU: RTL-to-GDS on sky130A and ML PPA Estimation

[![RTL Lint & Verification CI](https://github.com/i-am-somasai/16BITALU/actions/workflows/ci.yml/badge.svg)](https://github.com/i-am-somasai/16BITALU/actions/workflows/ci.yml)

This project implements a parameterized Verilog-2005 ALU and takes six 16-bit configurations through RTL-to-GDS signoff on SkyWater `sky130A` using OpenLane 2, closing typical-corner frequencies up to 191.57 MHz (`alu16_cla_top`) with +65.1% closed clock speed from 2-stage pipelining (`183.49` vs `111.11 MHz`). It also trains leak-free ML models on 67 routed OpenLane runs (43 distinct designs) to predict post-route area, cell count, 100 MHz VCD power, and typical-corner critical delay. Regularized log-linear models from OpenLane synthesis features cut post-route area and 100 MHz VCD power error to 4.73% and 7.14% MAPE vs 6.88% and 13.74% for a median synthesis-ratio baseline.

- **Widths & ISA**: 8 to 32 bits, 28 opcodes.
- **Architectures**: 5 adder architectures, 3 multiplier architectures plus multiplier-less, optional 2-stage pipelining, and integrated clock gating.
- **Flow**: RTL verification, OpenLane 2 RTL-to-GDS on `sky130A`, and leak-free ML PPA estimation.

---

## Design and Layout

![alu16_pipe_top sky130A layout](docs/img/alu16_pipe_top_layout.png)

*Routed `sky130A` layout of `alu16_pipe_top` (`kogge_stone + wallace`, 2-stage pipeline).*

This routed layout achieves a `5.45 ns` typical-corner clock (`183.49 MHz`), `45,065.7 um^2` stdcell area, and `7,098` cells, with zero Magic/KLayout DRC, LVS, or antenna errors. The top-level module `alu_top` (`rtl/alu_top.v`) supports operand widths `8`, `16`, `24`, and `32` across 28 operations: `ADD`, `SUB`, `ADC`, `SBC`, `INC`, `DEC`, `NEG`, `CMP`, bitwise operations, signed/unsigned `MIN`/`MAX`, a logarithmic barrel shifter (`SLL`, `SRL`, `SRA`, `ROL`, `ROR`), and unsigned/signed multiplication (`MUL`, `MULS`). Design variants select structural adders (ripple-carry, 2-level CLA, carry-select, Kogge-Stone, Brent-Kung), multipliers (combinational array, Wallace tree, Radix-4 Booth, or none), 2-stage execution pipelining (`PIPELINE=1`), and a `sky130_fd_sc_hd__dlclkp_1` clock-gating plus operand-isolation mode (`LOW_POWER=1`). Details live in [docs/ISA.md](docs/ISA.md) and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Flow Overview

```
rtl/*.v -> make lint (Verilator) & make sim (SBY + 1.05M exhaustive + 1.30M self-check + cocotb)
        -> OpenLane 2 PrePNR Synthesis (steps 06+12, ~17.3 s mean) -> netlist structural features
        -> OpenLane 2 Place & Route + Signoff (DRC/LVS/Antenna) -> GLS + 100 MHz VCD OpenSTA power
        -> data/ppa_dataset.csv (267 rows: 67 PnR + 200 synth) -> ml/prepare_data.py -> data/ml_table.csv
        -> ml/train.py & ml/evaluate.py (design_id GroupKFold CV + SHAP) -> ml/predict.py
```

---

## Results

### Closed 16-bit Baseline Architectures (`sky130A`, Typical Corner)

All six 16-bit layouts in `results/` passed Magic DRC, KLayout DRC, Netgen LVS, antenna checks, and gate-level simulation (`0 FAIL`). Clock frequencies report closed target frequency (`1000 / Target_Clk_ns`) at `nom_tt_025C_1v80`; timing is not closed at the slow corner (`max_ss_100C_1v60` WNS is `-2.73` to `-7.03 ns`). Power values come from OpenSTA driven by identical 100 MHz GLS VCD activity (`tb/tb_gls.v`). See [docs/PHYSICAL_DESIGN.md](docs/PHYSICAL_DESIGN.md) and [docs/VERIFICATION.md](docs/VERIFICATION.md).

| Design | Architecture | Target Clk (ns) | Closed Freq TT (MHz) | Max SS WNS (ns) | Stdcell Area (um^2) | Cells | 100 MHz VCD Power (uW) | Energy/Op (pJ) |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| `alu16_ripple_top` | `ripple_none` | 6.13 | 163.13 | -3.211 | 13,470.4 | 1,730 | 1,848.19 | 18.48 |
| `alu16_cla_top` | `cla_none` | 5.22 | 191.57 | -3.342 | 17,874.6 | 2,238 | 2,313.40 | 23.13 |
| `alu16_ks_top` | `kogge_stone_none` | 5.58 | 179.21 | -3.661 | 22,628.0 | 3,813 | 2,671.09 | 26.71 |
| `alu16_lp_top` | `cla_wallace_lp` | 7.87 | 127.06 | -7.029 | 51,380.5 | 8,135 | 4,116.32 | 41.16 |
| `alu16_mul_top` | `kogge_stone_wallace` | 9.00 | 111.11 | -4.331 | 45,611.2 | 7,046 | 5,644.16 | 56.44 |
| `alu16_pipe_top` | `kogge_stone_wallace_pipe2` | 5.45 | 183.49 | -2.727 | 45,065.7 | 7,098 | 6,381.87 | 63.82 |

Notes on comparisons:
- Pipelining (`alu16_pipe_top` vs `alu16_mul_top`): +65.1% closed TT frequency (`183.49` vs `111.11 MHz`) at +13.1% 100 MHz energy per op (`63.82` vs `56.44 pJ/op`).
- Low-power variant (`alu16_lp_top` vs `alu16_mul_top`): shows -27.1% 100 MHz VCD power (`4,116.32` vs `5,644.16 uW`) at +12.6% stdcell area (`51,380.5` vs `45,611.2 um^2`). This comparison mixes two changes (CLA + clock gating vs Kogge-Stone without gating), so the power delta is not clock gating alone. Under an 80% idle toggling-input test at 100 MHz (`results/lp_power_comparison.csv`), `alu16_lp_top` reduces sequential power by -62.9%, clock power by -38.8%, and total power by -27.0% (`1,723.87` vs `2,360.80 uW`).

### Post-Route PPA ML Models vs. Baselines

All splits group by `design_id` (43 distinct designs; never shared across train and validation). Headline numbers below use repeated `3x5` `GroupKFold` (`15` folds) on `data/ml_table.csv`; missing VCD power (`8` failed/unrouted runs) is omitted rather than imputed. Set A uses only the 9 RTL and config parameters; Set B adds OpenLane pre-PnR synthesis and netlist structural features (`nl_*`, `struct_*`). See [docs/ML_REPORT.md](docs/ML_REPORT.md).

| Target | `n` | Mean Baseline MAPE | Synthesis-Ratio Baseline MAPE | Best Set A Model (Config Only) | Set A MAPE (± std) | Best Set B Model (Config+Synth+NL) | Set B MAPE (± std) | Set B R^2 (± std) | Set B Small Holdout MAPE (`n=10`, 8 designs) |
|---|---:|---:|---:|---|---:|---|---:|---:|---:|
| `stdcell_area_um2` | 67 | 52.18% | 6.88% ± 1.43% | `gbr` | 16.50% ± 3.30% | `lasso` | 4.73% ± 1.28% | 0.969 ± 0.019 | 4.90% |
| `cell_count` | 67 | 57.67% | 7.79% ± 2.18% | `mlp` | 18.45% ± 4.88% | `ridge` | 6.02% ± 2.01% | 0.965 ± 0.043 | 4.81% |
| `pwr_100mhz_vcd_tot_uw` | 59 | 47.32% | 13.74% ± 3.34% | `mlp` | 14.86% ± 4.53% | `lasso` | 7.14% ± 1.93% | 0.919 ± 0.116 | 7.20% |
| `crit_path_delay_tt_ns` | 67 | 30.58% | 11.66% ± 2.29% | `mlp` | 11.55% ± 2.83% | `lasso` | 9.31% ± 2.08% | 0.803 ± 0.183 | 7.41% |

Key ML findings:
- Config-only models (Set A) cut MAPE substantially against the mean baseline (from 30.6–57.7% down to 11.6–18.5%), though they still trail running synthesis once (~17.3 s) and scaling by the median post/pre ratio (except marginal parity on delay).
- With synthesis features (Set B), Lasso and Ridge outperform the synthesis-ratio baseline across all four targets and halve power error (7.14% vs 13.74%), whereas tree models (`rf`, `gbr`, `lgbm`) fail to extrapolate across the ~10x bitwidth range (`9%–12%` CV MAPE) and lose to the ratio baseline on area and cells.

---

## Problems We Hit and How We Solved Them

- **Ripple vs. Kogge-Stone converging in full-ALU PnR**: Standalone Yosys mapped Kogge-Stone 2.60x faster than Ripple (`2.375` vs `6.184 ns`), yet full-ALU PnR closed near 163–179 MHz (`alu16_cla_top` won at 191.57 MHz). Path inspection showed three reasons: Yosys flattening let ABC restructure ripple carries (`4.851 ns` pre-PnR), the worst path ran through opcode decode, the 28-op result mux, and the 16-bit XOR parity flag (`~3.5–4.0 ns` floor), and `alu16_ks_top` bloated with 1,430 heuristic antenna diodes (`3,813` cells, `77,673 um` wire).
- **Heuristic diode bloat vs. antenna failures**: `alu16_ks_top` at default `HEURISTIC_ANTENNA_THRESHOLD=90` inserted 1,430 diodes, while disabling heuristic diodes on `alu16_lp_top` left 5 antenna violations. Tuning `alu16_lp_top` to `HEURISTIC_ANTENNA_THRESHOLD=130`, margin 65, 15 iterations, and 40% utilization cleared Antenna=0; sweeps standardized threshold 130 (`flow_version=ol2_v1`), though 8 tight/dense sweep runs still logged antenna failures.
- **CTS root-buffer max-capacitance failure on pipelined multiplier**: Four trials of `alu16_pipe_top` failed `cap_tt=1` (`0.234–0.258 pF` on `clkbuf_0_clk/X` vs `0.200 pF` limit). Adding `"CTS_DISTANCE_BETWEEN_BUFFERS": 40` built a 31-buffer 5-level H-tree (`cap_tt=0`, 183.49 MHz).
- **Detailed-routing stalls at tight clocks**: Dense 24-bit routing (`b2_w24_cla_nomul_p0lp0_u49d87_c10p09_d1`, 49% util / 87% density) hit the 1,500 s per-run limit inside `44-openroad-detailedrouting` on both initial and relaxed retries; both were kept as `partial_fail` rather than blocking the queue.
- **Vectorless power missing clock gating**: OpenSTA vectorless estimates (0.2 toggle assumption) reported `1,660.0 uW` on `alu16_lp_top` vs `5,230.1 uW` closed-clock VCD (`3.15x` low), and across all 10 routed `LOW_POWER=1` runs (`1` `dlclkp_1` `alu16_lp_top` + `9` latch + AND `b2_*`) the median vectorless-to-VCD ratio was `0.321` (`627.8` vs `2,903.6 uW`), vs `0.968` on `LOW_POWER=0` (`n=49`). Fixed 100 MHz GLS VCD power was adopted as the primary label.
- **Low-power hold violations (root cause found)**: All 56 `LOW_POWER=0` runs passed TT hold (`min 0.000 ns`), whereas 10 of 11 `LOW_POWER=1` runs failed TT hold (`-0.002` to `-0.020 ns`, median `-0.0081 ns`) at step 75. The sweep runs omitted `USE_SKY130_ICG`, so they synthesized the behavioral latch + AND clock gate (`sky130_fd_sc_hd__dlxtn_1`) instead of `sky130_fd_sc_hd__dlclkp_1`. One re-run of `b2_w8_rip_wal_p0lp1_u34d80_c14p82_d4` with `USE_SKY130_ICG` (with or without `LINTER_INCLUDE_PDK_MODELS: true`) closed TT hold (`+0.3259 ns` vs `-0.0198 ns`, `0` hold violations across all corners). The 10 recorded `LOW_POWER=1` rows were not re-run.
- **Standalone Yosys synthesis mismatch & Batch 1 confounding**: Initial standalone Yosys+STA numbers ignored strategy/clock constraints across identical widths/adders and inflated `stdcell_area / synth_area` to `2.225 ± 0.382x`. Batch 1 also coupled `PL_TARGET_DENSITY_PCT = FP_CORE_UTIL + 10` (`r = 1.000`) and skewed strategies. Batch 2 replaced standalone synthesis with OpenLane `steps 06+12` (separating `50/50` multi-run groups, area ratio `1.162 ± 0.115x`) and used stratified Latin-Hypercube sampling (`r = 0.008` util/density correlation in PnR).
- **Container restarts, 8 GB RAM limits, and sandbox setup**: Four Batch 1 runs died on container restarts; Batch 2 moved to a host `systemd-run --user` unit (`MemoryMax=3049M`, `MemorySwapMax=2G`, `systemd-inhibit`), peaking at 2.4 GB RAM / 621 MB swap. During ML work, OpenBLAS multithreading spun at 380% CPU until pinned via `OPENBLAS_NUM_THREADS=1`, and cloning into a 674 MB `/tmp` `tmpfs` broke `make setup` with `Errno 28` (fixed by creating `$HOME/.cache/pip_tmp` in `Makefile` and verifying on `/home`).
- **Replacement of synthetic-power prototype**: The original `legacy/ml/` code generated labels from `alu_scale * (0.8*y_toggles + 0.1*a_hw + 0.1*b_hw) * en + noise`; it has been moved to `legacy/` with provenance notes ([legacy/ml/README.md](legacy/ml/README.md)).

---

## How Long Things Take

Measured directly with `time` (and recorded run logs) on **AMD Ryzen 5 5500U (6C/12T), 8 GB RAM (6,739 MiB OS-visible + 8,191 MiB swap), Ubuntu 26.04.1 LTS**:

| Workload / Step | Scope | Measured Wall Time |
|---|---|---:|
| `make lint` | Verilator `-Wall` across 9 wrappers | 1.19 s |
| `make formal` | SymbiYosys k-induction across 5 adders | 0.73 s |
| 8-bit exhaustive sim (`iverilog`/`vvp`) | 1,048,576 unit evaluations | 65.32 s |
| `make sim` (full 5-stage suite) | Lint + SBY + 8-bit exhaustive + 1.30M self-check + 4 cocotb | 2m 43.36 s (163.4 s) |
| `make setup` | Fresh Python `.venv` + requirements install | 46.96 s |
| `make dataset` | Build `data/ml_table.csv` from `data/ppa_dataset.csv` | 0.65 s |
| `make ml` | Data prep + `3x5` GroupKFold + Holdout + LOFO + Clean sensitivity + SHAP/plots | 10m 57.89 s |
| Single OpenLane PnR run (`alu16_ripple_top`) | Fresh full RTL-to-GDS (`-j 8`, `12.0 ns` target) | 3m 57.98 s (238.0 s) |
| 6 closed 16-bit OpenLane PnR runs (from archive) | `ripple` `285.9s`, `cla` `326.4s`, `ks` `448.3s`, `mul` `533.9s`, `pipe` `653.7s`, `lp` `833.1s` | 285.9–833.1 s / run |
| OpenLane synthesis-stage (`steps 06+12`, `n=175`) | PrePNR synthesis + netlist feature extraction | 17.28 s mean (12.0 s med, 8–62 s) |
| Sweep PnR averages by width (`n=67`) | `8b`: 218.6s (n=14), `16b`: 395.3s (n=27), `24b`: 724.2s (n=17), `32b` (no mul): 452.2s (n=9) | 100.0–1,500.2 s / run |
| Sweep PnR averages by family (`n=67`) | `adder_only`: 396.9s, `mul_other`: 466.8s, `lowpower`: 482.2s, `pipelined`: 618.7s | — |
| Full Sweep Campaigns | Batch 1 (`50` runs): `2.39 h` (`8,592.6 s`); Batch 2 (`211` rows): `5.98 h` (`21,545.5 s`) | ~8.4 h total sweep rows |

---

## How to Run It

### Prerequisites
- Python 3.10+ (`python3 -m venv`, verified on 3.14.9)
- Open-source RTL/formal tools (required only for `make lint` / `make sim`): Verilator (`5.055 devel`), Icarus Verilog (`14.0 devel`), Yosys (`0.71+77`), SymbiYosys (`v0.71`).
- OSS CAD Suite tools come from `OSS_PATH` or the system `PATH`; an OpenLane 2 checkout outside `~/openlane2` is found through `OPENLANE2_DIR`.
- **OpenLane 2 (`v2.3.10`)** + SkyWater `sky130A` PDK + OpenROAD + OpenSTA + Magic (`8.3.489`) + KLayout (`0.29.4`) must be installed separately (via Determinate Nix `openlane2` flake or Docker) only if running physical design or sweeps.

### Execution Paths

1. **ML only from the saved dataset (~11.8 min setup + train + eval; zero EDA tools needed)**:
   ```bash
   make setup
   make ml
   .venv/bin/python ml/predict.py --width 16 --adder cla --mul wallace --pipeline 1 --clock 8.5
   ```
2. **Functional and formal verification (~2.7 min after `make setup`)**:
   ```bash
   make lint
   make sim
   ```
3. **Full RTL-to-GDS for one design (~4–14 min) and full sweep (~8+ hours on 8 GB laptop)**:
   ```bash
   make pd DESIGN=alu16_ripple_top JOBS=8
   .venv/bin/python scripts/sweep_ppa.py --batch batch2 --jobs 8 --max-wall-s 35400
   ```

*Note*: Fresh-clone verification (`git clone` -> `make setup` -> `make lint` -> `make sim` -> `make ml` -> `ml/predict.py`) passed on the saved dataset without running a fresh-clone PnR sweep; single-design OpenLane PnR (`alu16_ripple_top`) was verified separately via `nix develop` with `time`. GitHub Actions CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) installs pinned OSS CAD Suite (`2026-11-22`) and Python `3.14`, runs `make lint`, `make formal`, 8-bit exhaustive simulation, the 100k+ Verilator self-check matrix, all 4 `cocotb` wrappers, `make dataset`, and a 1-seed ML train/evaluate/`predict.py` check on the saved dataset; it does not run OpenLane 2 PnR.

---

## Repository Layout

```
.
├── rtl/            Verilog-2005 ALU core, 5 adders, 3 multipliers, ICG, and wrappers
├── tb/             Formal SBY, 8-bit exhaustive, Verilator self-check, cocotb, and GLS tests
├── physical/       OpenLane 2 per-design configuration JSON files
├── scripts/        Verification, RTL-to-GDS, report parsing, archiving, and sweep runners
├── data/           ppa_dataset.csv (267 rows), ml_table.csv (67 rows), raw_runs.csv, plans
├── ml/             prepare_data.py, train.py, evaluate.py, predict.py, notebook, models/, outputs/
├── results/        Closed GDS/LEF/SPEF/reports, ppa_summary.csv, 88 compact run_archive/ dirs
├── docs/           ARCHITECTURE.md, ISA.md, VERIFICATION.md, PHYSICAL_DESIGN.md, ML_REPORT.md, DATA_DICTIONARY.md, CHANGELOG.md
└── legacy/         Archived broken snippets, v1 RTL, and replaced synthetic-power ML work
```

---

## Limitations

1. **Typical-corner timing closure only**: Signoff timing is closed at `nom_tt_025C_1v80` only. Slow-corner (`max_ss_100C_1v60`) setup WNS ranges from `-2.73 ns` to `-7.03 ns` on the six aggressive 16-bit baselines (relaxed `12.0 ns` CLA/KS runs closed SS setup).
2. **Dataset size, family skew, and missing 32-bit multipliers**: `data/ml_table.csv` contains 67 post-route rows across 43 designs (`44` `adder_only`, `12` `pipelined`, `6` `lowpower`, `5` `mul_other`). Leave-One-Family-Out metrics for `lowpower` (`6`) and `mul_other` (`5`) are anecdotal due to tiny sample sizes. By width and multiplier mode, PnR rows break down as: 8-bit (`6` mul / `8` none), 16-bit (`9` mul / `18` none), 24-bit (**`4` multiplier rows**: `2` array, `1` wallace, `1` booth; plus `13` none, `1` of which is `p1_lp1`), and 32-bit (**`0` multiplier rows**, `9` none incl. `1` `p0_lp1`). Multiplier width extrapolation to 32 bits cannot be claimed.
3. **Low-power hold failures**: 10 of 11 `LOW_POWER=1` runs failed TT hold (`-0.002` to `-0.020 ns`), while `alu16_lp_top` passed when tuned separately. The sweep runs omitted `USE_SKY130_ICG`, so they used the behavioral latch + AND clock gate instead of `sky130_fd_sc_hd__dlclkp_1`; one re-run of `b2_w8_rip_wal_p0lp1_u34d80_c14p82_d4` with `USE_SKY130_ICG` closed TT hold (`+0.3259 ns` vs `-0.0198 ns`). The 10 recorded `LOW_POWER=1` rows in the sweep dataset were not re-run and reflect the latch + AND implementation.
4. **Vectorless power blindness**: Vectorless OpenSTA under-estimates clock-gated dynamic power (`0.321` median ratio vs 100 MHz VCD across `10` routed `LOW_POWER=1` runs: `1` `dlclkp_1` `alu16_lp_top` + `9` latch + AND `b2_*`); representative GLS VCD analysis is required for `LOW_POWER=1`.
5. **Pre-PnR synthesis runtime**: OpenLane synthesis (`steps 06+12`) averages `17.28 s` (8–62 s across 175 runs), not instantaneous zero-cost estimation.

---

## License

MIT License — see [LICENSE](LICENSE).
