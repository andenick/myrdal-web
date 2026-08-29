"""app/downloads.py — file serving for the Myrdal site.

DOWNLOAD_AND_FORMATS_STANDARD.md: **CSV, XLSX and Parquet. Never JSON as a data
download.** All three formats are PRE-GENERATED on the workstation by
``tools/build_web_package.py`` and shipped inside the read-only package mount, so
this module only ever streams a file that already exists — nothing is derived on
the serving box (``the estate resource policy``).

``series_registry.json`` is reachable, but only under ``/metadata/`` and labelled
as metadata, which is the one carve-out both the standard and the D13 no-JSON
check allow.

The data root comes from ``app/package.py`` and nowhere else.
"""
from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from app import package

router = APIRouter(tags=["downloads"])

MEDIA = {
    ".csv": "text/csv; charset=utf-8",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".parquet": "application/octet-stream",
    ".zip": "application/zip",
    ".md": "text/markdown; charset=utf-8",
    ".cff": "text/plain; charset=utf-8",
    ".json": "application/json",
}

DATA_ZIP = package.BUNDLES / "data" / "myrdal_data.zip"
CODE_ZIP = package.BUNDLES / "code" / "myrdal_code.zip"
DATA_BUNDLE_MANIFEST = package.BUNDLES / "data" / "BUNDLE_MANIFEST.csv"


def _send(path: Path, filename: str | None = None) -> FileResponse:
    if not path.is_file():
        raise HTTPException(404, f"not available: {filename or path.name}")
    return FileResponse(
        path,
        media_type=MEDIA.get(path.suffix.lower(), "application/octet-stream"),
        filename=filename or path.name,
    )


@router.get("/downloads/series/{sid}.csv")
def series_csv(sid: str):
    return _send(package.CHOPPED / sid / f"{sid}.csv", f"myrdal_{sid}.csv")


@router.get("/downloads/series/{sid}.xlsx")
def series_xlsx(sid: str):
    return _send(package.CHOPPED_XLSX / sid / f"{sid}.xlsx", f"myrdal_{sid}.xlsx")


@router.get("/downloads/series/{sid}.parquet")
def series_parquet(sid: str):
    return _send(package.CHOPPED_PARQUET / sid / f"{sid}.parquet",
                 f"myrdal_{sid}.parquet")


@router.get("/downloads/myrdal_data.zip")
def data_bundle():
    return _send(DATA_ZIP)


@router.get("/downloads/myrdal_code.zip")
def code_bundle():
    return _send(CODE_ZIP)


@router.get("/downloads/BUNDLE_MANIFEST.csv")
def bundle_manifest():
    """Per-member bytes + sha256 for the data bundle, and its TOTAL row.

    The on-page size label is rendered FROM this file's TOTAL row, never typed
    (kit lesson FN-3); publishing it lets a reader check the label themselves.
    """
    return _send(DATA_BUNDLE_MANIFEST)


@router.get("/downloads/data_dictionary.csv")
def data_dictionary():
    return _send(package.DICTIONARY, "myrdal_data_dictionary.csv")


@router.get("/downloads/PROVENANCE.csv")
def provenance():
    return _send(package.PROVENANCE, "myrdal_provenance.csv")


@router.get("/downloads/TERMS.md")
def terms():
    return _send(package.TERMS, "myrdal_terms.md")


@router.get("/downloads/CITATION.cff")
def citation():
    return _send(package.CITATION, "myrdal_CITATION.cff")


@router.get("/metadata/series_registry.json")
def series_registry():
    """METADATA, not a data offering — hence the /metadata/ prefix.

    DOWNLOAD_AND_FORMATS_STANDARD.md bans JSON as a *data* format; the kit's own
    bundle rule and the D13 no-JSON check both permit JSON under `metadata/`.
    """
    return _send(package.REGISTRY, "myrdal_series_registry.json")
