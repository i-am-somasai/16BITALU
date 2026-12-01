# Phase 5: ML Post-Route PPA Estimation Report (`sky130A`)

This report documents dataset preparation, leak-free `design_id` grouped validation, baseline comparisons, Leave-One-Family-Out (LOFO) generalization, SHAP/permutation explainability, and physical failure findings across OpenLane 2 (`sky130A`) ALU runs.

---

## 1. Data Preparation & Audit (`ml/prepare_data.py` -> `data/ml_table.csv`)

The raw dataset ([`data/ppa_dataset.csv`](../data/ppa_dataset.csv), `267` rows × `85` columns) contains `67` full post-route (`openlane_pnr`) runs across `43` unique `(WIDTH, adder, mul, PIPELINE, LOW_POWER)` `design_id`s plus `200` synthesis-stage (`synth_only`) rows.

1. **Uniform OpenLane Synthesis Hygiene**: All `25` Batch 1 PnR rows originally held standalone Yosys synthesis metrics and lacked OpenLane `nl_*` structural counts, `synth_wns_ss_ns`, `baseline_prep_delay_ns`, and `clock_mult`. `ml/prepare_data.py` backfills every Batch 1 PnR row from its exact matching `<run_tag>_olsyn` row (`25/25` present), sets `synth_source_used = openlane` for all `67` PnR rows, and writes [`data/ml_table.csv`](../data/ml_table.csv) (`67 × 94`) without mutating the raw CSV.
2. **Grouping & Mutual-Exclusion Policy**:
   - **`design_id`**: Grouping key `w<WIDTH>_<adder>_<mul>_p<PIPELINE>_lp<LOW_POWER>` (`43` unique values). Used for **every** CV split, nested hyperparameter search, and held-out split so the same RTL design never appears in both train and test.
   - **`design_family`**: Mutually exclusive stratum (`pipelined` for `PIPELINE=1` -> `12` rows / `12` designs, including `5` with `LOW_POWER=1`; `lowpower` for `PIPELINE=0, LOW_POWER=1` -> `6` rows / `6` designs; `mul_other` for `MUL_ARCH>0, PIPELINE=0, LOW_POWER=0` -> `5` rows / `5` designs; `adder_only` -> `44` rows / `20` designs).
3. **Target & Feature Policy**:
   - **Primary training**: All PnR rows with a valid target value (`any` status), keeping `status` as a metadata column only. Missing VCD power (`8` early-abort/timing-fail rows) is **never** imputed (`n=59` across `42` designs for `pwr_100mhz_vcd_tot_uw`; `n=67` across `43` designs for `stdcell_area_um2`, `cell_count`, `crit_path_delay_tt_ns`, and `delay_norm_synth`).
   - **Sensitivity run**: Restricted to `status == clean` (`n=38` rows across `25` designs).
   - **Strict no-leakage features**: Uses `FP_CORE_UTIL` and `PL_TARGET_DENSITY_PCT`; excludes achieved `utilization_pct`, all post-route metrics, `vcd_activity_factor`, and `status`.

| Family (`design_family`) | Rows | Unique `design_id`s | Clean Rows | Valid VCD Power Rows | Bit-Widths Present |
|---|---:|---:|---:|---:|---|
| `adder_only` | 44 | 20 | 30 | 37 | `{8: 8, 16: 16, 24: 12, 32: 8}` |
| `pipelined` | 12 | 12 | 4 | 12 | `{8: 3, 16: 5, 24: 4}` |
| `lowpower` (`PIPELINE=0`) | 6 | 6 | 1 | 5 | `{8: 1, 16: 3, 24: 1, 32: 1}` |
| `mul_other` | 5 | 5 | 3 | 5 | `{8: 2, 16: 3}` |
| **Total** | **67** | **43** | **38** | **59** | **32-bit non-adder `MUL_ARCH>0`: 0 rows** |

---

## 2. Models, Baselines, & Feature Sets

