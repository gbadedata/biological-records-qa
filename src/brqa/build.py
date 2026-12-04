"""Run every check on the fetched records and write the outputs.

``python -m brqa.build`` reads ``data/raw`` and writes:

* ``data/processed/records_checked.csv.gz``: every record with its reason codes
* ``data/processed/records_qa.gpkg``: layers for QGIS (British National Grid, EPSG:27700)
* ``data/processed/attribution.csv``: records by dataset, provider and licence
* ``reports/qa_report.md``: what the checks found
"""
from __future__ import annotations

import json
import sys
from datetime import date, datetime

import geopandas as gpd
import numpy as np
import pandas as pd
import pyogrio
from shapely.geometry import Point, box

from brqa import checks
from brqa.config import AREA, PROCESSED, RAW, REPORTS
from brqa.geo import format_gridref, precision_label

REVIEW_CODES = ["NAME_AND_KEY_DISAGREE", "NAME_MATCHED_TO_OTHER_TAXON", "GRIDREF_COORDS_DISAGREE",
                "OUTSIDE_AREA", "DUPLICATE_OTHER_DATASET"]


def load():
    recs = pd.read_csv(RAW / "nbn_records.csv.gz", dtype=str)
    names = pd.read_csv(RAW / "names_nbn_uksi.csv.gz", dtype=str)
    area = gpd.read_file(RAW / "boundary.geojson").to_crs(27700)
    land_path = RAW / "boundary_land.geojson"
    land = gpd.read_file(land_path).to_crs(27700) if land_path.exists() else area
    manifest = json.loads((RAW / "manifest.json").read_text())
    return recs, names, area, land, manifest


def run_checks(recs: pd.DataFrame, names: pd.DataFrame, area: gpd.GeoDataFrame, fetched: date) -> gpd.GeoDataFrame:
    issues = pd.Series("", index=recs.index)
    named, issues = checks.check_names(recs, names, issues)
    pl = checks.place(recs)
    squares, issues = checks.check_location(recs, pl, area, issues)
    event_date, issues = checks.check_dates(recs, fetched, AREA["first_year"], issues)
    issues = checks.check_verification(recs, issues)
    dup_group, issues = checks.check_duplicates(recs, pl, event_date, issues)
    issues = issues.str.strip(";")

    size = pl["sq_size"]
    out = pd.DataFrame({
        "record_id": recs["uuid"],
        "dataset": recs["dataResourceName"],
        "dataset_id": recs["dataResourceUid"],
        "provider": recs["dataProviderName"],
        "licence": recs["license"],
        **{c: named[c] for c in named.columns},
        "date": event_date.astype("string"),
        "year": pd.to_numeric(recs["year"], errors="coerce").astype("Int64"),
        "month": recs["month"],
        "grid_ref": recs["gridReference"],
        "square_m": size.astype("Int64"),
        "precision": [precision_label(int(s)) if pd.notna(s) else "none" for s in size],
        "place_method": pl["place_method"],
        "recorder": recs["recordedBy"],
        "verification": recs["identificationVerificationStatus"],
        "basis": recs["basisOfRecord"],
        "issues": issues,
        "n_issues": issues.apply(lambda s: len([x for x in s.split(";") if x])),
        "blocking": checks.blocking(issues),
        "review": issues.apply(lambda s: any(c in s.split(";") for c in REVIEW_CODES)),
        "duplicate_group": dup_group.astype("Int64"),
    })
    out["verified"] = out["verification"].fillna("").str.startswith("Accepted")
    centre = [Point(e + s / 2, n + s / 2) if pd.notna(e) else None
              for e, n, s in zip(pl["sq_e"], pl["sq_n"], pl["sq_size"])]
    gdf = gpd.GeoDataFrame(out, geometry=gpd.GeoSeries(centre, index=out.index, crs=27700))
    gdf.attrs["squares"] = squares
    return gdf


