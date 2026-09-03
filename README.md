# Myrdal-web — source for population.heterodata.org

Source for **[population.heterodata.org](https://population.heterodata.org)** — the population site: long-run world population, the demographic transition, US county age structure, and internal migration. FastAPI app + Dockerfile + compose; the generated data
package mounts read-only (never ETL on the host). Health endpoint is **count-bearing** — a bare
200 proves nothing; `/healthz` reports mount state + series counts and 503s when the package is
missing.

## Run locally

```
# data package from the site's downloads page -> ./data/Myrdal_Web_v1.0.0
echo 'MYRDAL_DATA_DIR=$PWD/data/Myrdal_Web_v1.0.0' > .env
docker compose up -d --build
curl localhost:8100/healthz   # expect: package=mounted series=... (counts, not just 200)
```

Tests: `python -m pytest tests/ -q` (no data mount needed for the structure suite).

License: MIT. See LICENSE. Citation: CITATION.cff.

## Anu replication package

The [`anu/`](anu/) directory contains a complete data-replication package:
`series_registry.json` (the canonical data contract), fetch/process/validate scripts,
and Data Provenance Records. See [`anu/README.md`](anu/README.md) to reproduce the data.
