# biological-records-qa

[![CI](https://github.com/gbadedata/biological-records-qa/actions/workflows/ci.yml/badge.svg)](https://github.com/gbadedata/biological-records-qa/actions/workflows/ci.yml)
[![Build](https://github.com/gbadedata/biological-records-qa/actions/workflows/build.yml/badge.svg)](https://github.com/gbadedata/biological-records-qa/actions/workflows/build.yml)
![Python](https://img.shields.io/badge/python-3.11%20%7C%203.12-3776ab)
![Data](https://img.shields.io/badge/data-NBN%20Atlas%20%7C%20UKSI%20%7C%20ONS-2a78d6)
[![Licence: MIT](https://img.shields.io/badge/code-MIT-lightgrey)](LICENSE)

**Quality checks for UK biological records, run the way a local environmental records centre checks data before it joins the centre's dataset.** Every species name is checked against the UK Species Inventory, and every grid reference for validity and precision. Each location is tested against the area boundary, and each record's date, verification status and possible duplicates are checked. Every problem gets a reason code and nothing is dropped silently. The results come out as a written report, a GeoPackage for QGIS, and a data search around any grid reference.

The test area is **Ipswich Borough**: all **89,790** records the NBN Atlas holds there from 2015 onwards. They come from 95 datasets and 50 data providers and cover 1,927 taxa at species level or below. The records were fetched on 4 December 2026.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/taxa_per_square_dark.png">
  <img alt="Map of Ipswich Borough divided into 58 one-kilometre squares, shaded by the number of taxa recorded in each. The richest square, TM1743, has 604 taxa from 4,415 records. Most squares at the edge of the borough have fewer taxa." src="docs/img/taxa_per_square_light.png">
</picture>

[Quality report](reports/qa_report.md) · [Example data search](reports/searches/TM165445_1000m.md) · [QGIS guide](docs/qgis_guide.md) · [Attribution](data/processed/attribution.csv)

## Contents

- [At a glance](#at-a-glance)
- [Why this exists](#why-this-exists)
- [What the checks found](#what-the-checks-found)
- [Quick start](#quick-start)
- [How it works](#how-it-works)
- [Every check](#every-check)
- [Answering a data search](#answering-a-data-search)
- [Outputs](#outputs)
- [Mapping in QGIS](#mapping-in-qgis)
- [Tests and automation](#tests-and-automation)
- [Design decisions](#design-decisions)
- [Limitations](#limitations)
- [Data, licences and attribution](#data-licences-and-attribution)

## At a glance

| | Ipswich Borough, 2015 onwards |
|---|---|
| Records checked | 89,790 from 95 datasets and 50 providers |
| Taxa | 1,927 at species level or below |
| Taxon keys looked up in the UK Species Inventory | 2,146 (2,124 found) |
| Checks | 23 reason codes, 5 of which block a record |
| Quarantined | 2 records that can't be named, placed or dated |
| Sent for review | 107 records a verifier should look at |
| Kept with notes | everything else, each with its reason codes |
| Tests | 49, most of them run on the real fetched records |

## Why this exists

A records centre pulls together species records from national recording schemes, apps, surveys and local recorders, and each source has its own conventions. Before a record can help answer a planning enquiry, the centre has to be sure of four things. The record needs a current, valid name. It needs a place at a known precision and a usable date. And there needs to be some confidence it isn't counted twice. The NBN Atlas brings all of those sources together in one place, which makes it a good test bed: problems that would reach a records centre are visible here too.

## What the checks found

**Records held under the wrong species.** 14 records sent in as *Oryctolagus cuniculus* (Rabbit) carry the taxon key for *Sorex minutus* (Pygmy Shrew). The NBN Atlas follows the key, so Ipswich has 14 unverified "Pygmy Shrew" records that the recorder sent in as rabbits. Separately, one record sent in as *Pipistrellus sp.* carries the key for Common Pipistrelle. And 27 Mallard records sent with no key were matched by name to *Anas platyrhynchos x*, a hybrid form.

**Old keys and old names.** 264 records carry an older taxon key for a name that hasn't changed. Another 90 were sent in under a synonym, such as *Natrix natrix* for what is now *Natrix helvetica* (grass snake), or *Sylvia communis* for *Curruca communis* (whitethroat). The Atlas maps both cases to the current name. A records centre that imports the same records into a system with an older species dictionary has to make the same mapping, or the records for one species end up split.

**Damaged text.** 510 names from one dataset have author strings garbled by a text-encoding error at source, for example `Schifferm├╝ller` for Schiffermüller.

**Precision limits what a record can say.** 73.9% of records are placed to a 1 km square, 15.6% to a 2 km tetrad and only 8.6% to 100 m or better. A third of all records (29,766, or 33.2%) sit in squares that straddle the borough boundary, so they can't be confirmed as inside Ipswich at all. Another 13 records sit in squares 107 to 159 m outside the boundary. They still appear on the Atlas as Ipswich records, apparently because their coordinates were rounded to two decimal places, which moved them inside.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/img/precision_dark.png">
  <img alt="Bar chart of all 89,790 records by grid square size. 1 km: 66,331 records (73.9%). 2 km tetrad: 14,006 (15.6%). 10 m: 3,743 (4.2%). 100 m: 3,723 (4.1%). 10 km: 1,618 (1.8%). 1 m: 287 (0.3%). Points with no uncertainty: 44. 100 km: 38." src="docs/img/precision_light.png">
</picture>

**Duplicates need a named recorder.** Many datasets publish a placeholder such as "Withheld", "PTES volunteer" or "UKBMS Recorder" instead of the recorder's name. Two records that share a placeholder prove nothing: a butterfly transect, for example, records the same species on the same day in each of its sections.
- **With named recorders:** 548 records are possible repeats within a dataset, and 31 across datasets (for example, the same shieldbug in a non-native species scheme and in the national shieldbug scheme).
- **Where the recorder is withheld:** 6,850 British Trust for Ornithology records share species, date and square with a record in another BTO dataset. That includes 3,425 of the 9,322 records in the BTO/JNCC/RSPB partnership dataset. It looks like the same survey records published twice, but only the provider can confirm it.

**Verification.** 5,239 records (5.8%) haven't yet been reviewed by a verifier.

The full breakdown, with the datasets behind each finding, is in [the quality report](reports/qa_report.md). The code writes the report, so every figure in it comes straight from the data.

## Quick start

The fetched records are committed, so the checks run without a network connection:

```bash
git clone https://github.com/gbadedata/biological-records-qa
cd biological-records-qa
pip install -e ".[dev]"

python -m brqa.build                     # every check -> data/processed and reports/qa_report.md
python -m brqa.search TM165445 --radius 1000 --name "Example site"
python -m brqa.figures                   # the figures in this README -> docs/img
pytest                                   # 49 tests
```

To refresh the data from the NBN Atlas, run `python -m brqa.fetch` first. To check another area, change `AREA` in [`src/brqa/config.py`](src/brqa/config.py), which takes an NBN Atlas spatial layer and an ONS district code.

## How it works

```mermaid
flowchart LR
  A["NBN Atlas<br/>occurrence search"] -->|"sliced under the<br/>5,000-record cap"| R["89,790 records"]
  U["NBN Atlas species index<br/>(UK Species Inventory)"] --> N["2,146 taxon keys"]
  O["ONS boundaries<br/>BFE and BFC"] --> B["area boundary"]
  R & N & B --> C["checks: names, grid refs,<br/>boundary, dates,<br/>verification, duplicates"]
  C --> Q["quarantine<br/>(can't name, place or date)"]
  C --> G["GeoPackage for QGIS<br/>records, 1 km squares,<br/>review queue"]
  C --> S["data search<br/>around a grid reference"]
  C --> P["quality report<br/>and figures"]
```

- **Fetching.** The NBN Atlas occurrence search returns at most 5,000 records per query. The fetch therefore splits the query, using the facet filters the API itself returns: by year first, then month, then dataset, then species group. It keeps splitting until every slice is under the cap. The slices must add back up to the total with no repeated record ids, or the fetch fails. Ipswich came back in 93 slices. The fetch also records a SHA-256 hash of every file in [`data/raw/manifest.json`](data/raw/manifest.json).
- **Names.** Every taxon key in the records is looked up in the NBN Atlas species index, both the keys supplied and the keys matched. That index serves the UK Species Inventory and reports `nameAuthority: UKSI`. Supplied names are then compared with matched names after removing authors, subgenera and rank markers. Hybrid formulae are compared regardless of parent order, so "A x B" equals "B x A". Any difference that remains is classified as one of:
  - a synonym;
  - a superseded key;
  - a key that isn't a UKSI key;
  - a name and key that disagree;
  - a name matched to a different taxon.
- **Grid references.** British National Grid references are read as squares, not points, including 2 km tetrads (the DINTY letters) and 5 km quadrants. Coordinates are checked against the square they should fall in, with 5 m allowed for datum shifts. Where there is no grid reference, the coordinates and their uncertainty are used instead.
- **Boundary.** The in-area check uses the ONS full-extent boundary (BFE), which includes the Orwell estuary. The coastline-clipped version (BFC) would wrongly exclude waterbird records on the river, so it is used only for maps.
- **Duplicates.** Possible duplicates must match on taxon, date, square and a named recorder. Where the recorder is withheld, the record gets a separate flag that asks the provider rather than giving a verdict.

## Every check

Blocking checks send the record to quarantine. Every other check keeps the record and notes the problem in its `issues` column.

<details>
<summary>All 23 reason codes, with counts for Ipswich</summary>

| Area | Code | Records | Blocks | What it means |
|---|---|---:|:---:|---|
| Names | `NAME_NOT_IN_UKSI` | 2 | yes | The record's taxon key isn't in the UK Species Inventory |
|  | `NAME_AND_KEY_DISAGREE` | 15 |  | The supplied name and the supplied taxon key are different species; the key won |
|  | `NAME_MATCHED_TO_OTHER_TAXON` | 27 |  | The supplied name was matched to a different taxon that isn't one of its synonyms |
|  | `NAME_SUPPLIED_AS_SYNONYM` | 90 |  | Supplied under a synonym; the record uses the recommended name |
|  | `SUPPLIED_KEY_SUPERSEDED` | 264 |  | Supplied with an older taxon key for the same name; the record uses the current key |
|  | `SUPPLIED_KEY_NOT_IN_UKSI` | 84 |  | The supplied taxon key isn't a UKSI key, so the name was matched instead |
|  | `NAME_NOT_ACCEPTED_NOW` | 0 |  | The matched name is no longer the accepted name in the current UKSI |
|  | `NAME_ABOVE_SPECIES` | 511 |  | Identified only to genus or higher, so it can't count towards species lists |
|  | `NAME_ENCODING_DAMAGED` | 510 |  | The supplied name has characters damaged by a wrong text encoding |
| Place | `NO_LOCATION` | 0 | yes | No grid reference and no coordinates |
|  | `GRIDREF_INVALID` | 0 | yes | The grid reference can't be read |
|  | `GRIDREF_COORDS_DISAGREE` | 34 |  | The coordinates fall outside the square the grid reference names, often because they were rounded |
|  | `OUTSIDE_AREA` | 13 |  | The square lies wholly outside the area boundary |
|  | `SQUARE_CROSSES_BOUNDARY` | 29,766 |  | The square straddles the area boundary, so the record may be outside it |
|  | `PRECISION_10KM_OR_COARSER` | 1,656 |  | A 10 km square or coarser: too coarse for a site-level search |
|  | `PRECISION_NOT_A_SQUARE` | 44 |  | Placed by coordinates alone, not a grid square (all 44 here give no uncertainty either) |
| Date | `NO_DATE` | 0 | yes | No date |
|  | `DATE_IN_FUTURE` | 0 | yes | The date is after the data were fetched |
|  | `DATE_YEAR_ONLY` | 10 |  | Only the year is known |
| Verification | `NOT_VERIFIED` | 5,239 |  | Not yet reviewed by a verifier |
| Duplicates | `DUPLICATE_SAME_DATASET` | 548 |  | Same taxon, date, square and named recorder as another record in the same dataset (may be separate counts or life stages; check before removing) |
|  | `DUPLICATE_OTHER_DATASET` | 31 |  | Same taxon, date, square and named recorder as a record in a different dataset |
|  | `POSSIBLY_PUBLISHED_TWICE` | 6,858 |  | Same taxon, date and square as a record in another dataset from the same provider; the recorder is withheld, so only the provider can confirm it |

</details>

## Answering a data search

Records centres answer enquiries like "what is recorded within 1 km of this site?". The search does the same:

```bash
python -m brqa.search TM165445 --radius 1000 --name "Example site, central Ipswich"
```

It returns every usable record whose grid square touches the search area. It also reports how many of those squares lie wholly inside the area, and how many coarser records touch it but were left out. That is how to answer without overstating where a 1 km record is. For the example site, the [report](reports/searches/TM165445_1000m.md) opens with:

> - **20,980 records of 968 taxa** in 31 groups.
> - 3,289 records are in squares wholly inside the search area; 17,691 are in squares that only partly overlap it.
> - 1,551 records are not yet verified.
> - 1,656 records in squares coarser than 2,000 m also touch the area and are not listed.

The search then lists every taxon, with its record count, latest year, best precision, how many records sit in squares wholly inside the area, unverified records and whether the species is non-native. The results are also written to a GeoPackage, so they can be drawn and checked by hand in QGIS. The option `--max-square` sets the coarsest square to include (2,000 m by default).

## Outputs

| Output | What it is |
|---|---|
| [`reports/qa_report.md`](reports/qa_report.md) | What the checks found, with the datasets behind each finding |
| [`data/processed/records_qa.gpkg`](data/processed/records_qa.gpkg) | QGIS layers in British National Grid (EPSG:27700): `records`, `review_queue`, `squares_1km`, `area_boundary`, `area_land`, `quarantine` |
| [`data/processed/records_checked.csv.gz`](data/processed/records_checked.csv.gz) | Every record with its reason codes, UKSI name, precision and verification status |
| [`reports/searches/TM165445_1000m.md`](reports/searches/TM165445_1000m.md) | The example data search as a species list |
| [`data/processed/search_TM165445_1000m.gpkg`](data/processed/search_TM165445_1000m.gpkg) | The example data search as layers: the site, the search area and the record squares |
| [`data/processed/attribution.csv`](data/processed/attribution.csv) | Records by data provider, dataset and licence |
| [`docs/img/`](docs/img) | The figures in this README, in light and dark versions |

## Mapping in QGIS

[`docs/qgis_guide.md`](docs/qgis_guide.md) turns the GeoPackages into five maps:

- taxa per square;
- recording effort and verification;
- record precision;
- the review queue;
- the data search.

The guide also repeats the data search by hand in QGIS, as a cross-check on the Python version, and exports the layers for MapInfo users. The finished maps go in [`docs/maps/`](docs/maps).

## Tests and automation

The 49 tests cover five areas:

- **Grid references:** reading every square size from 1 m to 10 km, including tetrads and quadrants; rejecting malformed references; round trips between grid references and coordinates; and NBN uncertainty values as half the square's diagonal.
- **Names:** matching names that differ only by author, subgenus, rank marker, spacing or hybrid order, and telling apart the kinds of name problem.
- **The fetch:** slices that add up to the total and stay under the cap.
- **The real records:**
  - no record is lost, and every code is known;
  - quarantine matches the blocking codes;
  - the rabbits held as Pygmy Shrews are caught;
  - duplicates need a named recorder;
  - coordinates fall inside their squares;
  - the 1 km summaries count the right records;
  - the search returns only records whose squares touch the area.
- **The figures:** written in both themes, and identical on every run.

| Workflow | When it runs | What it does |
|---|---|---|
| [CI](.github/workflows/ci.yml) | every push and pull request | runs the tests on Python 3.11 and 3.12 |
| [Build](.github/workflows/build.yml) | when the code changes | reruns the checks, the search and the figures on the committed data, and commits the outputs |
| [Fetch and build](.github/workflows/fetch.yml) | by hand, from the Actions tab | fetches fresh records, names and boundaries, then builds, tests and commits everything |

```
src/brqa/
  config.py    study area and paths
  fetch.py     NBN Atlas records, UKSI names, ONS boundaries, manifest
  geo.py       British National Grid references as squares
  checks.py    the 23 reason codes
  build.py     runs the checks and writes the GeoPackage
  report.py    writes reports/qa_report.md
  search.py    data search around a grid reference
  figures.py   the README figures
tests/         49 tests
docs/          QGIS guide, maps and figures
data/raw/      fetched records, names and boundaries, with hashes
data/processed/  checked records and GeoPackages
reports/       quality report and data searches
```

## Design decisions

- **Nothing is dropped silently.** A record is quarantined only when it can't be named, placed or dated. Everything else is kept and carries its reason codes, so a verifier can see why a record was flagged and decide.
- **Records are squares, not points.** A 1 km record could be anywhere in its square, so the boundary test, the 1 km summaries and the data search all work on the square. Treating it as a point at the centre would overstate the precision.
- **The fetch has to prove it is complete.** It fails unless its slices add up to the Atlas's own total with no repeated record, so a missed page can't pass unnoticed.
- **Duplicates need evidence.** A shared placeholder recorder isn't evidence of the same observation, so those records get a question for the provider rather than a duplicate flag.
- **The data can be reproduced.** The raw files are committed with their hashes and the fetch time, and every figure in the report and in this README is regenerated from them.

## Limitations

- **Name source.** Names are checked against the UKSI as served by the NBN Atlas species index, not the Natural History Museum's release file. The Museum's download sits behind a browser check that scripts can't pass. A copy downloaded by hand can be added as a cross-check with `python -m brqa.fetch --uksi-file <file.xlsx>`.
- **No designations.** The data search lists species but not their conservation designations. Check those against current legal and priority lists before advising anyone.
- **Edge of the area.** Only records the NBN Atlas assigns to Ipswich are fetched, so a search near the borough edge misses records just over it.
- **Sensitive species.** The Atlas has already blurred the locations of sensitive species, and that is respected here.
- **Withheld recorders.** Duplicate detection can't see through a withheld recorder. The "possibly published twice" flag is a question for the provider, not a verdict.
- **Snapshot.** The data are a snapshot taken on the fetch date in `data/raw/manifest.json`.

## Data, licences and attribution

- **Species records:** [NBN Atlas](https://nbnatlas.org), used under each dataset's own licence. By licence, that is 73,163 records under CC-BY-NC, 9,488 under OGL, 6,774 under CC-BY and 365 under CC0. Every provider and dataset is credited in [`attribution.csv`](data/processed/attribution.csv). This is a non-commercial analysis.
- **Names:** UK Species Inventory, Natural History Museum, via the NBN Atlas species index.
- **Boundaries:** Office for National Statistics, Local Authority Districts (May 2024), Open Government Licence v3.0. Contains OS data © Crown copyright and database right 2024.
- **Code:** [MIT](LICENSE).
