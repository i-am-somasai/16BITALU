# PPA Dataset Data Dictionary

Schema reference for [ppa_dataset.csv](../data/ppa_dataset.csv), [raw_runs.csv](../data/raw_runs.csv), and [sweep_plan.csv](../data/sweep_plan.csv). Note: all documents here describe schema definitions, units, and provenance only.

## 1. Provenance & Experiment Design Columns (`ppa_dataset.csv`)

| Column | Meaning | Unit / Domain | Source | Rows Present |
| --- | --- | --- | --- | --- |
| `run_tag` | Unique configuration/run identifier (`_relaxed` suffix if retried after stall/timeout; `_olsyn` suffix for OpenLane re-synthesis of Batch 1 configs) | string | Planner / CLI | All rows |
| `batch` | Collection batch identifier (`batch1`, `phase3`, `batch2`) | enum | Runner | All rows |
| `source` | Granular origin tag (`batch1`, `phase3`, `batch1_resynth`, `batch2`) | enum | Planner / Runner | All rows |
| `synth_source` | Synthesis extraction origin (`standalone` for initial Batch 1 Yosys+STA script; `openlane` for OpenLane steps `06`+`12` / 16-bit closed runs) | enum | Runner | All rows |
| `flow_version` | Physical flow configuration version (`ol2_v1`: OpenLane 2.3.10 + `sky130A`, `HEURISTIC_ANTENNA_THRESHOLD=130`, `GPL/DPL_CELL_PADDING=1`) | enum | Runner | All rows |
| `flow_stage` | Stage represented by the row (`synth_only` or `openlane_pnr`) | enum | Runner | All rows |
| `design` | Verilog top-level module name (`alu_sweep_top` for parameterized sweeps; `alu16_*_top` for 16-bit baseline designs) | string | Config / Runner | All rows |

## 2. RTL Parameters & Physical Knobs (`ppa_dataset.csv`, `sweep_plan.csv`)

| Column | Meaning | Unit / Domain | Source | Rows Present |
| --- | --- | --- | --- | --- |
| `WIDTH` | Datapath operand bit-width | bits (`8`, `16`, `24`, `32`) | Design config | All rows |
| `ADDER_ARCH` | Integer code for adder architecture (`0`–`4`) | int | Design config | All rows |
| `adder_name` | Adder architecture name (`ripple`, `cla`, `csel`, `kogge_stone`, `brent_kung`) | enum | Design config | All rows |
| `MUL_ARCH` | Integer code for multiplier architecture (`0`–`3`) | int | Design config | All rows |
| `mul_name` | Multiplier architecture name (`none`, `array`, `wallace`, `booth`) | enum | Design config | All rows |
| `PIPELINE` | Pipeline register insertion (`0`: 2-cycle unpipelined; `1`: 3-cycle pipelined) | binary (`0`/`1`) | Design config | All rows |
| `LOW_POWER` | Operand isolation + ICG clock-gating enable (`0`: off; `1`: on) | binary (`0`/`1`) | Design config | All rows |
| `FP_CORE_UTIL` | Requested floorplan core utilization target | % (`30`–`65`) | OpenLane config / LHS plan | All rows |
| `PL_TARGET_DENSITY_PCT` | Requested global placement target density (`FP_CORE_UTIL+10` in Batch 1 & closed 16-bit baselines; independent orthogonal LHS in Batch 2) | % (`40`–`88`) | OpenLane config / LHS plan | All rows |
| `clock_mult` | Ratio `CLOCK_PERIOD_ns / baseline_prep_delay_ns` (`~1.0`, `1.3`, `1.8` in Batch 2; actual ratio for closed 16-bit baselines & resynth) | dimensionless ratio | Planner / Calibration | Batch 2 & 16-bit closed baselines |
| `baseline_prep_delay_ns` | Baseline TT PrePNR critical delay measured once per `(WIDTH, ADDER_ARCH, MUL_ARCH, PIPELINE, LOW_POWER)` at nominal 20 ns `DELAY 1` | ns | `data/baseline_delays.json` | Batch 2 & 16-bit closed baselines |
| `CLOCK_PERIOD_ns` | Target clock constraint `T_clk` supplied to OpenROAD/Yosys | ns | Design config / LHS plan | All rows |
| `SYNTH_STRATEGY` | Yosys/ABC synthesis strategy (`AREA 0`, `AREA 2`, `DELAY 1`, `DELAY 4`) | enum | OpenLane config | All rows |

