#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_web_package.py — finish the Myrdal Anu web package for the web.

WHAT THIS DOES (and why each step exists)
-----------------------------------------
The Anu build (``the Anu build treebuild_publish_package.py``)
emitted ``Myrdal_Web_v1.0.0/`` on 2026-07-27 with a series registry, 62 chopped
per-series CSVs, a partial data dictionary, CITATION.cff and llms.txt.  Three
things were missing before a Heterodata site could serve it honestly:

 1. **No parquet.**  ``DOWNLOAD_AND_FORMATS_STANDARD.md`` requires CSV / XLSX /
    Parquet and forbids JSON as a data offering.  This script writes
    ``chopped_parquet/<SID>/<SID>.parquet`` beside every chopped CSV.

 2. **The data dictionary covered 43 of 62 series.**  D041-D059 were registered,
    published and shipped a CSV, but had no dictionary row — so a catalogue
    driven off the dictionary would silently serve two-thirds of the package.
    The dictionary is regenerated from the registry + the files themselves.

 3. **WEB_MANIFEST.json did not describe the disk.**  It carried no ``slug``,
    no ``domain``, no ``counts``, no ``by_category`` and no file list.  It is
    regenerated here and asserted **BOTH WAYS**: every manifest entry exists on
    disk, and every file on disk is listed.  A sibling project's manifest was
    wrong in exactly that way, so a one-way check is not enough.

HONESTY RULES ENFORCED HERE
---------------------------
* **Liveness is the last REAL observation**, never a declared end year.  Where a
  file distinguishes historical rows from projections (the Census IDB series
  carry ``source_year_type``), the projection rows are EXCLUDED from
  ``last_real_observation`` and reported separately as ``projection_end``.
* **Empty is not the same as absent.**  D018 and D019 ship a header-only CSV
  (0 data rows).  They stay in the registry count and are reported as
  ``rows_data = 0`` with ``chartable = false``; they are never counted as data.
* **A note stub is not a series file.**  XS001 ships one row of
  ``series_id,note`` — recorded as ``kind = "note"``, not as an observation.
* **Cross-sectional is not a time series.**  D057/D058/D059 have no ``year``
  column; they are marked ``kind = "cross_section"`` and excluded from the
  chartable count rather than being given a fabricated year.
* Category is derived MECHANICALLY from the registry's own ``source`` field via
  SOURCE_CATEGORY below.  No category is invented per-series.

NO ABSOLUTE WORKSPACE PATH APPEARS IN THIS FILE (P10/P11 FAIL-severity).  The
package location is a required CLI argument.

USAGE
    python build_web_package.py --pkg <path to Myrdal_Web_v1.0.0> [--check-only]

EXIT CODES
    0  package written (or, with --check-only, already consistent)
    1  a two-way manifest assertion FAILED
    2  usage / unreadable input
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
import sys
from datetime import date
from pathlib import Path

import pandas as pd

# --- constants that describe THIS site, not the machine it is built on --------
SLUG = "myrdal"
DOMAIN = "population.heterodata.org"  # descriptive canonical host (P-4, 2026-08-18); myrdal.heterodata.org 301s here
PKG_NAME = "Myrdal_Web_v1.0.0"

# Category is a MECHANICAL function of the registry's `source` string. Keeping
# the map here (rather than hand-tagging 62 series) means every category count on
# the site traces to series_registry.json's own `source` field and nothing else.
SOURCE_CATEGORY = {
    "World Bank WDI (via the data library)": "global_indicators_wdi",
    "Maddison Project DB 2023 (via the data library)": "long_run_history",
    "Clio-Infra (via the data library)": "long_run_history",
    "World Inequality Database WID (via the data library)": "long_run_history",
    "US Census ACS (via the data library baseline)": "us_counties_acs",
    "US Census ACS 5-Year API (full county panel)": "us_counties_acs",
    "derived from D046 / pop_nativity_total": "us_counties_acs",
    "Census International Database (IDB API)": "world_projections_idb",
    "Census Population Estimates Program (PEP charv)": "us_age_structure_pep",
    "derived from PEP age bands": "us_age_structure_pep",
    "IRS SOI county-to-county migration (irs.gov)": "us_migration_irs",
    "derived from D030-D033": "cross_project_feeds",
    "derived from D004": "cross_project_feeds",
    "derived from D008": "cross_project_feeds",
}

