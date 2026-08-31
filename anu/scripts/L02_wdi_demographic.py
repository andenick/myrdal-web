# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
L02_wdi_demographic.py — Extract World Bank WDI demographic/migration indicators
from Robin's local WDI store into Myrdal long-format.

SOURCE: the public source file (see scripts/README.md env table) WDICSV.csv
        (wide format: Country Name, Country Code, Indicator Name, Indicator Code, 1960..2024)
SCOPE:  Demographic & migration core — SP.* (population), SM.* (migration),
        EN.URB.* (urbanization). Health/mortality (SH.DYN.*, SH.STA.*) included
        as they are demographic-transition inputs.
RULES:  No synthetic data. Faithful replication of WDI values. Vintage stamped.
"""
from __future__ import annotations
import csv
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]  # anu/ package root

# --- Paths (pathlib — never backslash-concatenate) ---
# Public download (bulk WDI CSV zip, ~85MB): https://databankfiles.worldbank.org/data/download/catalog/WDICSV.zip
# Unzip and point this at WDICSV.csv (or set MYRDAL_WDI_CSV).
ROBIN_WDI = Path(os.environ.get("MYRDAL_WDI_CSV",
                        str(ROOT / "data/raw/_downloads/WDICSV.csv")))
OUT_DIR = ROOT / "data/raw/WDI"
OUT_DIR.mkdir(parents=True, exist_ok=True)
OUT_LONG = OUT_DIR / "wdi_demographic_long.csv"
OUT_INDICATORS = OUT_DIR / "wdi_demographic_indicators.csv"

# --- Demographic indicator prefix families to capture ---
# SP.*  = Population (totals, age structure, fertility, mortality, growth)
# SM.*  = Migration (net migration, migrant stock, refugees)
# EN.URB.* = Urbanization (urban population, agglomerations)
# SH.DYN.MORT*, SH.STA.BRTC*, SH.TFK.* = mortality/natality (demographic-transition inputs)
DEMO_PREFIXES = ("SP.", "SM.", "EN.URB.")
MORTALITY_KEEP = {  # selective health indicators that are demographic-transition inputs
    "SH.DYN.MORT", "SH.DYN.MORT.FE", "SH.DYN.MORT.MA",
    "SH.STA.BRTW.ZS", "SH.STA.MMRT", "SH.TFM.INFR", "SH.STA.ANVC.ZS",
}


def main() -> int:
    if not ROBIN_WDI.exists():
        print(f"ERROR: source not found: {ROBIN_WDI}", file=sys.stderr)
        return 1

    # Determine year columns from header
    with ROBIN_WDI.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f)
        header = next(reader)
        # Wide format: [Country Name, Country Code, Indicator Name, Indicator Code, 1960..2024]
        year_cols = [h for h in header[4:] if h.isdigit()]
        year_idx = {h: header.index(h) for h in year_cols}

    rows_written = 0
    indicators_seen: dict[str, str] = {}  # code -> name
    countries_seen: set[str] = set()

    with ROBIN_WDI.open(encoding="utf-8-sig", newline="") as fin, \
         OUT_LONG.open("w", encoding="utf-8", newline="") as fout:
        reader = csv.DictReader(fin)
        writer = csv.writer(fout)
        writer.writerow(["country_name", "country_code", "indicator_code",
                         "indicator_name", "year", "value"])
        for row in reader:
            code = row["Indicator Code"]
            # Demographic prefixes, or explicit mortality-keep set
            keep = code.startswith(DEMO_PREFIXES) or code in MORTALITY_KEEP
            if not keep:
                continue
            indicators_seen[code] = row["Indicator Name"]
            countries_seen.add(row["Country Code"])
            cname = row["Country Name"]
            ccode = row["Country Code"]
            iname = row["Indicator Name"]
            for yr in year_cols:
                raw = row[yr]
                if raw == "" or raw is None:
                    continue  # missing is missing — never fabricate
                try:
                    val = float(raw)
                except ValueError:
                    continue
                writer.writerow([cname, ccode, code, iname, yr, val])
                rows_written += 1

    # Write indicator metadata sidecar
    with OUT_INDICATORS.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["indicator_code", "indicator_name"])
        for code in sorted(indicators_seen):
            w.writerow([code, indicators_seen[code]])

    print(f"[L02] Wrote {rows_written:,} long-format observations to {OUT_LONG}")
    print(f"[L02] {len(indicators_seen)} indicators across {len(countries_seen)} countries")
    print(f"[L02] Indicator index: {OUT_INDICATORS}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
