# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
build_series_registry.py — Generate Myrdal's series_registry.json from the
extracted Tier 0 data (Anu Framework v12.2, AnuData v1.0).

Defines the primary D-series (international demographic backbone + US baseline)
and then **DERIVES every coverage / geography field from the shipped chopped
file itself**.  XS (appendix/external) series are added for cross-project feeds.

WHY THE DERIVATION PASS EXISTS  (2026-07-31)
--------------------------------------------
Until 2026-07-31 `coverage_years`, `n_countries` and `n_counties` were either
typed in by hand or derived once from an *input* file that is not what ships.
They were never re-derived, so they went stale, and five entries were caught
saying things the shipped file contradicts:

  D020      `coverage_years [null, null]`, `n_countries 0`   file: 1960-2024, 217 countries
  D023      `coverage_years [1, 2022]`,    `n_countries 169`  file: year 1-2024, 221 ISO3 codes
  D028-D037 `n_counties 330`                                  file: 3,231 counties + 52 states
  D039      `n_counties 3153`, `[2018, 2023]`                 file: 40 destinations, ONE flow period
  D040      `n_counties 3153`                                 file: state-level only, 51 states
  D049      `n_counties 3231`                                 file: state-only, 52 states

`derive_from_files()` now recomputes those fields from
`Outputs/Data/chopped/<SID>/<SID>.csv` on every run, so they cannot drift from
the data again.  What the file cannot answer stays hand-authored and is LABELLED
as such in `coverage_basis` (the three PEP cross-sections have no year column).

Run:    python Technical/AnuData/build_series_registry.py
Check:  python Technical/AnuData/build_series_registry.py --check
        (re-derives, prints every field that disagrees with the registry on
         disk, and exits 1 if any does — a gate, not a rebuild)
