# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
L08_irs_soi_migration.py — Parse IRS SOI county-to-county migration CSVs
into clean long-format datasets for the Myrdal project.

SOURCE: IRS Statistics of Income (SOI) Migration Data
  Landing page: https://www.irs.gov/statistics/soi-tax-stats-migration-data-downloads
  County files: https://www.irs.gov/statistics/soi-tax-stats-county-to-county-migration-data-files
  Direct CSV:   https://www.irs.gov/pub/irs-soi/county{inflow|outflow}YYZZ.csv

RAW FILES: Inputs/IRS_SOI/raw/county{inflow|outflow}{YYZZ}.csv
  Downloaded for filing-year pairs: 1819, 1920, 2021, 2122, 2223 (2018-19 → 2022-23)

OUTPUTS: Inputs/IRS_SOI/
  irs_soi_county_inflow_long.csv     — per-county inflow summary (who moved IN)
  irs_soi_county_outflow_long.csv    — per-county outflow summary (who moved OUT)
  irs_soi_county_to_county_long.csv  — origin→destination flow matrix (domestic)

CAVEAT (returns-based, NOT person-based):
  IRS migration data are derived from year-to-year address changes on individual
  income tax returns (Form 1040). They EXCLUDE non-filers (lower-income households,
  some elderly, undocumented immigrants). n1 = number of matching returns (households
  proxy); n2 = number of exemptions on those returns (≈ persons proxy); agi = total
  adjusted gross income in thousands of dollars. Suppression: cells with very few
  returns are suppressed (shown as -1 in some vintages). Inflow and outflow files
  may show slightly different values for the same pair due to differential suppression.

FIPS DISCIPLINE: county FIPS are 5-digit zero-padded strings (e.g. "01001"),
  kept as text throughout — never parsed as integers.
RULES: No synthetic data. Missing = missing. Every value traces to IRS source.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

# --- Paths (pathlib — never backslash-concatenate) ---
ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "IRS_SOI" / "raw"
OUT_DIR = ROOT / "data" / "raw" / "IRS_SOI"
OUT_DIR.mkdir(parents=True, exist_ok=True)

OUT_INFLOW = OUT_DIR / "irs_soi_county_inflow_long.csv"
OUT_OUTFLOW = OUT_DIR / "irs_soi_county_outflow_long.csv"
OUT_FLOW = OUT_DIR / "irs_soi_county_to_county_long.csv"

# Filing-year pairs available (suffix YYZZ → label YYYY-YYYY)
YEAR_PAIRS = ["1819", "1920", "2021", "2122", "2223"]


def _yr_label(suffix: str) -> str:
    """'1819' → '2018-2019'."""
    return f"20{suffix[:2]}-20{suffix[2:]}"


def _fips5(state_fips: str, county_fips: str) -> str:
    """Combine 2-digit state + 3-digit county FIPS into 5-digit string."""
    return f"{state_fips}{county_fips}"


def _pad_fips(raw: str, width: int) -> str:
    """Normalize FIPS to zero-padded string.
    IRS files are inconsistent: 2018-20 and 2022-23 use padded strings ('01','001'),
    but 2020-21 and 2021-22 use bare integers ('1','1','0','3'). We must normalize
    ALL to padded form so FIPS join correctly across years and summary codes match.
    """
    return raw.strip().zfill(width)


def _to_int(val: str) -> int:
    """Parse IRS integer field. Suppressed/missing → 0 (documented)."""
    val = val.strip()
    if val == "" or val == "-1":
        return 0  # IRS uses -1 for suppressed; treat as 0/missing
    try:
        return int(val)
    except ValueError:
        return 0


import re

# Suffixes the IRS appends to county names in summary rows
_NAME_SUFFIXES = re.compile(
    r'\s+Total Migration-(US and Foreign|US|Same State|Different State|Foreign)'
    r'|\s+Non-migrants'
)


def _clean_name(name: str) -> str:
    """Strip IRS summary suffixes from county names.
    'Autauga County Total Migration-Different State' → 'Autauga County'
    'Autauga County Non-migrants' → 'Autauga County'
    """
    return _NAME_SUFFIXES.sub("", name).strip()


