# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
P06_nativity_citizenship.py — Foreign-born share and nativity composition from
the full ACS county panel (research Q2: immigration).

Outputs:
  Outputs/Data/foreign_born_share_by_state.csv   (state × year)
  Outputs/Data/foreign_born_share_by_county.csv  (county × year, latest)
Construction: foreign_born / pop_nativity_total  (direct ratio of two ACS cells)
"""
from __future__ import annotations
import warnings
from pathlib import Path
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "data/raw/Census_ACS/acs5_county_long.csv"
OUT = ROOT / "data" / "processed"


def main() -> None:
    df = pd.read_csv(SRC, dtype={"state_fips": str, "county_fips": str})

    def pivot_share(level: str) -> pd.DataFrame:
        sub = df[df["geography_type"] == level]
        pv = sub.pivot_table(index=["NAME", "state_fips", "county_fips", "year"]
                             if level == "county" else ["NAME", "state_fips", "year"],
                             columns="indicator", values="value", aggfunc="first").reset_index()
        pv.columns.name = None
        if "foreign_born" in pv and "pop_nativity_total" in pv:
            pv["foreign_born_share"] = pv["foreign_born"] / pv["pop_nativity_total"]
        return pv

    state = pivot_share("state")
    county = pivot_share("county")
    state_out = state[["NAME", "state_fips", "year", "foreign_born",
                       "pop_nativity_total", "foreign_born_share"]]
    state_out.to_csv(OUT / "foreign_born_share_by_state.csv", index=False)
    county_out = county[["NAME", "state_fips", "county_fips", "year",
                         "foreign_born", "pop_nativity_total", "foreign_born_share"]]
    county_out.to_csv(OUT / "foreign_born_share_by_county.csv", index=False)

    yr = int(state["year"].max())
    latest = state_out[state_out["year"] == yr].sort_values("foreign_born_share", ascending=False)
    us_share = (latest["foreign_born"].sum() / latest["pop_nativity_total"].sum())
    print(f"[P06] Foreign-born share by state: {len(state_out):,} rows")
    print(f"[P06] Foreign-born share by county: {len(county_out):,} rows")
    print(f"[P06] {yr} US foreign-born share: {us_share:.1%}")
    print(f"[P06] {yr} top 5: {dict(latest.head(5)[['NAME','foreign_born_share']].round(3).values)}")
    print(f"[P06] {yr} bottom 5: {dict(latest.tail(5)[['NAME','foreign_born_share']].round(3).values)}")


if __name__ == "__main__":
    main()