## 3. Pre-PnR Synthesis & STA Features

| Column | Meaning | Unit | Source | Rows Present |
| --- | --- | --- | --- | --- |
| `synth_cells` | Mapped cell instance count after synthesis | count | Standalone Yosys / OpenLane `12-openroad-staprepnr` | All rows |
| `synth_area_um2` | Pre-PnR total standard-cell area | um² | Standalone Yosys / OpenLane `12-openroad-staprepnr` | All rows |
| `synth_crit_delay_ns` | Pre-PnR TT setup critical-path delay (`CLOCK_PERIOD_ns - synth_wns_tt_ns` for OpenLane; arrival time for standalone) | ns | Standalone OpenSTA / OpenLane `12-openroad-staprepnr` | All rows |
| `synth_wns_tt_ns` | Pre-PnR worst negative slack at typical corner (`nom_tt_025C_1v80`) | ns | Standalone OpenSTA / OpenLane `12-openroad-staprepnr` | All rows |
| `synth_wns_ss_ns` | Pre-PnR worst negative slack at slow corner (`nom_ss_100C_1v60`) | ns | OpenLane `12-openroad-staprepnr` | `synth_source=openlane` |
| `synth_slew_vios` | Pre-PnR max slew violations (TT corner) | count | OpenLane `12-openroad-staprepnr` | `synth_source=openlane` |
| `synth_cap_vios` | Pre-PnR max capacitance violations (TT corner) | count | OpenLane `12-openroad-staprepnr` | `synth_source=openlane` |
| `synth_fanout_vios` | Pre-PnR max fanout violations (TT corner) | count | OpenLane `12-openroad-staprepnr` | `synth_source=openlane` |
| `synth_power_vec_uw` | Pre-PnR vectorless total power at `CLOCK_PERIOD_ns` | uW | Standalone OpenSTA / OpenLane `12-openroad-staprepnr` | All rows |
| `synth_power_dyn_uw` | Pre-PnR vectorless dynamic power (`internal + switching`) | uW | OpenLane `12-openroad-staprepnr` | `synth_source=openlane` |

## 4. Netlist Structural & RTL Architecture Features