- **Feature Set A (`set_a`, Task 1 — Pre-Synthesis)**: `WIDTH`, `adder_name`, `mul_name`, `PIPELINE`, `LOW_POWER`, `FP_CORE_UTIL`, `PL_TARGET_DENSITY_PCT`, `CLOCK_PERIOD_ns`, `SYNTH_STRATEGY` (no synthesis or netlist features).
- **Feature Set B (`set_b`, Task 2 — Synth-to-Route)**: `set_a` + OpenLane `synth_*` timing/area/cell/violation metrics, deterministic pre-PnR transforms (`log_synth_area`, `log_synth_cells`, `log_synth_delay`, `synth_power_100mhz_est_uw = synth_power_vec_uw * CLOCK_PERIOD_ns / 10`, `log_synth_pwr_100mhz`), netlist structural features (`nl_*`), and unflattened module counts (`struct_*`).
- **Baselines (fit strictly inside training folds)**:
  - **`mean_baseline`**: Geometric mean of training target (`mean(log(y))` in log-space).
  - **`ratio_baseline`**: Synthesis metric × median training ratio (`synth_area_um2`, `synth_cells`, frequency-normalized `synth_power_100mhz_est_uw`, `synth_crit_delay_ns`, or median `delay_norm_synth`).
- **ML Models**: `Ridge`, `Lasso`, `RandomForestRegressor` (`rf`), `GradientBoostingRegressor` (`gbr`), `LGBMRegressor` (`lgbm`), and `MLPRegressor` (`mlp`), with inner `GroupKFold(n_splits=3)` hyperparameter selection inside each outer training fold (`n_jobs=1`).

---

## 3. Primary Evaluation Results (Repeated `5x5` GroupKFold CV & 20% Holdout)

![CV Comparison Chart](../ml/outputs/task1_vs_task2_mape.png)

| Task / Feature Set | Target | `n` | Mean Baseline MAPE | Ratio Baseline MAPE (± std) | Best ML Model | Best ML MAPE (± std) | Best ML R² (± std) | MAE / RMSE | Beats Ratio Baseline? | Held-Out MAPE (`n_te=10`) | Clean-Only MAPE (`n=38`) |
|---|---|---:|---:|---:|---|---:|---:|---:|:---:|---:|---:|
| **Task 1 (`set_a`)** | `stdcell_area_um2` | 67 | 52.39% | 6.93% ± 1.34% | `gbr` | **16.41% ± 4.11%** | 0.774 ± 0.094 | 4,440 / 7,603 um² | **No** | 11.41% | 24.01% |
| **Task 1 (`set_a`)** | `cell_count` | 67 | 58.03% | 7.82% ± 1.85% | `mlp` | **17.75% ± 5.17%** | 0.828 ± 0.097 | 689 / 1,047 | **No** | 19.32% | 23.56% |
| **Task 1 (`set_a`)** | `pwr_100mhz_vcd_tot_uw` | 59 | 47.39% | 13.63% ± 3.51% | `mlp` | **13.72% ± 4.17%** | 0.797 ± 0.162 | 469 / 780 uW | Mixed (`log_rmse` yes, MAPE no) | 14.98% | 19.92% |
| **Task 1 (`set_a`)** | `crit_path_delay_tt_ns` | 67 | 30.93% | 11.63% ± 2.48% | `mlp` | **11.73% ± 2.94%** | 0.799 ± 0.219 | 1.008 / 1.586 ns | **No** | 17.28% | 15.41% |
| **Task 1 (`set_a`)** | `delay_norm_synth` | 67 | 11.47% | 11.63% ± 2.48% | `ridge` | **10.59% ± 2.78%** | -0.130 ± 0.868 | 0.089 / 0.113 | Yes (tiny gain) | 6.15% | 10.71% |
| **Task 2 (`set_b`)** | `stdcell_area_um2` | 67 | 52.39% | 6.93% ± 1.34% | **`lasso`** | **4.63% ± 1.13%** | **0.969 ± 0.020** | **1,375 / 2,506 um²** | **Yes** | **4.90%** | **4.10%** |
| **Task 2 (`set_b`)** | `cell_count` | 67 | 58.03% | 7.82% ± 1.85% | **`ridge`** | **6.07% ± 2.12%** | **0.963 ± 0.045** | **258 / 424** | **Yes** | **4.81%** | **9.50%** |
| **Task 2 (`set_b`)** | `pwr_100mhz_vcd_tot_uw` | 59 | 47.39% | 13.63% ± 3.51% | **`lasso`** | **7.23% ± 1.67%** | **0.909 ± 0.110** | **232 / 386 uW** | **Yes (~47% cut)** | **7.20%** | **5.40%** |
| **Task 2 (`set_b`)** | `crit_path_delay_tt_ns` | 67 | 30.93% | 11.63% ± 2.48% | **`lasso`** | **9.01% ± 1.99%** | **0.813 ± 0.175** | **0.957 / 1.901 ns** | **Yes** | **7.41%** | **7.49%** |
| **Task 2 (`set_b`)** | `delay_norm_synth` | 67 | 11.47% | 11.63% ± 2.48% | **`mlp`** | **7.27% ± 2.22%** | **0.425 ± 0.414** | **0.061 / 0.081** | **Yes** | **4.90%** | **8.86%** |

