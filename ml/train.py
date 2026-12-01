#!/usr/bin/env python3
"""Phase 5 Step 1: Train, tune, and evaluate ML PPA models vs baselines with GroupKFold.

Enforces `design_id` grouping across ALL validation splits (zero shared designs
between train and validation/test), `n_jobs <= 2`, and strict pre-PnR feature hygiene.
Outputs:
  - ml/outputs/cv_results.csv          (Repeated 5x5 Grouped CV results)
  - ml/outputs/holdout_results.csv     (20% stratified-by-family held-out design_id test)
  - ml/outputs/lofo_results.csv        (Leave-One-Family-Out generalization)
  - ml/outputs/sensitivity_clean.csv   (Clean-GDS-only sensitivity run, n=38)
  - ml/outputs/lp_hold_and_power.json  (LOW_POWER hold skew & VCD vs vectorless audit)
  - ml/outputs/model_manifest.json     (Best models, training domain bounds, metadata)
  - ml/models/<feature_set>__<target>.joblib (Deployable best pipelines)
"""

from __future__ import annotations

import os
for _env in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ.setdefault(_env, "1")

import argparse
import json
import sys
import time
import warnings
from pathlib import Path
from typing import Any, Dict, List, Tuple

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.base import clone
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import Lasso, Ridge
from sklearn.model_selection import GroupKFold
from sklearn.neural_network import MLPRegressor
from sklearn.pipeline import Pipeline

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.common import (  # noqa: E402
    ML_TABLE_PATH,
    MODELS_DIR,
    OUTPUTS_DIR,
    SET_A_CAT,
    SET_A_NUM,
    TARGETS,
    add_derived_synth_features,
    build_preprocessor,
    compute_metrics,
    get_feature_columns,
    make_holdout_split,
    make_repeated_group_folds,
    predict_mean_baseline,
    predict_ratio_baseline,
)

warnings.filterwarnings("ignore", category=ConvergenceWarning)
warnings.filterwarnings("ignore", category=UserWarning, module="sklearn")

SEED = 42
MAX_N_JOBS = 2  # Hardware guard: stay <= 4 threads / keep >= 512 MB RAM free


def get_model_specs() -> Dict[str, Tuple[Any, bool, List[Dict[str, Any]]]]:
    """Return {model_name: (estimator_factory, needs_scaling, param_grid)}."""
    return {
        "ridge": (
            lambda p: Ridge(alpha=p["alpha"], random_state=SEED),
            True,
            [{"alpha": a} for a in (1.0, 10.0, 50.0)],
        ),
        "lasso": (
            lambda p: Lasso(alpha=p["alpha"], max_iter=3000, random_state=SEED),
            True,
            [{"alpha": a} for a in (0.002, 0.01, 0.04)],
        ),
        "rf": (
            lambda p: RandomForestRegressor(
                n_estimators=80,
                max_depth=p["max_depth"],
                min_samples_leaf=p["min_samples_leaf"],
                max_features=0.75,
                n_jobs=1,
                random_state=SEED,
            ),
            False,
            [{"max_depth": 3, "min_samples_leaf": 2}, {"max_depth": 6, "min_samples_leaf": 2}],
        ),
        "gbr": (
            lambda p: GradientBoostingRegressor(
                n_estimators=70,
                max_depth=p["max_depth"],
                learning_rate=p["learning_rate"],
                min_samples_leaf=3,
                subsample=0.85,
                random_state=SEED,
            ),
            False,
            [{"max_depth": 2, "learning_rate": 0.06}, {"max_depth": 3, "learning_rate": 0.05}],
        ),
        "lgbm": (
            lambda p: LGBMRegressor(
                n_estimators=50,
                max_depth=p["max_depth"],
                num_leaves=2 ** p["max_depth"],
                min_child_samples=p["min_child_samples"],
                learning_rate=0.06,
                subsample=0.85,
                colsample_bytree=0.85,
                n_jobs=1,
                random_state=SEED,
                verbosity=-1,
            ),
            False,
            [{"max_depth": 2, "min_child_samples": 3}, {"max_depth": 3, "min_child_samples": 5}],
        ),
        "mlp": (
            lambda p: MLPRegressor(
                hidden_layer_sizes=p["hidden"],
                alpha=p["alpha"],
                solver="lbfgs",
                max_iter=250,
                tol=1e-3,
                random_state=SEED,
            ),
            True,
            [{"hidden": (16, 8), "alpha": 1.0}, {"hidden": (24, 12), "alpha": 5.0}],
        ),
    }


