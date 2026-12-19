#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""smoke_counts.py — the count-asserting smoke for myrdal.

WHY IT ASSERTS COUNTS AND NOT STATUS CODES
------------------------------------------
A sibling site was deployed healthy and returned **HTTP 200 on every route while serving
an empty catalogue**: two modules disagreed about the data path,
and nothing that only checked a status code could see it. A smoke test for a data
site must therefore assert *how much data came back*, not that something came
back.

EVERY EXPECTED NUMBER IS READ FROM THE PACKAGE'S OWN ``WEB_MANIFEST.json``.
None is typed into this file. A sibling site's README contradicted itself — 330 in one
paragraph, 326 in another — precisely because the numbers were typed once and
then the data moved. A smoke whose expectations are literals fails the same way.

MODES
    --pkg <dir>          offline: assert the package is internally consistent and
                         the app serves it (in-process ASGI, no container).
    --base-url <url>     additionally hit a RUNNING deployment over HTTP and
                         assert the same counts come back from it.

USAGE
    python tools/smoke_counts.py --pkg <Myrdal_Web_v1.0.0>
    python tools/smoke_counts.py --pkg <...> --base-url https://population.heterodata.org

EXIT CODES
    0  every assertion passed        1  an assertion failed        2  usage
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

FAILURES: list[str] = []
CHECKS = 0


def check(label: str, got, want) -> None:
    global CHECKS
    CHECKS += 1
    ok = got == want
    print(f"  [{'PASS' if ok else 'FAIL'}] {label}: got {got!r}, expected {want!r}")
    if not ok:
        FAILURES.append(f"{label}: got {got!r}, expected {want!r}")


