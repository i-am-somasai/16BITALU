# Legacy Material (Archived)

This directory contains the original repository artifacts from before the RTL-to-GDS and ML-for-EDA overhaul. They are preserved for provenance only and are **not** used by the current build, verification, physical design, or ML pipelines.

## Contents

- `Code` and `testbenchALU`: Stray root Verilog snippets from initial prototyping (`Code` fails to elaborate due to undeclared `temp` and indexes `temp[4]` as `carry`).
- `tb/alu16_csv_tb.v` and `tb/alu16_lp_csv_tb.v`: Non-self-checking testbenches that dump switching-activity CSVs.
- `data/alu_data_ripple_16bit.csv`, `data/alu_data_cla_16bit.csv`, `data/alu_data_lp_16bit.csv`: 1,900-row total simulation CSVs (900 ripple, 900 CLA, 98 LP data rows).
- `ml/16bitalu_power_prediction.py`, `ml/16bitalu_power_prediction_notebook.ipynb`, `ml/plots/`: Original ML experiment where power labels were generated from a **synthetic mathematical formula**:
  ```
  power = alu_scale * (0.8 * y_toggles + 0.1 * a_hw + 0.1 * b_hw) * en + noise
  ```
  rather than any EDA synthesis or power-analysis tool. Replaced in the main repository by real OpenLane 2 / OpenSTA / OpenROAD tool-derived PPA measurements.