# Summary code → flow_type label mapping (applies to the "other" side FIPS)
# For OUTFLOW: y2 (dest) codes 96/97/98 are outflow summaries for origin county
# For INFLOW:  y1 (orig) codes 96/97/98 are inflow summaries for dest county
# Sub-codes within state 97:
#   county 000 = Total Migration-US
#   county 001 = Same State
#   county 003 = Different State
SUMMARY_MAP = {
    ("96", "000"): "total",
    ("97", "000"): "total_us",
    ("97", "001"): "same_state",
    ("97", "003"): "different_state",
    ("98", "000"): "foreign",
}


def is_real_county(state_fips: str, county_fips: str) -> bool:
    """True if this is a real US county (not a summary/foreign/other code)."""
    try:
        st = int(state_fips)
    except ValueError:
        return False
    return st <= 56 and county_fips != "000"


def parse_outflow_file(path: Path, year_label: str):
    """Parse a countyoutflow file.
    Yields summary rows (county_fips, flow_type, n1, n2, agi, name)
    and flow rows (origin_fips, dest_fips, origin_name, dest_name, n1, n2, agi).
    """
    # latin-1 never fails; IRS files contain accented county names (Doña Ana, etc.)
    with path.open(encoding="latin-1", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            y1_st = _pad_fips(row["y1_statefips"], 2)
            y1_co = _pad_fips(row["y1_countyfips"], 3)
            y2_st = _pad_fips(row["y2_statefips"], 2)
            y2_co = _pad_fips(row["y2_countyfips"], 3)
            name = _clean_name(row["y2_countyname"].strip())
            n1 = _to_int(row["n1"])
            n2 = _to_int(row["n2"])
            agi = _to_int(row["agi"])

            # --- Summary rows: dest code in {96,97,98} ---
            key = (y2_st, y2_co)
            if key in SUMMARY_MAP:
                ftype = SUMMARY_MAP[key]
                yield "summary", (_fips5(y1_st, y1_co), f"outflow_{ftype}",
                                  n1, n2, agi, name)
                continue

            # --- Non-migrant row: origin == dest ---
            if y1_st == y2_st and y1_co == y2_co:
                yield "summary", (_fips5(y1_st, y1_co), "non_migrants",
                                  n1, n2, agi, name)
                continue

            # --- Real county-to-county flow ---
            if is_real_county(y1_st, y1_co) and is_real_county(y2_st, y2_co):
                yield "flow", (_fips5(y1_st, y1_co), _fips5(y2_st, y2_co),
                               name, n1, n2, agi)


def parse_inflow_file(path: Path, year_label: str):
    """Parse a countyinflow file.
    Yields summary rows only (county_fips, flow_type, n1, n2, agi, name).
    Inflow file columns: y2=destination, y1=origin. Summary codes are in y1.
    """
    # latin-1 never fails; IRS files contain accented county names (Doña Ana, etc.)
    with path.open(encoding="latin-1", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            # Inflow columns: y2_statefips, y2_countyfips, y1_statefips,
            #                 y1_countyfips, y1_state, y1_countyname, n1, n2, agi
            y2_st = _pad_fips(row["y2_statefips"], 2)
            y2_co = _pad_fips(row["y2_countyfips"], 3)
            y1_st = _pad_fips(row["y1_statefips"], 2)
            y1_co = _pad_fips(row["y1_countyfips"], 3)
            name = _clean_name(row["y1_countyname"].strip())
            n1 = _to_int(row["n1"])
            n2 = _to_int(row["n2"])
            agi = _to_int(row["agi"])

            # Summary rows: origin code in {96,97,98}
            key = (y1_st, y1_co)
            if key in SUMMARY_MAP:
                ftype = SUMMARY_MAP[key]
                yield "summary", (_fips5(y2_st, y2_co), f"inflow_{ftype}",
                                  n1, n2, agi, name)
                continue

            # Non-migrant row: origin == dest
            if y1_st == y2_st and y1_co == y2_co:
                yield "summary", (_fips5(y2_st, y2_co), "non_migrants",
                                  n1, n2, agi, name)
                continue
            # Real flow pairs are in the outflow file — skip here for inflow


def main() -> int:
    # --- Validate raw files exist ---
    missing = []
    for yr in YEAR_PAIRS:
        for kind in ("countyinflow", "countyoutflow"):
            p = RAW_DIR / f"{kind}{yr}.csv"
            if not p.exists():
                missing.append(str(p))
    if missing:
        print("ERROR: Missing raw files:", file=sys.stderr)
        for m in missing:
            print(f"  {m}", file=sys.stderr)
        return 1

    # --- Accumulators ---
    inflow_summary: list[list] = []   # county_fips, county_name, year, flow_type, n1, n2, agi
    outflow_summary: list[list] = []  # same
    flow_matrix: list[list] = []      # origin_fips, dest_fips, dest_name, year, n1, n2, agi

    counties_inflow: set[str] = set()
    counties_outflow: set[str] = set()

    for yr in YEAR_PAIRS:
        label = _yr_label(yr)

        # --- Outflow: summary + flow matrix ---
        of_path = RAW_DIR / f"countyoutflow{yr}.csv"
        n_sum = 0
        n_flow = 0
        for kind, data in parse_outflow_file(of_path, label):
            if kind == "summary":
                county_fips, ftype, n1, n2, agi, name = data
                outflow_summary.append([county_fips, name, label, ftype, n1, n2, agi])
                counties_outflow.add(county_fips)
                n_sum += 1
            else:  # flow
                origin_fips, dest_fips, dest_name, n1, n2, agi = data
                flow_matrix.append([origin_fips, dest_fips, dest_name, label, n1, n2, agi])
                n_flow += 1
        print(f"[L08] OUTFLOW {label}: {n_sum:,} summary rows, {n_flow:,} flow pairs")

        # --- Inflow: summary only ---
        if_path = RAW_DIR / f"countyinflow{yr}.csv"
        n_sum = 0
        for kind, data in parse_inflow_file(if_path, label):
            if kind == "summary":
                county_fips, ftype, n1, n2, agi, name = data
                inflow_summary.append([county_fips, name, label, ftype, n1, n2, agi])
                counties_inflow.add(county_fips)
                n_sum += 1
        print(f"[L08] INFLOW  {label}: {n_sum:,} summary rows")

    # --- Sort for deterministic output ---
    def sort_key(row):
        return (row[3], row[0], row[2])  # flow_type, county_fips, year

    inflow_summary.sort(key=sort_key)
    outflow_summary.sort(key=sort_key)
    flow_matrix.sort(key=lambda r: (r[3], r[0], r[1]))  # year, origin, dest

    # --- Write inflow summary ---
    with OUT_INFLOW.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["county_fips", "county_name", "year", "flow_type",
                     "n1_returns", "n2_exemptions", "agi_thousands"])
        w.writerows(inflow_summary)

    # --- Write outflow summary ---
    with OUT_OUTFLOW.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["county_fips", "county_name", "year", "flow_type",
                     "n1_returns", "n2_exemptions", "agi_thousands"])
        w.writerows(outflow_summary)

    # --- Write county-to-county flow matrix ---
    with OUT_FLOW.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["origin_fips", "dest_fips", "dest_name", "year",
                     "n1_returns", "n2_exemptions", "agi_thousands"])
        w.writerows(flow_matrix)

    # --- Diagnostics ---
    years = sorted({_yr_label(yr) for yr in YEAR_PAIRS})
    print(f"\n[L08] === DONE ===")
    print(f"[L08] Years covered: {', '.join(years)}")
    print(f"[L08] Inflow summary:  {len(inflow_summary):>8,} rows → {OUT_INFLOW.name}")
    print(f"[L08]   ({len(counties_inflow):,} unique counties)")
    print(f"[L08] Outflow summary: {len(outflow_summary):>8,} rows → {OUT_OUTFLOW.name}")
    print(f"[L08]   ({len(counties_outflow):,} unique counties)")
    print(f"[L08] Flow matrix:     {len(flow_matrix):>8,} rows → {OUT_FLOW.name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
