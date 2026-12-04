"""Run the checks on the real fetched records and test what comes out."""
import json
from datetime import datetime

import pandas as pd
import pytest

from brqa import build, checks
from brqa.config import RAW
from brqa.search import search

pytestmark = pytest.mark.skipif(not (RAW / "nbn_records.csv.gz").exists(), reason="run the fetch first")


@pytest.fixture(scope="module")
def result():
    recs, names, area, land, manifest = build.load()
    fetched = datetime.fromisoformat(manifest["fetched_at"]).date()
    gdf = build.run_checks(recs, names, area, fetched)
    return recs, gdf, area, manifest


def codes_of(gdf):
    return gdf["issues"].fillna("").str.split(";")


def test_nothing_lost(result):
    recs, gdf, _, manifest = result
    assert len(gdf) == len(recs) == manifest["nbn_atlas"]["records"]
    assert gdf["record_id"].is_unique


def test_every_code_is_known(result):
    _, gdf, _, _ = result
    seen = {c for cs in codes_of(gdf) for c in cs if c}
    assert seen <= set(checks.CODES)


def test_blocking_matches_codes(result):
    _, gdf, _, _ = result
    block = {c for c, (b, _) in checks.CODES.items() if b}
    expected = codes_of(gdf).apply(lambda cs: bool(block & set(cs)))
    assert (gdf["blocking"] == expected).all()


def test_rabbits_held_as_pygmy_shrews_are_caught(result):
    _, gdf, _, _ = result
    hit = gdf[codes_of(gdf).apply(lambda cs: "NAME_AND_KEY_DISAGREE" in cs)]
    rabbits = hit[(hit["supplied_name"] == "Oryctolagus cuniculus") & (hit["uksi_name"] == "Sorex minutus")]
    assert len(rabbits) >= 1
    assert rabbits["review"].all()


def test_duplicates_need_a_named_recorder(result):
    _, gdf, _, _ = result
    dup = gdf[codes_of(gdf).apply(lambda cs: any(c.startswith("DUPLICATE_") for c in cs))]
    rec = checks.norm_recorder(dup["recorder"])
    assert not rec.str.contains(checks._PLACEHOLDER).any()
    assert dup["duplicate_group"].notna().all()


def test_coordinates_fall_inside_the_named_square(result):
    # coordinates are either the square's centre (derived from the grid reference) or a GPS point
    # inside it (app records); either way they should lie in the square for nearly every record
    recs, gdf, _, _ = result
    from pyproj import Transformer
    from brqa.geo import parse_gridref
    t = Transformer.from_crs(4326, 27700, always_xy=True)
    m = recs["gridReference"].notna() & recs["decimalLatitude"].notna()
    x, y = t.transform(pd.to_numeric(recs.loc[m, "decimalLongitude"]), pd.to_numeric(recs.loc[m, "decimalLatitude"]))
    sq = [parse_gridref(g) for g in recs.loc[m, "gridReference"]]
    inside = [(s.easting - 5 <= a <= s.easting + s.size + 5) and (s.northing - 5 <= b <= s.northing + s.size + 5)
              for s, a, b in zip(sq, x, y)]
    assert sum(inside) / len(inside) > 0.999
    flagged = codes_of(gdf.loc[m]).apply(lambda cs: "GRIDREF_COORDS_DISAGREE" in cs)
    assert int(flagged.sum()) == len(inside) - sum(inside)


def test_squares_count_the_records_they_should(result):
    _, gdf, area, _ = result
    sq = build.one_km_squares(gdf, area)
    eligible = (~gdf["blocking"]) & (gdf["square_m"] <= 1000) & gdf.geometry.notna()
    assert int(sq["records"].sum()) == int(eligible.sum())
    assert (sq["taxa"] <= sq["records"]).all()


def test_search_returns_only_records_touching_the_area(result, tmp_path):
    _, gdf, _, _ = result
    import geopandas as gpd
    from shapely.geometry import box
    from brqa.geo import parse_gridref
    d = gdf[~gdf["blocking"] & gdf["grid_ref"].notna()].copy()
    sqs = [parse_gridref(g) for g in d["grid_ref"]]
    recs = gpd.GeoDataFrame(d.drop(columns="geometry"),
                            geometry=[box(s.easting, s.northing, s.easting + s.size, s.northing + s.size) for s in sqs],
                            crs=27700)
    site, area, hit, coarse = search(recs, "TM165445", 1000, 2000)
    assert len(hit) > 0
    assert hit.intersects(area).all()
    assert (hit["square_m"] <= 2000).all() and (coarse["square_m"] > 2000).all()
    assert set(hit["position"]) <= {"inside", "overlaps"}