| Column | Meaning | Unit | Source | Rows Present |
| --- | --- | --- | --- | --- |
| `nl_wire_bits` | Total signal wire bits in post-ABC gate-level netlist | count | `06-yosys-synthesis/reports/stat.json` | `synth_source=openlane` |
| `nl_flops` | D flip-flop cell count (`sky130_fd_sc_hd__df*`) | count | `06-yosys-synthesis/reports/stat.json` | `synth_source=openlane` |
| `nl_latches` | Latch cell count (`sky130_fd_sc_hd__dl*`, e.g., ICG latches when `LOW_POWER=1`) | count | `06-yosys-synthesis/reports/stat.json` | `synth_source=openlane` |
| `nl_conb_cells` | Tie-high/tie-low constant cells (`conb`) | count | `06-yosys-synthesis/reports/stat.json` | `synth_source=openlane` |
| `nl_comb_cells` | Combinational logic cell count (`synth_cells - nl_flops - nl_latches - nl_conb_cells`) | count | `06-yosys-synthesis/reports/stat.json` | `synth_source=openlane` |
| `nl_buf_inv_cells` | Buffer, inverter, clock-buffer/inverter, and delay cell count | count | `06-yosys-synthesis/reports/stat.json` | `synth_source=openlane` |
| `nl_aoi_oai_cells` | Complex AND-OR-Invert / OR-AND-Invert family gates (`a2*`/`a3*`/`a4*`/`o2*`/`o3*`/`o4*`) | count | `06-yosys-synthesis/reports/stat.json` | `synth_source=openlane` |
| `nl_xor_xnor_cells` | Post-ABC mapped `xor*` / `xnor*` cells | count | `06-yosys-synthesis/reports/stat.json` | `synth_source=openlane` |
| `nl_mux_cells` | Post-ABC mapped `mux*` cells | count | `06-yosys-synthesis/reports/stat.json` | `synth_source=openlane` |
| `nl_simple_gate_cells` | Simple `and*`/`or*`/`nand*`/`nor*` gates | count | `06-yosys-synthesis/reports/stat.json` | `synth_source=openlane` |
| `nl_arith_fa_ha_cells` | Dedicated full-adder/half-adder/majority library cells (`fa*`/`ha*`/`maj*`) | count | `06-yosys-synthesis/reports/stat.json` | `synth_source=openlane` |
| `nl_drive_ge4_cells` | High-drive strength cells (`_4` or larger suffix) | count | `06-yosys-synthesis/reports/stat.json` | `synth_source=openlane` |
| `nl_pre_cells` | Pre-ABC generic gate cell count after `techmap` | count | `06-yosys-synthesis/reports/pre_techmap.json` | `synth_source=openlane` |
| `nl_pre_xor_xnor` | Pre-ABC generic `$_XOR_` + `$_XNOR_` gate count (captures adder/multiplier XOR trees prior to ABC absorption) | count | `06-yosys-synthesis/reports/pre_techmap.json` | `synth_source=openlane` |
| `nl_pre_mux` | Pre-ABC generic `$_MUX_` count | count | `06-yosys-synthesis/reports/pre_techmap.json` | `synth_source=openlane` |
| `nl_fanout_mean` | Mean logic net sink count (excluding `clk`/`rst_n`) | sinks/net | `06-yosys-synthesis/<top>.nl.v.json` | `synth_source=openlane` |
| `nl_fanout_max` | Maximum logic net sink count (excluding `clk`/`rst_n`) | sinks/net | `06-yosys-synthesis/<top>.nl.v.json` | `synth_source=openlane` |
| `nl_logic_depth_est` | Estimated longest topological combinational gate depth from inputs/flops to flops/outputs | gate levels | `06-yosys-synthesis/<top>.nl.v.json` | `synth_source=openlane` |
| `struct_adder_cells` | Unflattened Yosys generic-mapped cell count across instantiated `adder_*` submodules | count | Unflattened Yosys `stat -json` (`struct_counts_cache.json`) | All rows |
| `struct_mul_cells` | Unflattened Yosys generic-mapped cell count across instantiated `mul_*` submodules (`0` if `MUL_ARCH=0`) | count | Unflattened Yosys `stat -json` (`struct_counts_cache.json`) | All rows |
| `struct_shifter_cells` | Unflattened Yosys generic-mapped cell count inside `alu_barrel_shifter` | count | Unflattened Yosys `stat -json` (`struct_counts_cache.json`) | All rows |

## 5. Post-PnR Outcomes, Signoff Targets, & Power Labels (`openlane_pnr` rows)

