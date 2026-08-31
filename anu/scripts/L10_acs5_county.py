# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
L10_acs5_county.py — Pull the full Census ACS 5-Year county panel via API.

This is the headline Tier 2 expansion: ~3,220 counties × core demographic tables
× vintages (the 346K-row Robin baseline → millions expansion).

SOURCE: api.census.gov/data/{year}/acs/acs5  (registered key in lib/.census_key)
GEOGRAPHY: all US counties (county:*) + states (state:*)
VINTAGES: 2017-2022 (extends the Robin 2015-2022 baseline; API fast & reliable)
VARIABLES: ~25 core demographic cells (pop/age/sex/race/Hispanic/nativity/mobility/income/labor/housing)
RULES: No synthetic data. Sentinel negatives (-666666666 etc.) → NaN. Vintage stamped.
"""
from __future__ import annotations
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
KEY_FILE = Path(os.environ.get("MYRDAL_CENSUS_KEY_FILE", str(ROOT / "data" / ".census_key")))
OUT = ROOT / "data/raw/Census_ACS"
RAW = OUT / "raw"
OUT.mkdir(parents=True, exist_ok=True)
RAW.mkdir(exist_ok=True)
OUT_LONG = OUT / "acs5_county_long.csv"

VINTAGES = [2017, 2018, 2019, 2020, 2021, 2022]

# Core demographic variable set (table_cell -> label)
VARS = {
    "B01001_001E": "total_population",
    "B01001_002E": "male_population",
    "B01001_026E": "female_population",
    "B01002_001E": "median_age_years",
    "B03002_001E": "pop_race_total",
    "B03002_003E": "pop_white_not_hispanic",
    "B03002_004E": "pop_black_not_hispanic",
    "B03002_012E": "pop_hispanic_latino",
    "B02001_005E": "pop_asian_alone",
    "B05002_001E": "pop_nativity_total",
    "B05002_002E": "native_born",
    "B05002_013E": "foreign_born",
    "B07001_001E": "mobility_total_1yr_ago",
    "B07001_017E": "nonmover_same_house",
    "B07001_049E": "moved_from_other_county_same_state",
    "B07001_065E": "moved_from_other_state",
    "B07001_081E": "moved_from_abroad",
    "B19013_001E": "median_household_income_usd",
    "B23025_002E": "pop_16_plus",
    "B23025_003E": "labor_force",
    "B23025_005E": "unemployed",
    "B25001_001E": "housing_units_total",
    "B25002_002E": "housing_units_occupied",
}


def fetch(year: int, geo: str, key: str) -> list[list]:
    codes = ",".join(["NAME", *VARS.keys()])
    url = (f"https://api.census.gov/data/{year}/acs/acs5?"
           f"get={urllib.parse.quote(codes)}&for={geo}&key={key}")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception as e:
            if attempt == 2:
                raise
            time.sleep(3)
    return []


def main() -> int:
    if not KEY_FILE.exists():
        print("ERROR: lib/.census_key not found", file=sys.stderr)
        return 1
    key = KEY_FILE.read_text().strip()

    frames = []
    for yr in VINTAGES:
        for geo in ("county:*", "state:*"):
            data = fetch(yr, geo, key)
            if not data or len(data) < 2:
                print(f"[L10] {yr} {geo}: NO DATA", file=sys.stderr)
                continue
            header = data[0]
            df = pd.DataFrame(data[1:], columns=header)
            (RAW / f"{yr}_{geo.replace(':','').replace('*','all')}.json").write_text(
                json.dumps(data), encoding="utf-8")
            geo_type = "county" if geo.startswith("county") else "state"
            # melt value columns to long
            value_cols = [c for c in VARS if c in df.columns]
            meta_cols = [c for c in df.columns if c not in value_cols]
            long = df.melt(id_vars=meta_cols, value_vars=value_cols,
                           var_name="variable", value_name="value_raw")
            long["indicator"] = long["variable"].map(VARS)
            long["year"] = yr
            long["vintage"] = f"{yr}/acs/acs5"
            long["geography_type"] = geo_type
            long["value"] = pd.to_numeric(long["value_raw"], errors="coerce")
            long.loc[long["value"] < -100000, "value"] = pd.NA  # sentinel handling
            long = long.dropna(subset=["value"])
            long = long.drop(columns=["value_raw"])
            frames.append(long)
            print(f"[L10] {yr} {geo_type}: {len(long):,} obs, "
                  f"{long['NAME'].nunique() if 'NAME' in long else '?'} {geo_type}s")
            time.sleep(0.5)

    if not frames:
        print("ERROR: no data retrieved", file=sys.stderr)
        return 1
    out = pd.concat(frames, ignore_index=True)
    # Standardize FIPS
    if "state" in out.columns:
        out["state_fips"] = out["state"].astype(str).str.zfill(2)
    if "county" in out.columns:
        out["county_fips"] = (out["state_fips"] + out["county"].astype(str).str.zfill(3))
        out = out.drop(columns=["county"])
    keep = [c for c in ["NAME", "geography_type", "state_fips", "county_fips",
                        "year", "vintage", "variable", "indicator", "value"]
            if c in out.columns]
    out = out[keep].sort_values(["geography_type", "state_fips", "county_fips", "indicator", "year"])
    out.to_csv(OUT_LONG, index=False)
    print(f"\n[L10] TOTAL: {len(out):,} observations -> {OUT_LONG}")
    print(f"[L10] Counties: {out[out['geography_type']=='county']['county_fips'].nunique()}, "
          f"vintages: {sorted(out['year'].unique().tolist())}, "
          f"indicators: {out['indicator'].nunique()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
