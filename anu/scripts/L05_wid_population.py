# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
L05_wid_population.py — Extract World Inequality Database (WID) population series
from Robin's parquet into Myrdal long-format.

SOURCE: the public source file (see scripts/README.md env table)
        (142.9M rows; columns: country, variable, percentile, year, value, age, pop)
SCOPE:  WID population variables (npopul*) — the demographic denominators behind
        WID inequality shares. Links Myrdal → Piketty.
VARIABLES (WID codes, '999' = all/total):
    npopuli999  total population (income concept)
    npopulf999  female total population
    npopulm999  male total population
RULES:  Faithful replication. Efficient row-group filtering (never load all 142M).
"""
from __future__ import annotations
import os
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # anu/ package root
import pyarrow.parquet as pq
import pyarrow.compute as pc
import pandas as pd

warnings.filterwarnings("ignore")

# Public download: https://wid.world/data/ (WID Data Repository / API)
SRC = Path(os.environ.get("MYRDAL_WID_PARQUET",
                        str(ROOT / "data/raw/_downloads/wid_data.parquet")))
OUT_DIR = ROOT / "data/raw/WID"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT = OUT_DIR / "wid_population_long.csv"

TARGET_VARS = {
    "npopuli999": "total_population",
    "npopulf999": "female_population",
    "npopulm999": "male_population",
}


def main() -> int:
    if not SRC.exists():
        print(f"ERROR: source not found: {SRC}", file=sys.stderr)
        return 1
    pf = pq.ParquetFile(SRC)
    nrg = pf.metadata.num_row_groups
    keep_vars = set(TARGET_VARS)
    frames = []
    for i in range(nrg):
        t = pf.read_row_group(i)
        var_col = t.column("variable")
        mask = pc.is_in(var_col, value_set=pa_set(keep_vars))
        # filter rows whose variable is in our target set
        idx = pc.indices_nonzero(mask).to_pylist()
        if not idx:
            continue
        sub = t.take(idx)
        df = sub.select(["country", "variable", "year", "value"]).to_pandas()
        frames.append(df)
        if i % 30 == 0:
            print(f"  scanned rg {i}/{nrg}...")
    if not frames:
        print("ERROR: no matching population rows found", file=sys.stderr)
        return 1
    df = pd.concat(frames, ignore_index=True)
    df["series"] = df["variable"].map(TARGET_VARS)
    df = df.rename(columns={"country": "country_code"})
    df = df.dropna(subset=["value"])
    df["year"] = df["year"].astype(int)
    df = df[["country_code", "year", "series", "variable", "value"]]
    df = df.sort_values(["country_code", "series", "year"])
    df.to_csv(OUT, index=False)
    print(f"[L05] Wrote {len(df):,} observations to {OUT}")
    print(f"[L05] Year range: {df['year'].min()}-{df['year'].max()}, "
          f"countries: {df['country_code'].nunique()}, series: {df['series'].nunique()}")
    return 0


def pa_set(values):
    import pyarrow as pa
    return pa.array(list(values))


if __name__ == "__main__":
    raise SystemExit(main())
