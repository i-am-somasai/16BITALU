# Resume Bullets & Honest Technical Interview Q&A

All metrics below come directly from verified EDA tool runs (`verilator`, `iverilog`, `sby`, `cocotb`, OpenLane 2 / `sky130A`, OpenSTA VCD) and leak-free grouped ML experiments (`data/ml_table.csv`).

---

## Quantified Resume Bullets

- **Parameterized Verilog-2005 ASIC Design (`sky130A`)**: Architected a parameterized ALU (`WIDTH` 8–32, 28 opcodes, 5 structural adders, Array/Wallace/Radix-4 Booth multipliers, 2-stage pipeline, and `sky130_fd_sc_hd__dlclkp_1` ICG + operand isolation); verified with `1,048,576` exhaustive 8-bit vectors, `1.30M+` self-checking regression vectors, `cocotb` tests, and `SymbiYosys` formal equivalence (`0 FAIL`).
- **OpenLane 2 RTL-to-GDS Closure & Iso-Frequency Power Analysis**: Closed DRC/LVS/Antenna/GLS-clean `sky130A` GDSII across 6 16-bit configurations (`111.1–191.6 MHz` TT closed clocks; pipelining achieved `+65.1%` closed frequency `183.49` vs `111.11 MHz` at `+13.1%` 100 MHz energy/op), diagnosing ICG vectorless power under-estimation (`3.15x` gap vs GLS VCD) and reducing idle power by `-27.0%` (`-62.9%` sequential, `-38.8%` clock) at `80%` idle toggle workloads.
- **Automated Multi-Corner/LHS EDA Sweep Infrastructure**: Built a host-resilient OpenLane 2 data collection pipeline generating `267` runs (`67` post-route PnR + `200` synthesis points) with orthogonalized utilization/density Latin-Hypercube sampling (`r = 0.008` in Batch 2 vs `r = 1.0` naive coupling) and OpenSTA netlist graph extraction (`nl_logic_depth_est`, `nl_fanout_*`, unflattened module counts).
- **Leak-Free ML Post-Route PPA Modeling (`4.6%` Area / `7.2%` Power MAPE)**: Trained `design_id`-grouped cross-validated models (`5x5` GroupKFold across `43` distinct designs) predicting post-PnR stdcell area (`4.63%` MAPE, `R²=0.969` vs `6.93%` synthesis-ratio baseline), cell count (`6.07%` MAPE, `R²=0.963`), and 100 MHz VCD power (`7.23%` MAPE, `R²=0.909`, nearly halving `13.63%` ratio-baseline error), with Tree/Linear SHAP diagnostics and OOD CLI warnings (`ml/predict.py`).

---

## Likely Technical Interview Questions & Honest Answers

1. **Q: Your TT closed frequencies reach `183–192 MHz`, so would your chip run that fast on real silicon across temperature and voltage?**
   - **Honest answer**: **No.** Signoff timing closure in Phase 3 was achieved at the Typical corner (`nom_tt_025C_1v80`, 25 °C / 1.80 V) only. At the worst Slow-Slow corner (`max_ss_100C_1v60`), setup WNS is `-2.73 ns` to `-7.03 ns` at those aggressive TT targets. Relaxed `12.0 ns` (`83.3 MHz`) runs closed SS setup cleanly (`+0.85 ns` CLA, `+0.26 ns` KS).

2. **Q: Why did regular Lasso/Ridge beat Gradient Boosting and LightGBM on `data/ml_table.csv`?**
   - **Honest answer**: With `67` PnR rows (`43` designs) spanning a `~10x` dynamic range from 8-bit adders (`5,962 um²`) to 24-bit multipliers (`95,174 um²`), axis-aligned trees (`RF` `9.4%` / `LGBM` `10.4%` area MAPE) fail to extrapolate beyond seen leaf means and lose to a simple median `post/pre` ratio (`6.93%`). Transforming synthesis area/cells/power to log space lets Lasso/Ridge model multiplicative PnR bloat `target = synth * exp(delta)` cleanly (`4.63%` area MAPE).

3. **Q: Can your model predict PPA from RTL configuration alone (`set_a`), or predict 32-bit multipliers accurately?**
   - **Honest answer**: **No on both counts.** Pre-synthesis config alone (`set_a`) gets `16.41%` area and `17.75%` cells MAPE — beating a naive mean (`52–58%`), but **worse** than simply running a 10-second Yosys synthesis (`6.93%` / `7.82%` ratio baseline). Likewise, the PnR training set has `44` adder-only rows, only `6` standalone `lowpower` rows, `5` `mul_other` rows (anecdotal), and **zero** 32-bit multipliers — so `ml/predict.py` explicitly emits an out-of-domain warning on 24/32-bit multipliers.

4. **Q: What hardware bug or non-obvious failure mode did your automated sweep uncover?**
   - **Honest answer**: Every single non-LP PnR run (`56/56`) passed TT hold checks (`min hold = 0.000 ns`), whereas **`10 / 11` `LOW_POWER=1` runs failed TT hold by `2–20 ps`** (`-0.002` to `-0.020 ns`) because the explicit `sky130_fd_sc_hd__dlclkp_1` ICG cell creates clock latency skew between gated multiplier/operand registers and ungated valid flip-flops. Meanwhile, vectorless OpenSTA under-estimated those same `LOW_POWER=1` runs by `~3.1x` relative to 100 MHz GLS VCD power (`627.8 uW` vs `2,903.6 uW` median).
