#!/usr/bin/env python3
"""Shared feature definitions, baseline estimators, grouped CV splits, and metrics."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Tuple

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

REPO_ROOT = Path(__file__).resolve().parents[1]
ML_TABLE_PATH = REPO_ROOT / "data" / "ml_table.csv"
MODELS_DIR = REPO_ROOT / "ml" / "models"
OUTPUTS_DIR = REPO_ROOT / "ml" / "outputs"

SET_A_NUM = [
    "WIDTH",
    "PIPELINE",
    "LOW_POWER",
    "FP_CORE_UTIL",
    "PL_TARGET_DENSITY_PCT",
    "CLOCK_PERIOD_ns",
]
SET_A_CAT = ["adder_name", "mul_name", "SYNTH_STRATEGY"]

SET_B_SYNTH_NUM = [
    "synth_cells",
    "synth_area_um2",
    "synth_crit_delay_ns",
    "synth_wns_tt_ns",
    "synth_wns_ss_ns",
    "synth_slew_vios",
    "synth_cap_vios",
    "synth_fanout_vios",
    "synth_power_vec_uw",
    "synth_power_dyn_uw",
    # Deterministic log / freq-normalized transforms derived purely from Set A + synthesis:
    "synth_power_100mhz_est_uw",
    "log_synth_area",
    "log_synth_cells",
    "log_synth_delay",
    "log_synth_pwr_100mhz",
    # Netlist & RTL structural counts:
    "nl_wire_bits",
    "nl_flops",
    "nl_latches",
    "nl_conb_cells",
    "nl_comb_cells",
    "nl_buf_inv_cells",
    "nl_aoi_oai_cells",
    "nl_xor_xnor_cells",
    "nl_mux_cells",
    "nl_simple_gate_cells",
    "nl_arith_fa_ha_cells",
    "nl_drive_ge4_cells",
    "nl_pre_cells",
    "nl_pre_xor_xnor",
    "nl_pre_mux",
    "nl_fanout_mean",
    "nl_fanout_max",
    "nl_logic_depth_est",
    "struct_adder_cells",
    "struct_mul_cells",
    "struct_shifter_cells",
]

TARGETS: Dict[str, Dict[str, Any]] = {
    "area": {
        "y_col": "log_area",
        "orig_col": "stdcell_area_um2",
        "ratio_proxy": "synth_area_um2",
        "is_log": True,
        "unit": "um^2",
        "label": "Post-PnR Stdcell Area",
    },
    "cells": {
        "y_col": "log_cells",
        "orig_col": "cell_count",
        "ratio_proxy": "synth_cells",
        "is_log": True,
        "unit": "count",
        "label": "Post-PnR Cell Count",
    },
    "power": {
        "y_col": "log_power",
        "orig_col": "pwr_100mhz_vcd_tot_uw",
        "ratio_proxy": "synth_power_100mhz_est_uw",
        "is_log": True,
        "unit": "uW",
        "label": "100 MHz VCD Total Power",
    },
    "delay": {
        "y_col": "log_delay",
        "orig_col": "crit_path_delay_tt_ns",
        "ratio_proxy": "synth_crit_delay_ns",
        "is_log": True,
        "unit": "ns",
        "label": "Post-PnR TT Critical Delay",
    },
    "delay_norm": {
        "y_col": "log_delay_norm_synth",
        "orig_col": "delay_norm_synth",
        "ratio_proxy": None,  # normalized directly by synth_crit_delay_ns; ratio baseline = median(train ratio)
        "is_log": True,
        "unit": "ratio",
        "label": "Delay / Synth Delay",
    },
}


def add_derived_synth_features(df: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly pre-PnR transforms from OpenLane synthesis outputs."""
    out = df.copy()
    if "synth_area_um2" in out.columns and "synth_cells" in out.columns:
        out["synth_power_100mhz_est_uw"] = (
            out["synth_power_vec_uw"] * (out["CLOCK_PERIOD_ns"] / 10.0)
        )
        out["log_synth_area"] = np.log(np.clip(out["synth_area_um2"], 1e-6, None))
        out["log_synth_cells"] = np.log(np.clip(out["synth_cells"], 1e-6, None))
        out["log_synth_delay"] = np.log(np.clip(out["synth_crit_delay_ns"], 1e-6, None))
        out["log_synth_pwr_100mhz"] = np.log(
            np.clip(out["synth_power_100mhz_est_uw"], 1e-6, None)
        )
    return out


def get_feature_columns(feature_set: str) -> Tuple[List[str], List[str]]:
    if feature_set == "set_a":
        return list(SET_A_NUM), list(SET_A_CAT)
    if feature_set == "set_b":
        return list(SET_A_NUM) + list(SET_B_SYNTH_NUM), list(SET_A_CAT)
    raise ValueError(f"Unknown feature_set: {feature_set}")


