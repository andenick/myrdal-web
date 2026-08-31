# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
P04_migration_matrix.py — Analyze IRS SOI county-to-county migration:
  - net migration by county (inflow − outflow of exemptions, the persons proxy)
  - top migration corridors (origin → destination)
  - state-level net migration rollup
Grounds Myrdal research Q3 (internal migration & regional economies).

Inputs:  Inputs/IRS_SOI/irs_soi_county_{inflow,outflow,to_county}_long.csv
Outputs: Outputs/Data/migration_net_by_county.csv
         Outputs/Data/migration_top_corridors.csv
         Outputs/Data/migration_net_by_state.csv

Caveat (per DPR_irs_soi_migration): data are returns-based (Form 1040 address
changes); n2_exemptions ≈ persons; excludes non-filers. Documented honestly.
"""
from __future__ import annotations
import warnings
from pathlib import Path
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/raw/IRS_SOI"
OUT = ROOT / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)


def load(name: str) -> pd.DataFrame:
    return pd.read_csv(SRC / name, dtype={"origin_fips": str, "dest_fips": str,
                                          "state_fips": str, "county_fips": str})


def main() -> None:
    inflow = load("irs_soi_county_inflow_long.csv")
    outflow = load("irs_soi_county_outflow_long.csv")
    tocounty = load("irs_soi_county_to_county_long.csv")

    # --- Net migration by county (per year) ---
    # inflow: exemptions arriving INTO the county; outflow: exemptions leaving
    # Identify the destination/origin county FIPS column
    in_cols = [c for c in inflow.columns]
    # Normalize: assume 'dest_fips' in inflow is the receiving county, 'origin_fips' in outflow the sending
    def county_field(df):
        for c in ("dest_fips", "county_fips", "origin_fips"):
            if c in df.columns:
                return c
        return None

    in_fips = county_field(inflow)
    out_fips = county_field(outflow)
    # exemptions column
    ex_col = "n2_exemptions" if "n2_exemptions" in inflow.columns else "n2"

    agg_in = inflow.groupby([in_fips, "year"], as_index=False)[ex_col].sum().rename(
        columns={in_fips: "fips", ex_col: "inflow_exemptions"})
    agg_out = outflow.groupby([out_fips, "year"], as_index=False)[ex_col].sum().rename(
        columns={out_fips: "fips", ex_col: "outflow_exemptions"})

    net = agg_in.merge(agg_out, on=["fips", "year"], how="outer").fillna(0)
    net["net_migration_exemptions"] = net["inflow_exemptions"] - net["outflow_exemptions"]
    net["fips"] = net["fips"].astype(str).str.zfill(5)
    net["state_fips"] = net["fips"].str[:2]
    net = net.sort_values(["fips", "year"])
    net.to_csv(OUT / "migration_net_by_county.csv", index=False)
    print(f"[P04] Net migration by county: {len(net):,} county-years, "
          f"{net['fips'].nunique()} counties")

    # --- Top corridors (largest origin→dest flows, latest year) ---
    latest_year = tocounty["year"].max()
    cor = (tocounty[tocounty["year"] == latest_year]
           .sort_values("n2_exemptions", ascending=False)
           .head(50))
    cor.to_csv(OUT / "migration_top_corridors.csv", index=False)
    print(f"[P04] Top 50 corridors ({latest_year}); largest: "
          f"{cor.iloc[0]['origin_fips']}→{cor.iloc[0]['dest_fips']} "
          f"({cor.iloc[0]['n2_exemptions']:,.0f} exemptions)")

    # --- State-level net migration rollup ---
    state = (net.groupby(["state_fips", "year"], as_index=False)
             [["inflow_exemptions", "outflow_exemptions", "net_migration_exemptions"]].sum())
    state.to_csv(OUT / "migration_net_by_state.csv", index=False)
    print(f"[P04] State net migration: {len(state):,} state-years")

    # Sanity: largest net gainers/losers latest year
    latest_state = state[state["year"] == state["year"].max()].sort_values("net_migration_exemptions")
    print(f"[P04] {latest_year} — biggest net LOSERS: "
          f"{dict(latest_state.head(3)[['state_fips','net_migration_exemptions']].values)}")
    print(f"[P04] {latest_year} — biggest net GAINERS: "
          f"{dict(latest_state.tail(3)[['state_fips','net_migration_exemptions']].values)}")


if __name__ == "__main__":
    main()
