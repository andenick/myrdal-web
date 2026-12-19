"""app/package.py — the ONE place the Myrdal data root is resolved.

WHY THIS MODULE EXISTS (a defect found 2026-07-28)
--------------------------------------------------------
A sibling site resolved its data root in TWO modules. One module honoured an
environment variable; ``data_api.py`` hard-coded a workstation
absolute path. In the container that path does not exist, so every page still
returned **HTTP 200 while the site served nothing** — an empty catalogue and a
404 on every series. Nothing in the health check could see it, because the health
check only ever asserted a status code.

The remedy there was "keep the two lines identical, and grep per module". The
remedy here is structural: **there is only one line.** Every module that needs
the package imports ``PKG`` (or the helpers below) from this file. Adding a
second ``os.environ`` read for the data root anywhere under ``app/`` is a defect,
and ``tests/test_data_root_single_source.py`` fails the build if one appears.

The default is the CONTAINER MOUNT PATH, never a workstation path — a workspace
absolute path in shipped code is a P10/P11 FAIL-severity leak, and a wrong
default is exactly how ERW-2 stayed invisible.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path

#: The environment variable every deployment sets. Named once, read once.
ENV_VAR = "MYRDAL_WEB_PKG"

#: Container mount point, matching docker-compose.yml's volume target.
DEFAULT = "/data/Myrdal_Web_v1.0.0"

PKG = Path(os.environ.get(ENV_VAR, DEFAULT))

CHOPPED = PKG / "chopped"
CHOPPED_PARQUET = PKG / "chopped_parquet"
CHOPPED_XLSX = PKG / "chopped_xlsx"
MANIFEST = PKG / "WEB_MANIFEST.json"
REGISTRY = PKG / "series_registry.json"
DICTIONARY = PKG / "data_dictionary.csv"
PROVENANCE = PKG / "PROVENANCE.csv"
TERMS = PKG / "TERMS.md"
LLMS_TXT = PKG / "llms.txt"
CITATION = PKG / "CITATION.cff"
BUNDLES = PKG / "bundles"

#: Empty shape returned when the package is not mounted. It has the SAME KEYS as
#: a real manifest so a template can never silently render a blank number as if
#: it were a real one — every count is 0 and `available` is False.
EMPTY_META: dict = {
    "available": False,
    "counts": {
        "series_registered": 0, "series_published": 0, "chopped_csv": 0,
        "chopped_parquet": 0, "chopped_xlsx": 0, "series_with_data": 0,
        "series_chartable": 0, "series_empty": 0, "series_cross_section": 0,
        "series_note_stub": 0, "categories": 0, "observations_total": 0,
        "data_dictionary_rows": 0,
    },
    "by_category": {},
    "coverage": {"first_observation": None, "last_real_observation": None},
    "sources": [],
    "series": [],
    "by_id": {},
    "formats": [],
}


@lru_cache(maxsize=1)
def _load_manifest_cached(mtime: float) -> dict:
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    data["available"] = True
    # `by_id` lets a TEMPLATE cite a per-series fact (e.g. how far D001 really
    # runs) without a literal being typed into the HTML. a sibling site's README
    # contradicted itself, 330 vs 326, because a number was typed once and the
    # data moved underneath it.
    data["by_id"] = {s["series_id"]: s for s in data.get("series", [])}
    return data


def meta() -> dict:
    """The site's real numbers, read from the package's own WEB_MANIFEST.json.

    Never a literal typed into a template: a sibling site's README contradicted itself
    (330 vs 326) precisely because a number was typed rather than sourced.
    """
    try:
        return _load_manifest_cached(MANIFEST.stat().st_mtime)
    except Exception:
        return EMPTY_META


def series_index() -> dict[str, dict]:
    """series_id -> the manifest's per-series record."""
    return {s["series_id"]: s for s in meta().get("series", [])}


#: Preferred landing chart for /explore. D5 requires a default chart on load —
#: an empty plot frame reads as "broken" or, worse, as "no data".
PREFERRED_DEFAULT = "D001"


def default_series() -> str | None:
    """A series id that is CHARTABLE according to the manifest, or None.

    Never a hardcoded id on its own: the preference is checked against the
    manifest first, so a package where D001 stopped being chartable falls back
    to a real series instead of rendering a broken default.
    """
    idx = series_index()
    rec = idx.get(PREFERRED_DEFAULT)
    if rec and rec.get("chartable"):
        return PREFERRED_DEFAULT
    for sid, r in idx.items():
        if r.get("chartable"):
            return sid
    return None
