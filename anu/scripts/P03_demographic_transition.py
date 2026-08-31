# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
P03_demographic_transition.py — Classify countries by demographic-transition
stage using fertility, mortality, and age structure (the classical Notestein /
Lee framework), and track each country's stage trajectory over time.

Stages (operational thresholds on WDI):
  - Stage 1 "Pre-transition":      fertility > 5.0 OR under-5 mortality > 100
  - Stage 2 "Early transition":    fertility 3.5-5.0, under-5 mortality 30-100
  - Stage 3 "Late transition":     fertility 2.1-3.5, under-5 mortality 10-30
  - Stage 4 "Post-transition":     fertility < 2.1 (below replacement), u5mort < 10
  - Stage 5 "Second demographic dividend / aging": old-age dep ratio > 25 AND fertility < 1.6

Outputs:
  Outputs/Data/demographic_transition_stage_by_country.csv  (latest stage per country)
  Outputs/Data/demographic_transition_trajectory.csv         (stage × country-year panel)
"""
from __future__ import annotations
import warnings
from pathlib import Path
import numpy as np
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)

WDI = INPUTS / "WDI/wdi_demographic_long.csv"


def load_wdi_pivot() -> pd.DataFrame:
    df = pd.read_csv(WDI, low_memory=False)
    codes = {
        "SP.DYN.TFRT.IN": "tfr",
        "SH.DYN.MORT": "u5mort",
        "SP.POP.65UP.TO.ZS": "pct_65plus",
        "SP.POP.DPND.OL": "old_dep_ratio",
    }
    df = df[df["indicator_code"].isin(codes)]
    df["var"] = df["indicator_code"].map(codes)
    pv = df.pivot_table(index=["country_name", "country_code", "year"],
                        columns="var", values="value", aggfunc="first").reset_index()
    pv.columns.name = None
    return pv


def classify(row) -> str:
    tfr = row.get("tfr"); u5 = row.get("u5mort"); odr = row.get("old_dep_ratio")
    # Stage 5 first (aging)
    if pd.notna(odr) and odr > 25 and pd.notna(tfr) and tfr < 1.6:
        return "5_aging_dividend"
    if pd.notna(tfr) and tfr < 2.1 and (pd.isna(u5) or u5 < 10):
        return "4_post_transition"
    if pd.notna(tfr) and 2.1 <= tfr < 3.5 and (pd.isna(u5) or (u5 >= 10 and u5 < 30)):
        return "3_late_transition"
    if pd.notna(tfr) and 3.5 <= tfr <= 5.0 and (pd.isna(u5) or (u5 >= 30 and u5 < 100)):
        return "2_early_transition"
    if pd.notna(tfr) and tfr > 5.0 or (pd.notna(u5) and u5 >= 100):
        return "1_pre_transition"
    return "unclassified"


def main() -> None:
    pv = load_wdi_pivot()
    pv["stage"] = pv.apply(classify, axis=1)
    # Trajectory panel (all country-years)
    traj = pv[["country_name", "country_code", "year", "tfr", "u5mort",
               "pct_65plus", "old_dep_ratio", "stage"]].copy()
    traj = traj.sort_values(["country_name", "year"])
    traj.to_csv(OUT / "demographic_transition_trajectory.csv", index=False)

    # Latest stage per country (most recent year with a real stage, not unclassified)
    cls = traj[traj["stage"] != "unclassified"]
    latest = (cls.sort_values("year")
              .groupby("country_name", as_index=False).last()
              [["country_name", "country_code", "year", "stage"]])
    latest.to_csv(OUT / "demographic_transition_stage_by_country.csv", index=False)

    print(f"[P03] Trajectory panel: {len(traj):,} country-years, "
          f"{traj['country_name'].nunique()} countries")
    print("[P03] Latest-stage distribution:")
    dist = latest["stage"].value_counts()
    for stage, n in dist.items():
        print(f"       {stage:28s} {n:4d} countries")
    # Sanity check
    for c in ["United States", "Japan", "Niger", "Germany", "India", "China"]:
        row = latest[latest["country_name"] == c]
        if len(row):
            print(f"       {c:16s} -> {row.iloc[0]['stage']}")


if __name__ == "__main__":
    main()
