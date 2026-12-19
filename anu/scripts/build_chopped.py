#!/usr/bin/env python3
"""
build_chopped.py — Emit ALL 62 registered Myrdal series as per-series CSVs
(one file per series under data/final/chopped/<SID>/<SID>.csv) plus a
data_dictionary.csv.

Public-package edition: the internal snapshot of this script emitted only the
WDI backbone + long-run + ACS-baseline slices (33 series); this version adds
the Clio-Infra, WID, IRS SOI, ACS 5-Year (L10), Census IDB, PEP, processor
outputs (P02/P06/P09) and appendix (XS) emissions so every registered series
is reproducible from data/raw/ + data/processed/.

Emission rules (unchanged from the internal pipeline):
  * a sliced series keeps its source columns verbatim — no renaming beyond the
    documented entity/iso3 convention, no value edits, missing stays missing;
  * multi-measure series (D001, D038-D040, D049, D058-D059) ship one file whose
    value columns are listed in series_registry.json (value_column /
    value_columns);
  * the derived series (D058/D059) ship their component columns alongside the
    ratio so the formula can be recomputed rather than trusted.

Run: python scripts/build_chopped.py   (from anywhere; paths are self-relative)
"""
from __future__ import annotations

import json
import os
import warnings
from pathlib import Path

import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
PROC = ROOT / "data" / "processed"
CHOPPED = ROOT / "data" / "final" / "chopped"
REGISTRY = ROOT / "series_registry.json"
CHOPPED.mkdir(parents=True, exist_ok=True)


def wdi_country_csv() -> Path:
    return Path(os.environ.get(
        "MYRDAL_WDI_COUNTRY_CSV",
        str(ROOT / "data/raw/_downloads/WDICountry.csv")))


def real_countries() -> set:
    cc = pd.read_csv(wdi_country_csv(), encoding="utf-8-sig", low_memory=False)
    return set(cc[cc["Region"].notna()]["Country Code"])


def emit(sid: str, df: pd.DataFrame) -> None:
    d = CHOPPED / sid
    d.mkdir(parents=True, exist_ok=True)
    df.to_csv(d / f"{sid}.csv", index=False)


def wdi_long() -> pd.DataFrame:
    return pd.read_csv(RAW / "WDI/wdi_demographic_long.csv", low_memory=False)


# --- D002-D020: WDI backbone (country panels) -------------------------------
WDI_MAP = {
    "D002": "SP.POP.TOTL", "D003": "SP.POP.0014.TO", "D004": "SP.POP.1564.TO",
    "D005": "SP.POP.65UP.TO", "D006": "SP.POP.DPND", "D007": "SP.POP.DPND.YG",
    "D008": "SP.POP.DPND.OL", "D009": "SP.DYN.TFRT.IN", "D010": "SP.DYN.LE00.IN",
    "D011": "SM.POP.NETM", "D012": "SM.POP.TOTL.ZS", "D013": "SP.URB.TOTL.IN.ZS",
    "D014": "SP.POP.GROW", "D015": "SP.DYN.CBRT.IN", "D016": "SP.DYN.CDRT.IN",
    "D017": "SH.DYN.MORT", "D018": "SP.POP.0014.ZS", "D019": "SP.POP.1564.ZS",
    "D020": "SP.POP.65UP.TO.ZS",
}


def emit_wdi_backbone(df: pd.DataFrame, real: set) -> int:
    for sid, code in WDI_MAP.items():
        sub = df[(df["indicator_code"] == code) & (df["country_code"].isin(real))]
        out = sub[["country_name", "country_code", "year", "value"]].rename(
            columns={"country_name": "entity", "country_code": "iso3"})
        emit(sid, out)
    return len(WDI_MAP)


# --- D001: world total (long-run spine + WDI World official) ----------------
def emit_d001() -> None:
    # P09 already joins the long-run world spine with the WDI WLD official
    # total (NaN before 1960) -- ship it verbatim.
    emit("D001", pd.read_csv(PROC / "long_run_population_world.csv"))


