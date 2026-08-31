# Reproducing Myrdal Data

Run order mirrors the internal pipeline. Each script is idempotent and
resolves all paths relative to `anu/` (this package root), so you can run
from any working directory.

## Stage 1 — loaders (L##): public sources -> data/raw/

| Script | Source | Needs |
|---|---|---|
| `L01_census_acs_baseline.py` | ACS 5-Yr detailed tables (staged baseline CSV) | `MYRDAL_ACS_BASELINE_CSV` |
| `L02_wdi_demographic.py` | World Bank WDI bulk CSV | `MYRDAL_WDI_CSV` |
| `L03_clioinfra_historical.py` | Clio-Infra xlsx | `MYRDAL_CLIO_POP_XLSX`, `MYRDAL_CLIO_URB_XLSX` |
| `L04_maddison.py` | Maddison Project 2023 xlsx | `MYRDAL_MADDISON_XLSX` |
| `L05_wid_population.py` | WID bulk parquet | `MYRDAL_WID_PARQUET` |
| `L07_un_wpp.py` | UN WPP 2024 API | `WPP_API_TOKEN` (provenance only — see DPR) |
| `L08_irs_soi_migration.py` | IRS SOI county-to-county flows | none (direct download) |
| `L10_acs5_county.py` | Census ACS 5-Year API | `CENSUS_API_KEY` |
| `L12_pep_county.py` | Census PEP API | `CENSUS_API_KEY` |
| `L14_census_idb.py` | Census IDB API | `CENSUS_API_KEY` |

## Stage 2 — processors (P##): data/raw/ -> data/processed/

`P02` dependency ratios · `P03` demographic transition · `P04` migration
matrices · `P05` age-sex pyramids · `P06` nativity · `P09` long-run population
spine (Maddison<1960 + WDI>=1960).

## Stage 3 — output (build_chopped.py): -> data/final/chopped/

`build_chopped.py` emits all 62 registered per-series CSVs plus
`data_dictionary.csv`. `build_series_registry.py` re-derives the registry's
coverage/geography fields from the emitted files.

## Stage 4 — validators

`V01_schema_validate.py` (schema) · `V02_cross_source_reconcile.py`
(Maddison↔WDI, IDB↔WDI, SOI↔ACS, Robin-baseline↔fresh-ACS agreement checks).

## API keys

Only the Census key (free: https://api.census.gov/data/key_signup.html) and —
for L07 only — a UN WPP token are credentials; every other source is a public
bulk download. Keys are read from environment variables, never stored in git.
