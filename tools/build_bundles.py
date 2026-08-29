#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""build_bundles.py — build Myrdal's Research-Triad data + code bundles.

WHY
---
``CODE_DATA_FIRST_STANDARD.md`` puts three buttons above the fold: Download the
Data · Download the Code · Explore the Outputs.  A button whose target does not
exist is worse than no button.  This tool produces the two real zips, plus the
``BUNDLE_MANIFEST.csv`` whose ``TOTAL`` row is the ONLY permitted source of the
on-page size label (kit tool ``check_cdf.py`` check (e) compares them, and the
FN-3 lesson is that a typed size label drifts).

The zipping itself is delegated to the kit's own ``tools/make_bundles.py`` so
Myrdal's bundles are byte-reproducible in exactly the same way as every sibling
site's — this file only assembles the bundle manifests.  The kit tool's path is a
REQUIRED argument: no absolute workspace path is written into this file
(P10/P11 FAIL-severity).

WHAT GOES WHERE
---------------
    <pkg>/bundles/data/myrdal_data.zip      + BUNDLE_MANIFEST.csv   (the served one)
    <pkg>/bundles/code/myrdal_code.zip      + BUNDLE_MANIFEST.csv

Both land INSIDE the Anu web package, because that package is the single
read-only volume the container mounts — the serving box never builds anything
(``the estate resource policy``: no data derivation on the box).

RE-RUN IT when the package data changes (``build_web_package.py`` first) or when
the site's own app/tool code changes (the code bundle ships that code).

USAGE
    python build_bundles.py --pkg <Myrdal_Web_v1.0.0> --site-root <deploy/myrdal>
                            --make-bundles <kit>/tools/make_bundles.py

EXIT CODES
    0  both bundles written        2  usage / a bundle was refused
"""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
from datetime import date
from pathlib import Path

DATA_ZIP = "myrdal_data.zip"
CODE_ZIP = "myrdal_code.zip"

TERMS = """# Myrdal data — terms of use

This package is a **compilation** of demographic and migration statistics drawn
from the public sources named, series by series, in `PROVENANCE.csv`.

**The upstream sources keep their own terms.** Each series in `PROVENANCE.csv`
names the body that published it (World Bank WDI, the Maddison Project, Clio-Infra,
the World Inequality Database, the US Census Bureau, and the IRS Statistics of
Income division). Consult that body for the terms that apply to that series. No
term is asserted here on any upstream publisher's behalf.

**The compilation** — the series identifiers, the per-series files, the data
dictionary and the provenance record — is offered under **CC-BY-4.0**, as
declared in `CITATION.cff`. That grant covers this compilation only; it cannot
and does not re-license anyone else's underlying data.

It is a reconstruction: it can lag official revisions and can contain
reconstruction error, and it is not a substitute for the original source. For
authoritative figures, defer to the source named for that series.

**No warranty.** Provided as is.

Cite per `CITATION.cff`.
"""

MIT = """MIT License

