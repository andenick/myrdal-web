# DPR — Census PEP County Age Structure (L12)

**Series family:** US county age bands for dependency ratios (Myrdal D057,
D058, D059)
**Loader:** `scripts/L12_pep_county.py`
**Processor:** `scripts/P02_dependency_ratios.py`

## Source

- **Name:** US Census Bureau, Population Estimates Program (PEP),
  Characteristics (age) Vintage 2023 — `api.census.gov/data/2023/pep/charv`
- **Public URL:** https://api.census.gov/data/2023/pep/charv.html
- **License:** Public domain (US Government)
- **API key:** free (https://api.census.gov/data/key_signup.html)

## Construction method

L12 pulls the dependency-relevant age bands for all counties with SEX=0
(both) and HISP=0 (all Hispanic origin):

- `0000` total, `0401` under-5, `0509` 5-9, `1014` 10-14 -> under-15 bucket
- `6599` 65+ -> elderly bucket
- working 15-64 is derived downstream as total - under15 - 65+

P02 computes per-county youth / old-age / total dependency ratios and ships
them WITH their component columns so the ratio can be recomputed rather than
trusted. D058 and D059 are two named measures of ONE shipped file — their CSVs
are identical by design; select `value_column` per the registry.

## Known issues

One vintage (2023): the age bands are a point-in-time cross-section keyed by
county, not a time series; the registry records `coverage_years [2023, 2023]`.

## Validation

V01 schema-validates the long table; the registry re-derives row counts and
geography coverage from the shipped file.
