# Parameterized ALU RTL-to-GDS & ML PPA Estimation (`sky130A`)

End-to-end open-source ASIC design, RTL-to-GDS signoff (`sky130A`, OpenLane `v2.3.10`), gate-level VCD power extraction, and leak-free ML post-route PPA modeling across a parameterized Verilog-2005 ALU (`WIDTH` 8/16/24/32, 5 structural adders, Array/Wallace/Radix-4 Booth multipliers, 2-stage pipeline, and `sky130_fd_sc_hd__dlclkp_1` ICG clock gating + operand isolation).

![alu16_pipe_top sky130A layout](docs/img/alu16_pipe_top_layout.png)
*Promoted `alu16_pipe_top` (`kogge_stone + wallace`, 2-stage pipeline) closed TT GDSII layout (`5.45 ns` / `183.49 MHz`, `45,065.7 um²`, `7,098` cells, `0` DRC/LVS/Antenna errors).*

> **Legacy note**: The earlier prototype synthetic-power regression (`power = f(toggles, inputs) + noise`) has been archived in [`legacy/`](legacy/) with a full explanation ([`legacy/ml/README.md`](legacy/ml/README.md)). Every figure below comes strictly from real EDA runs (`Verilator`, `SymbiYosys`, `Icarus Verilog`, `cocotb`, OpenLane 2, OpenSTA, Magic, KLayout, Netgen).

---

## Architecture & Phase 3 Signoff Comparison (`sky130A`)

All six Phase 3 promoted designs in [`results/`](results/) closed `Magic DRC = 0`, `KLayout DRC = 0`, `Netgen LVS = 0`, `Antenna = 0`, `TT WNS >= 0`, `TT Hold WNS >= +0.251 ns`, and gate-level simulation (`0 FAIL`). Headline clocks report **closed target frequency (`1000 / Target_Clk_ns`)** at the Typical corner (`nom_tt_025C_1v80`) and representative GLS VCD power at fixed `100 MHz` (`10.0 ns`). See [`docs/PHYSICAL_DESIGN.md`](docs/PHYSICAL_DESIGN.md).

| Design | Arch | Target Clk (ns) | Closed Freq TT (MHz) | Max SS WNS (ns) | Cell Area (um²) | Cells | VCD Power @100MHz (uW) | Energy/Op (pJ) | GLS | Layout |
|---|---|---:|---:|---:|---:|---:|---:|---:|---|---|
| `alu16_ripple_top` | `ripple_none` | 6.13 | **163.13** | -3.211 | 13,470.4 | 1,730 | **1,848.19** | 18.48 | 12,087 PASS | [PNG](docs/img/alu16_ripple_top_layout.png) |
| `alu16_cla_top` | `cla_none` | 5.22 | **191.57** | -3.342 | 17,874.6 | 2,238 | **2,313.40** | 23.13 | 1,087 PASS | [PNG](docs/img/alu16_cla_top_layout.png) |
| `alu16_ks_top` | `kogge_stone_none` | 5.58 | **179.21** | -3.661 | 22,628.0 | 3,813 | **2,671.09** | 26.71 | 1,087 PASS | [PNG](docs/img/alu16_ks_top_layout.png) |
| `alu16_lp_top` | `cla_wallace_lp` | 7.87 | **127.06** | -7.029 | 51,380.5 | 8,135 | **4,116.32** | 41.16 | 1,087 PASS | [PNG](docs/img/alu16_lp_top_layout.png) |
| `alu16_mul_top` | `kogge_stone_wallace` | 9.00 | **111.11** | -4.331 | 45,611.2 | 7,046 | **5,644.16** | 56.44 | 1,087 PASS | [PNG](docs/img/alu16_mul_top_layout.png) |
| `alu16_pipe_top` | `kogge_stone_wallace_pipe2` | 5.45 | **183.49** | -2.727 | 45,065.7 | 7,098 | **6,381.87** | 63.82 | 12,088 PASS | [PNG](docs/img/alu16_pipe_top_layout.png) |

- **Pipelining (`alu16_pipe_top` vs `alu16_mul_top`)**: **`+65.1%` closed frequency** (`183.49` vs `111.11 MHz`) at `+13.1%` 100 MHz energy/op (`63.82` vs `56.44 pJ/op`).
- **Low-Power ICG (`alu16_lp_top` vs `alu16_mul_top` at 100 MHz, 80% idle toggling inputs)**: **`-62.9%` sequential power**, **`-38.8%` clock power**, **`-27.0%` total power** (`1,723.87` vs `2,360.80 uW`).

---

## ML Post-Route PPA Estimation (`data/ml_table.csv` -> `ml/`)

Trained across `67` OpenLane PnR runs (`43` distinct `design_id`s) using uniform OpenLane PrePNR synthesis/netlist features (`ml/prepare_data.py`), strict `design_id`-grouped `5x5` repeated cross-validation, nested inner tuning, and SHAP explainability. Full report in [`docs/ML_REPORT.md`](docs/ML_REPORT.md).