# --- D021-D022: Clio-Infra long-run history ---------------------------------
def emit_clioinfra() -> int:
    cl = pd.read_csv(RAW / "ClioInfra/clioinfra_population_long.csv")
    for sid, series in (("D021", "total_population"), ("D022", "urban_population")):
        emit(sid, cl[cl["series"] == series])
    return 2


# --- D023-D024: long-run spine + Maddison GDPpc ------------------------------
def emit_long_run() -> int:
    lr = pd.read_csv(PROC / "long_run_population_country.csv")  # P09 output
    out = lr[["country_name", "iso3", "year", "pop_persons", "source"]].rename(
        columns={"country_name": "entity"})
    emit("D023", out)
    madd = pd.read_csv(RAW / "Maddison/maddison_pop_gdppc_long.csv", low_memory=False)
    emit("D024", madd[["country_name", "country_code", "year", "gdppc"]].rename(
        columns={"country_name": "entity", "country_code": "iso3"}))
    return 2


# --- D025-D027: WID population denominators ----------------------------------
def emit_wid() -> int:
    wid = pd.read_csv(RAW / "WID/wid_population_long.csv", low_memory=False)
    for sid, series in (("D025", "total_population"),
                        ("D026", "female_population"),
                        ("D027", "male_population")):
        emit(sid, wid[wid["series"] == series])
    return 3


# --- D028-D037: ACS baseline (staged extract of ACS detailed tables) --------
ACS_BASELINE_MAP = {"D028": "total_population", "D029": "median_age_years",
             "D030": "population_white_alone", "D031": "population_black_alone",
             "D032": "population_asian_alone", "D033": "population_hispanic_latino",
             "D034": "median_household_income_usd", "D035": "labor_force",
             "D036": "unemployed", "D037": "housing_units_total"}


def emit_acs_baseline() -> int:
    df = pd.read_csv(RAW / "Census_Baseline/census_acs_baseline_long.csv", low_memory=False)
    for sid, ind in ACS_BASELINE_MAP.items():
        sub = df[df["indicator"] == ind]
        emit(sid, sub[["name", "geography_type", "state", "county", "year", "value"]].rename(
            columns={"name": "entity"}))
    return len(ACS_BASELINE_MAP)


# --- D038/D040: IRS SOI net migration (P04 outputs) --------------------------
def emit_soi_net() -> int:
    for sid, fname in (("D038", "migration_net_by_county.csv"),
                       ("D040", "migration_net_by_state.csv")):
        emit(sid, pd.read_csv(PROC / fname, dtype={"state_fips": str,
                                                   "fips": str}))
    return 2


# --- D039: IRS SOI county-to-county flows (documented partial extract) -------
def emit_soi_flows() -> None:
    flows = pd.read_csv(RAW / "IRS_SOI/irs_soi_county_to_county_long.csv",
                        dtype={"origin_fips": str, "dest_fips": str})
    last_year = sorted(flows["year"].unique())[-1]
    sub = flows[flows["year"] == last_year]
    # the shipped file is the top-50 corridors of the latest flow year by exemptions
    top = sub.nlargest(50, "n2_exemptions")
    emit("D039", top)


# --- D041-D048: ACS 5-Year full county panel (indicator slices) -------------
ACS_MAP = {"D041": "total_population", "D042": "median_age_years",
           "D043": "pop_hispanic_latino", "D044": "pop_white_not_hispanic",
           "D045": "pop_black_not_hispanic", "D046": "foreign_born",
           "D047": "moved_from_other_state", "D048": "moved_from_abroad"}


def emit_acs5() -> int:
    df = pd.read_csv(RAW / "Census_ACS/acs5_county_long.csv", low_memory=False,
                     dtype={"state_fips": str, "county_fips": str})
    for sid, ind in ACS_MAP.items():
        emit(sid, df[df["indicator"] == ind])
    return len(ACS_MAP)