def check_true(label: str, cond: bool, detail: str = "") -> None:
    global CHECKS
    CHECKS += 1
    print(f"  [{'PASS' if cond else 'FAIL'}] {label}{(' — ' + detail) if detail else ''}")
    if not cond:
        FAILURES.append(label + ((" — " + detail) if detail else ""))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Count-asserting smoke for myrdal")
    ap.add_argument("--pkg", required=True, help="path to Myrdal_Web_v1.0.0")
    ap.add_argument("--base-url", default=None,
                    help="also assert against a running deployment")
    args = ap.parse_args(argv)

    pkg = Path(args.pkg)
    man = pkg / "WEB_MANIFEST.json"
    if not man.is_file():
        print(f"ERROR: no WEB_MANIFEST.json under {pkg}", file=sys.stderr)
        return 2
    m = json.loads(man.read_text(encoding="utf-8"))
    c = m["counts"]

    # ---- 1. the manifest describes the disk, BOTH WAYS -------------------
    print("\n1. manifest <-> disk (two-way)")
    listed = {e["path"] for e in m["files"]}
    excluded = set(m.get("files_excluded_from_list", []))
    actual = set()
    for f in pkg.rglob("*"):
        if not f.is_file():
            continue
        rel = f.relative_to(pkg).as_posix()
        if rel in excluded or ".bak-" in rel or rel.endswith(".bak"):
            continue
        actual.add(rel)
    check_true("every manifest entry exists on disk", not (listed - actual),
               str(sorted(listed - actual)[:5]))
    check_true("every file on disk is listed", not (actual - listed),
               str(sorted(actual - listed)[:5]))
    check("no duplicate manifest paths", len(m["files"]), len(listed))

    # ---- 2. the file counts are real ------------------------------------
    print("\n2. files on disk match the counted formats")
    check("chopped CSV files", len(list((pkg / "chopped").rglob("*.csv"))), c["chopped_csv"])
    check("chopped Parquet files", len(list((pkg / "chopped_parquet").rglob("*.parquet"))), c["chopped_parquet"])
    check("chopped XLSX files", len(list((pkg / "chopped_xlsx").rglob("*.xlsx"))), c["chopped_xlsx"])
    check("data dictionary rows",
          sum(1 for _ in (pkg / "data_dictionary.csv").open(encoding="utf-8")) - 1,
          c["data_dictionary_rows"])
    check("provenance rows",
          sum(1 for _ in (pkg / "PROVENANCE.csv").open(encoding="utf-8")) - 1,
          c["series_published"])

    # ---- 3. the distinct measures stay distinct --------------------------
    print("\n3. the counts are DISTINCT measures, not one number repeated")
    check_true("with-data <= registered",
               c["series_with_data"] <= c["series_registered"])
    check_true("chartable <= with-data",
               c["series_chartable"] <= c["series_with_data"])
    check("empty + cross-section + note + chartable == registered",
          c["series_chartable"] + c["series_empty"] + c["series_cross_section"]
          + c["series_note_stub"], c["series_registered"])
    check_true("at least one measure genuinely differs from the others",
               len({c["series_registered"], c["series_with_data"],
                    c["series_chartable"]}) > 1,
               "if these are all equal the package changed shape — re-read it")

    # ---- 4. the app serves those counts (in-process, no container) -------
    print("\n4. the running app serves the same counts")
    os.environ["MYRDAL_WEB_PKG"] = str(pkg)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    try:
        from fastapi.testclient import TestClient  # noqa: PLC0415

        from app.main import app  # noqa: PLC0415
        client = TestClient(app)

        h = client.get("/healthz")
        check("/healthz status", h.status_code, 200)
        check_true("/healthz reports the series count",
                   f"series={c['series_published']}" in h.text, h.text)

        j = client.get("/api/series-list").json()
        check("/api/series-list count", j["count"], c["series_published"])
        check("/api/series-list categories", len(j["by_category"]), c["categories"])

        n_chartable = sum(1 for cat in j["by_category"].values()
                          for s in cat if s["chartable"])
        check("chartable series in the catalogue", n_chartable, c["series_chartable"])

        # A real series returns real points, not an empty 200.
        first = next(s for s in m["series"] if s["chartable"])
        d = client.get(f"/api/series/{first['series_id']}").json()
        check_true(f"/api/series/{first['series_id']} returns traces",
                   len(d["traces"]) > 0 and any(t["y"] for t in d["traces"]))
        check(f"/api/series/{first['series_id']} n_points",
              d["n_points"] > 0, True)

        # An empty series must SAY it is empty rather than return a blank chart.
        empties = [s for s in m["series"] if s["kind"] == "empty"]
        if empties:
            e = client.get(f"/api/series/{empties[0]['series_id']}").json()
            check(f"/api/series/{empties[0]['series_id']} traces", len(e["traces"]), 0)
            check_true("empty series states a reason", bool(e.get("no_chart_reason")))

        for path in ("/", "/explore", "/data", "/code", "/methodology", "/about"):
            r = client.get(path)
            check(f"GET {path}", r.status_code, 200)
        # The landing page must carry the real published count in its HTML.
        check_true("landing HTML contains the published series count",
                   str(c["series_published"]) in client.get("/").text)

        r = client.get(f"/downloads/series/{first['series_id']}.csv")
        check(f"CSV download {first['series_id']}", r.status_code, 200)
        check_true("CSV download is non-trivial", len(r.content) > 100,
                   f"{len(r.content)} bytes")
        r = client.get(f"/downloads/series/{first['series_id']}.parquet")
        check(f"Parquet download {first['series_id']}", r.status_code, 200)
        r = client.get(f"/downloads/series/{first['series_id']}.xlsx")
        check(f"XLSX download {first['series_id']}", r.status_code, 200)
    except ImportError as e:  # httpx/fastapi absent in a bare env
        print(f"  [SKIP] in-process app checks — {e}")

    # ---- 5. a live deployment, if one was named --------------------------
    if args.base_url:
        print("\n5. live deployment")
        try:
            import httpx  # noqa: PLC0415
            base = args.base_url.rstrip("/")
            # First-party probes DECLARE themselves so they are recorded as
            # synthetic and can never inflate the real usage number.
            #
            # They ALSO carry a browser User-Agent. `--base-url` points at a public
            # hostname, so the request traverses Cloudflare, and a default client UA
            # (`python-httpx/x.y`) gets a **403 Browser Integrity Check from the edge
            # before myrdal is ever reached** — a FALSE failure on a healthy site
            # (a sibling site lost 8/8 checks to exactly this on 2026-08-03).
            # REDEPLOY_QUEUE_20260731.md §4 rule A7. Never soften the gate to accept 403.
            hdrs = {
                "X-Myrdal-Synthetic": "1",
                "User-Agent": os.environ.get(
                    "MYRDAL_SMOKE_UA",
                    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
                ),
            }
            j = httpx.get(f"{base}/api/series-list", headers=hdrs, timeout=30).json()
            check("live /api/series-list count", j["count"], c["series_published"])
            r = httpx.get(f"{base}/healthz", headers=hdrs, timeout=30)
            check("live /healthz status", r.status_code, 200)
            check_true("live /healthz reports the series count",
                       f"series={c['series_published']}" in r.text, r.text)
        except ImportError:
            print("  [SKIP] httpx not installed")
    else:
        print("\n5. live deployment — NOT RUN (no --base-url)")

    print("\n" + "=" * 60)
    print(f"{CHECKS - len(FAILURES)}/{CHECKS} checks passed")
    for f in FAILURES:
        print("  FAIL " + f)
    print("=" * 60)
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