def build_preprocessor(feature_set: str, scale_numeric: bool = True) -> ColumnTransformer:
    num_cols, cat_cols = get_feature_columns(feature_set)
    num_steps: List[Tuple[str, Any]] = [("imputer", SimpleImputer(strategy="median"))]
    if scale_numeric:
        num_steps.append(("scaler", StandardScaler()))
    num_pipe = Pipeline(num_steps)
    cat_pipe = Pipeline(
        [
            ("imputer", SimpleImputer(strategy="most_frequent")),
            ("ohe", OneHotEncoder(handle_unknown="ignore", sparse_output=False)),
        ]
    )
    return ColumnTransformer(
        transformers=[("num", num_pipe, num_cols), ("cat", cat_pipe, cat_cols)],
        remainder="drop",
    )


def compute_metrics(
    y_true_orig: np.ndarray,
    y_pred_orig: np.ndarray,
    y_true_log: np.ndarray | None = None,
    y_pred_log: np.ndarray | None = None,
) -> Dict[str, float]:
    y_true_orig = np.asarray(y_true_orig, dtype=float)
    y_pred_orig = np.asarray(y_pred_orig, dtype=float)
    mae = float(mean_absolute_error(y_true_orig, y_pred_orig))
    rmse = float(np.sqrt(mean_squared_error(y_true_orig, y_pred_orig)))
    r2 = float(r2_score(y_true_orig, y_pred_orig)) if len(y_true_orig) >= 2 and np.std(y_true_orig) > 0 else float("nan")
    mape = float(np.mean(np.abs(y_true_orig - y_pred_orig) / np.clip(np.abs(y_true_orig), 1e-9, None)) * 100.0)
    out = {"mae": mae, "rmse": rmse, "r2": r2, "mape": mape}
    if y_true_log is not None and y_pred_log is not None:
        out["log_rmse"] = float(np.sqrt(mean_squared_error(y_true_log, y_pred_log)))
        out["log_r2"] = float(r2_score(y_true_log, y_pred_log)) if len(y_true_log) >= 2 and np.std(y_true_log) > 0 else float("nan")
    return out


def predict_mean_baseline(train_df: pd.DataFrame, test_df: pd.DataFrame, target_key: str) -> Tuple[np.ndarray, np.ndarray]:
    spec = TARGETS[target_key]
    mean_log = float(train_df[spec["y_col"]].mean())
    pred_log = np.full(len(test_df), mean_log, dtype=float)
    pred_orig = np.exp(pred_log) if spec["is_log"] else pred_log.copy()
    return pred_orig, pred_log


def predict_ratio_baseline(train_df: pd.DataFrame, test_df: pd.DataFrame, target_key: str) -> Tuple[np.ndarray, np.ndarray]:
    spec = TARGETS[target_key]
    orig_col = spec["orig_col"]
    proxy_col = spec["ratio_proxy"]
    if proxy_col is None:
        # delay_norm is already target / synth_delay -> median constant predictor
        med_ratio = float(train_df[orig_col].median())
        pred_orig = np.full(len(test_df), med_ratio, dtype=float)
    else:
        ratios = train_df[orig_col] / np.clip(train_df[proxy_col], 1e-9, None)
        med_ratio = float(ratios.median())
        pred_orig = test_df[proxy_col].to_numpy(dtype=float) * med_ratio
    pred_log = np.log(np.clip(pred_orig, 1e-9, None)) if spec["is_log"] else pred_orig.copy()
    return pred_orig, pred_log


def make_repeated_group_folds(
    groups: pd.Series, n_splits: int = 5, seeds: Tuple[int, ...] = (0, 1, 2, 3, 4)
) -> List[Tuple[int, int, np.ndarray, np.ndarray]]:
    """Create balanced grouped CV folds by shuffling unique design_ids per seed."""
    unique_groups = np.array(sorted(groups.unique()))
    folds: List[Tuple[int, int, np.ndarray, np.ndarray]] = []
    group_arr = groups.to_numpy()
    for seed in seeds:
        rng = np.random.default_rng(seed)
        shuffled = unique_groups.copy()
        rng.shuffle(shuffled)
        chunks = np.array_split(shuffled, n_splits)
        for fold_idx, val_groups in enumerate(chunks):
            val_mask = np.isin(group_arr, val_groups)
            tr_idx = np.where(~val_mask)[0]
            va_idx = np.where(val_mask)[0]
            folds.append((seed, fold_idx, tr_idx, va_idx))
    return folds


def make_holdout_split(
    df: pd.DataFrame, test_frac: float = 0.20, seed: int = 42
) -> Tuple[np.ndarray, np.ndarray]:
    """Select ~20% held-out design_ids stratified cleanly across design_family."""
    rng = np.random.default_rng(seed)
    design_meta = (
        df.groupby("design_id")
        .agg(family=("design_family", "first"), width=("WIDTH", "first"))
        .reset_index()
    )
    test_designs: List[str] = []
    for fam, sub in design_meta.groupby("family"):
        ids = np.array(sorted(sub["design_id"].tolist()))
        rng.shuffle(ids)
        k = max(1, int(round(len(ids) * test_frac)))
        test_designs.extend(ids[:k].tolist())
    test_mask = df["design_id"].isin(test_designs).to_numpy()
    return np.where(~test_mask)[0], np.where(test_mask)[0]
