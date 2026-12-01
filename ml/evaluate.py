#!/usr/bin/env python3
"""Phase 5 Step 1: Model diagnostics, SHAP & permutation explainability, and plots."""

from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path
from typing import Any, Dict, List

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import shap
from sklearn.inspection import permutation_importance
from sklearn.model_selection import GroupKFold

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.common import (  # noqa: E402
    ML_TABLE_PATH,
    MODELS_DIR,
    OUTPUTS_DIR,
    TARGETS,
    add_derived_synth_features,
    compute_metrics,
    get_feature_columns,
    make_holdout_split,
)

warnings.filterwarnings("ignore")


def get_transformed_feature_names(pipe: Any, num_cols: List[str], cat_cols: List[str]) -> List[str]:
    prep = pipe.named_steps["prep"]
    ohe = prep.named_transformers_["cat"].named_steps["ohe"]
    cat_names = list(ohe.get_feature_names_out(cat_cols))
    return list(num_cols) + cat_names


def compute_shap_and_perm(
    df: pd.DataFrame, manifest: Dict[str, Any]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    shap_rows: List[Dict[str, Any]] = []
    perm_rows: List[Dict[str, Any]] = []

    for key, meta in manifest["best_models"].items():
        fset = meta["feature_set"]
        t_key = meta["target"]
        model_type = meta["best_model"]
        spec = TARGETS[t_key]
        sub = df.dropna(subset=[spec["orig_col"], spec["y_col"]]).reset_index(drop=True)
        num_cols, cat_cols = get_feature_columns(fset)
        feat_cols = num_cols + cat_cols
        X_df = sub[feat_cols]
        y = sub[spec["y_col"]].to_numpy(dtype=float)

        pipe = joblib.load(REPO_ROOT / meta["model_file"])
        prep = pipe.named_steps["prep"]
        est = pipe.named_steps["model"]
        X_trans = prep.transform(X_df)
        trans_names = get_transformed_feature_names(pipe, num_cols, cat_cols)

        # SHAP values
        if model_type in ("rf", "gbr", "lgbm"):
            explainer = shap.TreeExplainer(est)
            sv = explainer.shap_values(X_trans)
        elif model_type in ("ridge", "lasso"):
            explainer = shap.LinearExplainer(est, X_trans)
            sv = explainer.shap_values(X_trans)
        else:
            bg = shap.kmeans(X_trans, min(15, len(X_trans)))
            explainer = shap.KernelExplainer(est.predict, bg)
            sv = explainer.shap_values(X_trans, nsamples=100)
        sv = np.asarray(sv)
        mean_abs = np.mean(np.abs(sv), axis=0)
        total = float(np.sum(mean_abs)) or 1.0
        for fname, val in zip(trans_names, mean_abs):
            shap_rows.append(
                {
                    "feature_set": fset,
                    "target": t_key,
                    "model": model_type,
                    "feature": fname,
                    "mean_abs_shap": float(val),
                    "share_pct": float(100.0 * val / total),
                }
            )

        # Held-out permutation importance (evaluated strictly on held-out design_ids to avoid train bias)
        tr_i, te_i = make_holdout_split(sub, test_frac=0.25, seed=42)
        pipe_cv = joblib.load(REPO_ROOT / meta["model_file"])
        # Re-fit clone on train designs before computing permutation importance on held-out test designs
        from sklearn.base import clone

        pipe_ho = clone(pipe_cv)
        pipe_ho.fit(X_df.iloc[tr_i], y[tr_i])
        perm = permutation_importance(
            pipe_ho,
            X_df.iloc[te_i],
            y[te_i],
            scoring="neg_root_mean_squared_error",
            n_repeats=15,
            random_state=42,
            n_jobs=1,
        )
        for fname, imp_m, imp_s in zip(feat_cols, perm.importances_mean, perm.importances_std):
            perm_rows.append(
                {
                    "feature_set": fset,
                    "target": t_key,
                    "model": model_type,
                    "feature": fname,
                    "perm_rmse_delta_mean": float(imp_m),
                    "perm_rmse_delta_std": float(imp_s),
                }
            )

    return pd.DataFrame(shap_rows), pd.DataFrame(perm_rows)


def make_cv_comparison_plot(cv_df: pd.DataFrame, out_path: Path) -> None:
    targets_order = ["area", "cells", "power", "delay", "delay_norm"]
    labels = ["Area", "Cells", "100MHz Power", "TT Delay", "Delay/Synth"]
    x = np.arange(len(targets_order))
    width = 0.20

    fig, ax = plt.subplots(figsize=(10.5, 5.2), dpi=160)
    mean_vals, ratio_vals, seta_vals, setb_vals = [], [], [], []
    seta_stds, setb_stds = [], []

    for t in targets_order:
        sub_b = cv_df[(cv_df["feature_set"] == "set_b") & (cv_df["target"] == t)]
        sub_a = cv_df[(cv_df["feature_set"] == "set_a") & (cv_df["target"] == t)]
        mean_r = sub_b[sub_b["model"] == "mean_baseline"].iloc[0]
        rat_r = sub_b[sub_b["model"] == "ratio_baseline"].iloc[0]
        ml_a = sub_a[~sub_a["model"].isin(["mean_baseline", "ratio_baseline"])].sort_values("log_rmse_mean").iloc[0]
        ml_b = sub_b[~sub_b["model"].isin(["mean_baseline", "ratio_baseline"])].sort_values("log_rmse_mean").iloc[0]
        mean_vals.append(mean_r["mape_mean"])
        ratio_vals.append(rat_r["mape_mean"])
        seta_vals.append(ml_a["mape_mean"])
        seta_stds.append(ml_a["mape_std"])
        setb_vals.append(ml_b["mape_mean"])
        setb_stds.append(ml_b["mape_std"])

    ax.bar(x - 1.5 * width, mean_vals, width, label="Mean Baseline", color="#9aa0a6")
    ax.bar(x - 0.5 * width, ratio_vals, width, label="Ratio Baseline (Median Target/Synth)", color="#fbbc04")
    ax.bar(x + 0.5 * width, seta_vals, width, yerr=seta_stds, capsize=3, label="Best Set A (Config Only)", color="#4285f4")
    ax.bar(x + 1.5 * width, setb_vals, width, yerr=setb_stds, capsize=3, label="Best Set B (Config + Synth + Netlist)", color="#34a853")

    for i in range(len(targets_order)):
        for offset, val in ((-0.5 * width, ratio_vals[i]), (0.5 * width, seta_vals[i]), (1.5 * width, setb_vals[i])):
            ax.text(x[i] + offset, val + 1.2, f"{val:.1f}%", ha="center", va="bottom", fontsize=7.5)

    ax.set_xticks(x)
    ax.set_xticklabels(labels, fontsize=10)
    ax.set_ylabel("Repeated GroupKFold MAPE (%) [lower is better]")
    ax.set_title("5x5 Grouped CV MAPE: Baselines vs Set A (Pre-Synth) vs Set B (Synth-to-Route)")
    ax.set_ylim(0, min(145, max(mean_vals) * 1.15))
    ax.grid(axis="y", alpha=0.3)
    ax.legend(loc="upper right", fontsize=8.5)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def make_oof_parity_plot(df: pd.DataFrame, manifest: Dict[str, Any], out_path: Path) -> None:
    """Plot clean GroupKFold(5) out-of-fold Set B predictions vs actual measurements."""
    from sklearn.base import clone

    fig, axes = plt.subplots(2, 2, figsize=(10.5, 9.0), dpi=160)
    targets = ["area", "cells", "power", "delay"]
    fam_colors = {
        "adder_only": "#1f77b4",
        "pipelined": "#2ca02c",
        "lowpower": "#ff7f0e",
        "mul_other": "#d62728",
    }

    for ax, t_key in zip(axes.flat, targets):
        spec = TARGETS[t_key]
        meta = manifest["best_models"][f"set_b__{t_key}"]
        sub = df.dropna(subset=[spec["orig_col"], spec["y_col"]]).reset_index(drop=True)
        num_cols, cat_cols = get_feature_columns("set_b")
        feat_cols = num_cols + cat_cols
        base_pipe = joblib.load(REPO_ROOT / meta["model_file"])
        gkf = GroupKFold(n_splits=5)
        oof_pred = np.zeros(len(sub))
        for tr_i, va_i in gkf.split(sub[feat_cols], sub[spec["y_col"]], sub["design_id"]):
            p = clone(base_pipe)
            p.fit(sub.iloc[tr_i][feat_cols], sub.iloc[tr_i][spec["y_col"]].to_numpy())
            oof_pred[va_i] = np.exp(p.predict(sub.iloc[va_i][feat_cols]))

        actual = sub[spec["orig_col"]].to_numpy()
        m = compute_metrics(actual, oof_pred)
        for fam, color in fam_colors.items():
            mask = sub["design_family"] == fam
            ax.scatter(actual[mask], oof_pred[mask], label=fam, color=color, alpha=0.85, edgecolors="k", linewidths=0.4, s=45)

        lo = min(actual.min(), oof_pred.min()) * 0.85
        hi = max(actual.max(), oof_pred.max()) * 1.15
        ax.plot([lo, hi], [lo, hi], "k--", lw=1.2, label="1:1 Ideal")
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(lo, hi)
        ax.set_ylim(lo, hi)
        ax.set_xlabel(f"Actual {spec['label']} ({spec['unit']})")
        ax.set_ylabel(f"Predicted {spec['label']} ({spec['unit']})")
        ax.set_title(f"{spec['label']} ({meta['best_model'].upper()}, n={len(sub)})\nOOF R²={m['r2']:.3f}, MAPE={m['mape']:.1f}%")
        ax.grid(True, which="both", alpha=0.25)

    handles, labels = axes.flat[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=5, fontsize=9, bbox_to_anchor=(0.5, 0.995))
    fig.suptitle("GroupKFold(design_id) Out-of-Fold Parity Plots (Task 2 Set B)", y=1.03, fontsize=12.5)
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def make_shap_plot(shap_df: pd.DataFrame, out_path: Path) -> None:
    fig, axes = plt.subplots(2, 2, figsize=(12.0, 8.5), dpi=160)
    for ax, t_key in zip(axes.flat, ("area", "cells", "power", "delay")):
        sub = (
            shap_df[(shap_df["feature_set"] == "set_b") & (shap_df["target"] == t_key)]
            .sort_values("mean_abs_shap", ascending=False)
            .head(8)
            .iloc[::-1]
        )
        mname = sub["model"].iloc[0].upper() if len(sub) else ""
        ax.barh(sub["feature"], sub["mean_abs_shap"], color="#3b78e7", alpha=0.9)
        ax.set_xlabel("Mean |SHAP| impact on log(target)")
        ax.set_title(f"{TARGETS[t_key]['label']} ({mname}, Set B)")
        ax.grid(axis="x", alpha=0.25)
    fig.suptitle("Top-8 Pre-PnR Feature Importances (SHAP on Best Set B Models)", fontsize=13)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def make_lofo_plot(lofo_df: pd.DataFrame, out_path: Path) -> None:
    families = ["adder_only", "pipelined", "lowpower", "mul_other"]
    fam_labels = [
        "adder_only\n(n=44)",
        "pipelined\n(n=12)",
        "lowpower*\n(n=6, anecdotal)",
        "mul_other*\n(n=5, anecdotal)",
    ]
    targets = ["area", "cells", "power", "delay"]
    mat_best = np.zeros((len(families), len(targets)))
    mat_ratio = np.zeros((len(families), len(targets)))

    for i, fam in enumerate(families):
        for j, t in enumerate(targets):
            sub = lofo_df[(lofo_df["heldout_family"] == fam) & (lofo_df["feature_set"] == "set_b") & (lofo_df["target"] == t)]
            mat_ratio[i, j] = sub[sub["model"] == "ratio_baseline"]["mape"].iloc[0]
            mat_best[i, j] = sub[~sub["model"].isin(["mean_baseline", "ratio_baseline"])]["mape"].min()

    fig, axes = plt.subplots(1, 2, figsize=(12.0, 4.6), dpi=160)
    for ax, mat, title in (
        (axes[0], mat_ratio, "Ratio Baseline LOFO MAPE (%)"),
        (axes[1], mat_best, "Best Set B ML Model LOFO MAPE (%)"),
    ):
        im = ax.imshow(np.clip(mat, 0, 80), cmap="YlOrRd", vmin=0, vmax=60)
        ax.set_xticks(np.arange(len(targets)))
        ax.set_xticklabels([TARGETS[t]["label"].replace("Post-PnR ", "") for t in targets], rotation=18, ha="right", fontsize=8.5)
        ax.set_yticks(np.arange(len(families)))
        ax.set_yticklabels(fam_labels, fontsize=8.5)
        ax.set_title(title)
        for i in range(len(families)):
            for j in range(len(targets)):
                ax.text(j, i, f"{mat[i, j]:.1f}%", ha="center", va="center", color="black" if mat[i, j] < 38 else "white", fontsize=9)
    fig.colorbar(im, ax=axes.ravel().tolist(), shrink=0.85, label="MAPE (%) (color clipped at 60%)")
    fig.suptitle("Leave-One-Family-Out Zero-Shot Error (* denotes n<=6 anecdotal stratum)", fontsize=12)
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def make_lp_diagnostic_plot(df: pd.DataFrame, out_path: Path) -> None:
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.6), dpi=160)
    lp0 = df[df["LOW_POWER"] == 0]["hold_tt_ns"].dropna()
    lp1 = df[df["LOW_POWER"] == 1]["hold_tt_ns"].dropna()

    ax1.boxplot([lp0, lp1], tick_labels=["LOW_POWER=0\n(n=56)", "LOW_POWER=1\n(n=11, 10/11 fail)"])
    for idx, vals, col in ((1, lp0, "#1f77b4"), (2, lp1, "#d62728")):
        jitter = np.linspace(-0.08, 0.08, len(vals))
        ax1.scatter(np.full(len(vals), idx) + jitter, vals, color=col, alpha=0.85, s=28, zorder=3)
    ax1.axhline(0.0, color="k", linestyle="--", lw=1.0, label="Hold Signoff Limit (0 ns)")
    ax1.set_ylabel("Post-Route TT Hold Slack (ns)")
    ax1.set_title("ICG Clock-Gating Skew Causes Hold Failures")
    ax1.legend(loc="upper right", fontsize=8.5)
    ax1.grid(axis="y", alpha=0.25)

    p = df.dropna(subset=["pwr_100mhz_vcd_tot_uw", "pwr_vec_uw"]).copy()
    for lp_val, label, col, marker in ((0, "LOW_POWER=0 (med vec/vcd=0.97)", "#1f77b4", "o"), (1, "LOW_POWER=1 (med vec/vcd=0.32)", "#d62728", "^")):
        sub = p[p["LOW_POWER"] == lp_val]
        ax2.scatter(sub["pwr_100mhz_vcd_tot_uw"], sub["pwr_vec_uw"], label=label, color=col, marker=marker, alpha=0.85, s=50, edgecolors="k", linewidths=0.4)
    lo = min(p["pwr_100mhz_vcd_tot_uw"].min(), p["pwr_vec_uw"].min()) * 0.8
    hi = max(p["pwr_100mhz_vcd_tot_uw"].max(), p["pwr_vec_uw"].max()) * 1.15
    ax2.plot([lo, hi], [lo, hi], "k--", lw=1.0, label="Vectorless = VCD (1:1)")
    ax2.set_xscale("log")
    ax2.set_yscale("log")
    ax2.set_xlabel("100 MHz Representative VCD Power (uW)")
    ax2.set_ylabel("OpenLane Vectorless Power at Clk (uW)")
    ax2.set_title("Vectorless Power Under-Reports ICG Designs (~3x)")
    ax2.legend(loc="upper left", fontsize=8)
    ax2.grid(True, which="both", alpha=0.25)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def main() -> int:
    OUTPUTS_DIR.mkdir(parents=True, exist_ok=True)
    df = add_derived_synth_features(pd.read_csv(ML_TABLE_PATH))
    cv_df = pd.read_csv(OUTPUTS_DIR / "cv_results.csv")
    holdout_df = pd.read_csv(OUTPUTS_DIR / "holdout_results.csv")
    lofo_df = pd.read_csv(OUTPUTS_DIR / "lofo_results.csv")
    clean_df = pd.read_csv(OUTPUTS_DIR / "sensitivity_clean.csv")
    manifest = json.loads((OUTPUTS_DIR / "model_manifest.json").read_text())

    shap_df, perm_df = compute_shap_and_perm(df, manifest)
    shap_df.to_csv(OUTPUTS_DIR / "shap_importance.csv", index=False)
    perm_df.to_csv(OUTPUTS_DIR / "permutation_importance.csv", index=False)

    make_cv_comparison_plot(cv_df, OUTPUTS_DIR / "task1_vs_task2_mape.png")
    make_oof_parity_plot(df, manifest, OUTPUTS_DIR / "parity_set_b.png")
    make_shap_plot(shap_df, OUTPUTS_DIR / "shap_summary_set_b.png")
    make_lofo_plot(lofo_df, OUTPUTS_DIR / "lofo_generalization.png")
    make_lp_diagnostic_plot(df, OUTPUTS_DIR / "lp_hold_and_vcd_power.png")

    # Summarize where ML beats vs loses to ratio_baseline in Repeated CV
    headline = []
    for fset in ("set_a", "set_b"):
        for t in ("area", "cells", "power", "delay", "delay_norm"):
            sub = cv_df[(cv_df["feature_set"] == fset) & (cv_df["target"] == t)]
            mean_r = sub[sub["model"] == "mean_baseline"].iloc[0]
            rat_r = sub[sub["model"] == "ratio_baseline"].iloc[0]
            ml_best = sub[~sub["model"].isin(["mean_baseline", "ratio_baseline"])].sort_values("log_rmse_mean").iloc[0]
            ho_sub = holdout_df[(holdout_df["feature_set"] == fset) & (holdout_df["target"] == t) & (holdout_df["model"] == ml_best["model"])].iloc[0]
            cl_sub = clean_df[(clean_df["feature_set"] == fset) & (clean_df["target"] == t) & (clean_df["model"] == ml_best["model"])].iloc[0]
            headline.append(
                {
                    "feature_set": fset,
                    "target": t,
                    "n_primary": int(df[TARGETS[t]["orig_col"]].notna().sum()),
                    "mean_mape": round(float(mean_r["mape_mean"]), 2),
                    "ratio_mape": round(float(rat_r["mape_mean"]), 2),
                    "ratio_mape_std": round(float(rat_r["mape_std"]), 2),
                    "best_model": str(ml_best["model"]),
                    "best_mape": round(float(ml_best["mape_mean"]), 2),
                    "best_mape_std": round(float(ml_best["mape_std"]), 2),
                    "best_r2": round(float(ml_best["r2_mean"]), 3),
                    "best_r2_std": round(float(ml_best["r2_std"]), 3),
                    "best_mae": round(float(ml_best["mae_mean"]), 3),
                    "best_rmse": round(float(ml_best["rmse_mean"]), 3),
                    "beats_ratio_baseline_mape": bool(ml_best["mape_mean"] < rat_r["mape_mean"]),
                    "beats_ratio_baseline_log_rmse": bool(ml_best["log_rmse_mean"] < rat_r["log_rmse_mean"]),
                    "holdout_mape": round(float(ho_sub["mape"]), 2),
                    "holdout_r2": round(float(ho_sub["r2"]), 3),
                    "clean_only_mape": round(float(cl_sub["mape_mean"]), 2),
                    "clean_only_r2": round(float(cl_sub["r2_mean"]), 3),
                }
            )
    (OUTPUTS_DIR / "summary_tables.json").write_text(json.dumps(headline, indent=2))

    print("=== SUMMARY HEADLINE (Repeated 5x5 GroupKFold CV) ===")
    print(pd.DataFrame(headline).to_string(index=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
