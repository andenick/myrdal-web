# DPR — World Bank WDI Demographic Indicators (L02)

**Source**: World Bank World Development Indicators (WDI), 2025-10-10 vintage
**Source URL**: https://datatopics.worldbank.org/world-development-indicators/
**Robin location**: `the staged public source file (see scripts/README.md) WDICSV.csv`
**Loader**: `L02_wdi_demographic.py`
**Myrdal output**: `data/raw/WDI/wdi_demographic_long.csv` (1,560,580 obs)

## Coverage
- **Geography**: 266 countries/economies (incl. aggregates; aggregates excluded from
  country-panel splices via `WDICountry.csv` Region filter)
- **Years**: 1960-2024
- **Frequency**: annual

## Methodology (source)
WDI compiles demographic data primarily from the UN Population Division (World
Population Prospects), supplemented by national statistical offices. Population,
fertility, and mortality series are UN WPP-sourced; migration from UN/DESA.

## Indicators captured (121)
- `SP.POP.*` — population totals, age structure (0-14, 15-64, 65+), growth, sex
- `SP.DYN.*` — fertility (TFR), birth/death rates, life expectancy, mortality
- `SM.POP.*` — net migration, migrant stock, refugees
- `EN.URB.*` — urbanization (urban share, agglomerations)
- Selective `SH.DYN.MORT*`, `SH.STA.*` — mortality inputs to demographic transition

## Transformations (loader)
- Wide format (Country × Indicator × Year) → **long format** (country, indicator, year, value)
- Blank string cells → dropped (missing is missing)
- No unit conversion; values preserved as-sourced
- Indicator metadata sidecar: `wdi_demographic_indicators.csv`

## Units (per indicator; match series_registry)
persons, percent, ratio, births_per_woman, years, per_1000

## Gaps
- Not all indicators available for all countries/years (esp. pre-1960, small states)
- `SP.POP.65UP.TO.ZS` (65+ share) uses `.TO.` infix, not `.ZS` — code-specific

## Validation
- Cross-validated against Maddison (1960-2022 overlap): **median ratio 0.997**, 99.9%
  within 0.5-2.0 band — sources reconcile near-perfectly (see P09 output).
- World total 2024 (real-country sum) = 8.12B vs WLD official aggregate 8.14B (0.2% gap).

## Vintage
2025-10-10 WDI release (Robin acquisition stamp).

---

*Adapted for the public replication package (`anu/`) in the myrdal-web repository. Internal workspace paths were rewritten to package-relative paths; bulk downloads referenced through environment variables are documented in `scripts/README.md`. Public download URLs are given in `series_registry.json` under `source_detail`.*