def make_pipeline(feature_set: str, estimator: Any, scale: bool) -> Pipeline:
    return Pipeline(
        [
            ("prep", build_preprocessor(feature_set, scale_numeric=scale)),
            ("model", estimator),
        ]
    )


def tune_on_train_groups(
    train_df: pd.DataFrame,
    feature_set: str,
    target_key: str,
    model_name: str,
    n_inner_splits: int = 3,
) -> Dict[str, Any]:
    """Select best hyperparameters purely inside train_df using GroupKFold(design_id)."""
    factory, scale, grid = get_model_specs()[model_name]
    if len(grid) == 1:
        return grid[0]
    spec = TARGETS[target_key]
    num_cols, cat_cols = get_feature_columns(feature_set)
    feat_cols = num_cols + cat_cols
    X = train_df[feat_cols]
    y = train_df[spec["y_col"]].to_numpy(dtype=float)
    groups = train_df["design_id"].to_numpy()
    n_groups = len(np.unique(groups))
    splits = min(n_inner_splits, n_groups)
    gkf = GroupKFold(n_splits=splits)

    best_score = float("inf")
    best_params = grid[0]
    for params in grid:
        fold_rmses: List[float] = []
        for tr_i, va_i in gkf.split(X, y, groups):
            pipe = make_pipeline(feature_set, factory(params), scale)
            pipe.fit(X.iloc[tr_i], y[tr_i])
            preds = pipe.predict(X.iloc[va_i])
            fold_rmses.append(float(np.sqrt(np.mean((y[va_i] - preds) ** 2))))
        mean_rmse = float(np.mean(fold_rmses))
        if mean_rmse < best_score:
            best_score = mean_rmse
            best_params = params
    return best_params


def fit_and_predict_model(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    feature_set: str,
    target_key: str,
    model_name: str,
    params: Dict[str, Any] | None = None,
    tune_nested: bool = True,
) -> Tuple[np.ndarray, np.ndarray, Pipeline, Dict[str, Any]]:
    spec = TARGETS[target_key]
    num_cols, cat_cols = get_feature_columns(feature_set)
    feat_cols = num_cols + cat_cols
    if params is None:
        params = (
            tune_on_train_groups(train_df, feature_set, target_key, model_name)
            if tune_nested
            else get_model_specs()[model_name][2][0]
        )
    factory, scale, _ = get_model_specs()[model_name]
    pipe = make_pipeline(feature_set, factory(params), scale)
    pipe.fit(train_df[feat_cols], train_df[spec["y_col"]].to_numpy(dtype=float))
    pred_log = pipe.predict(test_df[feat_cols])
    pred_orig = np.exp(np.clip(pred_log, -20.0, 20.0)) if spec["is_log"] else pred_log.copy()
    return pred_orig, pred_log, pipe, params