![Out-of-Fold Set B Parity Plots](../ml/outputs/parity_set_b.png)

### Key Observations & Honest Failures vs. Baselines
1. **Why log-linear (`Lasso` / `Ridge`) beats trees (`RF` / `GBR` / `LGBM`)**: Across `n=59–67` rows spanning `~10x` in physical scale (`5,962–95,174 um²`), axis-aligned trees (`RF`: `9.40%` area MAPE, `11.07%` power MAPE; `GBR`: `9.08%` area, `10.57%` power; `LGBM`: `10.36%` area, `11.86%` power) **lose** to the synthesis `ratio_baseline` (`6.93%` area, `7.82%` cells) because tree leaf means cannot smoothly extrapolate beyond training width bounds. Regularized log-linear regression (`Lasso` / `Ridge`) learns multiplicative scaling `target = synth * exp(delta)` cleanly.
2. **Pre-synthesis config alone (`set_a`) does NOT beat the synthesis ratio baseline**: Even though `set_a` improves massively over `mean_baseline` (`52.4% -> 16.4%`), OpenLane's `~8–60s` PrePNR synthesis already captures combinatorial/Booth/Wallace gate explosion far better than 9 raw RTL flags alone.
3. **Clean-only vs. All-status sensitivity**: On `clean`-only (`n=38`), `set_b` area (`4.10%` vs `4.63%`) and power (`5.40%` vs `7.23%`) improve slightly due to excluding high-antenna/early-abort outliers, whereas `cells` (`9.50%` vs `6.07%`) and `set_a` degrade due to losing nearly half the groups (`25` vs `43` designs).

---

## 4. Leave-One-Family-Out (LOFO) & Domain Scope Caveats

![LOFO Heatmap](../ml/outputs/lofo_generalization.png)

| Held-out Family (`n_test`) | Interpretation Caveat | Target | Ratio Baseline MAPE | Best `set_b` ML MAPE (Model) | Beats Ratio? |
|---|---|---|---:|---:|:---:|
| `adder_only` (`44`, power `37`) | Trained only on multiplier/LP/pipeline ALUs | Area / Cells / Power / Delay | 8.8% / 7.7% / 21.2% / 17.9% | **4.5%** (`lasso`) / **6.6%** (`lasso`) / **10.6%** (`lasso`) / **14.8%** (`mlp`) | Yes / Yes / Yes / Yes |
| `pipelined` (`12`) | `PIPELINE=1` unseen during training (flop count jumps) | Area / Cells / Power / Delay | 7.1% / 7.3% / 23.2% / 10.7% | **6.1%** (`lasso`) / 14.6% (`lasso`) / **9.9%** (`lasso`) / 18.8% (`rf`) | Yes / **No** / Yes / **No** |
| `lowpower` (`6`, power `5`) | **ANECDOTAL (`n<=6`)** (`5` `p1_lp1` rows remain in train) | Area / Cells / Power / Delay | 12.2% / 11.3% / 40.2% / 23.9% | **3.7%** (`ridge`) / **7.8%** (`rf`) / **11.0%** (`lgbm`) / **13.3%** (`mlp`) | Yes (caveat: tiny `n`) |
| `mul_other` (`5`) | **ANECDOTAL (`n=5`, `8/16`-bit only; `0` 24/32-bit rows)** | Area / Cells / Power / Delay | 7.9% / 5.7% / 14.2% / 7.9% | **4.6%** (`lasso`) / **2.5%** (`ridge`) / **8.6%** (`lgbm`) / 11.3% (`gbr`) | Yes / Yes / Yes / **No** |

- **Strict generalization boundary**: `lowpower` (`6` rows) and `mul_other` (`5` rows) results are **anecdotal** due to tiny group counts. Moreover, `openlane_pnr` contains only `4` rows of `24`-bit multipliers and **`0` rows of `32`-bit multipliers**, so width extrapolation for large multipliers **cannot** be claimed; [`ml/predict.py`](../ml/predict.py) warns explicitly whenever a `24`-bit or `32`-bit multiplier is queried.

---

## 5. SHAP Explainability & Hardware Interpretation

![SHAP Summary](../ml/outputs/shap_summary_set_b.png)