Copyright (c) 2026 Nick Anderson

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
"""

# Which of the site's own files are shipped as "the code". Deliberately NOT the
# vendored kit assets or the vendored telemetry package (both are third-party
# within this tree and have their own homes), and NOT plotly.min.js.
CODE_GLOBS = (
    "app/*.py", "app/requirements.txt",
    "tools/*.py",
    "templates/*.html", "templates/_shared/*.html",
    "templates/_shared/adapters/*.j2",
    "tests/*.py",
    "Dockerfile", "docker-compose.yml", ".env.example", ".dockerignore",
    "README.md", "SITE_SPEC.md",
)

CODE_ROLE = {
    "app/main.py": "FastAPI routes + page rendering",
    "app/data_api.py": "read-only JSON API over the Anu web package",
    "app/downloads.py": "CSV / XLSX / Parquet / bundle file serving",
    "app/chrome.py": "Arcanum Site Kit chrome context processor",
    "app/telemetry.py": "Telemetry Standard middleware + canary split",
    "app/requirements.txt": "pinned runtime dependencies",
    "tools/build_web_package.py": "regenerates parquet/xlsx, the data dictionary and WEB_MANIFEST",
    "tools/build_bundles.py": "builds these two bundles",
    "tools/render_static.py": "renders the site to a static tree for the D13 gate",
    "Dockerfile": "container image (gunicorn + UvicornWorker)",
    "docker-compose.yml": "service definition (homelab_default, no host ports)",
    "SITE_SPEC.md": "editorial scope of the site",
}


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def build_data_manifest(pkg: Path, stamp: str) -> Path:
    top = f"myrdal-demography-data-{stamp}"
    man = json.loads((pkg / "WEB_MANIFEST.json").read_text(encoding="utf-8"))
    files = []

    def _abs(rel: str) -> str:
        # make_bundles resolves a RELATIVE src against the MANIFEST's own
        # directory (bundles/data/), not the package root. Absolute paths are the
        # only unambiguous form here.
        return str((pkg / rel).resolve())

    for s in man["series"]:
        sid = s["series_id"]
        files.append({"src": _abs(s["csv_relpath"]), "arcname": f"{top}/csv/{sid}.csv"})
        files.append({"src": _abs(s["parquet_relpath"]), "arcname": f"{top}/parquet/{sid}.parquet"})
        files.append({"src": _abs(s["xlsx_relpath"]), "arcname": f"{top}/xlsx/{sid}.xlsx"})
    # JSON is permitted ONLY under a top-level `metadata/` prefix — the kit's
    # bundle rule matches the prefix at the START of the arcname, so this cannot
    # be nested inside the dated folder. It sits at the zip root instead, which
    # is also the honest place for it: it describes the whole bundle.
    files.append({"src": _abs("series_registry.json"),
                  "arcname": "metadata/series_registry.json"})
    # WEB_MANIFEST.json is deliberately NOT a member. It records this bundle's own
    # byte size, so it is rewritten AFTER the zip is built; shipping it inside
    # would guarantee a copy that is one generation stale. series_registry.json,
    # data_dictionary.csv and PROVENANCE.csv are all fixed before this step and
    # carry everything a consumer needs.
    files.append({"src": _abs("CITATION.cff"), "arcname": f"{top}/CITATION.cff"})
    files.append({"src": _abs("llms.txt"), "arcname": f"{top}/llms.txt"})
    bm = {
        "name": "myrdal-data",
        "license": _abs("TERMS.md"),
        "dictionary": _abs("data_dictionary.csv"),
        "provenance": _abs("PROVENANCE.csv"),
        "files": files,
    }
    return _write(pkg / "bundles" / "data" / "bundle_manifest.json",
                  json.dumps(bm, indent=2) + "\n")


def build_code_manifest(pkg: Path, site_root: Path, stamp: str) -> Path:
    top = f"myrdal-site-code-{stamp}"
    members: list[Path] = []
    for g in CODE_GLOBS:
        members.extend(sorted(p for p in site_root.glob(g) if p.is_file()))
    members = sorted(set(members))
    if not members:
        print("ERROR: no code files matched under %s" % site_root, file=sys.stderr)
        raise SystemExit(2)

    # CODE_INDEX.csv is this bundle's "dictionary": one row per shipped file.
    idx = pkg / "bundles" / "code" / "CODE_INDEX.csv"
    idx.parent.mkdir(parents=True, exist_ok=True)
    with idx.open("w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["path", "bytes", "role"])
        for m in members:
            rel = m.relative_to(site_root).as_posix()
            w.writerow([rel, m.stat().st_size, CODE_ROLE.get(rel, "")])

    prov = _write(pkg / "bundles" / "code" / "CODE_PROVENANCE.csv",
                  "artifact,produced_by,input\n"
                  "chopped_parquet/,tools/build_web_package.py,chopped/ (Anu chopped CSVs)\n"
                  "chopped_xlsx/,tools/build_web_package.py,chopped/ (Anu chopped CSVs)\n"
                  "data_dictionary.csv,tools/build_web_package.py,series_registry.json + chopped/\n"
                  "PROVENANCE.csv,tools/build_web_package.py,series_registry.json + chopped/\n"
                  "WEB_MANIFEST.json,tools/build_web_package.py,the package directory itself\n"
                  "bundles/,tools/build_bundles.py,the package + this site tree\n"
                  "the served pages,app/main.py + templates/,WEB_MANIFEST.json\n")

    lic = _write(pkg / "bundles" / "code" / "LICENSE-CODE.txt", MIT)

    files = [{"src": str(m.resolve()),
              "arcname": f"{top}/{m.relative_to(site_root).as_posix()}"}
             for m in members]
    bm = {
        "name": "myrdal-site-code",
        "license": str(lic.resolve()),
        "dictionary": str(idx.resolve()),
        "provenance": str(prov.resolve()),
        "files": files,
    }
    return _write(pkg / "bundles" / "code" / "bundle_manifest.json",
                  json.dumps(bm, indent=2) + "\n")


def run_make_bundles(make_bundles: Path, manifest: Path, out: Path) -> int:
    cmd = [sys.executable, str(make_bundles), "--manifest", str(manifest),
           "--out", str(out)]
    print("$ " + " ".join(cmd))
    return subprocess.call(cmd)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build Myrdal's data + code bundles")
    ap.add_argument("--pkg", required=True, help="path to Myrdal_Web_v1.0.0")
    ap.add_argument("--site-root", required=True, help="path to deploy/myrdal")
    ap.add_argument("--make-bundles", required=True,
                    help="path to the kit's tools/make_bundles.py")
    args = ap.parse_args(argv)

    pkg, site_root = Path(args.pkg), Path(args.site_root)
    mb = Path(args.make_bundles)
    for p, name in ((pkg, "--pkg"), (site_root, "--site-root")):
        if not p.is_dir():
            print(f"ERROR: {name} {p} is not a directory", file=sys.stderr)
            return 2
    if not mb.is_file():
        print(f"ERROR: --make-bundles {mb} not found", file=sys.stderr)
        return 2

    stamp = f"{date.today():%Y-%m-%d}"
    _write(pkg / "TERMS.md", TERMS)

    rc = run_make_bundles(mb, build_data_manifest(pkg, stamp),
                          pkg / "bundles" / "data" / DATA_ZIP)
    if rc:
        return 2
    rc = run_make_bundles(mb, build_code_manifest(pkg, site_root, stamp),
                          pkg / "bundles" / "code" / CODE_ZIP)
    if rc:
        return 2

    for kind, zname in (("data", DATA_ZIP), ("code", CODE_ZIP)):
        z = pkg / "bundles" / kind / zname
        print(f"{kind:5s} bundle: {z.name}  {z.stat().st_size} bytes")
    print("NOTE: re-run tools/build_web_package.py afterwards so WEB_MANIFEST.json "
          "lists the bundle files too (it asserts the package both ways).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
