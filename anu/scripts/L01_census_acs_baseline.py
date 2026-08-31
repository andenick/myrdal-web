# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
L01_robin_census_baseline.py — Consolidate the Robin CENSUS baseline
(~346K rows across 4 ACS extracts) into a clean Myrdal long-format table.

SOURCE: the public source file (see scripts/README.md env table) census_acs_detailed_*.csv
SCOPE:  Core ACS demographic/income/labor/housing variables for 3,231 counties +
        52 states, vintages 2015-2022 (ACS5) and 2019-2022 (ACS1).
NOTE:   CORRECTED 2026-07-31 — this used to say "330 of 3,220 counties". 330 was
        the number of distinct values in the within-state numeric `county` FIPS
        code column, NOT a county count (code 1.0 alone maps to 50 counties).
        The real defect is duplication: the output carries 2,685 duplicate
        (entity, year) keys, ~all with CONFLICTING values, and no `vintage`
        column. Use D041-D048 (0 duplicate keys) for analysis; keep this as a
        cross-validation reference only. See PROFILE_robin_census.md.
RULES:  Faithful replication. Variable codes (B-table_E) preserved as-is.
"""
from __future__ import annotations
import os
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # anu/ package root
import pandas as pd

warnings.filterwarnings("ignore")

# Public origin: US Census Bureau ACS 5-Year detailed tables (data.census.gov).
# Provide the staged long-format baseline CSV via env var or the default path.
SRC = Path(os.environ.get("MYRDAL_ACS_BASELINE_CSV",
                        str(ROOT / "data/raw/_downloads/census_acs_detailed_baseline.csv")))
OUT_DIR = ROOT / "data/raw/Robin_Census"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT = OUT_DIR / "robin_census_acs_long.csv"

# ACS B-table variable -> human-readable label (the demographic core)
VAR_LABELS = {
    "B01001_001E": "total_population",
    "B01001_002E": "male_population",
    "B01001_026E": "female_population",
    "B01002_001E": "median_age_years",
    "B02001_002E": "population_white_alone",
    "B02001_003E": "population_black_alone",
    "B02001_005E": "population_asian_alone",
    "B03001_003E": "population_hispanic_latino",
    "B08301_001E": "workers_total_commute",
    "B08301_003E": "commute_drove_alone",
    "B08301_004E": "commute_carpooled",
    "B08301_010E": "commute_public_transit",
    "B08301_019E": "commute_worked_from_home",
    "B15003_001E": "population_25_plus_total",
    "B15003_022E": "education_bachelors_degree",
    "B15003_023E": "education_masters_degree",
    "B15003_024E": "education_professional_degree",
    "B15003_025E": "education_doctorate_degree",
    "B17001_002E": "population_below_poverty",
    "B19013_001E": "median_household_income_usd",
    "B19301_001E": "per_capita_income_usd",
    "B23025_003E": "labor_force",
    "B23025_005E": "unemployed",
    "B25001_001E": "housing_units_total",
    "B25002_002E": "housing_units_occupied",
}


def main() -> int:
    if not SRC.exists():
        print(f"ERROR: source not found: {SRC}", file=sys.stderr)
        return 1
    df = pd.read_csv(SRC, low_memory=False)
    keep_meta = ["NAME", "state", "county", "dataset", "year", "geography"]
    meta = [c for c in keep_meta if c in df.columns]
    value_cols = [c for c in df.columns if c in VAR_LABELS]
    if not value_cols:
        print("ERROR: no recognized ACS variables found", file=sys.stderr)
        return 1
    # Census API uses negative sentinel codes for special meanings; coerce them to NaN
    sub = df[meta + value_cols].copy()
    long = sub.melt(id_vars=meta, value_vars=value_cols,
                    var_name="variable", value_name="value")
    # Convert sentinel negatives (-666666666 etc.) to NaN
    long["value"] = pd.to_numeric(long["value"], errors="coerce")
    long.loc[long["value"] < -100000, "value"] = pd.NA
    long = long.dropna(subset=["value"])
    long["indicator"] = long["variable"].map(VAR_LABELS)
    long["geography_type"] = long["geography"].map(
        lambda g: "county" if str(g).startswith("county") else ("state" if str(g).startswith("state") else "other"))
    long = long.rename(columns={"NAME": "name"})
    long = long[["name", "geography_type", "state", "county", "dataset", "year",
                 "variable", "indicator", "value"]]
    long = long.sort_values(["geography_type", "state", "county", "indicator", "year"])
    long.to_csv(OUT, index=False)
    print(f"[L01] Wrote {len(long):,} long-format observations to {OUT}")
    print(f"[L01] Indicators: {long['indicator'].nunique()}, "
          f"counties: {long[long['geography_type']=='county']['county'].nunique()}, "
          f"states: {long['state'].nunique()}, years: {sorted(long['year'].unique().tolist())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
