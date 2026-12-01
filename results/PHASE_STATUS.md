# Phase 5 & 6 Status

- **State**: PHASE 5/6 COMPLETE
- **ML Data Prep**: `data/ml_table.csv` (`67` PnR rows x `94` cols, `43` unique `design_id`s, `synth_source_used=openlane`)
- **ML Suite (`ml/train.py`, `ml/evaluate.py`)**: Repeated `5x5` GroupKFold CV + 20% Holdout + LOFO + Clean-Only Sensitivity (`n=38`) + SHAP/Permutation + `10` saved pipelines in `ml/models/`
- **Docs & Polish**: `README.md`, `docs/ML_REPORT.md`, `docs/VERIFICATION.md`, `docs/PHYSICAL_DESIGN.md`, `docs/DATA_DICTIONARY.md`, `docs/CHANGELOG.md`, `RESUME_BULLETS.md`, `LICENSE` (MIT), `legacy/ml/README.md`
- **Fresh Clone Verification**: `make setup`, `make lint`, `make sim`, `make ml`, and `ml/predict.py` verified PASS in clean `/home/somasai/16bitalu_fresh_verify` (subsequently removed; PnR smoke skipped per time scope)
- **Updated At**: 2026-12-01 16:08:30

PHASE 5/6 COMPLETE
