# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
V02_cross_source_reconcile.py — Cross-source reconciliation validator.
Formalizes the data-authenticity checks Myrdal's sources must pass:
  1. Maddison (pre-1960) vs WDI (1960+) population — splice agreement
  2. Census IDB vs WDI population (2000-2024 overlap) — UN-WPP-substitute check
  3. ACS baseline baseline vs fresh ACS API pull (2017-2022 overlap) — Tier 0↔2
  4. IRS SOI vs ACS mobility geography — migration-source agreement (state ranks)
Emits Outputs/Data/cross_source_reconciliation_report.csv + PASS/WARN/FAIL verdict.
"""
from __future__ import annotations
import sys
import warnings
from pathlib import Path
import pandas as pd

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "processed"


def real_countries() -> set:
    cc = pd.read_csv("the public source file (see scripts/README.md env table) WDICountry.csv",
                     encoding="utf-8-sig", low_memory=False)
    return set(cc[cc["Region"].notna()]["Country Code"])


def check_maddison_wdi() -> dict:
    madd = pd.read_csv(ROOT / "data/raw/Maddison/maddison_pop_gdppc_long.csv", low_memory=False)
    wdi = pd.read_csv(ROOT / "data/raw/WDI/wdi_demographic_long.csv", low_memory=False)
    m = madd.rename(columns={"country_code": "iso3", "pop_persons": "mpop"})[["iso3", "year", "mpop"]]
    w = wdi[wdi["indicator_code"] == "SP.POP.TOTL"].rename(columns={"country_code": "iso3", "value": "wpop"})
    w["year"] = w["year"].astype(int)
    mm = m.merge(w, on=["iso3", "year"]).dropna(subset=["mpop", "wpop"])
    mm = mm[(mm["mpop"] > 1e5) & (mm["wpop"] > 1e5)]
    mm["ratio"] = mm["mpop"] / mm["wpop"]
    med = float(mm["ratio"].median()); within = float(mm["ratio"].between(0.5, 2.0).mean() * 100)
    verdict = "PASS" if med > 0.95 and med < 1.05 else "WARN"
    return {"check": "Maddison vs WDI population (splice)", "verdict": verdict,
            "metric": f"median ratio {med:.3f}, {within:.1f}% in 0.5-2.0 band", "n": len(mm)}


def check_idb_wdi() -> dict:
    idb = pd.read_csv(ROOT / "data/raw/Census_IDB/census_idb_indicators_long.csv")
    cc = pd.read_csv("the public source file (see scripts/README.md env table) WDICountry.csv",
                     encoding="utf-8-sig", low_memory=False)
    xw = cc[["Country Code", "2-alpha code"]].rename(
        columns={"Country Code": "iso3", "2-alpha code": "genc"}).dropna()
    idb = idb.merge(xw, left_on="country_code", right_on="genc")
    ip = idb[idb["indicator"] == "POP"].rename(columns={"value": "ipop"})
    wdi = pd.read_csv(ROOT / "data/raw/WDI/wdi_demographic_long.csv", low_memory=False)
    wp = wdi[wdi["indicator_code"] == "SP.POP.TOTL"].rename(columns={"country_code": "iso3", "value": "wpop"})
    wp["year"] = wp["year"].astype(int)
    mm = ip.merge(wp[["iso3", "year", "wpop"]], on=["iso3", "year"]).dropna(subset=["ipop", "wpop"])
    mm = mm[(mm["ipop"] > 1e5) & (mm["wpop"] > 1e5)]
    mm["ratio"] = mm["ipop"] / mm["wpop"]
    med = float(mm["ratio"].median()); within = float(mm["ratio"].between(0.95, 1.05).mean() * 100)
    verdict = "PASS" if med > 0.97 and med < 1.03 else "WARN"
    return {"check": "Census IDB vs WDI population (UN-WPP substitute)", "verdict": verdict,
            "metric": f"median ratio {med:.3f}, {within:.1f}% within 5%", "n": len(mm)}


def check_acs_baseline() -> dict:
    acs_base = pd.read_csv(ROOT / "data/raw/Census_Baseline/census_acs_baseline_long.csv", low_memory=False)
    fresh = pd.read_csv(ROOT / "data/raw/Census_ACS/acs5_county_long.csv", dtype={"county_fips": str})
    # construct 5-digit FIPS from the baseline state+county columns
    r = acs_base[acs_base["indicator"] == "total_population"].copy()
    r = r[r["county"].notna()]
    r["cfips"] = r["state"].astype(int).astype(str).str.zfill(2) + r["county"].astype(int).astype(str).str.zfill(3)
    r = r[["cfips", "year", "value"]].rename(columns={"value": "rval"})
    f = fresh[(fresh["indicator"] == "total_population") & (fresh["geography_type"] == "county")
              ].rename(columns={"county_fips": "cfips"})[["cfips", "year", "value"]].rename(columns={"value": "fval"})
    mm = r.merge(f, on=["cfips", "year"]).dropna(subset=["rval", "fval"])
    mm = mm[(mm["rval"] > 100) & (mm["fval"] > 100)]
    mm["ratio"] = mm["rval"] / mm["fval"]
    med = float(mm["ratio"].median()); within = float(mm["ratio"].between(0.98, 1.02).mean() * 100)
    verdict = "PASS" if med > 0.97 and med < 1.03 else "WARN"
    return {"check": "ACS baseline vs fresh ACS API (total pop)", "verdict": verdict,
            "metric": f"median ratio {med:.3f}, {within:.1f}% within 2%", "n": len(mm)}


def check_soi_acs_mobility() -> dict:
    soi = pd.read_csv(ROOT / "data/processed/migration_net_by_state.csv", dtype={"state_fips": str})
    acs = pd.read_csv(ROOT / "data/raw/Census_ACS/acs5_county_long.csv", dtype={"state_fips": str})
    # Apples-to-apples: ACS interstate GROSS inflow vs SOI GROSS inflow (both absolute in-movers)
    ay = int(acs["year"].max())
    a = acs[(acs["indicator"] == "moved_from_other_state") & (acs["geography_type"] == "state") & (acs["year"] == ay)]
    a = a.groupby("state_fips", as_index=False)["value"].sum().rename(columns={"value": "acs_inflow"})
    sy = soi["year"].max()
    s = soi[soi["year"] == sy][["state_fips", "inflow_exemptions"]]
    mm = a.merge(s, on="state_fips").dropna()
    mm["acs_rank"] = mm["acs_inflow"].rank(ascending=False)
    mm["soi_rank"] = mm["inflow_exemptions"].rank(ascending=False)
    corr = float(mm[["acs_rank", "soi_rank"]].corr(method="spearman").iloc[0, 1])
    verdict = "PASS" if corr > 0.6 else ("WARN" if corr > 0.3 else "FAIL")
    return {"check": "IRS SOI gross inflow vs ACS interstate inflow (state ranks)",
            "verdict": verdict, "metric": f"Spearman rank corr {corr:.2f} ({ay}/{sy})", "n": len(mm)}


def main() -> int:
    checks = [check_maddison_wdi(), check_idb_wdi(), check_acs_baseline(), check_soi_acs_mobility()]
    df = pd.DataFrame(checks)
    df.to_csv(OUT / "cross_source_reconciliation_report.csv", index=False)
    print("[V02] Cross-source reconciliation:")
    for _, r in df.iterrows():
        print(f"  [{r['verdict']:4s}] {r['check']}: {r['metric']} (n={r['n']})")
    fails = int((df["verdict"] == "FAIL").sum())
    warns = int((df["verdict"] == "WARN").sum())
    if fails:
        print(f"[V02] {fails} FAIL -> exit 1"); return 1
    print(f"[V02] {warns} WARN, 0 FAIL -> {'PASS' if warns == 0 else 'PASS-with-warnings'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
