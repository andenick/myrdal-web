# DPR — Census ACS 5-Year Full County Panel (L10)

**Source**: U.S. Census Bureau American Community Survey (ACS) 5-Year Detailed Tables
**Source URL**: https://api.census.gov/data/{year}/acs/acs5
**Loader**: `L10_acs5_county.py`
**Myrdal output**: `data/raw/Census_ACS/acs5_county_long.csv` (449,246 obs)
**API key**: registered Census key in `Technical/AnuData/lib/.census_key`
  (free key: https://api.census.gov/data/key_signup.html; set CENSUS_API_KEY)

## Coverage
- **Geography**: all US counties (3,231) + states/DC/PR (52), pulled via `county:*` and `state:*`
- **Vintages**: 2017-2022 (ACS 5-Year)
- **Frequency**: annual (5-year pooled estimates)
- **Indicators**: 23 cells across population, age, sex, race, Hispanic origin, nativity,
  geographical mobility, income, labor force, and housing

## Variables pulled (table_cell → indicator)
- `B01001_001E/002E/026E` total / male / female population
- `B01002_001E` median age
- `B03002_001E/003E/004E/012E` race×Hispanic (white-NH, black-NH, Hispanic)
- `B02001_005E` Asian alone
- `B05002_001E/002E/013E` nativity (total, native-born, foreign-born)
- `B07001_001E/017E/049E/065E/081E` mobility (nonmover, moved within/other county, other state, abroad)
- `B19013_001E` median household income
- `B23025_002E/003E/005E` labor force (pop 16+, in LF, unemployed)
- `B25001_001E` / `B25002_002E` housing units / occupied

## Methodology (source)
ACS 5-Year Detailed Tables are period estimates pooled over 5 years of monthly
samples (~3.5M addresses/year). They are NOT point-in-time counts; the 2018-2022
vintage centers on 2020. Margins of error exist at small geographies (not pulled here).

## Transformations (loader)
- Wide API response → long format (geography × year × indicator × value)
- **Sentinel handling**: Census uses negative sentinels (-666666666 etc.) for special
  meanings; coerced to NaN (missing is missing)
- FIPS zero-padded: state 2-digit + county 3-digit → 5-digit county_fips
- Raw JSON cached per vintage in `data/raw/Census_ACS/raw/`

## Validation
- US 2022 total population (state sum) ≈ 334M (ACS 5-year period estimate — plausible)
- US 2022 foreign-born share = 13.6% (matches published ~13.7%)
- Top foreign-born states CA/NJ/NY/FL/NV; bottom WY/PR/MS/MT/WV — correct geography
- 3,231 counties (complete US coverage incl. independent cities)

## Caveats
- ACS 5-Year = pooled period estimates, not annual point counts
- Margins of error not captured (small counties noisier)
- 2020 reference-year vintage reflects pandemic-era data collection disruptions
- **Supersedes** the ACS baseline panel (L01) for these indicators — not on county coverage (corrected
  2026-07-31: L01 covers 3,231 counties too, and the "330" was a misread FIPS-code column), but because
  L01 carries 2,685 duplicate `(entity, year)` keys with conflicting values and no `vintage` column,
  while this panel has **0 duplicate keys** and an explicit `vintage`

## Vintage
ACS 5-Year vintages 2017 through 2022; raw responses cached with vintage stamps.

---

*Adapted for the public replication package (`anu/`) in the myrdal-web repository. Internal workspace paths were rewritten to package-relative paths; bulk downloads referenced through environment variables are documented in `scripts/README.md`. Public download URLs are given in `series_registry.json` under `source_detail`.*
