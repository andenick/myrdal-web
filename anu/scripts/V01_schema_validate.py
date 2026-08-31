# ---------------------------------------------------------------------------
# Public replication package (anu/) - adapted from the Myrdal project pipeline.
# Workspace-internal store paths were replaced by environment variables with
# package-local defaults; every source is public (see ../dpr/ for provenance).
# Runs from anywhere: all paths are resolved relative to this file.
# ---------------------------------------------------------------------------
#!/usr/bin/env python3
"""
V01_schema_validate.py — Validate Myrdal's series_registry.json schema
conformance (Anu Framework Series ID Spec v2.2).

Checks:
  - every series has a series_id with valid prefix (D / XS)
  - required fields present: display_name, source, units, content_type, construction, publish
  - units field non-empty (Unit Documentation rule)
  - content_type in allowed set
  - construction in allowed set
  - XS-series carry xs_class + xs_attribution
  - formula-type series carry components + formula
  - coverage_years is a valid [start, end] pair
Exit code: 0 if all pass, 1 if any FAIL.
"""
from __future__ import annotations
import json
import sys
from pathlib import Path

REG = Path(__file__).resolve().parents[1] / "series_registry.json"
REQUIRED = {"display_name", "source", "units", "content_type", "construction", "publish"}
CONTENT_TYPES = {"time_series", "cross_sectional", "theoretical", "derived"}
CONSTRUCTIONS = {"direct", "formula", "composite"}


def main() -> int:
    data = json.loads(REG.read_text(encoding="utf-8"))
    series = data.get("series", {})
    errors: list[str] = []
    warns: list[str] = []

    for sid, s in series.items():
        prefix = "XS" if sid.startswith("XS") else (sid[0] if sid else "")
        if prefix not in {"D", "XS"}:
            errors.append(f"{sid}: invalid prefix '{prefix}' (must be D or XS)")
        if prefix == "XS":
            pass  # validated
        elif not sid.startswith("D"):
            errors.append(f"{sid}: invalid prefix (must be D or XS)")
        missing = REQUIRED - set(s.keys())
        if missing:
            errors.append(f"{sid}: missing required fields {sorted(missing)}")
        if s.get("units") in (None, "", "mixed"):
            errors.append(f"{sid}: missing/empty units (Unit Documentation rule)")
        if s.get("content_type") not in CONTENT_TYPES:
            errors.append(f"{sid}: content_type '{s.get('content_type')}' not in {CONTENT_TYPES}")
        if s.get("construction") not in CONSTRUCTIONS:
            errors.append(f"{sid}: construction '{s.get('construction')}' not in {CONSTRUCTIONS}")
        if prefix == "XS":
            if "xs_class" not in s:
                errors.append(f"{sid}: XS series missing xs_class")
            if "xs_attribution" not in s:
                warns.append(f"{sid}: XS series missing xs_attribution")
        if s.get("construction") == "formula":
            if "components" not in s:
                errors.append(f"{sid}: formula series missing components list")
            if "formula" not in s:
                errors.append(f"{sid}: formula series missing formula field")
        cy = s.get("coverage_years")
        if cy is not None:
            if not (isinstance(cy, list) and len(cy) == 2):
                errors.append(f"{sid}: coverage_years not a [start,end] pair: {cy}")

    print(f"[V01] Validated {len(series)} series.")
    if warns:
        print(f"[V01] WARN ({len(warns)}):")
        for w in warns:
            print(f"       {w}")
    if errors:
        print(f"[V01] FAIL ({len(errors)}):")
        for e in errors:
            print(f"       {e}")
        return 1
    print("[V01] PASS — all series schema-conformant.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
