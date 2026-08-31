# Myrdal — Anu Replication Package

Public replication package for the population & migration data behind
**population.heterodata.org** (the `myrdal-web` site). Everything here
reproduces the site's 62 published series from public sources only.

## Layout

| Path | What it is |
|---|---|
| `series_registry.json` | Canonical registry: all 62 series, sources, units, construction, scripts |
| `scripts/` | L## loaders (fetch from public sources) → P## processors → V## validators → `build_chopped.py` |
| `dpr/` | Data Provenance Records, one per source family |
| `data/` | Gitignored pipeline output (`raw/` loader output, `processed/` processor output, `final/chopped/` per-series CSVs) |
| `requirements.txt` | Python dependencies |

## Quick start

```bash
cd anu
pip install -r requirements.txt
python scripts/L02_wdi_demographic.py      # example loader (needs the WDI bulk CSV, see below)
python scripts/build_chopped.py            # emit the 62 per-series CSVs
python scripts/V01_schema_validate.py      # schema validation
python scripts/V02_cross_source_reconcile.py  # cross-source checks
```

`data/final/chopped/<SID>/<SID>.csv` is the per-series output that mirrors the
site's download files (one CSV per registered series).

## Inputs that are bulk downloads

Some sources ship as bulk files rather than streaming APIs. Point the pipeline
at your copies via environment variables (defaults live under
`data/raw/_downloads/`):

| Env var | Source | Public download |
|---|---|---|
| `MYRDAL_WDI_CSV` | World Bank WDI bulk CSV | https://databankfiles.worldbank.org/data/download/catalog/WDICSV.zip |
| `MYRDAL_WDI_COUNTRY_CSV` | WDI country metadata (in the same zip) | same zip (`WDICountry.csv`) |
| `MYRDAL_MADDISON_XLSX` | Maddison Project 2023 | https://www.rug.nl/ggdc/historicaldevelopment/maddison/releases/maddison-project-database-2023 |
| `MYRDAL_CLIO_POP_XLSX` / `MYRDAL_CLIO_URB_XLSX` | Clio-Infra population | https://www.clio-infra.eu/ |
| `MYRDAL_WID_PARQUET` | World Inequality Database bulk parquet | https://wid.world/data/ |
| `MYRDAL_ACS_BASELINE_CSV` | ACS 5-Yr detailed-table baseline extract | https://data.census.gov/ |
| `CENSUS_API_KEY` | free key for api.census.gov (L10/L12/L14) | https://api.census.gov/data/key_signup.html |

API-based loaders (L10 ACS 5-Year, L12 PEP, L14 IDB) pull directly from
`api.census.gov` and need only the free Census key. L08 pulls IRS SOI migration
flows from irs.gov. L07 (UN WPP) is shipped for provenance: the 2024 revision
is token-gated — see `dpr/DPR_un_wpp.md` for the honest access story; the site
uses Census IDB (D050-D056) as the projections source instead.

## Series inventory (62)

- **D001-D020** — WDI international demographic backbone (population, fertility,
  mortality, migration, urbanization, age structure)
- **D021-D027** — Long-run history: Clio-Infra (1500-2000), Maddison spines, WID denominators
- **D028-D040** — United States: ACS baseline panel, IRS SOI county/state migration
- **D041-D059** — Full-county ACS 5-Year panel, Census IDB projections to 2100,
  PEP age structure, derived dependency ratios
- **XS001-XS003** — Appendix extracts (cross-sections and single-measure feeds)

See `series_registry.json` for the authoritative per-series contract
(units, coverage, construction, script chain, known issues).

## Honesty notes

- Missing is missing: no value in any shipped file is synthesized, interpolated
  or proxied. Where a source could not be obtained (UN WPP data values), the
  series uses a documented substitute (Census IDB) instead.
- `scripts/build_series_registry.py` re-derives every coverage/geography field
  from the shipped chopped CSVs, so the registry cannot drift from the data.
- Known defects are recorded in the registry (`notes`, `known_issues`), not hidden.
- Emission fidelity: re-running `scripts/build_chopped.py` on the internal inputs
  reproduced all 62 files with exact row counts; 15 of 20 spot-checked files were
  byte-identical to the deployed web-package CSVs. The 5 benign differences:
  D057/D058/D059 keep the source's zero-padded county FIPS codes (the deployed
  files had dropped leading zeros), XS003 differs in the last float digit
  (pandas repr), and XS001's stub note no longer references an internal path.

Generated 2026-08-26. License: see the repository root LICENSE (data licenses are
per-source; see `dpr/` and `series_registry.json` `source_detail.license`).
