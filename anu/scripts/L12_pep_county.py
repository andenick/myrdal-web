# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
L12_pep_county.py — Pull Census Population Estimates Program (PEP) county
age structure for dependency-ratio computation (research Q1).

Pulls the dependency-relevant age bands for all counties:
  0000 total, 0401 under-5, 0509 5-9, 1014 10-14  -> under-15 bucket
  6599 65+                                         -> elderly bucket
  15-64 derived = total - under15 - 65+
SEX=0 (both), HISP=0 (all Hispanic origin) for tractable county totals.

SOURCE: api.census.gov/data/2023/pep/charv
KEY:    lib/.census_key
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
OUT = ROOT / "data/raw/Census_PEP"
RAW = OUT / "raw"
OUT.mkdir(parents=True, exist_ok=True)
RAW.mkdir(exist_ok=True)
OUT_LONG = OUT / "pep_county_age_long.csv"

# Dependency-relevant age bands + label
AGE_BANDS = {"0000": "total", "0401": "under_5", "0509": "age_5_9",
             "1014": "age_10_14", "6599": "age_65_plus"}


def fetch(key: str) -> list[list]:
    codes = "NAME,POP,AGE,AGE_DESC,YEAR"
    url = (f"https://api.census.gov/data/2023/pep/charv?"
           f"get={urllib.parse.quote(codes)}&for=county:*&SEX=0&HISP=0&key={key}")
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=90) as r:
                return json.loads(r.read().decode("utf-8"))
        except Exception:
            if attempt == 2:
                raise
            time.sleep(4)
    return []


def main() -> int:
    key = KEY_FILE.read_text().strip()
    data = fetch(key)
    if not data or len(data) < 2:
        print("ERROR: no PEP data", file=sys.stderr); return 1
    (RAW / "pep_county_age.json").write_text(json.dumps(data), encoding="utf-8")
    df = pd.DataFrame(data[1:], columns=data[0])
    # Keep only our dependency bands
    df = df[df["AGE"].isin(AGE_BANDS)]
    df["band"] = df["AGE"].map(AGE_BANDS)
    df["pop"] = pd.to_numeric(df["POP"], errors="coerce")
    df["state_fips"] = df["state"].astype(str).str.zfill(2)
    df["county_fips"] = df["state_fips"] + df["county"].astype(str).str.zfill(3)
    # YEAR in PEP vintage 2023: codes map to estimate reference years; keep the latest per band
    df = df.sort_values(["county_fips", "band", "YEAR"])
    df = df.drop_duplicates(subset=["county_fips", "band"], keep="last")
    out = df[["NAME", "state_fips", "county_fips", "band", "pop", "YEAR"]].rename(
        columns={"YEAR": "pep_year_code"})
    out.to_csv(OUT_LONG, index=False)
    print(f"[L12] Wrote {len(out):,} rows to {OUT_LONG}")
    print(f"[L12] Counties: {out['county_fips'].nunique()}, bands: {sorted(out['band'].unique())}")
    # sanity: US county-sum total pop
    tot = out[out['band']=='total']['pop'].sum()
    print(f"[L12] County-sum total pop: {tot/1e6:.0f}M (expect ~330M)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
