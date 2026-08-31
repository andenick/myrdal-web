# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
P02_dependency_ratios.py — County-level dependency ratios from PEP age structure.

Computes (per Anu No-Lazy-Splices rule: formula on components, never spliced):
  under_15     = under_5 + age_5_9 + age_10_14
  working_15_64 = total - under_15 - age_65_plus
  youth_dep    = under_15 / working_15_64
  old_dep      = age_65_plus / working_15_64
  total_dep    = (under_15 + age_65_plus) / working_15_64
Outputs county + state rollups. Grounds research Q1 (dependency-ratio evolution).
"""
from __future__ import annotations
import warnings
from pathlib import Path
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/raw/Census_PEP/pep_county_age_long.csv"
OUT = ROOT / "data" / "processed"


def compute(df: pd.DataFrame, level: str) -> pd.DataFrame:
    wide = df.pivot_table(index=["NAME", "state_fips", "county_fips"]
                          if "county_fips" in df.columns else ["NAME", "state_fips"],
                          columns="band", values="pop", aggfunc="sum").reset_index()
    wide.columns.name = None
    wide["under_15"] = wide["under_5"] + wide["age_5_9"] + wide["age_10_14"]
    wide["working_15_64"] = wide["total"] - wide["under_15"] - wide["age_65_plus"]
    wide["youth_dependency_ratio"] = wide["under_15"] / wide["working_15_64"]
    wide["old_age_dependency_ratio"] = wide["age_65_plus"] / wide["working_15_64"]
    wide["total_dependency_ratio"] = (wide["under_15"] + wide["age_65_plus"]) / wide["working_15_64"]
    return wide


def main() -> None:
    df = pd.read_csv(SRC, dtype={"state_fips": str, "county_fips": str})
    county = compute(df, "county")
    county.to_csv(OUT / "dependency_ratios_by_county.csv", index=False)

    # State rollup: sum the age bands then recompute
    state_bands = (df.groupby(["state_fips", "band"], as_index=False)["pop"].sum())
    state_bands["NAME"] = state_bands["state_fips"]  # placeholder
    sw = state_bands.pivot_table(index=["state_fips"], columns="band",
                                 values="pop", aggfunc="sum").reset_index()
    sw.columns.name = None
    sw["under_15"] = sw["under_5"] + sw["age_5_9"] + sw["age_10_14"]
    sw["working_15_64"] = sw["total"] - sw["under_15"] - sw["age_65_plus"]
    sw["youth_dependency_ratio"] = sw["under_15"] / sw["working_15_64"]
    sw["old_age_dependency_ratio"] = sw["age_65_plus"] / sw["working_15_64"]
    sw["total_dependency_ratio"] = (sw["under_15"] + sw["age_65_plus"]) / sw["working_15_64"]
    sw.to_csv(OUT / "dependency_ratios_by_state.csv", index=False)

    print(f"[P02] County dependency ratios: {len(county):,} counties")
    print(f"[P02] State dependency ratios: {len(sw)} states")
    # national aggregate
    nat_under15 = sw["under_15"].sum(); nat_wa = sw["working_15_64"].sum(); nat_65 = sw["age_65_plus"].sum()
    print(f"[P02] US aggregate: youth_dep={nat_under15/nat_wa:.3f}  "
          f"old_dep={nat_65/nat_wa:.3f}  total_dep={(nat_under15+nat_65)/nat_wa:.3f}")
    top_old = sw.nlargest(3, "old_age_dependency_ratio")[["state_fips", "old_age_dependency_ratio"]]
    bot_old = sw.nsmallest(3, "old_age_dependency_ratio")[["state_fips", "old_age_dependency_ratio"]]
    print(f"[P02] Highest old-age dep states: {dict(top_old.round(3).values)}")
    print(f"[P02] Lowest old-age dep states: {dict(bot_old.round(3).values)}")


if __name__ == "__main__":
    main()
