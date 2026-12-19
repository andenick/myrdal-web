# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
L07_un_wpp.py — UN World Population Prospects (WPP) 2024 revision
==================================================================
Extract demographic & age-sex population series from the official UN
Population Division **Data Portal API** into Myrdal long-format CSVs.

SOURCE (vintage = WPP 2024, 28th revision):
  API base : https://population.un.org/dataportalapi/api/v1
  Swagger  : https://population.un.org/dataportalapi/index.html
  Landing  : https://population.un.org/wpp/
  Coverage : 237 countries/areas (+ aggregates) x 1950-2100, Medium variant

>>> IMPORTANT — VINTAGE / ACCESS NOTE (read before running) <<<
  The WPP 2024 revision REMOVED the legacy bulk-CSV ZIPs that prior revisions
  hosted at https://population.un.org/wpp/Download/Standard/CSV/ (that path now
  returns HTTP 404 for every 2022 *and* 2024 file). The 2024 data is published
  exclusively through the Data Portal API. The DATA endpoints
  (/api/v1/data/...) require a **free Bearer JWT token**; the token form
  (https://population.un.org/dataportalapi/token/index.html) is protected by a
  Cloudflare Turnstile challenge and an email field, so it cannot be obtained
  programmatically — a human must request it once. The METADATA endpoints
  (/indicators, /locations, /variants, /sources, /metadata/...) are OPEN and are
  always fetched successfully by this loader (see Inputs/UN_WPP/raw/).

  To obtain data values:
    1. Open https://population.un.org/dataportalapi/token/index.html in a browser
    2. Complete the (CAPTCHA + email) form -> you receive a JWT by email
    3. Provide it to this loader via either:
         env var:   set WPP_API_TOKEN=<your_jwt>
         or file:   Inputs/UN_WPP/raw/_TOKEN.txt   (one line, the raw JWT)

OUTPUTS (long format; columns per the Myrdal site spec):
  Inputs/UN_WPP/wpp_demographic_indicators_long.csv
      country_name, country_code, iso3, year, variant, sex,
      indicator_id, indicator_name, value
  Inputs/UN_WPP/wpp_population_agesex_long.csv
      country_name, country_code, iso3, year, variant, sex, age_group,
      indicator_id, indicator_name, value

RULES: No synthetic / placeholder / approximated data. Missing is missing.
       Every value traces to the UN WPP 2024 source. Idempotent: reads from
       local raw cache, re-fetches only missing artifacts.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

# --- Paths (pathlib — never backslash-concatenate; Windows escape-safe) ---
ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "data" / "raw" / "UN_WPP"
RAW_DIR = OUT_DIR / "raw"
OUT_DIR.mkdir(parents=True, exist_ok=True)
RAW_DIR.mkdir(parents=True, exist_ok=True)

OUT_DEMOG = OUT_DIR / "wpp_demographic_indicators_long.csv"
OUT_AGESEX = OUT_DIR / "wpp_population_agesex_long.csv"

# --- Source constants ---
API_BASE = "https://population.un.org/dataportalapi/api/v1"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
      "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36")
WPP_REVISION = "2024"          # 28th revision
VARIANT_MEDIUM = 4            # API label "Median" == WPP "Medium" projection
START_YEAR, END_YEAR = 1950, 2100

# Dimension codes (verified via open /metadata/sexes endpoint)
SEX_BOTH, SEX_MALE, SEX_FEMALE = 3, 1, 2

# --- Target indicator sets (verified via open /indicators endpoint) ---
# Scalar demographic indicators -> wpp_demographic_indicators_long.csv
DEMOG_INDICATORS = {
    19: "Total fertility rate",
    22: "Infant mortality rate (IMR)",
    24: "Under-five mortality rate (U5MR)",
    41: "Female population of reproductive age (15-49)",
    49: "Total population by sex",
    50: "Population change",
    51: "Rate of population change",
    52: "Natural change of population",
    53: "Crude rate of natural change of population",
    54: "Population density",
    55: "Crude birth rate",
    56: "Net Reproduction Rate",
    57: "Total births by sex",
    58: "Sex ratio at birth",
    59: "Crude death rate",
    60: "Total deaths by sex",
    61: "Life expectancy at birth",
    62: "Probability of dying 15-50 (35q15)",
    63: "Probability of dying 15-60 (45q15)",
    65: "Total net-migration",
    66: "Crude rate of net migration",
    67: "Median age of population",
    72: "Sex ratio of the total population",
    83: "Child dependency ratio",
    84: "Old-age dependency ratio",
    85: "Potential support ratio",
    86: "Total dependency ratio",
}