def eval_repeated_grouped_cv(
    df: pd.DataFrame,
    feature_sets: Tuple[str, ...] = ("set_a", "set_b"),
    targets: Tuple[str, ...] = ("area", "cells", "power", "delay", "delay_norm"),
    seeds: Tuple[int, ...] = (0, 1, 2, 3, 4),
    n_splits: int = 5,
    tune_nested: bool = True,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Run Repeated GroupKFold(design_id) CV for baselines + all 6 ML models."""
    fold_rows: List[Dict[str, Any]] = []
    model_names = list(get_model_specs().keys())

    for target_key in targets:
        spec = TARGETS[target_key]
        sub = df.dropna(subset=[spec["orig_col"], spec["y_col"]]).reset_index(drop=True)
        folds = make_repeated_group_folds(sub["design_id"], n_splits=n_splits, seeds=seeds)
        print(
            f"[CV] target={target_key:<10} n={len(sub)} ({sub['design_id'].nunique()} designs), folds={len(folds)}"
        )

        for fset in feature_sets:
            # Tune hyperparameters per seed or nested per fold;
            # inner GroupKFold tuning inside every training fold is strictly leak-free.
            for seed, fold_idx, tr_i, va_i in folds:
                tr_df = sub.iloc[tr_i]
                va_df = sub.iloc[va_i]
                y_true_orig = va_df[spec["orig_col"]].to_numpy(dtype=float)
                y_true_log = va_df[spec["y_col"]].to_numpy(dtype=float)

                # Baselines
                for b_name, b_fn in (
                    ("mean_baseline", predict_mean_baseline),
                    ("ratio_baseline", predict_ratio_baseline),
                ):
                    p_orig, p_log = b_fn(tr_df, va_df, target_key)
                    m = compute_metrics(y_true_orig, p_orig, y_true_log, p_log)
                    fold_rows.append(
                        {
                            "feature_set": fset,
                            "target": target_key,
                            "model": b_name,
                            "seed": seed,
                            "fold": fold_idx,
                            "n_val": len(va_df),
                            **m,
                        }
                    )

                for m_name in model_names:
                    p_orig, p_log, _, _ = fit_and_predict_model(
                        tr_df, va_df, fset, target_key, m_name, tune_nested=tune_nested
                    )
                    m = compute_metrics(y_true_orig, p_orig, y_true_log, p_log)
                    fold_rows.append(
                        {
                            "feature_set": fset,
                            "target": target_key,
                            "model": m_name,
                            "seed": seed,
                            "fold": fold_idx,
                            "n_val": len(va_df),
                            **m,
                        }
                    )

    fold_df = pd.DataFrame(fold_rows)
    agg = (
        fold_df.groupby(["feature_set", "target", "model"], sort=False)
        .agg(
            folds=("mae", "count"),
            mae_mean=("mae", "mean"),
            mae_std=("mae", "std"),
            rmse_mean=("rmse", "mean"),
            rmse_std=("rmse", "std"),
            r2_mean=("r2", "mean"),
            r2_std=("r2", "std"),
            mape_mean=("mape", "mean"),
            mape_std=("mape", "std"),
            log_rmse_mean=("log_rmse", "mean"),
            log_rmse_std=("log_rmse", "std"),
            log_r2_mean=("log_r2", "mean"),
        )
        .reset_index()
    )
    return fold_df, agg


def eval_holdout_split(
    df: pd.DataFrame,
    feature_sets: Tuple[str, ...] = ("set_a", "set_b"),
    targets: Tuple[str, ...] = ("area", "cells", "power", "delay", "delay_norm"),
) -> pd.DataFrame:
    """Evaluate baselines + tuned models on ~20% held-out design_id test split."""
    rows: List[Dict[str, Any]] = []
    model_names = list(get_model_specs().keys())
    # Split on full df design_ids first so held-out design IDs stay consistent across targets
    tr_full_i, te_full_i = make_holdout_split(df, test_frac=0.20, seed=SEED)
    test_design_ids = set(df.iloc[te_full_i]["design_id"].tolist())

    for target_key in targets:
        spec = TARGETS[target_key]
        sub = df.dropna(subset=[spec["orig_col"], spec["y_col"]]).reset_index(drop=True)
        te_mask = sub["design_id"].isin(test_design_ids)
        tr_df = sub[~te_mask]
        te_df = sub[te_mask]
        y_true_orig = te_df[spec["orig_col"]].to_numpy(dtype=float)
        y_true_log = te_df[spec["y_col"]].to_numpy(dtype=float)

        for fset in feature_sets:
            for b_name, b_fn in (
                ("mean_baseline", predict_mean_baseline),
                ("ratio_baseline", predict_ratio_baseline),
            ):
                p_orig, p_log = b_fn(tr_df, te_df, target_key)
                m = compute_metrics(y_true_orig, p_orig, y_true_log, p_log)
                rows.append(
                    {
                        "feature_set": fset,
                        "target": target_key,
                        "model": b_name,
                        "n_train": len(tr_df),
                        "n_test": len(te_df),
                        "test_designs": int(te_df["design_id"].nunique()),
                        **m,
                    }
                )
            for m_name in model_names:
                p_orig, p_log, _, best_p = fit_and_predict_model(
                    tr_df, te_df, fset, target_key, m_name, tune_nested=True
                )
                m = compute_metrics(y_true_orig, p_orig, y_true_log, p_log)
                rows.append(
                    {
                        "feature_set": fset,
                        "target": target_key,
                        "model": m_name,
                        "n_train": len(tr_df),
                        "n_test": len(te_df),
                        "test_designs": int(te_df["design_id"].nunique()),
                        "best_params": json.dumps(best_p),
                        **m,
                    }
                )
    return pd.DataFrame(rows)


def eval_leave_one_family_out(
    df: pd.DataFrame,
    feature_sets: Tuple[str, ...] = ("set_a", "set_b"),
    targets: Tuple[str, ...] = ("area", "cells", "power", "delay", "delay_norm"),
) -> pd.DataFrame:
    """Evaluate zero-shot generalization to each held-out design_family."""
    rows: List[Dict[str, Any]] = []
    families = ("adder_only", "pipelined", "lowpower", "mul_other")
    model_names = list(get_model_specs().keys())

    for fam in families:
        for target_key in targets:
            spec = TARGETS[target_key]
            sub = df.dropna(subset=[spec["orig_col"], spec["y_col"]]).reset_index(drop=True)
            te_df = sub[sub["design_family"] == fam]
            tr_df = sub[sub["design_family"] != fam]
            y_true_orig = te_df[spec["orig_col"]].to_numpy(dtype=float)
            y_true_log = te_df[spec["y_col"]].to_numpy(dtype=float)

            for fset in feature_sets:
                for b_name, b_fn in (
                    ("mean_baseline", predict_mean_baseline),
                    ("ratio_baseline", predict_ratio_baseline),
                ):
                    p_orig, p_log = b_fn(tr_df, te_df, target_key)
                    m = compute_metrics(y_true_orig, p_orig, y_true_log, p_log)
                    rows.append(
                        {
                            "heldout_family": fam,
                            "feature_set": fset,
                            "target": target_key,
                            "model": b_name,
                            "n_train": len(tr_df),
                            "n_test": len(te_df),
                            "anecdotal_flag": fam in ("lowpower", "mul_other"),
                            **m,
                        }
                    )
                for m_name in model_names:
                    p_orig, p_log, _, _ = fit_and_predict_model(
                        tr_df, te_df, fset, target_key, m_name, tune_nested=True
                    )
                    m = compute_metrics(y_true_orig, p_orig, y_true_log, p_log)
                    rows.append(
                        {
                            "heldout_family": fam,
                            "feature_set": fset,
                            "target": target_key,
                            "model": m_name,
                            "n_train": len(tr_df),
                            "n_test": len(te_df),
                            "anecdotal_flag": fam in ("lowpower", "mul_other"),
                            **m,
                        }
                    )
    return pd.DataFrame(rows)


def analyze_lp_findings(df: pd.DataFrame) -> Dict[str, Any]:
    """Quantify LOW_POWER hold skew and vectorless vs 100 MHz VCD power gap."""
    res: Dict[str, Any] = {}
    for lp_val, label in ((0, "non_lp"), (1, "low_power")):
        sub = df[df["LOW_POWER"] == lp_val]
        sub_p = sub.dropna(subset=["pwr_100mhz_vcd_tot_uw"])
        res[label] = {
            "n_rows": int(len(sub)),
            "hold_neg_count": int((sub["hold_tt_ns"] < 0).sum()),
            "hold_min_ns": float(sub["hold_tt_ns"].min()),
            "hold_median_ns": float(sub["hold_tt_ns"].median()),
            "n_power": int(len(sub_p)),
            "med_pwr_vec_uw": float(sub_p["pwr_vec_uw"].median()),
            "med_synth_pwr_vec_uw": float(sub_p["synth_power_vec_uw"].median()),
            "med_pwr_100mhz_vcd_uw": float(sub_p["pwr_100mhz_vcd_tot_uw"].median()),
            "med_vec_to_vcd_ratio": float((sub_p["pwr_vec_uw"] / sub_p["pwr_100mhz_vcd_tot_uw"]).median()),
            "med_vcd_activity": float(sub_p["vcd_activity_factor"].dropna().median()) if sub_p["vcd_activity_factor"].notna().any() else None,
        }
    return res


def fit_and_save_best_models(
    df: pd.DataFrame, cv_summary: pd.DataFrame
) -> Dict[str, Any]:
    """Select best model per (feature_set, target) by lowest CV log_rmse_mean and save."""
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    ml_only = cv_summary[~cv_summary["model"].isin(["mean_baseline", "ratio_baseline"])]
    best_records: Dict[str, Any] = {}

    for (fset, target_key), grp in ml_only.groupby(["feature_set", "target"]):
        best_row = grp.sort_values("log_rmse_mean").iloc[0]
        model_name = str(best_row["model"])
        spec = TARGETS[target_key]
        sub = df.dropna(subset=[spec["orig_col"], spec["y_col"]]).reset_index(drop=True)
        best_params = tune_on_train_groups(sub, str(fset), str(target_key), model_name)
        factory, scale, _ = get_model_specs()[model_name]
        num_cols, cat_cols = get_feature_columns(str(fset))
        pipe = make_pipeline(str(fset), factory(best_params), scale)
        pipe.fit(sub[num_cols + cat_cols], sub[spec["y_col"]].to_numpy(dtype=float))

        model_path = MODELS_DIR / f"{fset}__{target_key}.joblib"
        joblib.dump(pipe, model_path)
        key = f"{fset}__{target_key}"
        best_records[key] = {
            "feature_set": str(fset),
            "target": str(target_key),
            "best_model": model_name,
            "best_params": best_params,
            "n_train": int(len(sub)),
            "n_designs": int(sub["design_id"].nunique()),
            "cv_log_rmse_mean": float(best_row["log_rmse_mean"]),
            "cv_mape_mean": float(best_row["mape_mean"]),
            "cv_mape_std": float(best_row["mape_std"]),
            "cv_r2_mean": float(best_row["r2_mean"]),
            "model_file": str(model_path.relative_to(REPO_ROOT)),
        }

    manifest = {
        "n_pnr_rows": int(len(df)),
        "n_unique_designs": int(df["design_id"].nunique()),
        "domain_bounds": {
            "WIDTH_values": sorted(df["WIDTH"].unique().astype(int).tolist()),
            "adder_values": sorted(df["adder_name"].unique().tolist()),
            "mul_values": sorted(df["mul_name"].unique().tolist()),
            "strategy_values": sorted(df["SYNTH_STRATEGY"].unique().tolist()),
            "FP_CORE_UTIL_range": [float(df["FP_CORE_UTIL"].min()), float(df["FP_CORE_UTIL"].max())],
            "PL_TARGET_DENSITY_PCT_range": [float(df["PL_TARGET_DENSITY_PCT"].min()), float(df["PL_TARGET_DENSITY_PCT"].max())],
            "CLOCK_PERIOD_ns_range": [float(df["CLOCK_PERIOD_ns"].min()), float(df["CLOCK_PERIOD_ns"].max())],
            "mul_max_width_pnr": int(df.loc[df["MUL_ARCH"] > 0, "WIDTH"].max()),
            "non_adder_w24_count": int(len(df[(df["MUL_ARCH"] > 0) & (df["WIDTH"] >= 24)])),
            "non_adder_w32_mul_count": int(len(df[(df["MUL_ARCH"] > 0) & (df["WIDTH"] == 32)])),
        },
        "best_models": best_records,
    }
    (OUTPUTS_DIR / "model_manifest.json").write_text(json.dumps(manifest, indent=2))
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description="Train and evaluate ML PPA models.")
    parser.add_argument("--input", type=Path, default=ML_TABLE_PATH)
    parser.add_argument("--seeds", type=int, default=5, help="Number of Repeated GroupKFold seeds (default: 5)")
    args = parser.parse_args()

    t0 = time.time()
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    df = add_derived_synth_features(pd.read_csv(args.input))
    seed_tuple = tuple(range(args.seeds))

    print(f"Loaded {len(df)} rows ({df['design_id'].nunique()} design_ids) from {args.input}")
    print("Running Primary Repeated GroupKFold CV...")
    cv_folds, cv_summary = eval_repeated_grouped_cv(df, seeds=seed_tuple, tune_nested=True)
    cv_folds.to_csv(OUTPUTS_DIR / "cv_folds.csv", index=False)
    cv_summary.to_csv(OUTPUTS_DIR / "cv_results.csv", index=False)

    print("Running 20% Held-out Design Split Evaluation...")
    holdout_df = eval_holdout_split(df)
    holdout_df.to_csv(OUTPUTS_DIR / "holdout_results.csv", index=False)

    print("Running Leave-One-Family-Out (LOFO) Generalization...")
    lofo_df = eval_leave_one_family_out(df)
    lofo_df.to_csv(OUTPUTS_DIR / "lofo_results.csv", index=False)

    print("Running Clean-Only Sensitivity Check (n=38, 25 designs)...")
    clean_df = df[df["status"] == "clean"].reset_index(drop=True)
    _, clean_summary = eval_repeated_grouped_cv(clean_df, seeds=seed_tuple[:3], tune_nested=True)
    clean_summary.to_csv(OUTPUTS_DIR / "sensitivity_clean.csv", index=False)

    lp_findings = analyze_lp_findings(df)
    (OUTPUTS_DIR / "lp_hold_and_power.json").write_text(json.dumps(lp_findings, indent=2))

    manifest = fit_and_save_best_models(df, cv_summary)
    print(f"Training & evaluation complete in {time.time() - t0:.1f}s -> saved outputs in {OUTPUTS_DIR}")
    print(f"Saved {len(manifest['best_models'])} best deployable pipelines in {MODELS_DIR}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