def one_km_squares(gdf: gpd.GeoDataFrame, area: gpd.GeoDataFrame) -> gpd.GeoDataFrame:
    """Summary per 1 km square, from records placed to 1 km or better that aren't quarantined."""
    use = gdf[(~gdf["blocking"]) & (gdf["square_m"] <= 1000) & gdf.geometry.notna()].copy()
    use["km_e"] = (use.geometry.x // 1000).astype(int) * 1000
    use["km_n"] = (use.geometry.y // 1000).astype(int) * 1000
    use["species_level"] = ~use["issues"].str.contains("NAME_ABOVE_SPECIES")
    g = use.groupby(["km_e", "km_n"])
    tab = pd.DataFrame({
        "records": g.size(),
        "taxa": g.apply(lambda d: d.loc[d["species_level"], "uksi_key"].nunique(), include_groups=False),
        "groups": g["taxon_group"].nunique(),
        "pct_verified": (g["verified"].mean() * 100).round(1),
        "first_year": g["year"].min(),
        "latest_year": g["year"].max(),
        "datasets": g["dataset_id"].nunique(),
        "top_group": g["taxon_group"].agg(lambda s: s.value_counts().index[0] if s.notna().any() else None),
    }).reset_index()
    geoms = [box(e, n, e + 1000, n + 1000) for e, n in zip(tab["km_e"], tab["km_n"])]
    sq = gpd.GeoDataFrame(tab, geometry=geoms, crs=27700)
    sq.insert(0, "grid_ref", [format_gridref(e, n, 1000) for e, n in zip(tab["km_e"], tab["km_n"])])
    a = area.geometry.union_all()
    sq["pct_in_area"] = (sq.geometry.intersection(a).area / 1e6 * 100).round(1)
    return sq.drop(columns=["km_e", "km_n"])


def attribution(gdf: pd.DataFrame) -> pd.DataFrame:
    return (gdf.groupby(["provider", "dataset", "licence"], dropna=False).size()
            .rename("records").reset_index().sort_values("records", ascending=False))


def write_gpkg(gdf: gpd.GeoDataFrame, sq: gpd.GeoDataFrame, area: gpd.GeoDataFrame, land: gpd.GeoDataFrame) -> None:
    path = PROCESSED / "records_qa.gpkg"
    path.unlink(missing_ok=True)
    keep = ["record_id", "uksi_name", "common_name", "taxon_group", "uksi_rank", "date", "year", "grid_ref",
            "precision", "square_m", "verification", "verified", "dataset", "licence", "issues", "n_issues",
            "blocking", "review", "geometry"]
    placed = gdf[gdf.geometry.notna()]
    placed[keep].to_file(path, layer="records", driver="GPKG")
    placed[placed["review"]][keep].to_file(path, layer="review_queue", driver="GPKG")
    sq.to_file(path, layer="squares_1km", driver="GPKG")
    area[["geometry"]].assign(name=AREA["name"].split(",")[0]).to_file(path, layer="area_boundary", driver="GPKG")
    land[["geometry"]].assign(name=AREA["name"].split(",")[0]).to_file(path, layer="area_land", driver="GPKG")
    q = pd.DataFrame(gdf[gdf["blocking"]].drop(columns="geometry"))
    pyogrio.write_dataframe(q.astype({c: "string" for c in q.columns if q[c].dtype == object}), path,
                            layer="quarantine", driver="GPKG")


def main() -> int:
    recs, names, area, land, manifest = load()
    fetched = datetime.fromisoformat(manifest["fetched_at"]).date()
    gdf = run_checks(recs, names, area, fetched)
    sq = one_km_squares(gdf, area)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(gdf.drop(columns="geometry")).to_csv(PROCESSED / "records_checked.csv.gz", index=False,
                                                     compression="gzip")
    attribution(gdf).to_csv(PROCESSED / "attribution.csv", index=False)
    write_gpkg(gdf, sq, area, land)
    from brqa.report import write_report
    write_report(gdf, sq, area, manifest)
    print(f"{len(gdf)} records, {int(gdf['blocking'].sum())} quarantined, {int(gdf['review'].sum())} for review, "
          f"{len(sq)} 1 km squares")
    return 0


if __name__ == "__main__":
    sys.exit(main())
