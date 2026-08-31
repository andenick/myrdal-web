# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
L03_clioinfra_historical.py — Extract ClioInfra long-run historical population
(total + urban) from Robin into Myrdal long-format.

SOURCE:
  the public source file (see scripts/README.md env table) TotalPopulation_broad.xlsx
  the public source file (see scripts/README.md env table) TotalUrbanPopulation_broad.xlsx
SCOPE: Pre-1960 country-level population + urbanization (Clio-Infra project
       compiles 1500-onward estimates). Extends WDI backward.
SHEET: "Data Long Format" (ccode, country.name, year, value) — already long.
RULES: Faithful replication. Missing is missing.
"""
from __future__ import annotations
import os
import sys
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # anu/ package root
import pandas as pd

warnings.filterwarnings("ignore")

# Public download: https://www.clio-infra.eu/ (Total Population / Total Urban Population datasets)
SRC_POP = Path(os.environ.get("MYRDAL_CLIO_POP_XLSX",
                        str(ROOT / "data/raw/_downloads/clioinfra_total_population.xlsx")))
SRC_URB = Path(os.environ.get("MYRDAL_CLIO_URB_XLSX",
                        str(ROOT / "data/raw/_downloads/clioinfra_total_urban_population.xlsx")))
OUT_DIR = ROOT / "data/raw/ClioInfra"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def extract(src: Path, series_label: str) -> pd.DataFrame:
    df = pd.read_excel(src, sheet_name="Data Long Format")
    df = df.rename(columns={"ccode": "country_code", "country.name": "country_name"})
    df = df[["country_code", "country_name", "year", "value"]].copy()
    df["series"] = series_label
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    df = df.dropna(subset=["value"])
    return df


def main() -> int:
    frames = []
    for src, label in [(SRC_POP, "total_population"), (SRC_URB, "urban_population")]:
        if not src.exists():
            print(f"WARN: missing {src}", file=sys.stderr)
            continue
        frames.append(extract(src, label))
        print(f"[L03] {label}: {len(frames[-1]):,} obs from {src.name}")
    if not frames:
        print("ERROR: no source files found", file=sys.stderr)
        return 1
    out = pd.concat(frames, ignore_index=True)
    out_path = OUT_DIR / "clioinfra_population_long.csv"
    out.to_csv(out_path, index=False)
    print(f"[L03] Wrote {len(out):,} observations to {out_path}")
    print(f"[L03] Year range: {int(out['year'].min())}-{int(out['year'].max())}, "
          f"countries: {out['country_name'].nunique()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
