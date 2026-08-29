#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""render_static.py — render the Jinja site to a static tree for the D13 gate.

``check_cdf.py --mode tree`` reads **rendered** pages, not Jinja source. Pointing
it at ``templates/`` would test template text rather than what a visitor gets, and
the Research Triad is server-rendered from the ecosystem manifest, so it only
exists after rendering. This walks the real ASGI app in-process (no container, no
network) and writes ``index.html`` plus one directory per route.

It also copies ``BUNDLE_MANIFEST.csv`` for the data bundle into the tree, because
check (e) locates the manifest by ``rglob`` under ``--site-root`` and would
otherwise SKIP — and a SKIP is not a PASS.

USAGE
    python tools/render_static.py --pkg <Myrdal_Web_v1.0.0> --out <dir>
"""
from __future__ import annotations

import argparse
import os
import shutil
import sys
from pathlib import Path

ROUTES = {
    "/": "index.html",
    "/explore": "explore/index.html",
    "/data": "data/index.html",
    "/code": "code/index.html",
    "/methodology": "methodology/index.html",
    "/about": "about/index.html",
}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Render myrdal to a static tree")
    ap.add_argument("--pkg", required=True, help="path to Myrdal_Web_v1.0.0")
    ap.add_argument("--out", required=True, help="output directory (recreated)")
    args = ap.parse_args(argv)

    pkg, out = Path(args.pkg), Path(args.out)
    if not pkg.is_dir():
        print(f"ERROR: --pkg {pkg} is not a directory", file=sys.stderr)
        return 2

    os.environ["MYRDAL_WEB_PKG"] = str(pkg)
    site_root = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(site_root))

    from fastapi.testclient import TestClient  # noqa: PLC0415

    from app.main import app  # noqa: PLC0415

    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    client = TestClient(app)
    for route, rel in ROUTES.items():
        r = client.get(route)
        if r.status_code != 200:
            print(f"ERROR: {route} -> HTTP {r.status_code}", file=sys.stderr)
            return 1
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text(r.text, encoding="utf-8")
        print(f"  {route:14s} -> {rel} ({len(r.text)} bytes)")

    # /llms.txt is a FILE check in tree mode.
    (out / "llms.txt").write_text(client.get("/llms.txt").text, encoding="utf-8")
    print("  /llms.txt      -> llms.txt")

    # Static assets, so the rendered tree is self-contained.
    shutil.copytree(site_root / "static", out / "static")

    bm = pkg / "bundles" / "data" / "BUNDLE_MANIFEST.csv"
    if bm.is_file():
        shutil.copy2(bm, out / "BUNDLE_MANIFEST.csv")
        print("  BUNDLE_MANIFEST.csv copied (check (e) needs it under --site-root)")
    else:
        print("  WARNING: no BUNDLE_MANIFEST.csv — check (e) will SKIP, which is "
              "NOT a pass. Run tools/build_bundles.py first.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
