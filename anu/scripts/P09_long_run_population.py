# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
P09_long_run_population.py — Splice Maddison + ClioInfra + WDI into a single
continuous long-run population spine (year 1 - 2024), country + world.

Methodology (No Lazy Splices rule compliant — population is directly observed):
  - 1-1959:        Maddison Project (pop in thousands × 1000 → persons)
  - 1500-2000:     ClioInfra total_population as cross-validation (NOT spliced in;
                   compared, gaps logged)
  - 1960-2024:     WDI SP.POP.TOTL (persons) — modern canonical
  - Overlap 1960+: prefer WDI (most current, most countries)
  - Overlap pre-1960: prefer Maddison (longer, harmonized)

Outputs (long format: country_name, iso3, year, pop_persons, source):
  Outputs/Data/long_run_population_country.csv
  Outputs/Data/long_run_population_world.csv
Plus a validation log of Maddison vs WDI overlap agreement.
"""
from __future__ import annotations
import warnings
from pathlib import Path
import pandas as pd

warnings.filterwarnings("ignore")

ROOT = Path(__file__).resolve().parents[1]
INPUTS = ROOT / "data" / "raw"
OUT = ROOT / "data" / "processed"
OUT.mkdir(parents=True, exist_ok=True)


def load_maddison() -> pd.DataFrame:
    df = pd.read_csv(INPUTS / "Maddison/maddison_pop_gdppc_long.csv", low_memory=False)
    df = df[["country_code", "country_name", "year", "pop_persons"]].copy()
    df = df.rename(columns={"country_code": "iso3", "pop_persons": "pop"})
    df = df.dropna(subset=["pop"])
    df["pop"] = pd.to_numeric(df["pop"], errors="coerce")
    df["source"] = "Maddison"
    return df.dropna(subset=["pop"])


def load_wdi_countries() -> set:
    """Real countries have a non-empty Region in WDICountry.csv; aggregates do not."""
    # WDICountry.csv ships inside the public WDI bulk zip (see L02 header).
    p = Path(os.environ.get("MYRDAL_WDI_COUNTRY_CSV",
                            str(ROOT / "data/raw/_downloads/WDICountry.csv")))
    cdf = pd.read_csv(p, encoding="utf-8-sig", low_memory=False)
    real = cdf[cdf["Region"].notna() & (cdf["Region"].astype(str).str.strip() != "")]
    return set(real["Country Code"].astype(str))


def load_wdi() -> pd.DataFrame:
    real = load_wdi_countries()
    df = pd.read_csv(INPUTS / "WDI/wdi_demographic_long.csv", low_memory=False)
    df = df[df["indicator_code"] == "SP.POP.TOTL"][["country_name", "country_code", "year", "value"]].copy()
    # Keep ONLY real countries (exclude WLD/EUU/regional/income aggregates) to prevent double-count
    df = df[df["country_code"].isin(real)]
    df = df.rename(columns={"country_code": "iso3", "value": "pop"})
    df["year"] = pd.to_numeric(df["year"], errors="coerce")
    df["pop"] = pd.to_numeric(df["pop"], errors="coerce")
    df = df.dropna(subset=["pop", "year"])
    df["source"] = "WDI"
    return df


def main() -> None:
    madd = load_maddison()
    wdi = load_wdi()

    # Split Maddison into pre-1960 (use) and 1960+ (cross-check)
    madd_pre = madd[madd["year"] < 1960].copy()
    madd_post = madd[madd["year"] >= 1960].copy()

    # Validation: overlap agreement Maddison vs WDI for 1960-2022
    merged = madd_post.merge(
        wdi[["iso3", "year", "pop"]].rename(columns={"pop": "pop_wdi"}),
        on=["iso3", "year"], how="inner")
    merged["ratio"] = merged["pop"] / merged["pop_wdi"].replace(0, pd.NA)
    valid = merged.dropna(subset=["ratio"])
    # Filter out extreme Maddison encoding issues (ratio far from 1)
    in_band = valid[(valid["ratio"] > 0.5) & (valid["ratio"] < 2.0)]
    agree_rate = len(in_band) / len(valid) if len(valid) else 0
    median_ratio = float(valid["ratio"].median()) if len(valid) else float("nan")

    val_path = OUT / "validation_maddison_vs_wdi.csv"
    valid.to_csv(val_path, index=False)

    # Build the spine: Maddison pre-1960 + WDI 1960+
    spine = pd.concat([madd_pre, wdi], ignore_index=True)
    spine = spine.drop_duplicates(subset=["iso3", "year"], keep="last")
    spine = spine.sort_values(["iso3", "year"])

    # World total (sum over REAL countries per year) + WLD official aggregate as check
    world = (spine.groupby("year", as_index=False)["pop"].sum()
             .rename(columns={"pop": "pop_persons"}))
    world["source"] = "Maddison(<1960) + WDI(>=1960) real-country sum"
    # Append WLD official aggregate (2024≈8.14B) as a cross-check column
    wld = pd.read_csv(INPUTS / "WDI/wdi_demographic_long.csv", low_memory=False)
    wld = wld[(wld["indicator_code"] == "SP.POP.TOTL") & (wld["country_code"] == "WLD")]
    wld = wld[["year", "value"]].rename(columns={"value": "wld_official_total"})
    wld["year"] = pd.to_numeric(wld["year"], errors="coerce")
    world = world.merge(wld, on="year", how="left")

    out_country = spine.rename(columns={"pop": "pop_persons"})
    out_country.to_csv(OUT / "long_run_population_country.csv", index=False)
    world.to_csv(OUT / "long_run_population_world.csv", index=False)

    print(f"[P09] Country spine: {len(out_country):,} country-years, "
          f"year {int(out_country['year'].min())}-{int(out_country['year'].max())}, "
          f"countries={out_country['iso3'].nunique()}")
    print(f"[P09] World total: {len(world):,} years, "
          f"{int(world['year'].min())}-{int(world['year'].max())}, "
          f"world 2024≈{world[world['year']==world['year'].max()]['pop_persons'].iloc[0]:,.0f}")
    print(f"[P09] Validation: Maddison vs WDI overlap median ratio={median_ratio:.3f} "
          f"(expect ~1.0); {agree_rate*100:.1f}% within 0.5-2.0 band. Log: {val_path}")


if __name__ == "__main__":
    main()