# --- D049: foreign-born share by state (P06 output) ---------------------------
def emit_d049() -> None:
    emit("D049", pd.read_csv(PROC / "foreign_born_share_by_state.csv"))


# --- D050-D056: Census IDB indicator slices ----------------------------------
IDB_MAP = {"D050": "POP", "D051": "TFR", "D052": "CBR", "D053": "CDR",
           "D054": "NATINCR", "D055": "FPOP", "D056": "POP_DENS"}


def emit_idb() -> int:
    df = pd.read_csv(RAW / "Census_IDB/census_idb_indicators_long.csv")
    for sid, ind in IDB_MAP.items():
        emit(sid, df[df["indicator"] == ind])
    return len(IDB_MAP)


# --- D057: PEP county age bands ------------------------------------------------
def emit_d057() -> None:
    emit("D057", pd.read_csv(RAW / "Census_PEP/pep_county_age_long.csv",
                             dtype={"state_fips": str, "county_fips": str}))


# --- D058-D059: dependency ratios (P02 output, one file, two measures) --------
def emit_dependency() -> None:
    df = pd.read_csv(PROC / "dependency_ratios_by_county.csv",
                     dtype={"state_fips": str, "county_fips": str})
    # D058 and D059 ship the SAME file (two named measures); read value_column
    # per the registry to select the measure.
    emit("D058", df)
    emit("D059", df)


# --- XS001-XS003: appendix extracts -------------------------------------------
def emit_xs(df: pd.DataFrame, real: set) -> int:
    # XS001: documented stub (cross-section note; no data rows)
    emit("XS001", pd.DataFrame({
        "series_id": ["XS001"],
        "note": ["cross-project feed; see registry xs_attribution"],
    }))
    # XS002: working-age population (WDI SP.POP.1564.TO, real countries)
    wa = df[(df["indicator_code"] == "SP.POP.1564.TO") & (df["country_code"].isin(real))]
    emit("XS002", wa[["country_name", "country_code", "year", "value"]].rename(
        columns={"country_name": "entity", "country_code": "iso3",
                 "value": "working_age_population"}))
    # XS003: elderly dependency ratio (WDI SP.POP.DPND.OL, real countries)
    ed = df[(df["indicator_code"] == "SP.POP.DPND.OL") & (df["country_code"].isin(real))]
    emit("XS003", ed[["country_name", "country_code", "year", "value"]].rename(
        columns={"country_name": "entity", "country_code": "iso3",
                 "value": "old_age_dependency_ratio"}))
    return 3


def build_dictionary() -> None:
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
    rows = []
    for sid, s in reg["series"].items():
        rows.append({
            "series_id": sid, "display_name": s.get("display_name"),
            "units": s.get("units"), "source": s.get("source"),
            "construction": s.get("construction"),
            "coverage_start": (s.get("coverage_years") or [None])[0],
            "coverage_end": (s.get("coverage_years") or [None, None])[-1],
            "content_type": s.get("content_type"),
        })
    pd.DataFrame(rows).to_csv(PROC / "data_dictionary.csv", index=False)


def main() -> None:
    df = wdi_long()
    try:
        real = real_countries()
    except FileNotFoundError:
        print("[chopped] WARN: WDICountry.csv not found — emitting WDI series "
              "without the real-country filter (aggregates included)")
        real = set(df["country_code"].unique())

    n = 0
    n += emit_wdi_backbone(df, real)
    emit_d001(); n += 1
    n += emit_clioinfra()
    n += emit_long_run()
    n += emit_wid()
    n += emit_acs_baseline()
    n += emit_soi_net()
    emit_soi_flows(); n += 1
    n += emit_acs5()
    emit_d049(); n += 1
    n += emit_idb()
    emit_d057(); n += 1
    emit_dependency(); n += 2
    n += emit_xs(df, real)
    build_dictionary()
    print(f"[chopped] Emitted {n} series CSVs to {CHOPPED}")


if __name__ == "__main__":
    main()
