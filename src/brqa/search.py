"""A records-centre style data search: what is recorded within a radius of a site?

    python -m brqa.search TM165445 --radius 1000 --name "Example site"

A record is included if its grid square touches the search area, which is how records
centres report: a 1 km record can't be placed more exactly than its square. Records are
labelled ``inside`` when the whole square is within the search area and ``overlaps`` when
only part of it is. Quarantined records are left out, and so are records coarser than
``--max-square`` (2 km by default), which are counted in the report instead.

Writes ``reports/searches/<ref>_<radius>m.md`` and ``.csv``, and a GeoPackage with the site,
the search area and the records for QGIS.
"""
from __future__ import annotations

import argparse
import re
import sys

import geopandas as gpd
import pandas as pd
from shapely.geometry import box

from brqa.config import PROCESSED, REPORTS
from brqa.geo import parse_gridref


def load_records() -> gpd.GeoDataFrame:
    d = pd.read_csv(PROCESSED / "records_checked.csv.gz", dtype={"grid_ref": str, "issues": str},
                    keep_default_na=True)
    d = d[~d["blocking"].astype(bool) & d["grid_ref"].notna()].copy()
    sq = [parse_gridref(g) for g in d["grid_ref"]]
    geoms = [box(s.easting, s.northing, s.easting + s.size, s.northing + s.size) for s in sq]
    return gpd.GeoDataFrame(d, geometry=geoms, crs=27700)


def search(records: gpd.GeoDataFrame, ref: str, radius: float, max_square: int):
    site_sq = parse_gridref(ref)
    site = box(site_sq.easting, site_sq.northing, site_sq.easting + site_sq.size, site_sq.northing + site_sq.size)
    area = site.buffer(radius)
    hit = records[records.intersects(area)].copy()
    coarse = hit[hit["square_m"] > max_square]
    hit = hit[hit["square_m"] <= max_square].copy()
    hit["position"] = hit.within(area).map({True: "inside", False: "overlaps"})
    return site, area, hit, coarse


def species_table(hit: pd.DataFrame) -> pd.DataFrame:
    hit = hit.assign(unverified=~hit["verified"].astype(bool),
                     non_native=hit["establishment"].fillna("").str.contains("Non-native", case=False))
    g = hit.groupby(["taxon_group", "uksi_name"], dropna=False)
    t = pd.DataFrame({
        "common_name": g["common_name"].first(),
        "records": g.size(),
        "latest_year": g["year"].max(),
        "best_precision_m": g["square_m"].min(),
        "inside": g["position"].apply(lambda s: int((s == "inside").sum())),
        "unverified": g["unverified"].sum(),
        "non_native": g["non_native"].any(),
        "datasets": g["dataset"].nunique(),
    }).reset_index().sort_values(["taxon_group", "uksi_name"])
    return t


def main() -> int:
    ap = argparse.ArgumentParser(description="Records-centre style data search around a grid reference.")
    ap.add_argument("gridref", help="site grid reference, e.g. TM165445")
    ap.add_argument("--radius", type=float, default=1000, help="search radius in metres (default 1000)")
    ap.add_argument("--max-square", type=int, default=2000, help="coarsest square to include, metres (default 2000)")
    ap.add_argument("--name", default="", help="site name for the report")
    a = ap.parse_args()

    ref = re.sub(r"\s+", "", a.gridref).upper()
    records = load_records()
    site, area, hit, coarse = search(records, ref, a.radius, a.max_square)
    tab = species_table(hit)

    out = REPORTS / "searches"
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{ref}_{int(a.radius)}m"
    tab.to_csv(out / f"{stem}.csv", index=False)

    title = a.name or ref
    lines = [f"# Data search: {title}", "",
             f"Site {ref}, search radius {int(a.radius):,} m. Records come from the NBN Atlas and have passed the "
             "checks in `reports/qa_report.md`; quarantined records are left out.", "",
             f"- **{len(hit):,} records of {tab['uksi_name'].nunique():,} taxa** in "
             f"{tab['taxon_group'].nunique()} groups.",
             f"- {int((hit['position'] == 'inside').sum()):,} records are in squares wholly inside the search area; "
             f"{int((hit['position'] == 'overlaps').sum()):,} are in squares that only partly overlap it.",
             f"- {int((~hit['verified'].astype(bool)).sum()):,} records are not yet verified.",
             f"- {len(coarse):,} records in squares coarser than {a.max_square:,} m also touch the area and are "
             "not listed.",
             "- Conservation designations are not included: check the species against current legal and "
             "priority lists before advising.",
             "- The dataset holds only records the NBN Atlas assigns to the study area, so for a site near its "
             "edge, records just across the boundary are missing.", ""]
    show = tab.copy()
    show["non_native"] = show["non_native"].map({True: "yes", False: ""})
    show.columns = ["Group", "Taxon", "Common name", "Records", "Latest year", "Best precision (m)",
                    "In squares wholly inside", "Unverified", "Non-native", "Datasets"]
    cols = list(show.columns)
    lines += ["| " + " | ".join(cols) + " |", "|" + "|".join("---" for _ in cols) + "|"]
    for row in show.itertuples(index=False):
        lines.append("| " + " | ".join("" if pd.isna(v) else str(v) for v in row) + " |")
    (out / f"{stem}.md").write_text("\n".join(lines) + "\n")

    gpkg = PROCESSED / f"search_{stem}.gpkg"
    gpkg.unlink(missing_ok=True)
    gpd.GeoDataFrame({"gridref": [ref]}, geometry=[site], crs=27700).to_file(gpkg, layer="site", driver="GPKG")
    gpd.GeoDataFrame({"radius_m": [a.radius]}, geometry=[area], crs=27700).to_file(gpkg, layer="search_area",
                                                                                  driver="GPKG")
    keep = ["record_id", "uksi_name", "common_name", "taxon_group", "year", "grid_ref", "square_m", "position",
            "verification", "dataset", "licence", "geometry"]
    hit[keep].to_file(gpkg, layer="records", driver="GPKG")
    print(f"{stem}: {len(hit)} records, {tab['uksi_name'].nunique()} taxa -> {out / (stem + '.md')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
