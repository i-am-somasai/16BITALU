#!/usr/bin/env python3
"""Phase 5 Step 1: CLI & library predictor for ALU PPA estimation (sky130A).

Supports:
  - Task 1 (Set A): Pure RTL + OpenLane physical config -> predicted Area, Cells, Power, TT Delay
  - Task 2 (Set B): Config + OpenLane synthesis + netlist JSON/dict -> refined post-PnR PPA

Emits explicit out-of-domain warnings whenever parameters lie outside the training
coverage recorded in ml/outputs/model_manifest.json (e.g., 32-bit multipliers,
unsupported widths, or extreme utilization/density/clock constraints).
"""

from __future__ import annotations

import argparse
import json
import sys
import warnings
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from ml.common import (  # noqa: E402
    MODELS_DIR,
    OUTPUTS_DIR,
    SET_B_SYNTH_NUM,
    TARGETS,
    add_derived_synth_features,
    get_feature_columns,
)

MANIFEST_PATH = OUTPUTS_DIR / "model_manifest.json"


def check_domain_warnings(config: Dict[str, Any], manifest: Dict[str, Any]) -> List[str]:
    bounds = manifest["domain_bounds"]
    msgs: List[str] = []

    width = int(config["WIDTH"])
    mul_name = str(config["mul_name"])
    adder_name = str(config["adder_name"])
    strategy = str(config["SYNTH_STRATEGY"])
    util = float(config["FP_CORE_UTIL"])
    density = float(config["PL_TARGET_DENSITY_PCT"])
    clk = float(config["CLOCK_PERIOD_ns"])

    if width not in bounds["WIDTH_values"]:
        msgs.append(
            f"WIDTH={width} is outside trained discrete widths {bounds['WIDTH_values']} (extrapolation)."
        )
    if mul_name != "none" and width >= 24:
        if width > bounds["mul_max_width_pnr"]:
            msgs.append(
                f"WIDTH={width} with mul_name='{mul_name}' is UNSEEN in PnR training "
                f"(0 rows of 32-bit multipliers in data/ml_table.csv; max mul PnR width={bounds['mul_max_width_pnr']})."
            )
        else:
            msgs.append(
                f"24-bit non-adder PnR coverage is sparse (only {bounds['non_adder_w24_count']} rows with MUL_ARCH>0 at WIDTH=24); expect wider uncertainty."
            )
    if adder_name not in bounds["adder_values"]:
        msgs.append(f"adder_name='{adder_name}' was not seen during training {bounds['adder_values']}.")
    if mul_name not in bounds["mul_values"]:
        msgs.append(f"mul_name='{mul_name}' was not seen during training {bounds['mul_values']}.")
    if strategy not in bounds["strategy_values"]:
        msgs.append(f"SYNTH_STRATEGY='{strategy}' was not seen during training {bounds['strategy_values']}.")

    u_lo, u_hi = bounds["FP_CORE_UTIL_range"]
    if not (u_lo <= util <= u_hi):
        msgs.append(f"FP_CORE_UTIL={util}% is outside trained range [{u_lo}, {u_hi}].")

    d_lo, d_hi = bounds["PL_TARGET_DENSITY_PCT_range"]
    if not (d_lo <= density <= d_hi):
        msgs.append(f"PL_TARGET_DENSITY_PCT={density}% is outside trained range [{d_lo}, {d_hi}].")

    c_lo, c_hi = bounds["CLOCK_PERIOD_ns_range"]
    if not (c_lo <= clk <= c_hi):
        msgs.append(f"CLOCK_PERIOD_ns={clk} ns is outside trained range [{c_lo}, {c_hi}].")

    if int(config.get("LOW_POWER", 0)) == 1:
        msgs.append(
            "LOW_POWER=1 (ICG clock gating): 10/11 OpenLane runs exhibited small TT hold violations "
            "(-0.002 to -0.020 ns) unless CTS/hold margins are tuned separately."
        )
    return msgs


