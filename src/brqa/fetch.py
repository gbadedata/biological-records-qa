"""Fetch the raw inputs: NBN Atlas records, their names in the UK Species Inventory, and the area boundary.

Run with ``python -m brqa.fetch``. Everything lands in ``data/raw`` with a manifest
recording where each file came from, when, and its SHA-256.

The NBN Atlas occurrence search returns at most 5,000 records for any one query
(startIndex + pageSize may not pass 5,000), so the query is split into slices using
the facet filters the API itself returns (year, then month, then data resource)
until every slice is under the cap. The slices must add back up to the total, and
every record id must be unique, or the fetch fails.

Names are checked against the UK Species Inventory (UKSI) as served by the NBN Atlas
species index, which reports ``nameAuthority: UKSI`` for each name. The Natural History
Museum's own download of the UKSI sits behind a browser check that scripts can't pass,
so it isn't fetched here. A copy downloaded by hand can be added as a cross-check with
``python -m brqa.fetch --uksi-file <path to the .xlsx>``.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import pandas as pd
import requests

from brqa.config import AREA, RAW

NBN_SEARCH = "https://records-ws.nbnatlas.org/occurrences/search"
NBN_SPECIES = "https://species-ws.nbnatlas.org/species/"
ONS_LAD = (
    "https://services1.arcgis.com/ESMARspQHYMw9BZ9/arcgis/rest/services/"
    "Local_Authority_Districts_May_2024_Boundaries_UK_{kind}/FeatureServer/0/query"
)

CAP = 5000          # NBN Atlas limit on startIndex + pageSize
PAGE = 1000         # NBN Atlas asks for no more than 1,000 per page
SPLIT_FIELDS = ["year", "month", "data_resource_uid", "species_group"]

FIELDS = [
    "uuid", "occurrenceID", "dataProviderName", "dataResourceUid", "dataResourceName", "license",
    "raw_scientificName", "raw_taxonId", "raw_vernacularName", "scientificName", "taxonConceptID",
    "vernacularName", "taxonRank", "kingdom", "phylum", "classs", "order", "family", "genus",
    "speciesGroups", "eventDate", "year", "month", "gridReference", "decimalLatitude",
    "decimalLongitude", "coordinateUncertaintyInMeters", "recordedBy", "identificationVerificationStatus",
    "basisOfRecord", "vitality", "assertions",
]

TVK_RE = re.compile(r"^[A-Z]{6}\d{10}$")
UA = {"User-Agent": "biological-records-qa (github.com/gbadedata/biological-records-qa)"}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def get_json(url: str, params: list[tuple[str, str]] | dict, tries: int = 5) -> dict:
    for attempt in range(tries):
        try:
            r = requests.get(url, params=params, headers=UA, timeout=120)
            if r.status_code == 200:
                return r.json()
            if r.status_code in (429, 500, 502, 503, 504):
                time.sleep(int(r.headers.get("Retry-After", 2 ** attempt * 5)))
                continue
            r.raise_for_status()
        except requests.RequestException:
            if attempt == tries - 1:
                raise
            time.sleep(2 ** attempt * 5)
    raise RuntimeError(f"gave up on {url}")


# ---------------------------------------------------------------- NBN Atlas
def nbn_params(fqs: list[str], **extra) -> list[tuple[str, str]]:
    p = [("q", AREA["nbn_q"])] + [("fq", f) for f in AREA["nbn_fq"] + fqs]
    p += [(k, str(v)) for k, v in extra.items()]
    return p


def nbn_count(fqs: list[str]) -> int:
    return int(get_json(NBN_SEARCH, nbn_params(fqs, pageSize=0))["totalRecords"])


def plan_slices(fqs: list[str], total: int, depth: int = 0) -> list[tuple[list[str], int]]:
    """Split the query until every slice is within the API cap."""
    if total <= CAP:
        return [(fqs, total)]
    if depth >= len(SPLIT_FIELDS):
        raise RuntimeError(f"cannot split {fqs} ({total} records) under the cap")
    field = SPLIT_FIELDS[depth]
    res = get_json(NBN_SEARCH, nbn_params(fqs, pageSize=0, facets=field, flimit=-1))
    facets = res.get("facetResults") or []
    values = facets[0]["fieldResult"] if facets else []
    out, covered = [], 0
    for v in values:
        out += plan_slices(fqs + [v["fq"]], int(v["count"]), depth + 1)
        covered += int(v["count"])
    missing = total - covered
    if missing:  # records with no value for this field
        out += plan_slices(fqs + [f"-{field}:*"], nbn_count(fqs + [f"-{field}:*"]), depth + 1)
    return out


def fetch_slice(fqs: list[str], n: int) -> list[dict]:
    rows: list[dict] = []
    for start in range(0, n, PAGE):
        res = get_json(NBN_SEARCH, nbn_params(fqs, pageSize=PAGE, startIndex=start, sort="id", dir="asc"))
        rows += res.get("occurrences") or []
        time.sleep(0.3)
    if len(rows) != n:
        raise RuntimeError(f"slice {fqs}: expected {n}, got {len(rows)}")
    return rows


def flatten(o: dict) -> dict:
    row = {}
    for f in FIELDS:
        v = o.get(f)
        row[f] = " | ".join(map(str, v)) if isinstance(v, list) else v
    return row


def fetch_nbn(manifest: dict) -> None:
    total = nbn_count([])
    slices = plan_slices([], total)
    print(f"NBN Atlas: {total} records in {len(slices)} slices", flush=True)
    rows: list[dict] = []
    for i, (fqs, n) in enumerate(slices, 1):
        if n:
            rows += [flatten(o) for o in fetch_slice(fqs, n)]
        if i % 20 == 0:
            print(f"  {i}/{len(slices)} slices, {len(rows)} records", flush=True)
    df = pd.DataFrame(rows, columns=FIELDS)
    dupes = int(df["uuid"].duplicated().sum())
    if len(df) != total or dupes:
        raise RuntimeError(f"fetched {len(df)} rows ({dupes} repeated ids) against a total of {total}")
    df = df.sort_values("uuid")
    out = RAW / "nbn_records.csv.gz"
    with gzip.open(out, "wt", encoding="utf-8", newline="") as fh:
        df.to_csv(fh, index=False)
    manifest["nbn_atlas"] = {
        "endpoint": NBN_SEARCH, "q": AREA["nbn_q"], "fq": AREA["nbn_fq"], "records": int(len(df)),
        "slices": len(slices), "file": out.name, "sha256": sha256(out),
    }


# ---------------------------------------------------------------- names (UKSI via the NBN Atlas)
NAME_FIELDS = ["guid", "nameString", "author", "rankString", "rankID", "taxonomicStatus", "nameAuthority",
               "acceptedConceptID", "acceptedConceptName", "parentGuid"]


def lookup_name(key: str) -> dict:
    row = {"requested": key, "found": False}
    for attempt in range(5):
        try:
            r = requests.get(NBN_SPECIES + quote(key, safe=""), headers=UA, timeout=60)
        except requests.RequestException:
            time.sleep(2 ** attempt * 3)
            continue
        if r.status_code == 404:
            return row
        if r.status_code in (429, 500, 502, 503, 504):
            time.sleep(int(r.headers.get("Retry-After", 2 ** attempt * 3)))
            continue
        r.raise_for_status()
        a = r.json()
        tc = a.get("taxonConcept") or {}
        row.update({f: tc.get(f) for f in NAME_FIELDS})
        row.update({
            "found": True,
            "commonName": next((c.get("nameString") for c in a.get("commonNames") or [] if c.get("nameString")), None),
            "speciesGroup": " | ".join(a.get("speciesGroup") or []),
            "taxonGroup": a.get("taxonGroup_s"),
            "establishmentMeans": a.get("establishmentMeans"),
            "synonyms": " | ".join(f"{x.get('nameString')}={x.get('guid')}" for x in a.get("synonyms") or []),
        })
        return row
    raise RuntimeError(f"gave up looking up {key}")


def fetch_names(manifest: dict) -> None:
    recs = pd.read_csv(RAW / "nbn_records.csv.gz", dtype=str)
    allkeys = (set(recs["taxonConceptID"].dropna()) | set(recs["raw_taxonId"].dropna())) - {""}
    keys = sorted(k for k in allkeys if TVK_RE.match(k))
    print(f"Names: looking up {len(keys)} taxon version keys ({len(allkeys) - len(keys)} other ids skipped)", flush=True)
    with ThreadPoolExecutor(max_workers=4) as pool:
        rows = list(pool.map(lookup_name, keys))
    df = pd.DataFrame(rows).sort_values("requested")
    out = RAW / "names_nbn_uksi.csv.gz"
    df.to_csv(out, index=False, compression="gzip")
    manifest["names"] = {
        "source": "NBN Atlas species index (UK Species Inventory), " + NBN_SPECIES + "{key}",
        "keys": len(keys), "found": int(df["found"].sum()), "not_tvk_format": sorted(allkeys - set(keys))[:50],
        "file": out.name, "sha256": sha256(out),
    }


def extract_uksi_file(path: Path, manifest: dict) -> None:
    """Optional cross-check: keep the rows of a hand-downloaded UKSI release that the records use."""
    blob = path.read_bytes()
    sheets = pd.read_excel(io.BytesIO(blob), sheet_name=None, dtype=str)

    recs = pd.read_csv(RAW / "nbn_records.csv.gz", dtype=str)
    want_keys = set(recs["taxonConceptID"].dropna()) | set(recs["raw_taxonId"].dropna())
    want_names = set(recs["raw_scientificName"].dropna()) | set(recs["scientificName"].dropna())

    def hits(df: pd.DataFrame, keys: set[str], names: set[str]) -> pd.Series:
        m = pd.Series(False, index=df.index)
        for c in df.columns:
            col = df[c].astype(str)
            m |= col.isin(keys) | col.isin(names)
        return m

    schema = {name: {"rows": int(len(df)), "columns": list(df.columns),
                     "sample": df.head(3).fillna("").to_dict("records")} for name, df in sheets.items()}
    keys: set[str] = set()
    for df in sheets.values():
        first = df[hits(df, want_keys, want_names)]
        keys |= {v for v in first.astype(str).values.ravel() if TVK_RE.match(v)}
    kept = {name: df[hits(df, keys, set())] for name, df in sheets.items()}
    for name, df in kept.items():
        safe = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_").lower()
        df.to_csv(RAW / f"uksi_{safe}.csv.gz", index=False, compression="gzip")
    (RAW / "uksi_schema.json").write_text(json.dumps(schema, indent=1, default=str))
    manifest["uksi_file"] = {
        "dataset": "UK Species Inventory - Simplified copy, Natural History Museum (CC BY)",
        "doi": "https://doi.org/10.5519/0070624", "file": path.name,
        "sha256_source": hashlib.sha256(blob).hexdigest(),
        "extract_rows": {k: int(len(v)) for k, v in kept.items()},
    }


# ---------------------------------------------------------------- boundary
def fetch_boundary(manifest: dict) -> None:
    """Full extent (BFE, includes estuaries) for the in-area checks; clipped to the coast (BFC) for maps."""
    params = {"where": f"LAD24CD='{AREA['lad_code']}'", "outFields": "LAD24CD,LAD24NM", "outSR": 4326, "f": "geojson"}
    files = {}
    for kind, name in (("BFE", "boundary.geojson"), ("BFC", "boundary_land.geojson")):
        gj = get_json(ONS_LAD.format(kind=kind), params)
        if len(gj.get("features", [])) != 1:
            raise RuntimeError(f"expected exactly one {kind} boundary feature")
        out = RAW / name
        out.write_text(json.dumps(gj))
        files[name] = {"version": kind, "sha256": sha256(out)}
    manifest["boundary"] = {
        "dataset": "Local Authority Districts (May 2024) Boundaries UK, BFE and BFC, Office for National Statistics",
        "licence": "Open Government Licence v3.0; contains OS data (c) Crown copyright and database right 2024",
        "code": AREA["lad_code"], "files": files,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--uksi-file", type=Path, help="hand-downloaded UKSI Simplified Copy .xlsx (optional)")
    args = ap.parse_args()
    RAW.mkdir(parents=True, exist_ok=True)
    mpath = RAW / "manifest.json"
    manifest = json.loads(mpath.read_text()) if mpath.exists() else {}
    if args.uksi_file:
        extract_uksi_file(args.uksi_file, manifest)
    else:
        manifest.update({"fetched_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "area": AREA["name"]})
        fetch_boundary(manifest)
        fetch_nbn(manifest)
        fetch_names(manifest)
    mpath.write_text(json.dumps(manifest, indent=2))
    print(json.dumps(manifest, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
