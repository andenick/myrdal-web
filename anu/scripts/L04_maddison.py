# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
L04_maddison.py — Extract Maddison Project Database 2023 (population + GDPpc)
from Robin into Myrdal long-format.

SOURCE: the public source file (see scripts/README.md env table) maddison_project_2023.xlsx
SHEET:  "Full data" (countrycode, country, region, year, gdppc, pop) — already long.
SCOPE:  Population + real GDP per capita, ~1500-2022, ~170 countries. The canonical
        long-run economic-demographic spine. Links Myrdal to Piketty (GDPpc × pop).
RULES:  Faithful replication. pop is in THOUSANDS in MPD2023 (documented).
"""
from __future__ import annotations
import os
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # anu/ package root
import pandas as pd

warnings.filterwarnings("ignore")

# Public download: https://www.rug.nl/ggdc/historicaldevelopment/maddison/releases/maddison-project-database-2023
SRC = Path(os.environ.get("MYRDAL_MADDISON_XLSX",
                        str(ROOT / "data/raw/_downloads/maddison_project_2023.xlsx")))
OUT_DIR = ROOT / "data/raw/Maddison"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT = OUT_DIR / "maddison_pop_gdppc_long.csv"


def main() -> int:
    if not SRC.exists():
        print(f"ERROR: source not found: {SRC}", file=sys.stderr)
        return 1
    df = pd.read_excel(SRC, sheet_name="Full data")
    keep = ["countrycode", "country", "region", "year", "gdppc", "pop"]
    df = df[[c for c in keep if c in df.columns]].copy()
    df = df.rename(columns={"countrycode": "country_code", "country": "country_name"})
    df = df.dropna(subset=["year"])
    df["year"] = df["year"].astype(int)
    # MPD2023 reports pop in THOUSANDS — keep raw value, add persons column
    df["pop"] = pd.to_numeric(df["pop"], errors="coerce")
    df["gdppc"] = pd.to_numeric(df["gdppc"], errors="coerce")
    df["pop_persons"] = df["pop"] * 1000.0
    df.to_csv(OUT, index=False)
    print(f"[L04] Wrote {len(df):,} rows to {OUT}")
    print(f"[L04] Year range: {int(df['year'].min())}-{int(df['year'].max())}, "
          f"countries: {df['country_name'].nunique()}")
    print("[L04] NOTE: 'pop' is MPD2023 thousands; 'pop_persons' is derived persons (×1000).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