def predict_ppa(
    config: Dict[str, Any],
    synth_features: Optional[Dict[str, Any]] = None,
    manifest_path: Path = MANIFEST_PATH,
    models_dir: Path = MODELS_DIR,
) -> Dict[str, Any]:
    """Predict post-PnR Area, Cells, 100 MHz Power, and TT Critical Delay."""
    manifest = json.loads(manifest_path.read_text())
    domain_warnings = check_domain_warnings(config, manifest)

    has_synth = synth_features is not None
    feature_set = "set_b" if has_synth else "set_a"
    row_dict = dict(config)
    if has_synth:
        row_dict.update(synth_features or {})
        raw_req = [c for c in SET_B_SYNTH_NUM if not c.startswith("log_synth_") and c != "synth_power_100mhz_est_uw"]
        missing_syn = [c for c in raw_req if c not in row_dict]
        if missing_syn:
            domain_warnings.append(
                f"Set B synthesis inputs missing {len(missing_syn)} columns (imputed via training medians): {missing_syn[:6]}"
            )
            for c in missing_syn:
                row_dict[c] = np.nan

    df_in = pd.DataFrame([row_dict])
    if has_synth:
        df_in = add_derived_synth_features(df_in)

    num_cols, cat_cols = get_feature_columns(feature_set)
    feat_df = df_in[num_cols + cat_cols]

    preds: Dict[str, Dict[str, Any]] = {}
    targets_to_run = ["area", "cells", "power", "delay"] + (["delay_norm"] if has_synth else [])
    for t_key in targets_to_run:
        spec = TARGETS[t_key]
        meta = manifest["best_models"][f"{feature_set}__{t_key}"]
        pipe = joblib.load(REPO_ROOT / meta["model_file"])
        pred_log = float(pipe.predict(feat_df)[0])
        pred_val = float(np.exp(np.clip(pred_log, -20.0, 20.0))) if spec["is_log"] else pred_log
        preds[t_key] = {
            "value": round(pred_val, 3),
            "unit": spec["unit"],
            "model": meta["best_model"],
            "cv_mape_pct": round(meta["cv_mape_mean"], 2),
        }

    return {
        "feature_set": feature_set,
        "input_config": config,
        "warnings": domain_warnings,
        "predictions": preds,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Predict sky130A ALU post-PnR PPA metrics.")
    parser.add_argument("--width", type=int, required=True, help="Bit width (8, 16, 24, 32)")
    parser.add_argument("--adder", type=str, required=True, choices=["ripple", "cla", "csel", "kogge_stone", "brent_kung"])
    parser.add_argument("--mul", type=str, default="none", choices=["none", "array", "wallace", "booth"])
    parser.add_argument("--pipeline", type=int, default=0, choices=[0, 1])
    parser.add_argument("--low-power", type=int, default=0, choices=[0, 1])
    parser.add_argument("--util", type=float, default=45.0, help="FP_CORE_UTIL (%%)")
    parser.add_argument("--density", type=float, default=65.0, help="PL_TARGET_DENSITY_PCT (%%)")
    parser.add_argument("--clock", type=float, required=True, help="CLOCK_PERIOD_ns (ns)")
    parser.add_argument("--strategy", type=str, default="DELAY 1", choices=["AREA 0", "AREA 2", "DELAY 1", "DELAY 4"])
    parser.add_argument("--synth-json", type=Path, default=None, help="Optional JSON file with Set B OpenLane synth/netlist features")
    parser.add_argument("--json", action="store_true", help="Emit JSON output")
    args = parser.parse_args()

    cfg = {
        "WIDTH": args.width,
        "adder_name": args.adder,
        "mul_name": args.mul,
        "PIPELINE": args.pipeline,
        "LOW_POWER": args.low_power,
        "FP_CORE_UTIL": args.util,
        "PL_TARGET_DENSITY_PCT": args.density,
        "CLOCK_PERIOD_ns": args.clock,
        "SYNTH_STRATEGY": args.strategy,
    }
    synth = json.loads(args.synth_json.read_text()) if args.synth_json else None
    result = predict_ppa(cfg, synth_features=synth)

    for w in result["warnings"]:
        warnings.warn(w, UserWarning, stacklevel=2)

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    print(f"=== ALU PPA Prediction ({result['feature_set'].upper()}) ===")
    print(f"Config: WIDTH={args.width}, adder={args.adder}, mul={args.mul}, pipe={args.pipeline}, lp={args.low_power}, util={args.util}%, dens={args.density}%, clk={args.clock}ns, strat={args.strategy}")
    if result["warnings"]:
        print("\nWARNINGS:")
        for w in result["warnings"]:
            print(f"  [!] {w}")
    print("\nPredictions:")
    for t_key, info in result["predictions"].items():
        print(f"  {t_key:<10}: {info['value']:>10.3f} {info['unit']:<6} (model={info['model']}, CV MAPE={info['cv_mape_pct']:.2f}%)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
