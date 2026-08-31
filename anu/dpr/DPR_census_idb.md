# DPR — Census International Database / IDB (L14)

**Source**: U.S. Census Bureau International Database (IDB)
**Source URL**: https://api.census.gov/data/timeseries/idb/5year
**Loader**: `L14_census_idb.py`
**Myrdal output**: `data/raw/Census_IDB/census_idb_indicators_long.csv` (55,969 obs)
**API key**: registered Census key in `lib/.census_key`

## Role in Myrdal
**IDB is the UN WPP substitute.** When UN WPP 2024 proved unreachable (CAPTCHA-gated
JWT token, no bulk CSVs), the Census IDB provides the same international demographic
dimension — 227 countries, fertility (TFR, CBR), mortality (CDR), natural increase,
population, and density — with projections to 2100, via a standard Census API call.

## Coverage
- **Geography**: 227 countries (GENC 2-letter codes)
- **Years**: 2000-2024 (historical) + 2030/2040/2050/2060/2080/2100 (projection milestones)
- **Indicators**: TFR, CBR, CDR, NATINCR (natural increase), FPOP/MPOP/POP (population), POP_DENS

## Methodology (source)
IDB is the Census Bureau's international demographic database, built from country
censuses, vital registration, and the Bureau's own projections. Methodologically
parallel to UN WPP (both derive from similar national sources); independent
projection assumptions.

## Transformations (loader)
- IDB 5year returns ~61 rows per country (denormalized by 5-year age group); **deduped
  to one row per country-year** keeping the country-level summary indicators
- Numeric coercion; missing left as missing
- `POP` derived = FPOP + MPOP
- Raw JSON cached per year in `data/raw/Census_IDB/raw/`

## Validation (vs WDI, 2000-2024 overlap)
- 4,717 country-years across 191 countries
- **Median ratio IDB/WDI = 0.9939** — near-identical
- Big-country checks: US 1.000, China 0.999, India 0.971, Nigeria 1.025, Japan 0.994
- 76% within 5% (remainder are small states with revision differences)

## Projection trajectory (IDB world total)
- 2024: 8.06B (vs WDI 8.12B — 0.7% gap)
- 2050: 9.63B (consistent with UN medium variant ~9.7B)
- 2100: 10.52B (within UN medium range 10.3-10.9B)

## Caveats
- Country-level summary only (5-year age-group detail not extracted here — available if needed)
- Projections are scenario-dependent (IDB uses its own assumptions, not UN medium variant)
- IDB TFR for some developed countries occasionally null (US 2024) — use WDI as fallback

## Vintage
IDB as accessed 2026-07-27 (live timeseries endpoint).

---

*Adapted for the public replication package (`anu/`) in the myrdal-web repository. Internal workspace paths were rewritten to package-relative paths; bulk downloads referenced through environment variables are documented in `scripts/README.md`. Public download URLs are given in `series_registry.json` under `source_detail`.*
