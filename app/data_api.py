"""app/data_api.py — read-only series API over the Myrdal Anu web package.

Endpoints
    GET /api/series-list          the catalogue, grouped by category
    GET /api/series/{sid}         chart-ready traces for one series
    GET /api/counts               the manifest's counts block, verbatim

NO FABRICATION. Every response is assembled from files in the mounted package:
``WEB_MANIFEST.json`` for metadata, ``chopped/<SID>/<SID>.csv`` for values. A
series with no data returns an explicit, labelled "no data" payload — never an
empty chart that looks like a flat line.

The data root is resolved in ``app/package.py`` and NOWHERE ELSE (see that
module's header: erwin defect ERW-2 shipped a site that returned 200 on every
route while serving nothing, because two modules disagreed about the path).
"""
from __future__ import annotations

import pandas as pd
from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from app import package

router = APIRouter(prefix="/api", tags=["data"])

#: A 3,231-county or 265-country panel cannot be drawn as 3,231 lines. We chart
#: the largest contributors and SAY SO in `capped_note`; we never silently drop
#: entities and never aggregate them into an invented total.
MAX_TRACES = 12


@router.get("/counts")
def counts():
    m = package.meta()
    return JSONResponse({
        "available": m.get("available", False),
        "counts": m.get("counts", {}),
        "by_category": m.get("by_category", {}),
        "coverage": m.get("coverage", {}),
    })


@router.get("/series-list")
def series_list():
    m = package.meta()
    if not m.get("available"):
        # Same SHAPE as the success path. An unmounted package must be
        # distinguishable from an empty one by the caller, not guessed at.
        return JSONResponse({"count": 0, "by_category": {}, "available": False,
                             "error": "data package not mounted"}, status_code=503)
    out = []
    for s in m["series"]:
        out.append({
            "sid": s["series_id"],
            "title": s["display_name"],
            "category": s["category"],
            "units": s["units"],
            "source": s["source"],
            "kind": s["kind"],
            "chartable": s["chartable"],
            "rows": s["rows_data"],
            "start": s["first_observation"],
            "end": s["last_real_observation"],
            "projection_end": s["projection_end"],
        })
    by_cat: dict[str, list] = {}
    for s in out:
        by_cat.setdefault(s["category"], []).append(s)
    return JSONResponse({"count": len(out), "available": True,
                         "by_category": by_cat})


def _numeric(df: pd.DataFrame, col: str) -> pd.Series:
    return pd.to_numeric(df[col], errors="coerce")


@router.get("/series/{sid}")
def series_data(sid: str, measure: str | None = Query(default=None)):
    idx = package.series_index()
    rec = idx.get(sid)
    if rec is None:
        raise HTTPException(404, f"unknown series {sid}")

    base = {
        "sid": sid, "title": rec["display_name"], "unit": rec["units"],
        "category": rec["category"], "source": rec["source"],
        "kind": rec["kind"], "chart_mode": rec["chart_mode"],
        "start": rec["first_observation"], "end": rec["last_real_observation"],
        "projection_end": rec["projection_end"],
        "n_rows": rec["rows_data"],
        "downloads": {
            "csv": f"/downloads/series/{sid}.csv",
            "xlsx": f"/downloads/series/{sid}.xlsx",
            "parquet": f"/downloads/series/{sid}.parquet",
        },
    }

    if not rec["chartable"]:
        reason = {
            "empty": "This series is registered and published but its file "
                     "contains 0 data rows. Nothing is charted because there is "
                     "nothing to chart.",
            "cross_section": "This is a cross-section (one vintage, no year "
                             "column), so it has no time axis. Download it to "
                             "work with it.",
            "note": "This entry is a cross-project hand-off note, not an "
                    "observation series.",
        }.get(rec["kind"], "Not chartable from the file as published.")
        return JSONResponse({**base, "traces": [], "no_chart_reason": reason})

    src = package.CHOPPED / sid / f"{sid}.csv"
    if not src.is_file():
        raise HTTPException(404, f"no chopped CSV on disk for {sid}")
    df = pd.read_csv(src)

    measures = [c for c in rec["value_columns"] if c in df.columns]
    chosen = rec["value_column"]
    if chosen is None:
        chosen = measure if measure in measures else (measures[0] if measures else None)
    elif measure and measure in measures:
        chosen = measure
    if chosen is None:
        raise HTTPException(500, f"no measure column resolvable for {sid}")

    xcol = "year"
    group = rec["group_column"] if rec["group_column"] in df.columns else None
    df = df[df[chosen].notna()]

    traces = []
    capped_note = None
    if group:
        n_groups = int(df[group].nunique())
        groups = df[group].dropna().astype(str).unique().tolist()
        if n_groups > MAX_TRACES:
            means = df.assign(_v=_numeric(df, chosen)).groupby(group)["_v"].apply(
                lambda s: s.abs().mean())
            groups = means.sort_values(ascending=False).head(MAX_TRACES).index.astype(str).tolist()
            capped_note = (f"Showing the {len(groups)} largest of {n_groups} "
                           f"{group} values by mean absolute {chosen}. "
                           f"The download contains all {n_groups}.")
        for g in groups:
            sub = df[df[group].astype(str) == g].sort_values(xcol)
            traces.append({
                "name": str(g),
                "x": sub[xcol].astype(str).tolist(),
                "y": [None if pd.isna(v) else float(v) for v in _numeric(sub, chosen)],
            })
    elif rec["chart_mode"] == "multi_measure":
        sub = df.sort_values(xcol)
        for mcol in measures:
            traces.append({
                "name": mcol,
                "x": sub[xcol].astype(str).tolist(),
                "y": [None if pd.isna(v) else float(v) for v in _numeric(sub, mcol)],
            })
    else:
        sub = df.sort_values(xcol)
        traces.append({
            "name": rec["display_name"],
            "x": sub[xcol].astype(str).tolist(),
            "y": [None if pd.isna(v) else float(v) for v in _numeric(sub, chosen)],
        })

    return JSONResponse({
        **base,
        "x_label": "Year" if rec["year_format"] == "single_year" else "Flow period",
        "y_label": rec["units"],
        "measure": chosen,
        "measures": measures,
        "group_column": group,
        "capped_note": capped_note,
        "n_points": int(len(df)),
        "traces": traces,
    })
