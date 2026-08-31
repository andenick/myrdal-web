# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
L14_census_idb.py — Pull Census International Database (IDB) demographic
indicators for all countries, historical (2000-2024) + projection milestones.

This is the UN WPP SUBSTITUTE: IDB provides country-level fertility (TFR, CBR),
mortality (CDR), natural increase, population, and density for 227 countries,
with projections to 2100 — the same dimension UN WPP covers, via the Census API
(no CAPTCHA token needed).

SOURCE: api.census.gov/data/timeseries/idb/5year
KEY:    lib/.census_key (registered Census key)
RULES:  No synthetic data. Dedupe the IDB age-group denormalization to one row
        per country-year. Vintage = IDB (Census Bureau international projections).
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
OUT = ROOT / "data/raw/Census_IDB"
RAW = OUT / "raw"
OUT.mkdir(parents=True, exist_ok=True)
RAW.mkdir(exist_ok=True)
OUT_LONG = OUT / "census_idb_indicators_long.csv"

HIST_YEARS = list(range(2000, 2025))   # 2000-2024
PROJ_YEARS = [2030, 2040, 2050, 2060, 2080, 2100]

# Country-level summary variables (deduped — the 5yr set denormalizes by age group)
SUMMARY_VARS = ["TFR", "CBR", "CDR", "NATINCR", "FPOP", "MPOP", "POP_DENS"]


def fetch(year: int, key: str) -> list[list]:
    codes = ",".join(["GENC", "YR", *SUMMARY_VARS])
    url = (f"https://api.census.gov/data/timeseries/idb/5year?"
           f"get={urllib.parse.quote(codes)}&YR={year}&key={key}")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if attempt == 2:
                raise
            time.sleep(3)
    return []


def main() -> int:
    key = KEY_FILE.read_text().strip()
    frames = []
    for yr in HIST_YEARS + PROJ_YEARS:
        data = fetch(yr, key)
        if not data or len(data) < 2:
            print(f"[L14] {yr}: NO DATA", file=sys.stderr); continue
        df = pd.DataFrame(data[1:], columns=data[0])
        (RAW / f"{yr}.json").write_text(json.dumps(data), encoding="utf-8")
        # Dedupe to one row per country (IDB 5yr returns ~61 age-group rows/country)
        df = df.drop_duplicates(subset=["GENC"], keep="first")
        df["year"] = yr
        df["source_year_type"] = "historical" if yr <= 2024 else "projection"
        for v in SUMMARY_VARS:
            df[v] = pd.to_numeric(df[v], errors="coerce")
        # total pop = FPOP + MPOP (only where both present)
        df["POP"] = df["FPOP"] + df["MPOP"]
        frames.append(df)
        print(f"[L14] {yr}: {len(df)} countries")
        time.sleep(0.4)

    out = pd.concat(frames, ignore_index=True)
    # long format: country, year, indicator, value
    value_vars = SUMMARY_VARS + ["POP"]
    long = out.melt(id_vars=["GENC", "year", "source_year_type"],
                    value_vars=value_vars, var_name="indicator", value_name="value")
    long = long.rename(columns={"GENC": "country_code"})
    long = long.dropna(subset=["value"])
    long = long.sort_values(["country_code", "indicator", "year"])
    long.to_csv(OUT_LONG, index=False)
    print(f"\n[L14] TOTAL: {len(long):,} observations -> {OUT_LONG}")
    print(f"[L14] Countries: {long['country_code'].nunique()}, "
          f"years: {long['year'].min()}-{long['year'].max()}, "
          f"indicators: {sorted(long['indicator'].unique())}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
