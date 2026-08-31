# DPR — UN World Population Prospects (WPP) 2024

**Series family:** Demographic & age-sex population (Myrdal)
**Source:** United Nations, Department of Economic and Social Affairs,
Population Division — *World Population Prospects 2024* (28th revision)
**Vintage:** WPP **2024** revision (released July 2024)
**Loader:** `scripts/L07_un_wpp.py`
**Output dir:** `data/raw/UN_WPP/`

---

## 1. Source & access method

| | |
|---|---|
| API base | `https://population.un.org/dataportalapi/api/v1` |
| Swagger | `https://population.un.org/dataportalapi/index.html` |
| Landing | `https://population.un.org/wpp/` |
| Token form | `https://population.un.org/dataportalapi/token/index.html` |

The WPP 2024 revision **removed the legacy bulk-CSV ZIPs** that prior revisions
hosted at `https://population.un.org/wpp/Download/Standard/CSV/`. That path now
returns HTTP 404 for **every** 2022 *and* 2024 file (verified). The 2024 data is
published exclusively through the **Data Portal API**.

- **Metadata endpoints** (`/indicators`, `/locations`, `/variants`, `/sources`,
  `/topics`, `/metadata/sexes`, `/metadata/ages`) are **OPEN** (no auth). These
  were successfully retrieved and cached in `data/raw/UN_WPP/raw/`.
- **Data endpoints** (`/api/v1/data/...`) require a **free Bearer JWT token**
  (HTTP 401 without it). The token form is protected by a **Cloudflare Turnstile
  challenge + email field**, so it cannot be obtained programmatically; a human
  must request it once (token delivered by email). This is the sole blocker to
  autonomous data-value retrieval.

Genuine effort exhausted (per task): canonical CSV path (404), multiple URL
variants (404), Wayback Machine (no binary ZIP captures), the documented Data
Portal API (data = 401 / token-gated), GitHub mirror search (only partial /
reprocessed extracts such as `jdebacker/Population-Data`, 9 countries for OG
models — not suitable). **No data values were fabricated.**

## 2. Coverage

- **Geography:** 237 countries/areas + aggregates (World, SDG/development
  groups, regions, subregions) = **300 locations** (per `wpp2024_locations.csv`).
- **Time:** estimates **1950–2023**, projections to **2100** (Medium variant,
  API variant id 4 = "Median").
- **Variant:** Medium (id 4). High/Low/prediction-interval bounds available on
  the same API if needed later.

## 3. Target indicators

**`wpp_demographic_indicators_long.csv`** — scalar country-year indicators
(id: name):
19 TFR · 22 IMR · 24 U5MR · 41 female reproductive-age pop · 49 total pop (by
sex) · 50 pop change · 51 rate of change · 52/53 natural change · 54 density ·
55 CBR · 56 NRR · 57 births (by sex) · 58 sex ratio at birth · 59 CDR · 60 deaths
(by sex) · 61 life expectancy at birth · 62/63 prob. of dying · 65 net migration
· 66 net-migration rate · 67 median age · 72 sex ratio · 83/84/85/86 dependency
& potential-support ratios.

**`wpp_population_agesex_long.csv`** — age-sex detail:
46 population by **5-year** age groups & sex · 47 population by **1-year** age
groups & sex. (Sex ids: 1 Male, 2 Female, 3 Both.)

## 4. Units

Native to the source (from `/indicators` metadata `UnitLongLabel`), e.g.:
populations in **thousands**, rates per **1,000 population** (CBR, CDR,
net-migration rate), TFR in **births per woman**, life expectancy in **years**,
ratios as **ratios**. Units are NOT rescaled by the loader — values are passed
through verbatim from the API. (Confirm exact `UnitShortLabel` per indicator once
the first real data sample is retrieved.)

## 5. Output schema (long format)

```
country_name, country_code, iso3, year, variant, sex[, age_group],
indicator_id, indicator_name, value
```

Missing values are dropped (no interpolation, no fill-forward).

## 6. Methodology notes

- Medium variant is the UN probabilistic median projection; 1950–2023 are
  estimates, 2024–2100 projections.
- The API returns pipe-delimited CSV (`sep =|`); the loader skips the `sep =|`
  header line and parses with `sep="|"`.
- Filter-param grammar (`variants=/sexes=/ages=`) follows the Swagger spec;
  column-name mapping in the parser is defensive and should be re-verified
  against a real retrieved sample once a token is supplied.

## 7. Gaps & next steps

- **Data values not yet populated** — pending a free API token (see §1).
- To complete: request token at the URL above, then either
  `set WPP_API_TOKEN=<jwt>` or write it to `data/raw/UN_WPP/raw/_TOKEN.txt`, and
  re-run `python scripts/L07_un_wpp.py` (idempotent).
- If a token is unobtainable, an acceptable fallback is WPP **2022** — but the
  2022 bulk CSVs are also removed from the live site (404), so a token is
  required for either revision via this API.

---

*Adapted for the public replication package (`anu/`) in the myrdal-web repository. Internal workspace paths were rewritten to package-relative paths; bulk downloads referenced through environment variables are documented in `scripts/README.md`. Public download URLs are given in `series_registry.json` under `source_detail`.*