"""
from __future__ import annotations
import argparse
import json
import sys
from datetime import date
from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "data" / "raw"
CHOPPED = ROOT / "data/processed/chopped"
OUT = ROOT / "series_registry.json"

# Columns that identify an entity or a period rather than carry an observation.
# Kept deliberately identical in spirit to deploy/myrdal/tools/build_web_package.py
# so the two profilers agree about what a "measure" is.
KEY_COLS = {
    "entity", "iso3", "country_code", "country_name", "NAME", "state", "county",
    "state_fips", "county_fips", "fips", "origin_fips", "dest_fips", "dest_name",
    "geography_type", "vintage", "variable", "indicator", "series",
    "source", "source_year_type", "band", "pep_year_code", "series_id", "note",
    "year",
}
NAME_COLS = ("entity", "NAME", "country_name", "dest_name")
COUNTRY_COLS = ("iso3", "country_code")


def _load(name: str) -> pd.DataFrame:
    p = INPUTS / name
    return pd.read_csv(p, low_memory=False) if p.exists() else pd.DataFrame()


def wdi() -> pd.DataFrame:
    df = _load("WDI/wdi_demographic_long.csv")
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df["value"] = pd.to_numeric(df["value"], errors="coerce")
    return df


def clio() -> pd.DataFrame:
    return _load("ClioInfra/clioinfra_population_long.csv")


def madd() -> pd.DataFrame:
    return _load("Maddison/maddison_pop_gdppc_long.csv")


def wid() -> pd.DataFrame:
    return _load("WID/wid_population_long.csv")


def robin() -> pd.DataFrame:
    return _load("Robin_Census/robin_census_acs_long.csv")


def coverage(df: pd.DataFrame, ccol: str = "country_code",
             ycol: str = "year", filt=None) -> dict:
    """Provisional coverage from the INPUT file.

    Kept because it seeds the entry before the chopped file exists, but it is
    NOT the published answer: derive_from_files() overwrites every field it can
    compute from what actually ships.
    """
    sub = df
    if filt is not None:
        sub = sub.query(filt)
    yr = sub[ycol].dropna()
    return {
        "start_year": int(yr.min()) if len(yr) else None,
        "end_year": int(yr.max()) if len(yr) else None,
        "n_countries": int(sub[ccol].nunique()) if ccol in sub.columns else None,
        "n_obs": int(len(sub)),
    }


# ---------------------------------------------------------------------------
# THE DERIVATION PASS — the registry's coverage/geography fields are a function
# of the shipped file, never of anybody's memory.
# ---------------------------------------------------------------------------
def profile_chopped(sid: str) -> dict | None:
    """Describe ONE shipped chopped CSV. Returns None if the file is absent."""
    path = CHOPPED / sid / f"{sid}.csv"
    if not path.is_file():
        return None
    df = pd.read_csv(path, low_memory=False)
    cols = list(df.columns)
    colset = set(cols)
    prof: dict = {
        "chopped_relpath": f"chopped/{sid}/{sid}.csv",
        "n_rows": int(len(df)),
        "coverage_years": None,
        "coverage_basis": None,
        "year_format": None,
        "n_periods": None,
        "geography_level": None,
        "n_entities": None,
        "n_countries": None,
        "n_counties": None,
        "n_states": None,
        "known_issues": [],
    }

    # ---- the time axis ----------------------------------------------------
    # `year` where there is one; the PEP cross-sections carry their vintage in
    # `pep_year_code` instead, which is a real, checkable year and so is used.
    ycol = ("year" if "year" in colset
            else ("pep_year_code" if "pep_year_code" in colset else None))
    if ycol and len(df):
        raw = df[ycol].astype(str)
        if bool(raw.str.fullmatch(r"\d{4}-\d{4}").all()):
            # IRS SOI keys on a FLOW PERIOD ("2022-2023"): a migration flow
            # genuinely spans two filing years and must never be silently
            # aligned with a single calendar year.
            periods = sorted(raw.unique().tolist())
            prof["year_format"] = "flow_pair"
            prof["n_periods"] = len(periods)
            prof["flow_periods"] = periods
            prof["coverage_years"] = [int(periods[0][:4]), int(periods[-1][5:9])]
            prof["coverage_basis"] = (
                f"derived from `{ycol}` ({len(periods)} flow period"
                f"{'s' if len(periods) != 1 else ''}: {periods[0]}"
                + (f" to {periods[-1]}" if len(periods) > 1 else "") + ")"
            )
        else:
            yr = pd.to_numeric(df[ycol], errors="coerce").dropna()
            prof["year_format"] = "single_year"
            prof["n_periods"] = int(yr.nunique()) if len(yr) else 0
            prof["coverage_years"] = ([int(yr.min()), int(yr.max())]
                                      if len(yr) else [None, None])
            prof["coverage_basis"] = f"derived from `{ycol}` in the chopped file"
    elif len(df) == 0:
        prof["coverage_years"] = [None, None]
        prof["coverage_basis"] = "no data rows in the chopped file"
    else:
        # No time axis at all: keep whatever was authored, but say so.
        prof["coverage_basis"] = ("authored — the chopped file is a cross-section "
                                  "with no year column")

    # ---- the geography ----------------------------------------------------
    namecol = next((c for c in NAME_COLS if c in colset), None)
    if namecol and len(df):
        prof["n_entities"] = int(df[namecol].nunique())
    ccol = next((c for c in COUNTRY_COLS if c in colset), None)

    if len(df) == 0:
        prof["geography_level"] = None
    elif "geography_type" in colset and namecol:
        gt = df["geography_type"].astype(str)
        n_cty = int(df.loc[gt == "county", namecol].nunique())
        n_st = int(df.loc[gt == "state", namecol].nunique())
        prof["n_counties"] = n_cty or None
        prof["n_states"] = n_st or None
        prof["geography_level"] = ("us_county+state" if n_cty and n_st
                                   else ("us_county" if n_cty else "us_state"))
    elif ccol:
        prof["n_countries"] = int(df[ccol].nunique())
        prof["geography_level"] = "country"
    elif {"origin_fips", "dest_fips"} <= colset:
        prof["n_origin_fips"] = int(df["origin_fips"].nunique())
        prof["n_dest_fips"] = int(df["dest_fips"].nunique())
        prof["geography_level"] = "us_county_pair"
    elif "county_fips" in colset:
        prof["n_counties"] = int(df["county_fips"].nunique())
        if "state_fips" in colset:
            prof["n_states"] = int(df["state_fips"].nunique())
        prof["geography_level"] = "us_county"
    elif "fips" in colset:
        prof["n_counties"] = int(df["fips"].nunique())
        if "state_fips" in colset:
            prof["n_states"] = int(df["state_fips"].nunique())
        prof["geography_level"] = "us_county"
    elif "state_fips" in colset:
        prof["n_states"] = int(df["state_fips"].nunique())
        prof["geography_level"] = "us_state"

    # ---- duplicate (entity, period) keys ----------------------------------
    # A registry that reports a clean entity count for a file holding the SAME
    # key twice with DIFFERENT values is lying by omission, so the duplicates
    # are counted here and published as a known issue.
    keycols = [c for c in ("entity", "NAME", "iso3", "country_code",
                           "state", "county", "state_fips", "county_fips",
                           "fips", "origin_fips", "dest_fips", "band",
                           "variable", "indicator", "series", "source_year_type")
               if c in colset]
    if ycol:
        keycols.append(ycol)
    measures = [c for c in cols if c not in KEY_COLS]
    if keycols and measures and len(df):
        grouped = df.groupby(keycols, dropna=False)
        sizes = grouped.size()
        n_dup_keys = int((sizes > 1).sum())
        prof["duplicate_keys"] = n_dup_keys
        if n_dup_keys:
            nuniq = grouped[measures].nunique()
            conflicting = int((nuniq > 1).any(axis=1).sum())
            prof["duplicate_keys_conflicting"] = conflicting
            prof["known_issues"].append(
                f"{n_dup_keys:,} duplicate ({', '.join(keycols)}) keys, "
                f"{conflicting:,} of them carrying CONFLICTING values — this "
                f"file cannot be joined on that key without a de-duplication "
                f"rule; the D041-D048 ACS panel carries an explicit `vintage` "
                f"column and does not have this problem."
            )
        else:
            prof["duplicate_keys_conflicting"] = 0
    return prof


DERIVED_FIELDS = ("n_rows", "coverage_years", "coverage_basis", "year_format",
                  "n_periods", "flow_periods", "geography_level", "n_entities",
                  "n_countries", "n_counties", "n_states", "n_origin_fips",
                  "n_dest_fips", "duplicate_keys", "duplicate_keys_conflicting",
                  "known_issues", "chopped_relpath")


def derive_from_files(series: dict) -> list[str]:
    """Overwrite every derivable field from the shipped chopped file.

    Returns the list of series ids that had NO chopped file (the fields stay
    hand-authored for those, and that is reported, never hidden).
    """
    missing: list[str] = []
    for sid, entry in series.items():
        prof = profile_chopped(sid)
        if prof is None:
            missing.append(sid)
            entry["coverage_basis"] = "authored — no chopped file on disk"
            continue
        authored_cov = entry.get("coverage_years")
        for k in DERIVED_FIELDS:
            if k in prof:
                entry[k] = prof[k]
        if prof["coverage_years"] is None:
            # The file has no time axis; keep what was authored and say so.
            entry["coverage_years"] = authored_cov
        if not entry.get("known_issues"):
            entry.pop("known_issues", None)
        # An empty file is not a verified one.
        if prof["n_rows"] == 0:
            entry["status"] = "data_unavailable"
            wrong = entry.get("wdi_code_requested_by_build_chopped")
            if wrong:
                reason = (
                    "the chopped file has 0 data rows. Root cause identified "
                    "2026-07-31: build_chopped.py's WDI_MAP requests "
                    f"`{wrong}`, which is not a World Bank indicator code. The "
                    f"real code is `{entry.get('wdi_code')}` and the input "
                    "extract holds 17,225 rows under it. This is a build defect, "
                    "NOT an upstream gap, and it is tracked separately from this "
                    "metadata pass because fixing it changes shipped data."
                )
            else:
                reason = ("the chopped file has 0 data rows; the cause has not "
                          "been established. Do not describe this series as "
                          "verified until it has.")
            entry["triage"] = {"verdict": "fix", "reason": reason,
                               "date": "2026-07-31"}
    return missing


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build Myrdal's series registry")
    ap.add_argument("--check", action="store_true",
                    help="re-derive and report drift against the registry on "
                         "disk without writing; exit 1 if anything disagrees")
    args = ap.parse_args(argv)

    WDI, CLIO, MADD, WID, ROBIN = wdi(), clio(), madd(), wid(), robin()
    series = {}

    def add(sid, **kw):
        kw["series_id"] = sid
        kw.setdefault("publish", True)
        kw.setdefault("triage", {"verdict": "verified",
                                 "reason": "loaded from canonical source",
                                 "date": "2026-07-27"})
        series[sid] = kw

    # ---------- D001-D020: WDI international demographic backbone ----------
    # The three percentage-of-total codes carry a `.TO` infix that was missing
    # until 2026-07-31 (`SP.POP.65UP.ZS` is not a World Bank code, which is why
    # D020 derived `n_countries: 0` from an input that in fact holds 17,225 rows
    # under `SP.POP.65UP.TO.ZS`).
    wdi_spec = [
        ("D001", "SP.POP.TOTL", "World population, total", "persons", "all countries sum available"),
        ("D002", "SP.POP.TOTL", "Population, total by country", "persons", "country panel"),
        ("D003", "SP.POP.0014.TO", "Population ages 0-14, total by country", "persons", "youth denominator"),
        ("D004", "SP.POP.1564.TO", "Population ages 15-64 (working-age), total by country", "persons", "working-age denominator"),
        ("D005", "SP.POP.65UP.TO", "Population ages 65 and above, total by country", "persons", "elderly numerator"),
        ("D006", "SP.POP.DPND", "Age dependency ratio (total) by country", "ratio", "derived"),
        ("D007", "SP.POP.DPND.YG", "Youth dependency ratio by country", "ratio", "derived"),
        ("D008", "SP.POP.DPND.OL", "Old-age dependency ratio by country", "ratio", "derived"),
        ("D009", "SP.DYN.TFRT.IN", "Fertility rate, total (births per woman) by country", "births_per_woman", "direct"),
        ("D010", "SP.DYN.LE00.IN", "Life expectancy at birth, total by country", "years", "direct"),
        ("D011", "SM.POP.NETM", "Net migration by country", "persons", "direct"),
        ("D012", "SM.POP.TOTL.ZS", "International migrant stock (% of population) by country", "percent", "direct"),
        ("D013", "SP.URB.TOTL.IN.ZS", "Urban population (% of total) by country", "percent", "direct"),
        ("D014", "SP.POP.GROW", "Population growth (annual %) by country", "percent", "direct"),
        ("D015", "SP.DYN.CBRT.IN", "Birth rate, crude (per 1,000) by country", "per_1000", "direct"),
        ("D016", "SP.DYN.CDRT.IN", "Death rate, crude (per 1,000) by country", "per_1000", "direct"),
        ("D017", "SH.DYN.MORT", "Under-5 mortality rate (per 1,000) by country", "per_1000", "direct"),
        ("D018", "SP.POP.0014.TO.ZS", "Population ages 0-14 (% of total) by country", "percent", "direct"),
        ("D019", "SP.POP.1564.TO.ZS", "Working-age population (% of total) by country", "percent", "direct"),
        ("D020", "SP.POP.65UP.TO.ZS", "Population ages 65+ (% of total) by country", "percent", "direct"),
    ]
    # What build_chopped.py actually asked the extract for, per series. Recorded
    # so the registry can name the exact defect behind an empty file instead of
    # calling it an upstream gap.
    CHOPPED_CODE_REQUESTED = {
        "D018": "SP.POP.0014.ZS",
        "D019": "SP.POP.1564.ZS",
    }
    for sid, code, disp, unit, note in wdi_spec:
        cov = coverage(WDI, filt=f"indicator_code == '{code}'")
        kw = dict(display_name=disp, source="World Bank WDI (via Robin)",
                  units=unit, content_type="time_series", construction="direct",
                  frequency="annual", wdi_code=code,
                  coverage_years=[cov["start_year"], cov["end_year"]],
                  n_countries=cov["n_countries"], notes=note)
        if sid in CHOPPED_CODE_REQUESTED:
            kw["wdi_code_requested_by_build_chopped"] = CHOPPED_CODE_REQUESTED[sid]
        add(sid, **kw)

    # ---------- D021-D024: Long-run historical population ----------
    c = coverage(CLIO, ycol="year", ccol="country_name", filt="series == 'total_population'")
    add("D021", display_name="Historical population, total by country (ClioInfra 1500-2000)",
        source="Clio-Infra (via Robin)", units="persons",
        content_type="time_series", construction="direct", frequency="annual",
        coverage_years=[c["start_year"], c["end_year"]], n_countries=c["n_countries"])
    c = coverage(CLIO, ycol="year", ccol="country_name", filt="series == 'urban_population'")
    add("D022", display_name="Historical urban population by country (ClioInfra)",
        source="Clio-Infra (via Robin)", units="persons",
        content_type="time_series", construction="direct", frequency="annual",
        coverage_years=[c["start_year"], c["end_year"]], n_countries=c["n_countries"])
    c = coverage(MADD, ccol="country_code")
    # D023 is the SPLICED long-run spine (Maddison <=1959 + WDI >=1960), not raw
    # Maddison, so its coverage is NOT Maddison's — the derivation pass reads the
    # spliced file and reports what it actually contains.
    add("D023", display_name="Long-run population by country (Maddison spliced with WDI)",
        source="Maddison Project DB 2023 (via Robin)", units="persons",
        content_type="time_series", construction="composite", frequency="annual",
        coverage_years=[c["start_year"], c["end_year"]], n_countries=c["n_countries"],
        components=["Maddison Project DB 2023 (year 1 to 1959)",
                    "World Bank WDI SP.POP.TOTL (1960 onward)"],
        notes="pop in MPD2023 thousands; pop_persons=pop*1000 derived. The shipped "
              "file is the P09 spliced spine and carries a per-row `source` column "
              "naming which publisher each observation came from.")
    add("D024", display_name="Maddison Project GDP per capita by country (1-2022)",
        source="Maddison Project DB 2023 (via Robin)", units="2011_international_dollars_geary_khamis",
        content_type="time_series", construction="direct", frequency="annual",
        coverage_years=[c["start_year"], c["end_year"]], n_countries=c["n_countries"])

    # ---------- D025-D027: WID population denominators ----------
    for sid, var, disp in [
        ("D025", "total_population", "WID total population by country"),
        ("D026", "female_population", "WID female population by country"),
        ("D027", "male_population", "WID male population by country"),
    ]:
        c = coverage(WID, ccol="country_code", filt=f"series == '{var}'")
        add(sid, display_name=disp, source="World Inequality Database WID (via Robin)",
            units="persons", content_type="time_series", construction="direct",
            frequency="annual", coverage_years=[c["start_year"], c["end_year"]],
            n_countries=c["n_countries"])

    # ---------- D038-D040: IRS SOI internal migration (Tier 1) ----------
    # These key on a FLOW PERIOD, not a calendar year, and they are NOT all at
    # county level: D039 is a county-PAIR extract and D040 is a state rollup.
    # Every count below is replaced by derive_from_files().
    for sid, disp, unit, note in [
        ("D038", "US county net domestic migration (IRS SOI)", "persons_proxy",
         "inflow - outflow of exemptions; returns-based"),
        ("D039", "US county-to-county migration flows (IRS SOI, partial extract)", "persons_proxy",
         "origin->destination exemptions. The shipped file is a PARTIAL extract, "
         "not the full flow matrix: see n_periods / n_dest_fips for what it "
         "actually contains."),
        ("D040", "US state net domestic migration (IRS SOI)", "persons_proxy",
         "state rollup of county net migration; state level, no county rows"),
    ]:
        add(sid, display_name=disp, source="IRS SOI county-to-county migration (irs.gov)",
            units=unit, content_type="time_series", construction="direct",
            frequency="annual_flow_period", coverage_years=[2018, 2023],
            notes=note)

    # ---------- D050-D056: Census IDB international projections (UN WPP substitute) ----------
    idb_spec = [
        ("D050", "POP", "Population by country, IDB (2000-2100 incl. projections)", "persons"),
        ("D051", "TFR", "Total fertility rate by country, IDB (2000-2100)", "births_per_woman"),
        ("D052", "CBR", "Crude birth rate by country, IDB", "per_1000"),
        ("D053", "CDR", "Crude death rate by country, IDB", "per_1000"),
        ("D054", "NATINCR", "Natural increase by country, IDB", "persons"),
        ("D055", "FPOP", "Female population by country, IDB", "persons"),
        ("D056", "POP_DENS", "Population density by country, IDB", "persons_per_km2"),
    ]
    for sid, code, disp, unit in idb_spec:
        add(sid, display_name=disp, source="Census International Database (IDB API)",
            units=unit, content_type="time_series", construction="direct",
            frequency="annual", coverage_years=[2000, 2100],
            notes="UN WPP substitute; historical 2000-2024 + projection milestones to 2100. "
                  "Validated vs WDI (median ratio 0.994)")

    # ---------- D041-D048: Full ACS 5-Year county panel (Tier 2) ----------
    acs_new = [
        ("D041", "total_population", "US county/state total population (ACS 5-Yr full)", "persons"),
        ("D042", "median_age_years", "US county/state median age (ACS 5-Yr full)", "years"),
        ("D043", "pop_hispanic_latino", "US county/state Hispanic/Latino population (ACS)", "persons"),
        ("D044", "pop_white_not_hispanic", "US county/state White non-Hispanic (ACS)", "persons"),
        ("D045", "pop_black_not_hispanic", "US county/state Black non-Hispanic (ACS)", "persons"),
        ("D046", "foreign_born", "US county/state foreign-born population (ACS)", "persons"),
        ("D047", "moved_from_other_state", "US county/state interstate in-migrants (ACS)", "persons"),
        ("D048", "moved_from_abroad", "US county/state international in-migrants (ACS)", "persons"),
    ]
    for sid, ind, disp, unit in acs_new:
        add(sid, display_name=disp, source="US Census ACS 5-Year API (full county panel)",
            units=unit, content_type="time_series", construction="direct",
            frequency="annual", coverage_years=[2017, 2022],
            notes="full county pull with an explicit `vintage` column and no "
                  "duplicate (entity, year) keys; supersedes the D028-D037 Robin "
                  "baseline (L01), which has both")
    add("D049", display_name="US foreign-born share by state (derived)",
        source="derived from D046 / pop_nativity_total", units="ratio",
        content_type="time_series", construction="formula",
        components=["foreign_born", "pop_nativity_total"], formula="foreign_born / pop_nativity_total",
        frequency="annual", coverage_years=[2017, 2022],
        notes="P06 processor output. STATE LEVEL ONLY — the shipped file has no "
              "county rows, so it cannot answer a county question despite being "
              "built from a county-capable source.")

    # ---------- D057-D059: PEP county age structure + dependency ratios ----------
    add("D057", display_name="US county population by age band (PEP)",
        source="Census Population Estimates Program (PEP charv)", units="persons",
        content_type="cross_sectional", construction="direct", frequency="annual",
        coverage_years=[2023, 2023],
        notes="under-5, 5-9, 10-14, 65+, total bands for dependency computation; "
              "one vintage, keyed on `pep_year_code`, long by `band`")
    # D058 and D059 SHIP THE SAME WIDE FILE (byte-identical CSV and parquet): the
    # P02 processor emits one table carrying every component and all three ratio
    # columns. They are distinguished by WHICH COLUMN each series is, which is
    # what `value_column` records; the formulas below are each verified exactly
    # (0 violations over all 3,222 rows, 2026-07-31).
    _pep_note = ("P02 processor. D058 and D059 are two columns of ONE shipped "
                 "file, which is why their CSVs are byte-identical; read "
                 "`value_column`. Components ship in the same file so the ratio "
                 "can be recomputed rather than trusted. Population-weighted US "
                 "totals over counties: total dependency 0.549, old-age 0.275.")
    add("D058", display_name="US old-age dependency ratio by county (derived)",
        source="derived from PEP age bands", units="ratio",
        content_type="cross_sectional", construction="formula",
        components=["age_65_plus", "working_15_64"],
        formula="age_65_plus / working_15_64",
        value_column="old_age_dependency_ratio",
        frequency="annual", coverage_years=[2023, 2023], notes=_pep_note)
    add("D059", display_name="US total dependency ratio by county (derived)",
        source="derived from PEP age bands", units="ratio",
        content_type="cross_sectional", construction="formula",
        components=["under_15", "age_65_plus", "working_15_64"],
        formula="(under_15 + age_65_plus) / working_15_64",
        value_column="total_dependency_ratio",
        frequency="annual", coverage_years=[2023, 2023], notes=_pep_note)

    # ---------- D028-D037: US sub-national baseline (Robin CENSUS) ----------
    # NOT a 330-county baseline. The "330" that stood here until 2026-07-31 was
    # the nunique of a within-state numeric `county` code, not a county count:
    # the file names 3,231 distinct counties and 52 states. What is genuinely
    # wrong with this family is duplication, not coverage — see known_issues.
    robin_spec = [
        ("D028", "total_population", "US county/state total population (ACS)"),
        ("D029", "median_age_years", "US county/state median age (ACS)"),
        ("D030", "population_white_alone", "US county/state White population (ACS)"),
        ("D031", "population_black_alone", "US county/state Black population (ACS)"),
        ("D032", "population_asian_alone", "US county/state Asian population (ACS)"),
        ("D033", "population_hispanic_latino", "US county/state Hispanic/Latino population (ACS)"),
        ("D034", "median_household_income_usd", "US county/state median household income (ACS)"),
        ("D035", "labor_force", "US county/state labor force (ACS)"),
        ("D036", "unemployed", "US county/state unemployed (ACS)"),
        ("D037", "housing_units_total", "US county/state housing units (ACS)"),
    ]
    for sid, ind, disp in robin_spec:
        c = coverage(ROBIN, ccol="county", ycol="year", filt=f"indicator == '{ind}'")
        add(sid, display_name=disp, source="US Census ACS (via Robin baseline)",
            units="persons" if "population" in ind or "labor" in ind or "unemployed" in ind
                  or "housing" in ind else ("years" if "age" in ind else "usd"),
            content_type="time_series", construction="direct", frequency="annual",
            coverage_years=[c["start_year"], c["end_year"]],
            notes="Robin ACS baseline. Superseded for analysis by the D041-D048 "
                  "full ACS panel, which carries an explicit `vintage` column and "
                  "has no duplicate keys. Kept for cross-validation.")

    # ---------- XS-series: cross-project feeds ----------
    # PUBLIC-SURFACE WARNING: both `display_name` AND `xs_attribution` are served to
    # visitors — display_name via data_dictionary.csv / PROVENANCE.csv / WEB_MANIFEST.json
    # and the /data page, and xs_attribution because the whole registry is exposed at
    # GET /metadata/series_registry.json (deploy/myrdal/app/downloads.py). These fields
    # therefore may NOT carry internal Arcanum project codenames. Until 2026-07-29 all
    # three of these named the consuming project directly ("feed to Michelle",
    # "... Luxemburg", "... Nightingale"), which published our internal roster. Name the
    # SUBJECT the feed serves, never the codename of the project consuming it.
    add("XS001", display_name="US state population by race (cross-project extract)",
        source="derived from D030-D033", units="persons",
        content_type="time_series", construction="composite", frequency="annual",
        coverage_years=[2015, 2022], xs_class="appendix",
        xs_attribution="cross-project feed (incarceration demographics)")
    add("XS002", display_name="Working-age population by country (cross-project extract)",
        source="derived from D004", units="persons",
        content_type="time_series", construction="direct", frequency="annual",
        coverage_years=[1960, 2024], xs_class="external_study",
        xs_attribution="cross-project feed (labor supply)")
    add("XS003", display_name="Elderly dependency ratio (cross-project extract)",
        source="derived from D008", units="ratio",
        content_type="time_series", construction="formula",
        components=["SP.POP.65UP.TO", "SP.POP.1564.TO"], formula="pop_65_plus / pop_15_64",
        frequency="annual", coverage_years=[1960, 2024], xs_class="external_study",
        xs_attribution="cross-project feed (healthcare demand)")

    # ---- THE DERIVATION PASS: the file, not anybody's memory, is the answer --
    missing = derive_from_files(series)

    registry = {
        "_meta": {
            "project": "Myrdal",
            "domain": "Demographics, migration & population economics",
            "schema": "Anu Framework v12.2 / AnuData v1.0",
            "series_id_scheme": "v2.2 (D primary, XS appendix/external)",
            "generated_at": date.today().isoformat(),
            "tier_0_complete": True,
            "tier_1_in_progress": True,
            "sources_loaded": ["Robin_Census", "WDI", "ClioInfra", "Maddison", "WID"],
            "coverage_fields_derivation": (
                "n_rows, coverage_years, year_format, n_periods, geography_level, "
                "n_entities, n_countries, n_counties, n_states, duplicate_keys and "
                "known_issues are DERIVED on every run from "
                "Outputs/Data/chopped/<SID>/<SID>.csv — the file that ships — so "
                "they cannot go stale. Where a file has no time axis, "
                "coverage_years stays hand-authored and coverage_basis says so. "
                "Run `build_series_registry.py --check` to gate the registry "
                "against the files without rebuilding."
            ),
            "series_without_chopped_file": missing,
        },
        "series": series,
    }

    if args.check:
        return _check(registry)

    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(registry, indent=2, ensure_ascii=False), encoding="utf-8")
    n_d = sum(1 for s in series.values() if s["series_id"].startswith("D"))
    n_xs = sum(1 for s in series.values() if s["series_id"].startswith("XS"))
    print(f"[registry] Wrote {len(series)} series ({n_d} D + {n_xs} XS) to {OUT}")
    if missing:
        print(f"[registry] WARNING: no chopped file for {missing} — their coverage "
              f"fields remain hand-authored")
    print(f"[registry] Loaders complete: L01 (Robin), L02 (WDI), L03 (ClioInfra), L04 (Maddison), L05 (WID)")
    return 0


def _check(fresh: dict) -> int:
    """Compare freshly derived fields against the registry on disk."""
    if not OUT.is_file():
        print(f"CHECK FAIL: {OUT} does not exist")
        return 1
    disk = json.loads(OUT.read_text(encoding="utf-8"))
    ds, fs = disk.get("series", {}), fresh["series"]
    only_disk, only_fresh = sorted(set(ds) - set(fs)), sorted(set(fs) - set(ds))
    drift = []
    for sid in sorted(set(ds) & set(fs)):
        for k in DERIVED_FIELDS:
            a, b = ds[sid].get(k), fs[sid].get(k)
            if a != b:
                drift.append((sid, k, a, b))
    print("=" * 72)
    print("MYRDAL SERIES REGISTRY — DERIVED-FIELD DRIFT CHECK")
    print("=" * 72)
    print(f"  series on disk / freshly derived : {len(ds)} / {len(fs)}")
    print(f"  in registry but not derived      : {len(only_disk)} {only_disk[:5]}")
    print(f"  derived but not in registry      : {len(only_fresh)} {only_fresh[:5]}")
    print(f"  derived fields disagreeing       : {len(drift)}")
    for sid, k, a, b in drift[:40]:
        print(f"    {sid} {k}: registry={a!r}  file={b!r}")
    ok = not (only_disk or only_fresh or drift)
    print(f"  RESULT                           : {'PASS' if ok else 'FAIL'}")
    print("=" * 72)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