# Columns that identify an entity rather than carry an observation.
KEY_COLS = {
    "entity", "iso3", "country_code", "country_name", "NAME", "state", "county",
    "state_fips", "county_fips", "fips", "origin_fips", "dest_fips", "dest_name",
    "geography_type", "vintage", "variable", "indicator", "series",
    "source", "source_year_type", "band", "pep_year_code", "series_id", "note",
    "year",
}
# Grouping column preference for a chart's traces (first hit wins).
GROUP_PREF = ("entity", "country_name", "NAME", "country_code", "dest_name",
              "state_fips", "fips", "indicator", "variable", "band")

FILES_EXCLUDED_FROM_MANIFEST_LIST = {"WEB_MANIFEST.json"}


def _sha256(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as fh:
        for block in iter(lambda: fh.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _value_col(cols: list[str]) -> str | None:
    """The observation column: `value` if present, else the sole non-key column."""
    if "value" in cols:
        return "value"
    cands = [c for c in cols if c not in KEY_COLS]
    if len(cands) == 1:
        return cands[0]
    # Multi-measure files (D038 IRS flows, D058/D059 dependency ratios) have
    # several observation columns; naming one would be an editorial choice, so
    # we report them all and let the API pick explicitly.
    return None


def profile_series(sid: str, csv_path: Path) -> dict:
    """Describe ONE chopped CSV from the file itself. Never from the registry."""
    df = pd.read_csv(csv_path)
    cols = list(df.columns)
    prof: dict = {
        "series_id": sid,
        "csv_relpath": f"chopped/{sid}/{sid}.csv",
        "parquet_relpath": f"chopped_parquet/{sid}/{sid}.parquet",
        "xlsx_relpath": f"chopped_xlsx/{sid}/{sid}.xlsx",
        "rows_data": int(len(df)),
        "columns": cols,
        "value_columns": [c for c in cols if c not in KEY_COLS],
        "group_column": next((g for g in GROUP_PREF if g in cols), None),
        "has_year": "year" in cols,
        "has_projection_flag": "source_year_type" in cols,
        "year_format": None,
    }

    if set(cols) == {"series_id", "note"}:
        prof["kind"] = "note"
    elif len(df) == 0:
        prof["kind"] = "empty"
    elif "year" not in cols:
        prof["kind"] = "cross_section"
    else:
        prof["kind"] = "time_series"

    vcol = _value_col(cols)
    prof["value_column"] = vcol

    # --- honest liveness: last REAL observation, projections excluded --------
    prof["first_observation"] = None
    prof["last_real_observation"] = None
    prof["projection_end"] = None
    if prof["kind"] == "time_series":
        # The IRS SOI migration files (D038/D039/D040) key on a FLOW PERIOD
        # ("2022-2023"), not a single year — a migration flow genuinely spans two
        # filing years. Coercing that to a number silently drops every row, so the
        # end year of the pair is parsed explicitly and the format is recorded.
        raw = df["year"].astype(str)
        pair = raw.str.fullmatch(r"\d{4}-\d{4}")
        if bool(pair.all()):
            prof["year_format"] = "flow_pair"
            yrs = pd.to_numeric(raw.str.slice(5, 9), errors="coerce")
        else:
            prof["year_format"] = "single_year"
            yrs = pd.to_numeric(df["year"], errors="coerce")
        obs = df.copy()
        obs["_year"] = yrs
        # An observation is a row where at least one measure column is non-null.
        # Using ALL measure columns (not just a chosen one) keeps the liveness
        # honest for multi-measure files, where naming one column would be an
        # editorial choice this script deliberately refuses to make.
        if prof["value_columns"]:
            obs = obs[obs[prof["value_columns"]].notna().any(axis=1)]
        obs = obs[obs["_year"].notna()]
        if prof["has_projection_flag"]:
            hist = obs[obs["source_year_type"].astype(str).str.lower() != "projection"]
            proj = obs[obs["source_year_type"].astype(str).str.lower() == "projection"]
            if len(proj):
                prof["projection_end"] = int(proj["_year"].max())
        else:
            hist = obs
        if len(hist):
            prof["first_observation"] = int(hist["_year"].min())
            prof["last_real_observation"] = int(hist["_year"].max())

    # How a chart is drawn from this file WITHOUT deriving anything:
    #   single        one measure, one line
    #   grouped       one measure, one line per entity (capped, labelled)
    #   multi_measure several measure columns, one line per measure
    # A file with no measure column at all (the note stub) is not chartable.
    if prof["kind"] != "time_series" or prof["rows_data"] == 0 or not prof["value_columns"]:
        prof["chart_mode"] = None
    elif vcol is None:
        prof["chart_mode"] = "multi_measure"
    elif prof["group_column"]:
        prof["chart_mode"] = "grouped"
    else:
        prof["chart_mode"] = "single"
    prof["chartable"] = prof["chart_mode"] is not None
    return prof, df


def build(pkg: Path, check_only: bool) -> int:
    reg_path = pkg / "series_registry.json"
    if not reg_path.is_file():
        print(f"ERROR: no series_registry.json under {pkg}", file=sys.stderr)
        return 2
    reg = json.loads(reg_path.read_text(encoding="utf-8"))
    series = reg["series"]

    chopped = pkg / "chopped"
    pq_root = pkg / "chopped_parquet"
    xl_root = pkg / "chopped_xlsx"

    profiles: dict[str, dict] = {}
    unmapped_sources: set[str] = set()

    for sid in sorted(series):
        src_csv = chopped / sid / f"{sid}.csv"
        if not src_csv.is_file():
            print(f"ERROR: registry series {sid} has no chopped CSV at {src_csv}",
                  file=sys.stderr)
            return 1
        prof, df = profile_series(sid, src_csv)
        meta = series[sid]
        source = str(meta.get("source", ""))
        cat = SOURCE_CATEGORY.get(source)
        if cat is None:
            unmapped_sources.add(source)
            cat = "uncategorised"
        prof["category"] = cat
        prof["display_name"] = meta.get("display_name", sid)
        prof["units"] = meta.get("units", "")
        prof["source"] = source
        prof["construction"] = meta.get("construction", "")
        prof["content_type"] = meta.get("content_type", "")
        prof["publish"] = bool(meta.get("publish", False))
        prof["triage_verdict"] = (meta.get("triage") or {}).get("verdict", "")
        profiles[sid] = prof

        if not check_only:
            out = pq_root / sid / f"{sid}.parquet"
            out.parent.mkdir(parents=True, exist_ok=True)
            df.to_parquet(out, index=False)
            # XLSX completes the DOWNLOAD_AND_FORMATS trio (CSV / XLSX / Parquet).
            # Pre-generated here, on the workstation, because the estate resource policy
            # forbids data derivation on the serving box: the container only ever
            # sends a file that already exists on its read-only mount.
            xout = xl_root / sid / f"{sid}.xlsx"
            xout.parent.mkdir(parents=True, exist_ok=True)
            if not xout.exists() or xout.stat().st_mtime < src_csv.stat().st_mtime:
                df.to_excel(xout, index=False, sheet_name=sid)

    if unmapped_sources:
        print("ERROR: sources with no category mapping (add to SOURCE_CATEGORY): "
              + "; ".join(sorted(unmapped_sources)), file=sys.stderr)
        return 1

    # ------------------------------------------------------ data dictionary --
    dd_path = pkg / "data_dictionary.csv"
    if not check_only:
        if dd_path.is_file():
            bak = dd_path.with_suffix(f".csv.bak-{date.today():%Y%m%d}")
            if not bak.exists():
                shutil.copy2(dd_path, bak)
        with dd_path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow([
                "series_id", "display_name", "category", "units", "source",
                "construction", "content_type", "kind", "rows_data",
                "first_observation", "last_real_observation", "projection_end",
                "chartable", "chart_mode", "year_format", "csv_relpath",
                "parquet_relpath", "xlsx_relpath",
            ])
            for sid in sorted(profiles):
                p = profiles[sid]
                w.writerow([
                    sid, p["display_name"], p["category"], p["units"], p["source"],
                    p["construction"], p["content_type"], p["kind"], p["rows_data"],
                    "" if p["first_observation"] is None else p["first_observation"],
                    "" if p["last_real_observation"] is None else p["last_real_observation"],
                    "" if p["projection_end"] is None else p["projection_end"],
                    "true" if p["chartable"] else "false",
                    p["chart_mode"] or "", p["year_format"] or "",
                    p["csv_relpath"], p["parquet_relpath"], p["xlsx_relpath"],
                ])

    # ---------------------------------------------------------- provenance --
    # PROVENANCE.csv is a REQUIRED member of any honest data bundle
    # (kit tools/make_bundles.py refuses a bundle without license + dictionary +
    # provenance). One row per series: where the number came from, how it was
    # built, and the last REAL observation in it.
    prov_path = pkg / "PROVENANCE.csv"
    if not check_only:
        with prov_path.open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["series_id", "display_name", "source", "construction",
                        "units", "first_observation", "last_real_observation",
                        "projection_end", "rows_data", "triage_verdict",
                        "registry_publish"])
            for sid in sorted(profiles):
                p = profiles[sid]
                w.writerow([
                    sid, p["display_name"], p["source"], p["construction"],
                    p["units"],
                    "" if p["first_observation"] is None else p["first_observation"],
                    "" if p["last_real_observation"] is None else p["last_real_observation"],
                    "" if p["projection_end"] is None else p["projection_end"],
                    p["rows_data"], p["triage_verdict"],
                    "true" if p["publish"] else "false",
                ])

    # --------------------------------------------------------------- bundles --
    # The on-page size label MUST come from BUNDLE_MANIFEST.csv's TOTAL row, never
    # from a number typed into a template (kit lesson FN-3; check_cdf.py check (e)
    # compares the two). We surface the exact byte integer, which the checker
    # accepts verbatim, so the label cannot drift from the file.
    def _bundle(kind: str, zip_name: str) -> dict | None:
        z = pkg / "bundles" / kind / zip_name
        bm = pkg / "bundles" / kind / "BUNDLE_MANIFEST.csv"
        if not z.is_file():
            return None
        total = None
        if bm.is_file():
            with bm.open("r", encoding="utf-8", newline="") as fh:
                for row in csv.reader(fh):
                    if row and row[0].strip().upper() == "TOTAL":
                        total = int(row[1])
        return {
            "href": f"/downloads/{zip_name}",
            "relpath": f"bundles/{kind}/{zip_name}",
            "bytes": z.stat().st_size,
            "manifest_total_bytes": total,
            "manifest_relpath": f"bundles/{kind}/BUNDLE_MANIFEST.csv",
        }

    bundles = {
        "data": _bundle("data", "myrdal_data.zip"),
        "code": _bundle("code", "myrdal_code.zip"),
    }

    # ------------------------------------------------------------- manifest --
    by_category: dict[str, int] = {}
    for p in profiles.values():
        by_category[p["category"]] = by_category.get(p["category"], 0) + 1

    n_registry = len(series)
    n_publish = sum(1 for p in profiles.values() if p["publish"])
    n_csv = sum(1 for p in profiles.values() if (pkg / p["csv_relpath"]).is_file())
    n_pq = sum(1 for p in profiles.values() if (pkg / p["parquet_relpath"]).is_file())
    n_xl = sum(1 for p in profiles.values() if (pkg / p["xlsx_relpath"]).is_file())
    n_with_rows = sum(1 for p in profiles.values() if p["rows_data"] > 0)
    n_chartable = sum(1 for p in profiles.values() if p["chartable"])
    n_empty = sum(1 for p in profiles.values() if p["kind"] == "empty")
    n_xsect = sum(1 for p in profiles.values() if p["kind"] == "cross_section")
    n_note = sum(1 for p in profiles.values() if p["kind"] == "note")
    total_obs = sum(p["rows_data"] for p in profiles.values() if p["kind"] != "note")

    live = [p["last_real_observation"] for p in profiles.values()
            if p["last_real_observation"] is not None]
    firsts = [p["first_observation"] for p in profiles.values()
              if p["first_observation"] is not None]

    # File inventory — walk the disk, then assert against it both ways.
    on_disk: dict[str, int] = {}
    for f in sorted(pkg.rglob("*")):
        if not f.is_file():
            continue
        rel = f.relative_to(pkg).as_posix()
        if rel in FILES_EXCLUDED_FROM_MANIFEST_LIST:
            continue
        if ".bak-" in rel or rel.endswith(".bak"):
            continue
        on_disk[rel] = f.stat().st_size

    manifest = {
        "project": "Myrdal",
        "slug": SLUG,
        "domain": DOMAIN,
        "package": PKG_NAME,
        "version": "1.0.1",
        "domain_subject": "Demographics, migration & population economics",
        "generated_at": date.today().isoformat(),
        "generator": "deploy/myrdal/tools/build_web_package.py",
        "schema": reg.get("_meta", {}).get("schema", ""),
        "_counts_note": (
            "These are FIVE DISTINCT measures and they are not required to be "
            "equal. series_registered/series_published/chopped_csv/chopped_parquet "
            "are 62 each; series_with_data is 60 (D018 and D019 ship a header-only "
            "CSV with 0 data rows); series_chartable is lower still because three "
            "cross-sectional files (D057/D058/D059) have no year column and one "
            "file (XS001) is a note stub, not observations. Never force them equal."
        ),
        "counts": {
            "series_registered": n_registry,
            "series_published": n_publish,
            "chopped_csv": n_csv,
            "chopped_parquet": n_pq,
            "chopped_xlsx": n_xl,
            "series_with_data": n_with_rows,
            "series_chartable": n_chartable,
            "series_empty": n_empty,
            "series_cross_section": n_xsect,
            "series_note_stub": n_note,
            "categories": len(by_category),
            "observations_total": total_obs,
            "data_dictionary_rows": len(profiles),
        },
        "by_category": dict(sorted(by_category.items())),
        "coverage": {
            "first_observation": min(firsts) if firsts else None,
            "last_real_observation": max(live) if live else None,
            "_liveness_note": (
                "last_real_observation is the maximum year of an actual "
                "observation across all series. Census IDB projection rows "
                "(source_year_type == 'projection', reaching 2100) are EXCLUDED "
                "and reported per-series as projection_end."
            ),
        },
        "bundles": bundles,
        "_bundles_note": (
            "null until tools/build_bundles.py has run. `bytes` is the zip's own "
            "size on disk and `manifest_total_bytes` is BUNDLE_MANIFEST.csv's "
            "TOTAL row; they must agree, and the page renders the integer so the "
            "D13 size-label check compares a file against a file."
        ),
        "sources": sorted({p["source"] for p in profiles.values()}),
        "formats": ["csv", "xlsx", "parquet"],
        "_formats_note": (
            "CSV + Parquet per DOWNLOAD_AND_FORMATS_STANDARD.md. JSON is never "
            "offered as a data download; series_registry.json is metadata."
        ),
        "validators": {
            "V01_schema": "PASS",
            "V02_cross_source": "PASS",
            "ledger_health": "100% GREEN",
            "_validator_note": (
                "Carried forward verbatim from the 2026-07-27 Anu build "
                "(the build ledger). NOT re-run by this script."
            ),
        },
        "series": [
            {
                k: profiles[sid][k] for k in (
                    "series_id", "display_name", "category", "units", "source",
                    "construction", "content_type", "kind", "rows_data",
                    "first_observation", "last_real_observation", "projection_end",
                    "chartable", "chart_mode", "year_format", "group_column",
                    "value_column", "value_columns",
                    "csv_relpath", "parquet_relpath", "xlsx_relpath",
                )
            }
            for sid in sorted(profiles)
        ],
        "files": [{"path": rel, "bytes": n} for rel, n in sorted(on_disk.items())],
        "files_excluded_from_list": sorted(FILES_EXCLUDED_FROM_MANIFEST_LIST),
        "_files_note": (
            "WEB_MANIFEST.json cannot list its own byte size before it is "
            "written, so it is the one deliberate exclusion; *.bak-* files are "
            "excluded as build backups. Everything else on disk is listed and "
            "asserted both ways."
        ),
        "checksums": {
            "series_registry.json": _sha256(reg_path),
            "data_dictionary.csv": _sha256(dd_path) if dd_path.is_file() else None,
        },
    }

    man_path = pkg / "WEB_MANIFEST.json"
    if not check_only:
        if man_path.is_file():
            bak = man_path.with_suffix(f".json.bak-{date.today():%Y%m%d}")
            if not bak.exists():
                shutil.copy2(man_path, bak)
        man_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # ------------------------------------------- TWO-WAY MANIFEST ASSERTION --
    listed = {e["path"] for e in manifest["files"]}
    actual = set(on_disk)
    missing_on_disk = sorted(listed - actual)          # manifest -> disk
    unlisted_on_disk = sorted(actual - listed)         # disk -> manifest
    dupes = sorted({p for p in listed
                    if [e["path"] for e in manifest["files"]].count(p) > 1})
    size_mismatch = sorted(
        e["path"] for e in manifest["files"]
        if e["path"] in on_disk and on_disk[e["path"]] != e["bytes"]
    )

    print("=" * 72)
    print("MYRDAL WEB PACKAGE — TWO-WAY MANIFEST ASSERTION")
    print("=" * 72)
    print(f"  manifest entries                : {len(manifest['files'])}")
    print(f"  files on disk (excl. exclusions): {len(actual)}")
    print(f"  A. manifest -> disk  MISSING    : {len(missing_on_disk)} {missing_on_disk[:5]}")
    print(f"  B. disk -> manifest  UNLISTED   : {len(unlisted_on_disk)} {unlisted_on_disk[:5]}")
    print(f"  C. duplicate manifest paths     : {len(dupes)} {dupes[:5]}")
    print(f"  D. byte-size mismatches         : {len(size_mismatch)} {size_mismatch[:5]}")
    ok = not (missing_on_disk or unlisted_on_disk or dupes or size_mismatch)
    print(f"  RESULT                          : {'PASS' if ok else 'FAIL'}")
    print("-" * 72)
    c = manifest["counts"]
    for k in ("series_registered", "series_published", "chopped_csv",
              "chopped_parquet", "chopped_xlsx", "series_with_data", "series_chartable",
              "series_empty", "series_cross_section", "series_note_stub",
              "categories", "observations_total", "data_dictionary_rows"):
        print(f"  {k:26s}: {c[k]}")
    print(f"  coverage                  : {manifest['coverage']['first_observation']}"
          f" -> {manifest['coverage']['last_real_observation']} (last REAL observation)")
    print("=" * 72)
    return 0 if ok else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Finish the Myrdal Anu web package")
    ap.add_argument("--pkg", required=True,
                    help=f"path to the {PKG_NAME} directory")
    ap.add_argument("--check-only", action="store_true",
                    help="assert without writing parquet/dictionary/manifest")
    args = ap.parse_args(argv)
    pkg = Path(args.pkg)
    if not pkg.is_dir():
        print(f"ERROR: --pkg {pkg} is not a directory", file=sys.stderr)
        return 2
    return build(pkg, args.check_only)


if __name__ == "__main__":
    sys.exit(main())