| Column | Meaning | Unit | Source | Rows Present |
| --- | --- | --- | --- | --- |
| `utilization_pct` | Achieved post-PnR instance utilization (outcome, distinct from requested `FP_CORE_UTIL`) | % | `final/metrics.json` or latest `state_out.json` | `openlane_pnr` |
| `core_area_um2` | Placed core bounding-box area | um² | OpenLane PnR metrics | `openlane_pnr` |
| `stdcell_area_um2` | Final post-PnR total standard-cell + diode/buffer area (primary area target) | um² | OpenLane PnR metrics | `openlane_pnr` |
| `cell_count` | Final post-PnR instance count (buffers, CTS, diodes, logic, flops) | count | OpenLane PnR metrics | `openlane_pnr` |
| `wirelength_um` | Total routed wirelength after `tritonRoute`/DRT | um | OpenLane routing metrics | `openlane_pnr` (when routed) |
| `vias_count` | Total routed vias count | count | OpenLane routing metrics | `openlane_pnr` (when routed) |
| `WNS_tt_ns` | Post-route setup worst negative slack (`nom_tt_025C_1v80`) | ns | OpenLane STA signoff | `openlane_pnr` |
| `crit_path_delay_tt_ns` | Achieved post-route TT setup critical-path delay (`CLOCK_PERIOD_ns - WNS_tt_ns`) | ns | Computed | `openlane_pnr` |
| `WNS_ss_ns` | Post-route setup worst negative slack at slow corner (`nom_ss_100C_1v60` / `max_ss_100C_1v60`) | ns | OpenLane STA signoff | `openlane_pnr` |
| `hold_tt_ns` | Post-route worst hold slack (`nom_tt_025C_1v80`) | ns | OpenLane STA signoff | `openlane_pnr` |
| `hold_r2r_ws_ns` | Post-route register-to-register hold worst slack | ns | OpenLane STA signoff | `openlane_pnr` |
| `closed_frequency_mhz` | Verified closed clock frequency (`1000 / CLOCK_PERIOD_ns`) populated only when `status == clean` | MHz | Computed | `openlane_pnr` (`clean` only) |
| `pwr_vec_uw` | OpenLane vectorless total power at `CLOCK_PERIOD_ns` (secondary; misjudges clock gating) | uW | OpenLane `metrics.json` | `openlane_pnr` |
| `pwr_vcd_clk_dyn_uw` | Representative-stimulus VCD dynamic power at each run's own `CLOCK_PERIOD_ns` | uW | OpenSTA + SPEF + VCD (`tb_gls`) | `openlane_pnr` (with GLS/SPEF) |
| `pwr_vcd_clk_tot_uw` | Representative-stimulus VCD total power at `CLOCK_PERIOD_ns` | uW | OpenSTA + SPEF + VCD (`tb_gls`) | `openlane_pnr` (with GLS/SPEF) |
| `pwr_100mhz_vcd_dyn_uw` | **Primary normalized dynamic power label**: identical-stimulus VCD dynamic power evaluated at fixed 100 MHz (`10.0 ns`) | uW | OpenSTA + SPEF + 100 MHz VCD | `openlane_pnr` (with GLS/SPEF) |
| `pwr_100mhz_vcd_leak_uw` | Static leakage power under 100 MHz VCD evaluation (secondary) | uW | OpenSTA + SPEF + 100 MHz VCD | `openlane_pnr` (with GLS/SPEF) |
| `pwr_100mhz_vcd_tot_uw` | **Primary normalized total power label**: identical-stimulus VCD total power at 100 MHz (`10.0 ns`) | uW | OpenSTA + SPEF + 100 MHz VCD | `openlane_pnr` (with GLS/SPEF) |
| `energy_per_op_100mhz_pj` | Energy per clock cycle at 100 MHz (`pwr_100mhz_vcd_tot_uw * 0.01`) | pJ | Computed | `openlane_pnr` (with GLS/SPEF) |
| `vcd_nets_tracked` | Number of VCD signal identifiers monitored inside DUT (`tb_gls/dut`) | count | 100 MHz VCD (`parse_vcd_toggles`) | Baseline & Batch 2 PnR |
| `vcd_sim_time_ns` | Total simulated duration of the representative VCD | ns | 100 MHz VCD | Baseline & Batch 2 PnR |
| `vcd_toggle_count` | Cumulative bit transitions observed across DUT signals in the 100 MHz VCD | bit flips | 100 MHz VCD | Baseline & Batch 2 PnR |
| `vcd_toggle_rate_per_ns` | Mean bit-toggle rate (`vcd_toggle_count / vcd_sim_time_ns`) | transitions/ns | 100 MHz VCD | Baseline & Batch 2 PnR |
| `vcd_activity_factor` | Normalized toggle activity per net per 10 ns clock cycle | flips/(net·cycle) | 100 MHz VCD | Baseline & Batch 2 PnR |
| `gls_pass` | Gate-level verification passing test vector count (`tb_gls`) | count | `iverilog` + `vvp` | `openlane_pnr` (with GLS) |
| `gls_fail` | Gate-level verification failing test vector count (`0` expected) | count | `iverilog` + `vvp` | `openlane_pnr` (with GLS) |
| `drc_errors` | Final Magic + KLayout DRC violation count | count | Signoff DRC | `openlane_pnr` |
| `lvs_errors` | Final Netgen LVS error count | count | Signoff LVS | `openlane_pnr` |
| `antenna_violations` | Final antenna-violating net count | count | Antenna checker | `openlane_pnr` |
| `slew_tt_vios` | Post-route max slew violation count (TT corner) | count | OpenLane STA signoff | `openlane_pnr` |
| `cap_tt_vios` | Post-route max capacitance violation count (TT corner) | count | OpenLane STA signoff | `openlane_pnr` |
| `elapsed_s` | Wall-clock tool runtime | seconds | Runner timer | All rows |
| `status` | Outcome status (`synth_ok`, `synth_fail`, `clean`, `timing_fail`, `antenna_fail`, `drc_fail`, `lvs_fail`, `slew_fail`, `cap_fail`, `partial_fail`, `partial`, `killed`, `OOM`, `crashed`) | enum | Runner / `archive_runs.py` | All rows |
| `failure_reason` | Diagnostic failure reason (`none` if `clean` or `synth_ok`) | string | Runner / `archive_runs.py` | All rows |

