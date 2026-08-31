# DPR — US Census ACS Detailed-Table Baseline (L01)

**Series family:** US county/state ACS baseline panel (Myrdal D028-D037)
**Loader:** `scripts/L01_census_acs_baseline.py`
**Output:** `data/raw/Census_Baseline/census_acs_baseline_long.csv`

## Source

- **Name:** US Census Bureau, American Community Survey 5-Year detailed tables
  (staged baseline extract; ~346K rows across 4 ACS extracts)
- **Public URL:** https://data.census.gov/
- **License:** Public domain (US Government)
- **Vintage:** 2015-2022 (ACS5) and 2019-2022 (ACS1), staged 2025-09-29

## Construction method

The loader consolidates the staged ACS detailed-table extracts into one long
format table (`entity, geography_type, state, county, year, value` per
indicator) covering 3,231 counties + 52 states across ten indicators: total
population, median age, race/ethnicity populations (White, Black, Asian,
Hispanic/Latino), median household income, labor force, unemployed, housing
units.

## Known issues (IMPORTANT — read before using D028-D037)

This baseline carries **2,685 duplicate (entity, year) keys, ~all with
conflicting values**, and no `vintage` column disambiguating ACS1 vs ACS5.
It is retained as a **cross-validation reference only**. For analysis use
D041-D048 (the full ACS 5-Year API pull), which carries an explicit `vintage`
column and zero duplicate keys. The shipped registry records this on every
affected series.

## Validation

- V02 cross-checks this baseline against the fresh L10 ACS panel (county-level
  agreement on shared indicators).
- `scripts/build_series_registry.py` counts the duplicate keys from the shipped
  file itself so the defect figure cannot drift.
