# DPR — Clio-Infra + Maddison Long-Run Population (L03/L04)

**Series family:** Long-run historical population and GDP per capita
(Myrdal D021, D022, D023, D024, D001)
**Loaders:** `scripts/L03_clioinfra_historical.py`, `scripts/L04_maddison.py`
**Processor:** `scripts/P09_long_run_population.py` (the splice)

## Sources

| | Clio-Infra | Maddison Project 2023 |
|---|---|---|
| URL | https://www.clio-infra.eu/ | https://www.rug.nl/ggdc/historicaldevelopment/maddison/releases/maddison-project-database-2023 |
| License | Free for academic use | CC BY 4.0 |
| Vintage | staged 2025-10-09 | MPD2023, staged 2025-10-09 |
| Coverage | total + urban population, 1500-2000, broad country set | population (THOUSANDS) + real GDP per capita (2011 USD), ~1500-2022, ~170 countries |
| Sheet | "Data Long Format" (ccode, country.name, year, value) | "Full data" (countrycode, country, region, year, gdppc, pop) |

## Construction method

- **L03** reshapes both Clio-Infra workbooks into one long table with a `series`
  column (`total_population` / `urban_population`). Faithful replication;
  missing is missing.
- **L04** extracts `countrycode, country, year, gdppc, pop` from the "Full data"
  sheet. `pop` is in THOUSANDS in MPD2023; `pop_persons = pop * 1000` is derived
  and documented per series.
- **P09** builds the long-run spine (D023/D001): Maddison population for years
  < 1960, WDI `SP.POP.TOTL` (real countries only, aggregates excluded to
  prevent double-count) for years >= 1960, with a `source` column marking each
  row's origin. The world total (D001) joins the WDI `WLD` official total as a
  second measure.

## Transformations applied

- Unit conversion: Maddison pop thousands -> persons (x1000), documented.
- Splice rule: strictly source-labeled; no interpolation, no smoothing.
- WDI aggregate exclusion via `WDICountry.csv` Region filter (fixes an
  87.9B-vs-8.12B world double-count found during the build).

## Validation

- V02 computes the Maddison-vs-WDI overlap ratio (`validation_maddison_vs_wdi.csv`).
- D023/D001 coverage is re-derived from the shipped chopped files.
