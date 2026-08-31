# DPR — IRS SOI County-to-County Migration Data

## Source

**Publisher:** IRS Statistics of Income (SOI) Division
**Landing page:** https://www.irs.gov/statistics/soi-tax-stats-migration-data-downloads
**County files page:** https://www.irs.gov/statistics/soi-tax-stats-county-to-county-migration-data-files
**Users Guide:** https://www.irs.gov/statistics/soi-tax-stats-migration-data-user-guide
**Direct CSV URL pattern:** `https://www.irs.gov/pub/irs-soi/county{inflow|outflow}YYZZ.csv`
  where `YYZZ` = two-digit start and end filing years (e.g. `1819` = 2018→2019)
**Downloaded:** 2026-07-27. All 10 files HTTP 200.

## Coverage Obtained

| Filing year pair | Files | Outflow summary rows | Flow pairs |
|---|---|---|---|
| 2018-2019 | inflow + outflow CSV | 15,571 | 47,974 |
| 2019-2020 | inflow + outflow CSV | 15,556 | 51,445 |
| 2020-2021 | inflow + outflow CSV | 15,542 | 53,715 |
| 2021-2022 | inflow + outflow CSV | 15,580 | 54,522 |
| 2022-2023 | inflow + outflow CSV | 15,880 | 53,614 |

**3,153 unique county FIPS** (counties + county-equivalents; includes VA independent cities,
AK boroughs/census areas, DC, and territories-coded-as-states).

## Format Decision: CSV (not ASCII .dat)

The IRS publishes each year in two formats:
1. **Generic ASCII (.dat)** — fixed-width, requires a record layout to parse
2. **CSV (.csv)** — comma-separated with header row

**Decision: CSV.** All 5 year-pairs have CSV files available. CSV includes a header row
(`y1_statefips,y1_countyfips,y2_statefips,y2_countyfips,y2_state,y2_countyname,n1,n2,agi`)
eliminating the need for a fixed-width record layout. The ASCII `.dat` files are only
needed for the pre-CSV years (discussed in the full-range plan below).

## Outputs

| File | Rows | Description |
|---|---|---|
| `irs_soi_county_inflow_long.csv` | 78,047 | Per-county inflow summary (who moved IN) |
| `irs_soi_county_outflow_long.csv` | 78,129 | Per-county outflow summary (who moved OUT) |
| `irs_soi_county_to_county_long.csv` | 261,270 | Origin→destination domestic flow matrix |

All in `the package root`. Raw CSVs in `data/raw/IRS_SOI/raw/`.

### Column Schemas

**Inflow / Outflow summary** (`county_fips, county_name, year, flow_type, n1_returns, n2_exemptions, agi_thousands`):
- `county_fips`: 5-digit zero-padded FIPS string (e.g. `"01001"`)
- `flow_type`: one of `{inflow|outflow}_{total|total_us|same_state|different_state|foreign}` or `non_migrants`
- `n1_returns`: number of matching tax returns (household proxy)
- `n2_exemptions`: number of exemptions on those returns (**≈ persons proxy**)
- `agi_thousands`: total adjusted gross income in **thousands of dollars**

**Flow matrix** (`origin_fips, dest_fips, dest_name, year, n1_returns, n2_exemptions, agi_thousands`):
- Domestic county-to-county flows only (both origin and dest are real US counties, FIPS state ≤ 56)
- Excludes summary rows, non-migrants, and foreign/other flows (captured in the summary files)

## Critical Caveat: Returns-Based, NOT Person-Based

IRS SOI migration data are derived from **year-to-year address changes on individual income
tax returns (Form 1040)**. They are matched by SSN between consecutive filing years. This means:

1. **Excludes non-filers:** Lower-income households below filing thresholds, some elderly
   on Social Security only, and undocumented immigrants are underrepresented or absent.
2. **n1 = returns (household proxy):** Each return ≈ one tax-filing unit (household), not
   one person.
3. **n2 = exemptions (persons proxy):** The number of personal exemptions claimed on the
   return approximates the number of persons in the household. *Caveat:* the 2017 TCJA
   eliminated the personal exemption (set to $0 after 2017), but the IRS continued to
   count exemptions for migration-matching purposes — the n2 field remains populated.
4. **agi in thousands:** Total adjusted gross income of the moving returns, in $1,000s.
5. **Suppression:** Cells with very few returns are suppressed by the IRS to protect
   taxpayer confidentiality. Inflow and outflow files may show slightly different values
   for the same county pair due to differential suppression rules (inflow is computed from
   the destination county's perspective, outflow from the origin's).

This is the **gold-standard US internal-migration dataset** but is not a census of persons.

## Data Quality Notes

### FIPS Zero-Padding Inconsistency (IMPORTANT)
IRS files are internally inconsistent across years:
- **2018-2019, 2019-2020, 2022-2023:** FIPS are zero-padded strings (`01,001,96,000`)
- **2020-2021, 2021-2022:** FIPS are bare integers (`1,1,96,0`)

The loader normalizes ALL FIPS to zero-padded form (state → 2 digits, county → 3 digits)
so that county FIPS join correctly across years and summary codes (96/97/98) match
consistently. Without this normalization, 2020-2021 and 2021-2022 data would be silently
mishandled.

### Encoding
Some IRS files contain Latin-1/CP1252 characters (e.g. "Doña Ana County", 0xF1 = ñ).
The loader reads all raw files with `encoding="latin-1"`.

### Inflow ≠ Outflow for Same Pair
Due to IRS suppression rules, the inflow and outflow files report slightly different
n1/n2/agi values for the same county pair. The flow matrix uses the **outflow** file
(origin perspective). This asymmetry is an inherent property of the source data, not a bug.

## Full-Range Plan: 1991-2023 (32 Filing-Year Pairs)

The IRS has published migration data since 1991-1992. The CSV format is available for
**2004-2005 through 2022-2023** (19 year-pairs). Pre-2004 years (1991-1992 through
2003-2004) are available only as fixed-width ASCII `.dat` files requiring a record layout.

**Phase 2 (CSV extension, straightforward):**
- Download CSV files for 2004-2005 through 2017-2018 (14 additional year-pairs)
- URL pattern: `https://www.irs.gov/pub/irs-soi/county{inflow|outflow}YYZZ.csv`
- Same parser handles them (with FIPS normalization + latin-1 encoding)
- Adds 14 years to the current 5-year subset

**Phase 3 (ASCII .dat extension, requires record-layout parsing):**
- Download ASCII `.dat` files for 1991-1992 through 2003-2004 (13 year-pairs)
- Requires fixed-width record layout from:
  https://www.irs.gov/statistics/soi-tax-stats-county-to-county-record-layouts-dat-files
- Record layouts changed over time (pre-2005 vs post-2005) — each era needs its own layout
- Estimated effort: 1-2 days of careful parsing + validation

**Phase 4 (validation):**
- Cross-check against published IRS state-level totals
- Verify county counts match Census county universe per year
- Flag any years with anomalous FIPS universes (county formations/dissolutions)

## Loader

`scripts/L08_irs_soi_migration.py` — reads from `data/raw/IRS_SOI/raw/`,
writes 3 output CSVs. Runnable, idempotent (checksum-stable across re-runs), uses pathlib
+ forward slashes throughout. No synthetic data.

---

*Adapted for the public replication package (`anu/`) in the myrdal-web repository. Internal workspace paths were rewritten to package-relative paths; bulk downloads referenced through environment variables are documented in `scripts/README.md`. Public download URLs are given in `series_registry.json` under `source_detail`.*