1. **Area (`Lasso`, Set B)**: Driven by `log_synth_area` (`67.7%`), `log_synth_cells` (`14.6%`), **`nl_fanout_mean` (`7.5%`)**, and **`PL_TARGET_DENSITY_PCT` (`5.2%`)**. Higher pre-PnR average net fanout causes OpenROAD `resizer` to insert buffer trees for `max_cap`/`max_slew` closure, while tighter placement density adds buffer/routing overhead.
2. **Cell Count (`Ridge`, Set B)**: Driven by `log_synth_cells` (`12.2%`), `log_synth_area` (`11.8%`), `log_synth_pwr_100mhz` (`7.7%`), and `nl_fanout_mean` (`5.6%`). Held-out permutation importance also surfaces `synth_cap_vios` (`+0.122`) and `synth_slew_vios` (`+0.053`), reflecting OpenROAD buffer cloning to resolve pre-PnR electrical violations.
3. **100 MHz VCD Power (`Lasso`, Set B)**: **`log_synth_area` (`41.6%`)** is roughly twice as important as `log_synth_pwr_100mhz` (`20.5%`), followed by `log_synth_cells` (`12.2%`) and `nl_fanout_mean`/`nl_fanout_max` (`9.2%` combined). Because vectorless OpenSTA systematically mis-estimates clock-gated cells (Section 6), silicon cell/wire area is a more faithful predictor of physical switching capacitance.
4. **TT Critical Delay (`Lasso`, Set B) & `delay_norm` (`MLP`)**: Delay is dominated by `log_synth_delay` (`68.3%`), **`CLOCK_PERIOD_ns` (`23.5%`)**, and **`nl_latches` (`7.0%`, ICG clock-gating latch)**. The `23.5%` share on `CLOCK_PERIOD_ns` confirms OpenROAD's bounded-optimization behavior (resizing/buffering stops as soon as `WNS_tt >= 0`). Normalized `delay_norm` (`MLP`) relies on pre-PnR slack (`synth_wns_ss_ns` `11.7%`, `synth_wns_tt_ns` `11.2%`) and `synth_fanout_vios` (`10.8%`).
5. **What `SYNTH_STRATEGY` CAN and CANNOT Separate**: Although Batch 2 (`n=186` LHS) balanced `AREA 0`, `AREA 2`, `DELAY 1`, and `DELAY 4` orthogonally across `clock_mult` (`~1.0x/1.3x/1.8x`), in the full `67`-row PnR table Batch 1 + Phase 3 contributed `20` `DELAY 1` runs, `0` `AREA 2` runs, and tighter target clocks on `DELAY 4` (median `6.80 ns` vs `11.13 ns` on `AREA 2`). Consequently, `SYNTH_STRATEGY` dummies carry minor SHAP share (`< 2%`) globally and no causal claim should be drawn across all 67 PnR rows beyond pre-PnR synthesis-stage strategy separation (`50/50` multi-run groups differing cleanly).

---

## 6. Additional Physical Finding: `LOW_POWER=1` Hold Skew & Vectorless Power Bias

![LP Hold and Power Diagnostic](../ml/outputs/lp_hold_and_vcd_power.png)

- **ICG Hold Skew (`10 / 11` negative `hold_tt_ns`)**: Across all `LOW_POWER=0` runs (`n=56`), **`0 / 56`** had negative TT hold slack (`min = 0.0000 ns`). Across `LOW_POWER=1` runs (`n=11`), **`10 / 11`** (all 10 Batch 2 runs; only custom-closed Phase 3 `alu16_lp_top` passed) failed TT hold at step `75-misc-reportmanufacturability` with **`-0.0019` to `-0.0198 ns`** (`median = -0.0081 ns`). Root cause: inserting the `sky130_fd_sc_hd__dlclkp_1` integrated clock-gating cell introduces clock-tree arrival skew between gated operand/multiplier flip-flops and ungated valid/output flip-flops that OpenLane's default TT hold buffer margin fails to close reliably. Recorded strictly as a hardware finding (not leaked as an ML feature).
- **Vectorless vs. VCD Power Misestimation**: On `LOW_POWER=0` (`n=49`), OpenLane vectorless power tracks 100 MHz VCD total power (`med vec / VCD = 0.968`). On `LOW_POWER=1` (`n=10`), vectorless OpenSTA assigns low static default toggle probabilities past the ICG cell (`med pwr_vec_uw = 627.8 uW`, `med synth_power_vec_uw = 372.5 uW`) while identical-stimulus 100 MHz VCD total power has median **`2,903.6 uW`** (`med vec / VCD = 0.321` — a **`~3.1x` under-estimate**).
