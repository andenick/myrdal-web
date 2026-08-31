# DPR — World Inequality Database Population (L05)

**Series family:** WID population denominators (Myrdal D025, D026, D027)
**Loader:** `scripts/L05_wid_population.py`
**Output:** `data/raw/WID/wid_population_long.csv`

## Source

- **Name:** World Inequality Database (WID.world), bulk data extract
- **Public URL:** https://wid.world/data/ (Data Repository)
- **License:** CC BY
- **Vintage:** staged 2026-07-06 (142.9M rows in the full bulk parquet)

## Construction method

The loader filters the WID bulk parquet to the population variables (row-group
streaming — the full 142M rows are never loaded) and emits one long table with
a `series` column:

- `npopuli999` -> `total_population` (income concept)
- `npopulf999` -> `female_population`
- `npopulm999` -> `male_population`

`'999'` is WID's all/total percentile code.

## Transformations applied

Filter + rename only. No unit conversion (persons), no imputation.

## Known issues

Coverage begins 1800 for a subset of countries; earlier years are absent by
source, not by omission.

## Validation

D025-D027 coverage/row counts are re-derived from the shipped chopped files;
V02 does not cross WID against WDI (different concepts), but D025 totals are
sanity-checked against WDI `SP.POP.TOTL` in the build notes.
