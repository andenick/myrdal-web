# SITE_SPEC — population.heterodata.org

*(Canonical host renamed 2026-08-18 per ESTATE_PAIRING_HYPERPLAN_2026-08-18 P-4;
`myrdal.heterodata.org` 301s here. The site name "Myrdal" and its editorial scope
below are unchanged.)*

**Status: 🟡 DRAFT — awaiting user ratification.**
Editorial scope is the owner's call, not the builder's. Nothing below is settled until the user
ratifies it; until then it is the *proposed* boundary, written down so that it can be argued with
precisely rather than drifted through silently.

**Site:** `myrdal` · **Standard:** the site focus-spec standard (v1.0)
**Package:** `Myrdal_Web_v1.0.0` (Anu web package)
**Created:** 2026-07-29 · **Author:** the build agent · **Version:** 0.1-draft

> **Why this file exists.** Gerhard is a public-finance site whose underlying project is a tax and
> inequality dataset, and top-income-share material leaked onto it as "catalog-only". Nothing stopped
> it, because nothing had been written down. A SITE_SPEC is the only defence against that, and it has
> to exist *before* the copy is written, which is why this draft precedes ratification rather than
> following it.

---

```yaml
site: myrdal
thesis: >
  Population structure is a cause of economic outcomes, not a backdrop to them: age structure sets
  who can work and who must be supported, migration moves labour and demand between places, and
  fertility and mortality set both decades in advance.
audience: >
  Economists, demographers, graduate students and data-literate journalists who need the measured
  series behind a demographic claim, with its provenance and its gaps visible, and who will often
  want the file rather than the chart.
north_star: >
  A visitor can find the demographic series they need, see exactly how far it really runs and where
  it came from, and leave with it in CSV, XLSX or Parquet inside two clicks.
perspective: neutral
in_scope:
  - Population levels and age structure (country and US county)
  - The demographic transition — fertility, crude birth/death rates, life expectancy, under-5 mortality
  - Dependency ratios (youth, old-age, total)
  - Migration — international migrant stock and net migration; US internal county/state flows
  - Nativity and the foreign-born share
  - Long-run historical population (year 1 CE onward, Maddison / Clio-Infra)
  - Census-published race and ethnicity counts, AS POPULATION COMPOSITION
  - Cross-project feed series (XS001–XS003), labelled as feeds to sibling projects
out_of_scope:
  - Income and wealth distribution, inequality shares, DINA-style top-income series
    (this is the Gerhard drift; the fact that the WID is a SOURCE here does not make
    inequality a subject here — only WID's population variables are used)
  # NOTE: this file ships to visitors inside myrdal_code.zip, so it must not name
  # internal Arcanum project codenames. Describe the SUBJECT that is out of scope,
  # never the codename of the sibling project that owns it.
  - Health outcomes and health systems beyond mortality/life-expectancy as transition measures
    (health systems are a separate project's subject)
  - Labour-market outcomes beyond labour-force and unemployment counts as composition
    (labour-market outcomes are a separate project's subject)
  - Immigration policy advocacy or political commentary
  - Any population forecast produced by us. A publisher's own projections may be SHOWN, labelled as
    that publisher's projections and kept apart from observations; they are never extended,
    smoothed, or reported as coverage.
comparison_scope: >
  Global by construction — the World Development Indicators and Maddison panels are all countries,
  and truncating them would misrepresent the source. Sub-national detail is United States only,
  because that is the only sub-national panel in the package; the site must not imply otherwise.
  Charts cap the number of drawn lines and SAY SO; the download always contains every entity.
borderline_policy: >
  demote-with-explicit-framing. A series that is in the package but sits at the edge of the thesis
  (median household income D034; GDP per head D024) stays in the catalogue and the downloads, is
  NOT featured on the landing page or in a headline chart, and carries a one-line note saying why a
  demography site holds it (both exist as denominators/covariates for demographic measures). If a
  borderline item cannot be framed that way in one line, it is out of scope.
```

---

## Surfaces this spec governs

| Surface | Rule |
|---|---|
| `/` landing | Research Triad above the fold; at most three headline facts, each naming the series file it comes from |
| `/explore` | Every published series is listed, including the ones that cannot be charted — labelled, never hidden |
| `/data` | Every series downloadable in CSV + XLSX + Parquet; counts read from `WEB_MANIFEST.json`, never typed |
| `/code` | States which code is downloadable and which is not, and why |
| `/methodology` | Names every source; states every gap; defines liveness as the last real observation |
| `/about` | Carries the thesis and the in/out-of-scope lists in prose |

## Standing editorial rules

1. **Liveness is the last real observation.** Never a declared `end_year`, never a projection.
   The Census International Database series project to 2100 and are observed to 2024; the site says
   2024 and labels 2100 as the publisher's projection.
2. **Complete years only.** No part-year figure is shown beside full years.
3. **No number without a file.** Every figure in prose names the series id it comes from.
4. **A gap is content.** The two empty series, the three cross-sections and the note stub are named
   on `/methodology`. Removing them to tidy a count is forbidden.
5. **No JSON as a data download.** CSV / XLSX / Parquet. The registry is reachable only under
   `/metadata/` and labelled metadata.
6. **The counts are five different measures.** registered · published · with-data · chartable ·
   observations. They must never be forced equal to make a headline read better.

## Open questions for the owner (ratification gate)

1. **Race and ethnicity composition** — in scope as published population composition (as drafted), or
   out of scope to keep the site strictly on structure and movement? Myrdal's own *An American
   Dilemma* argues for the former; the risk of drift argues for care in framing.
2. **GDP per head (D024) and median household income (D034)** — keep as demoted covariates (as
   drafted), or drop from the site's catalogue and leave them to the sibling projects?
3. **Cross-project feed series (XS001–XS003)** — surface them publicly at all? They exist to feed
   sibling projects rather than to be read here.
4. **Site accent `#1d4ed8`** — proposed, unused elsewhere in the estate. Confirm or change.
5. **Code licence MIT** for the site/tooling bundle — estate convention, but the owner's call.
6. **Public repository** — none exists; the footer therefore shows no "Website source" button. Create
   one, or accept its absence?

## Version history

- 0.1-draft (2026-07-29) — first draft, written before any page copy. Not ratified.