| Target (`n` / designs) | Feature Set | Mean Baseline MAPE | Ratio Baseline MAPE (± std) | Best Model | Best ML MAPE (± std) | Best ML R² (± std) | Held-Out MAPE (`n_te=10`) | Beats Ratio? |
|---|---|---:|---:|---|---:|---:|---:|:---:|
| **`stdcell_area_um2`** (`67` / `43`) | **Set B** (Config+Synth+NL) | 52.39% | 6.93% ± 1.34% | **`lasso`** | **4.63% ± 1.13%** | **0.969 ± 0.020** | 4.90% | **Yes** |
| **`cell_count`** (`67` / `43`) | **Set B** (Config+Synth+NL) | 58.03% | 7.82% ± 1.85% | **`ridge`** | **6.07% ± 2.12%** | **0.963 ± 0.045** | 4.81% | **Yes** |
| **`pwr_100mhz_vcd_tot_uw`** (`59` / `42`) | **Set B** (Config+Synth+NL) | 47.39% | 13.63% ± 3.51% | **`lasso`** | **7.23% ± 1.67%** | **0.909 ± 0.110** | 7.20% | **Yes** |
| **`crit_path_delay_tt_ns`** (`67` / `43`) | **Set B** (Config+Synth+NL) | 30.93% | 11.63% ± 2.48% | **`lasso`** | **9.01% ± 1.99%** | **0.813 ± 0.175** | 7.41% | **Yes** |
| **`delay_norm_synth`** (`67` / `43`) | **Set B** (Config+Synth+NL) | 11.47% | 11.63% ± 2.48% | **`mlp`** | **7.27% ± 2.22%** | **0.425 ± 0.414** | 4.90% | **Yes** |
| **Pre-Synth Targets** (`area..delay`) | **Set A** (Config only) | 30.93%–58.03% | 6.93%–13.63% | `gbr` / `mlp` | 11.73%–17.75% | 0.774–0.828 | 11.41%–19.32% | **No** (synth needed) |

![Task 1 vs Task 2 ML MAPE](ml/outputs/task1_vs_task2_mape.png)

---

## Quick Start

```bash
make setup     # Create .venv and install Python dependencies
make lint      # Verilator -Wall checks on all wrappers (rtl/wrappers/*.v)
make sim       # Formal proof (SBY) + 1.05M 8b exhaustive + 1.30M self-check + cocotb
make pd        # OpenLane 2 RTL-to-GDS closure for Phase 3 designs (requires OpenLane 2)
make dataset   # Validate sweep CLI & regenerate leak-free data/ml_table.csv
make ml        # Train/evaluate grouped ML suite & regenerate ml/outputs/ + ml/models/
.venv/bin/python ml/predict.py --width 16 --adder cla --mul wallace --pipeline 1 --clock 8.5
```

---

## Limitations & Scope

1. **TT-corner timing closure only**: Phase 3 GDSII runs closed setup timing at `nom_tt_025C_1v80`; slow-corner (`max_ss_100C_1v60`) setup WNS is **`-2.73` to `-7.03 ns`** at these aggressive TT clocks (`12.0 ns` runs close SS cleanly).
2. **Dataset size & adder skew**: Total PnR coverage is `67` rows across `43` unique designs (`44` `adder_only`, `12` `pipelined`, `6` `lowpower`, `5` `mul_other`). `lowpower` and `mul_other` Leave-One-Family-Out metrics are anecdotal (`n <= 6`), and there are only `4` 24-bit multiplier rows and **`0` 32-bit multiplier PnR rows** (no multiplier width extrapolation claim).
3. **`LOW_POWER=1` ICG hold skew**: `10 / 11` `LOW_POWER=1` PnR runs failed TT hold checks (`-0.002` to `-0.020 ns`, vs `0 / 56` on `LOW_POWER=0`) due to ICG insertion skew between gated and ungated registers unless hold/CTS margins are tuned specifically as in `alu16_lp_top`.
4. **Vectorless power caveat**: OpenSTA vectorless power severely under-reports `LOW_POWER=1` circuits (`med vec / 100 MHz VCD = 0.321` across Batch 2 + Phase 3); always use GLS VCD power (`pwr_100mhz_vcd_tot_uw`) when evaluating clock-gated designs.

---

## Repository Map & Project Status

- [`rtl/`](rtl/) — Parameterized Verilog-2005 ALU, structural adders, multipliers, barrel shifter, ICG (`docs/ISA.md`, `docs/ARCHITECTURE.md`)
- [`tb/`](tb/), [`docs/VERIFICATION.md`](docs/VERIFICATION.md) — Formal, exhaustive, regression, `cocotb`, and GLS suites
- [`results/`](results/), [`docs/PHYSICAL_DESIGN.md`](docs/PHYSICAL_DESIGN.md) — Promoted GDSII + `88` run archives + `data/ppa_dataset.csv` (`267` runs, [`docs/DATA_DICTIONARY.md`](docs/DATA_DICTIONARY.md))
- [`ml/`](ml/), [`docs/ML_REPORT.md`](docs/ML_REPORT.md) — Data prep (`ml/prepare_data.py`), training (`ml/train.py`), SHAP evaluation (`ml/evaluate.py`), notebook ([`ppa_modeling.ipynb`](ml/notebooks/ppa_modeling.ipynb)), and CLI predictor (`ml/predict.py`)
- [`RESUME_BULLETS.md`](RESUME_BULLETS.md) | [`docs/CHANGELOG.md`](docs/CHANGELOG.md) | [`LICENSE`](LICENSE) (MIT)

- [x] **Phases 0–3**: Audit, RTL, multi-engine verification (`make sim`), and TT-closed `sky130A` GDSII across 6 architectures
- [x] **Phase 4**: Multi-width/architecture EDA dataset (`267` rows: `67` OpenLane PnR + `200` synthesis-stage)
- [x] **Phases 5–6**: Leak-free `design_id`-grouped ML pipeline, SHAP analysis, CLI predictor, full docs & fresh-clone verification