# Age-sex detail indicators -> wpp_population_agesex_long.csv
AGESEX_INDICATORS = {
    46: "Population by 5-year age groups and sex",
    47: "Population by 1-year age groups and sex",
}

# --- Open metadata endpoints (no token required) ---
METADATA_ENDPOINTS = {
    "wpp2024_indicators.csv": f"{API_BASE}/indicators/?format=csv",
    "wpp2024_locations.csv":  f"{API_BASE}/locations/?format=csv",
    "wpp2024_sources.csv":    f"{API_BASE}/sources/?format=csv",
    "wpp2024_topics.csv":     f"{API_BASE}/topics/?format=csv",
    "wpp2024_variants.json":  f"{API_BASE}/dimensions/variants",
}


# ============================================================================
# HTTP helpers
# ============================================================================
def _http_get(url: str, token: str | None = None,
              timeout: int = 90, retries: int = 3) -> tuple[int, bytes]:
    """GET with retry. Returns (status_code, body_bytes). Never raises."""
    headers = {"User-Agent": UA, "Accept": "*/*"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    last_err = ""
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return int(resp.status), resp.read()
        except urllib.error.HTTPError as e:
            # 4xx (incl. 401 Unauthorized) are definitive — do not retry
            return int(e.code), (e.read() or b"")
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            last_err = str(e)
            time.sleep(2 * attempt)        # transient -> linear backoff
    print(f"  ! GET failed after {retries} retries: {url} ({last_err})",
          file=sys.stderr)
    return 0, b""


def load_token() -> str | None:
    """Read Bearer JWT from env WPP_API_TOKEN or raw/_TOKEN.txt."""
    tok = os.environ.get("WPP_API_TOKEN", "").strip()
    if tok:
        return tok
    tok_file = RAW_DIR / "_TOKEN.txt"
    if tok_file.exists():
        return tok_file.read_text(encoding="utf-8").strip() or None
    return None


# ============================================================================
# Phase 1 — metadata (always works; token-independent)
# ============================================================================
def fetch_metadata(force: bool = False) -> int:
    """Download the open metadata sidecars into raw/. Returns files written."""
    written = 0
    for name, url in METADATA_ENDPOINTS.items():
        dest = RAW_DIR / name
        if dest.exists() and not force:
            continue
        status, body = _http_get(url)
        if status == 200 and body:
            dest.write_bytes(body)
            print(f"  [meta] {name:<28} {len(body):>8,} bytes  ({status})")
            written += 1
        else:
            print(f"  [meta] {name:<28} FAILED ({status})", file=sys.stderr)
    return written


def load_locations() -> list[dict]:
    """Parse wpp2024_locations.csv -> [{Id, Name, Iso3, Iso2, ...}]."""
    path = RAW_DIR / "wpp2024_locations.csv"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        next(f)                       # skip the 'sep =|' line
        return list(csv.DictReader(f, delimiter="|"))


# ============================================================================
# Phase 2 — data values (REQUIRES token; idempotent via cache)
# ============================================================================
def _data_url(indicator_id: int, locations_csv: str,
              sexes_csv: str, ages_csv: str | None) -> str:
    """Build the documented data endpoint URL (Medium variant, full range)."""
    # Swagger: /api/v1/data/indicators/{indicators}/locations/{locations}
    #          /start/{startYear}/end/{endYear}
    path = (f"/data/indicators/{indicator_id}/locations/{locations_csv}"
            f"/start/{START_YEAR}/end/{END_YEAR}")
    params = {"format": "csv", "variants": str(VARIANT_MEDIUM),
              "sexes": sexes_csv}
    if ages_csv:
        params["ages"] = ages_csv
    return f"{API_BASE}{path}?{urllib.parse.urlencode(params)}"


def fetch_indicator_data(indicator_id: int, locations: list[dict],
                         token: str, sexes_csv: str,
                         ages_csv: str | None = None) -> Path | None:
    """
    Fetch one indicator x all locations (Medium variant, 1950-2100) and cache
    the pipe-delimited CSV. Returns the cached path, or None on auth failure.
    NOTE: the exact filter-param grammar (variants=/sexes=/ages=) follows the
    Swagger spec; re-verify column names once a token yields a real sample.
    """
    suffix = f"_ages_{ages_csv}" if ages_csv else ""
    cache = RAW_DIR / f"data_ind{indicator_id}{suffix}.csv"
    if cache.exists():                 # idempotent: never re-fetch cached data
        return cache

    loc_csv = ",".join(loc["Id"] for loc in locations)   # 300 ids ~1.2KB url
    url = _data_url(indicator_id, loc_csv, sexes_csv, ages_csv)
    status, body = _http_get(url, token=token)
    if status == 401:
        print(f"  [data] ind {indicator_id}: HTTP 401 — token rejected/expired.",
              file=sys.stderr)
        return None
    if status == 404:
        print(f"  [data] ind {indicator_id}: HTTP 404 — check filter-param "
              f"syntax (see DPR). URL: {url}", file=sys.stderr)
        return None
    if status != 200 or not body:
        print(f"  [data] ind {indicator_id}: HTTP {status} (no token?)",
              file=sys.stderr)
        return None
    cache.write_bytes(body)
    print(f"  [data] ind {indicator_id:>3}  {len(body):>10,} bytes cached")
    return cache


# ============================================================================
# Phase 3 — parse pipe-CSV -> long format  (pandas)
# ============================================================================
def _read_pipe_csv(path: Path):
    """Read an API pipe-delimited CSV (first line is 'sep =|')."""
    import pandas as pd
    return pd.read_csv(path, sep="|", skiprows=1, encoding="utf-8",
                       low_memory=False)


def _pick(df, *candidates):
    """Return the first present column from candidates (case-insensitive)."""
    lower = {c.lower(): c for c in df.columns}
    for cand in candidates:
        if cand.lower() in lower:
            return lower[cand.lower()]
    return None


def parse_demographic_indicators(locations: list[dict]) -> int:
    """
    Build wpp_demographic_indicators_long.csv from cached scalar-indicator data.
    Columns: country_name, country_code, iso3, year, variant, sex,
             indicator_id, indicator_name, value
    """
    import pandas as pd
    loc_map = {str(l["Id"]): l for l in locations}
    out_rows = []
    for ind_id, ind_name in DEMOG_INDICATORS.items():
        cache = RAW_DIR / f"data_ind{ind_id}.csv"
        if not cache.exists():
            continue
        df = _read_pipe_csv(cache)
        loc_col = _pick(df, "LocationId", "locationid", "locid")
        year_col = _pick(df, "TimeLabel", "Year", "TimeMidPeriod", "year", "time")
        val_col = _pick(df, "Value", "value")
        sex_col = _pick(df, "SexId", "sexid")
        if not (loc_col and year_col and val_col):
            print(f"  [parse] ind {ind_id}: could not locate required columns "
                  f"({list(df.columns)})", file=sys.stderr)
            continue
        for _, r in df.iterrows():
            loc = loc_map.get(str(r[loc_col]))
            if loc is None:
                continue
            val = r[val_col]
            try:
                fv = float(val)
            except (TypeError, ValueError):
                continue                        # missing is missing
            sex_name = ""
            if sex_col and str(r[sex_col]).strip() in ("1", "2", "3"):
                sex_name = {"1": "Male", "2": "Female", "3": "Both"}[str(r[sex_col]).strip()]
            out_rows.append({
                "country_name": loc["Name"],
                "country_code": loc["Id"],
                "iso3": loc.get("Iso3", ""),
                "year": r[year_col],
                "variant": "Medium",
                "sex": sex_name,
                "indicator_id": ind_id,
                "indicator_name": ind_name,
                "value": fv,
            })
    if not out_rows:
        return -1
    cols = ["country_name", "country_code", "iso3", "year", "variant", "sex",
            "indicator_id", "indicator_name", "value"]
    pd.DataFrame(out_rows, columns=cols).to_csv(OUT_DEMOG, index=False,
                                                encoding="utf-8")
    return len(out_rows)


def parse_population_agesex(locations: list[dict]) -> int:
    """
    Build wpp_population_agesex_long.csv from cached age-sex data.
    Columns: country_name, country_code, iso3, year, variant, sex, age_group,
             indicator_id, indicator_name, value
    """
    import pandas as pd
    loc_map = {str(l["Id"]): l for l in locations}
    out_rows = []
    for ind_id, ind_name in AGESEX_INDICATORS.items():
        cache = RAW_DIR / f"data_ind{ind_id}.csv"
        if not cache.exists():
            continue
        df = _read_pipe_csv(cache)
        loc_col = _pick(df, "LocationId", "locationid")
        year_col = _pick(df, "TimeLabel", "Year", "TimeMidPeriod", "year")
        val_col = _pick(df, "Value", "value")
        sex_col = _pick(df, "SexId", "sexid")
        age_col = _pick(df, "AgeLabel", "Age", "age")
        if not (loc_col and year_col and val_col and age_col):
            print(f"  [parse] ind {ind_id}: missing required columns "
                  f"({list(df.columns)})", file=sys.stderr)
            continue
        for _, r in df.iterrows():
            loc = loc_map.get(str(r[loc_col]))
            if loc is None:
                continue
            val = r[val_col]
            try:
                fv = float(val)
            except (TypeError, ValueError):
                continue
            sex_name = ""
            if sex_col and str(r[sex_col]).strip() in ("1", "2", "3"):
                sex_name = {"1": "Male", "2": "Female", "3": "Both"}[str(r[sex_col]).strip()]
            out_rows.append({
                "country_name": loc["Name"],
                "country_code": loc["Id"],
                "iso3": loc.get("Iso3", ""),
                "year": r[year_col],
                "variant": "Medium",
                "sex": sex_name,
                "age_group": str(r[age_col]),
                "indicator_id": ind_id,
                "indicator_name": ind_name,
                "value": fv,
            })
    if not out_rows:
        return -1
    cols = ["country_name", "country_code", "iso3", "year", "variant", "sex",
            "age_group", "indicator_id", "indicator_name", "value"]
    pd.DataFrame(out_rows, columns=cols).to_csv(OUT_AGESEX, index=False,
                                                encoding="utf-8")
    return len(out_rows)


# ============================================================================
# main
# ============================================================================
def main() -> int:
    print(f"[L07] UN World Population Prospects — revision {WPP_REVISION}")
    print(f"[L07] source: {API_BASE}")
    print(f"[L07] out:    {OUT_DIR}")

    # Phase 1 — open metadata (always runs)
    print("[L07] Phase 1: metadata (open endpoints)")
    fetch_metadata()
    locations = load_locations()
    print(f"[L07]   {len(locations)} locations loaded")

    token = load_token()

    # Phase 2 — data values (token-gated)
    have_data = any((RAW_DIR / f"data_ind{i}.csv").exists()
                    for i in list(DEMOG_INDICATORS) + list(AGESEX_INDICATORS))
    if not token and not have_data:
        print()
        print("[L07] *** DATA VALUES UNAVAILABLE — free API token required ***")
        print("[L07] The WPP 2024 data endpoints need a Bearer JWT. The token")
        print("[L07] form is behind a Cloudflare CAPTCHA + email field, so it")
        print("[L07] cannot be fetched automatically. To populate the data:")
        print("[L07]   1) https://population.un.org/dataportalapi/token/index.html")
        print("[L07]   2) set WPP_API_TOKEN=<jwt>   OR put it in")
        print(f"[L07]      {RAW_DIR / '_TOKEN.txt'}")
        print("[L07]   3) re-run this loader")
        print("[L07] Metadata sidecars were saved to raw/ (real, open endpoints).")
        print("[L07] No data values were fabricated. Exiting code 2.")
        return 2

    if token:
        print("[L07] Phase 2: fetching data values (token present)")
        # scalar demographic indicators — all sexes
        sexes_all = ",".join(str(s) for s in (SEX_MALE, SEX_FEMALE, SEX_BOTH))
        for ind_id in DEMOG_INDICATORS:
            fetch_indicator_data(ind_id, locations, token, sexes_all)
        # age-sex indicators — all sexes, all ages (omit ages= to get full set)
        for ind_id in AGESEX_INDICATORS:
            fetch_indicator_data(ind_id, locations, token, sexes_all,
                                 ages_csv=None)
    else:
        print("[L07] Phase 2: skipped fetch (no token) — parsing cached data")

    # Phase 3 — parse -> long format
    print("[L07] Phase 3: parse to long format")
    n_demog = parse_demographic_indicators(locations)
    n_agesex = parse_population_agesex(locations)
    if n_demog >= 0:
        print(f"[L07]   {OUT_DEMOG.name:<42} {n_demog:>12,} rows")
    if n_agesex >= 0:
        print(f"[L07]   {OUT_AGESEX.name:<42} {n_agesex:>12,} rows")
    if n_demog < 0 and n_agesex < 0:
        print("[L07] No cached data to parse yet (token needed).")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
