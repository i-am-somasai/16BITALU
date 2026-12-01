#!/usr/bin/env python3
"""Phase 5 Step 0: Prepare leak-free ML dataset (data/ml_table.csv) from data/ppa_dataset.csv.

Reads data/ppa_dataset.csv in read-only mode, filters to openlane_pnr rows (n=67),
backfills Batch 1 PnR rows' synthesis/netlist/baseline columns from matching
`_olsyn` OpenLane synthesis rows so every PnR row uses `synth_source_used=openlane`,
constructs `design_id` and `design_family`, computes log targets (leaving missing VCD
power as NaN), and prints a complete data audit.
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[1]
RAW_DATASET_PATH = REPO_ROOT / "data" / "ppa_dataset.csv"
DEFAULT_OUT_PATH = REPO_ROOT / "data" / "ml_table.csv"

OLS_BACKFILL_PREFIXES = ("synth_", "nl_", "struct_")
OLS_BACKFILL_EXACT = ("baseline_prep_delay_ns", "clock_mult")


def compute_design_id(row: pd.Series) -> str:
    return (
        f"w{int(row['WIDTH'])}_{row['adder_name']}_{row['mul_name']}"
        f"_p{int(row['PIPELINE'])}_lp{int(row['LOW_POWER'])}"
    )


def compute_design_family(row: pd.Series) -> str:
    """Assign mutually exclusive design family consistent with evaluation strata:
    pipelined (PIPELINE==1, incl. 5 with LOW_POWER=1) -> 12 rows,
    lowpower (PIPELINE==0 & LOW_POWER==1) -> 6 rows,
    mul_other (MUL_ARCH>0 & PIPELINE==0 & LOW_POWER==0) -> 5 rows,
    adder_only (remaining MUL_ARCH==0 & PIPELINE==0 & LOW_POWER==0) -> 44 rows.
    """
    if int(row["PIPELINE"]) == 1:
        return "pipelined"
    if int(row["LOW_POWER"]) == 1:
        return "lowpower"
    if int(row["MUL_ARCH"]) > 0:
        return "mul_other"
    return "adder_only"


def build_ml_table(raw_path: Path = RAW_DATASET_PATH) -> pd.DataFrame:
    raw = pd.read_csv(raw_path)
    pnr = raw[raw["flow_stage"] == "openlane_pnr"].copy().reset_index(drop=True)
    syn_ols = raw[
        (raw["flow_stage"] == "synth_only") & (raw["synth_source"] == "openlane")
    ].set_index("run_tag")

    backfill_cols = [
        c
        for c in raw.columns
        if c.startswith(OLS_BACKFILL_PREFIXES) or c in OLS_BACKFILL_EXACT
    ]

    b1_mask = pnr["source"] == "batch1"
    for idx in pnr[b1_mask].index:
        tag = pnr.at[idx, "run_tag"]
        ols_tag = f"{tag}_olsyn"
        if ols_tag not in syn_ols.index:
            raise KeyError(f"Missing OpenLane resynth row for Batch 1 PnR: {ols_tag}")
        syn_row = syn_ols.loc[ols_tag]
        for col in backfill_cols:
            pnr.at[idx, col] = syn_row[col]

    pnr["synth_source_used"] = "openlane"
    pnr["design_id"] = pnr.apply(compute_design_id, axis=1)
    pnr["design_family"] = pnr.apply(compute_design_family, axis=1)

    # Targets (keep NaN where actual outcome is missing; never impute targets)
    pnr["log_area"] = np.where(
        pnr["stdcell_area_um2"] > 0, np.log(pnr["stdcell_area_um2"]), np.nan
    )
    pnr["log_cells"] = np.where(
        pnr["cell_count"] > 0, np.log(pnr["cell_count"]), np.nan
    )
    pnr["log_power"] = np.where(
        pnr["pwr_100mhz_vcd_tot_uw"] > 0, np.log(pnr["pwr_100mhz_vcd_tot_uw"]), np.nan
    )
    pnr["log_delay"] = np.where(
        pnr["crit_path_delay_tt_ns"] > 0, np.log(pnr["crit_path_delay_tt_ns"]), np.nan
    )
    pnr["delay_norm_synth"] = np.where(
        (pnr["crit_path_delay_tt_ns"] > 0) & (pnr["synth_crit_delay_ns"] > 0),
        pnr["crit_path_delay_tt_ns"] / pnr["synth_crit_delay_ns"],
        np.nan,
    )
    pnr["log_delay_norm_synth"] = np.where(
        pnr["delay_norm_synth"] > 0, np.log(pnr["delay_norm_synth"]), np.nan
    )
    return pnr


def print_audit(df: pd.DataFrame) -> None:
    print("=" * 68)
    print("ML DATA AUDIT (data/ml_table.csv)")
    print("=" * 68)
    print(f"Total PnR rows: {len(df)} | Unique design_id groups: {df['design_id'].nunique()}")
    print(f"synth_source_used counts: {df['synth_source_used'].value_counts().to_dict()}")
    print("\nRows & unique designs by design_family:")
    fam_tbl = df.groupby("design_family").agg(
        rows=("run_tag", "count"),
        unique_designs=("design_id", "nunique"),
        clean_rows=("status", lambda s: int((s == "clean").sum())),
        power_rows=("pwr_100mhz_vcd_tot_uw", lambda s: int(s.notna().sum())),
        widths=("WIDTH", lambda s: s.value_counts().sort_index().to_dict()),
    )
    print(fam_tbl.to_string())

    print("\nRows by WIDTH x status:")
    print(pd.crosstab(df["WIDTH"], df["status"], margins=True).to_string())

    print("\nRows by design_family x status:")
    print(pd.crosstab(df["design_family"], df["status"], margins=True).to_string())

    print("\nNon-missing target counts (Primary any-status vs Sensitivity clean-only):")
    targets = [
        ("stdcell_area_um2 / log_area", "log_area"),
        ("cell_count / log_cells", "log_cells"),
        ("pwr_100mhz_vcd_tot_uw / log_power", "log_power"),
        ("crit_path_delay_tt_ns / log_delay", "log_delay"),
        ("delay_norm_synth", "delay_norm_synth"),
    ]
    clean_df = df[df["status"] == "clean"]
    for label, col in targets:
        n_all = int(df[col].notna().sum())
        g_all = int(df.loc[df[col].notna(), "design_id"].nunique())
        n_clean = int(clean_df[col].notna().sum())
        g_clean = int(clean_df.loc[clean_df[col].notna(), "design_id"].nunique())
        print(f"  {label:<36} primary n={n_all:2d} ({g_all:2d} designs) | clean-only n={n_clean:2d} ({g_clean:2d} designs)")

    req_features = [
        "WIDTH", "ADDER_ARCH", "MUL_ARCH", "PIPELINE", "LOW_POWER",
        "FP_CORE_UTIL", "PL_TARGET_DENSITY_PCT", "CLOCK_PERIOD_ns",
        "synth_cells", "synth_area_um2", "synth_crit_delay_ns",
        "nl_flops", "nl_comb_cells", "nl_pre_cells", "nl_logic_depth_est",
        "nl_fanout_mean", "nl_fanout_max", "struct_adder_cells", "struct_mul_cells",
    ]
    null_feats = df[req_features].isna().sum()
    null_feats = null_feats[null_feats > 0]
    print("\nMissing feature values across unified table:", null_feats.to_dict() if len(null_feats) else "NONE (0 missing)")
    print("=" * 68)


def main() -> int:
    parser = argparse.ArgumentParser(description="Build leak-free ML dataset table.")
    parser.add_argument("--input", type=Path, default=RAW_DATASET_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUT_PATH)
    args = parser.parse_args()

    df = build_ml_table(args.input)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(args.output, index=False)
    print_audit(df)
    print(f"Wrote {len(df)} rows x {len(df.columns)} cols -> {args.output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