## 6. Auxiliary Files

- **`data/raw_runs.csv`**: Run-level historical ledger across initial 16-bit tuning trials (including pruned/superseded/failed runs) and multi-width sweep PnR runs; mirrors `archive_runs.RAW_FIELDS`.
- **`data/sweep_plan.csv`**: Reproducible fixed-seed (`SEED=42`) stratified Latin-Hypercube Sampling design for Batch 2, containing planned knobs, clock multiples (`clock_mult`), baseline delays (`baseline_prep_delay_ns`), and estimated runtimes (`est_wall_s`).

## 7. Prepared ML Dataset (`data/ml_table.csv`)

Generated by `ml/prepare_data.py` in read-only mode from `data/ppa_dataset.csv` (without altering `ppa_dataset.csv`). Contains the `67` `openlane_pnr` rows (`43` distinct `design_id` groups), with all `25` Batch 1 rows backfilled from their matching `<run_tag>_olsyn` OpenLane synthesis rows (`synth_source_used=openlane`) so every PnR row shares consistent OpenLane pre-PnR synthesis and netlist structural features. Missing targets (`pwr_100mhz_vcd_tot_uw`, `n=59`) are never imputed.

| Column | Meaning | Unit / Domain | Source |
| --- | --- | --- | --- |
| `synth_source_used` | Uniform synthesis source indicator (`openlane` for all 67 rows after Batch 1 `_olsyn` backfill) | enum | `ml/prepare_data.py` |
| `design_id` | Grouping key `w<WIDTH>_<adder>_<mul>_p<PIPELINE>_lp<LOW_POWER>` used for all grouped CV splits (`43` unique values) | string | `ml/prepare_data.py` |
| `design_family` | Mutually exclusive design stratum: `pipelined` (`PIPELINE=1`, `12` rows), `lowpower` (`PIPELINE=0 & LOW_POWER=1`, `6` rows), `mul_other` (`MUL_ARCH>0 & PIPELINE=0 & LOW_POWER=0`, `5` rows), `adder_only` (`44` rows) | enum | `ml/prepare_data.py` |
| `log_area` | Natural log of `stdcell_area_um2` (primary area target, `n=67`) | log(um²) | Computed |
| `log_cells` | Natural log of `cell_count` (primary cell-count target, `n=67`) | log(count) | Computed |
| `log_power` | Natural log of `pwr_100mhz_vcd_tot_uw` (primary power target, `n=59`) | log(uW) | Computed |
| `log_delay` | Natural log of `crit_path_delay_tt_ns` (primary TT delay target, `n=67`) | log(ns) | Computed |
| `delay_norm_synth` | Normalized delay ratio `crit_path_delay_tt_ns / synth_crit_delay_ns` (`n=67`) | dimensionless ratio | Computed |
| `log_delay_norm_synth` | Natural log of `delay_norm_synth` (`n=67`) | log(ratio) | Computed |
