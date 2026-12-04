"""Record checks, each with a reason code.

A record is never dropped silently. Every problem found is written to the record's
``issues`` column as a code from ``CODES``; a record with a *blocking* code also goes to
the quarantine table, because it can't be placed, dated or named. Everything else stays
in the dataset with its flags, so whoever uses it can decide.
"""
from __future__ import annotations

import re
from datetime import date

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer
from shapely.geometry import box

from brqa.geo import parse_gridref, size_from_uncertainty

# code: (blocking?, plain description)
CODES = {
    # names
    "NAME_NOT_IN_UKSI": (True, "the record's taxon key isn't in the UK Species Inventory"),
    "NAME_AND_KEY_DISAGREE": (False, "the supplied name and the supplied taxon key are different species; the key won"),
    "NAME_MATCHED_TO_OTHER_TAXON": (False, "the supplied name was matched to a different taxon that isn't one of its synonyms"),
    "NAME_SUPPLIED_AS_SYNONYM": (False, "supplied under a synonym; the record uses the recommended name"),
    "SUPPLIED_KEY_SUPERSEDED": (False, "supplied with an older taxon key for the same name; the record uses the current key"),
    "SUPPLIED_KEY_NOT_IN_UKSI": (False, "the supplied taxon key isn't a UKSI key, so the name was matched instead"),
    "NAME_NOT_ACCEPTED_NOW": (False, "matched name is no longer the accepted name in the current UKSI"),
    "NAME_ABOVE_SPECIES": (False, "identified only to genus or higher, so it can't count towards species lists"),
    "NAME_ENCODING_DAMAGED": (False, "supplied name has characters damaged by a wrong text encoding"),
    # location
    "NO_LOCATION": (True, "no grid reference and no coordinates"),
    "GRIDREF_INVALID": (True, "grid reference can't be read"),
    "GRIDREF_COORDS_DISAGREE": (False, "coordinates fall outside the square the grid reference names (often because "
                                       "they were rounded)"),
    "OUTSIDE_AREA": (False, "the square lies wholly outside the area boundary"),
    "SQUARE_CROSSES_BOUNDARY": (False, "the square straddles the area boundary, so the record may be outside it"),
    "PRECISION_10KM_OR_COARSER": (False, "10 km square or coarser: too coarse for a site-level search"),
    "PRECISION_NOT_A_SQUARE": (False, "point with an uncertainty radius rather than a grid square"),
    # date
    "NO_DATE": (True, "no date"),
    "DATE_IN_FUTURE": (True, "date is after the data were fetched"),
    "DATE_YEAR_ONLY": (False, "only the year is known"),
    # verification
    "NOT_VERIFIED": (False, "not yet reviewed by a verifier"),
    # duplicates
    "DUPLICATE_SAME_DATASET": (False, "possible duplicate: same taxon, date, square and named recorder as another record "
                                      "in the same dataset (may be separate counts or life stages; check before removing)"),
    "DUPLICATE_OTHER_DATASET": (False, "possible duplicate: same taxon, date, square and named recorder as a record in "
                                       "a different dataset"),
    "POSSIBLY_PUBLISHED_TWICE": (False, "same taxon, date and square as a record in another dataset from the same "
                                        "provider; the recorder is withheld, so only the provider can confirm it"),
}

# recorder values that name nobody: matching on them proves nothing
_PLACEHOLDER = re.compile(r"withheld|anonymous|unknown|^public$|volunteer|\buser\b|\brecorder\b|not recorded|^n/?a$")

_TO_BNG = Transformer.from_crs(4326, 27700, always_xy=True)


def _add(issues: pd.Series, mask, code: str) -> pd.Series:
    mask = pd.Series(mask, index=issues.index).fillna(False).astype(bool)
    return issues.where(~mask, issues + ";" + code)


def norm_name(s: pd.Series) -> pd.Series:
    return s.fillna("").str.replace(r"\s+", " ", regex=True).str.strip()


def norm_recorder(s: pd.Series) -> pd.Series:
    return s.fillna("").str.lower().str.replace(r"[^a-z0-9|]+", " ", regex=True).str.strip()


# ---------------------------------------------------------------- names
_SUBGENUS = re.compile(r" \([A-Z][a-z]+\)")
_MOJIBAKE = re.compile("[\u2500-\u257f\u00c3\u00c2\ufffd]")


_RANK_MARKERS = re.compile(r"\b(subsp|ssp|var|f|forma|agg|s\.l|s\.s)\.?(?=\s|$)")


def canonical(name: str) -> str:
    """Name without subgenus, rank markers, extra spaces or case differences.

    Hybrid formulae are reduced to their sorted parents, so "A x B = C" equals "B x A = C".
    """
    s = _SUBGENUS.sub("", re.sub(r"\s+", " ", str(name or ""))).strip().lower()
    if " x " in s:
        s = s.split(" = ")[0]
        parts = [p.strip() for p in s.split(" x ")]
        genus = parts[0].split()[0] if parts and parts[0] else ""
        eps = sorted(p.split()[-1] for p in parts if p)
        return genus + " x " + " ".join(eps)
    return re.sub(r"\s+", " ", _RANK_MARKERS.sub("", s)).strip()


def same_name(supplied: str, matched: str) -> bool:
    """True if the supplied name is the matched name, perhaps with an author or qualifier added."""
    s, m = canonical(supplied), canonical(matched)
    if not s or not m:
        return False
    k = len(m.split())
    return s == m or " ".join(s.split()[:k]) == m


def _synonym_names(cell) -> set[str]:
    if not isinstance(cell, str) or not cell:
        return set()
    return {canonical(x.split("=")[0]) for x in cell.split(" | ")}


def classify_name(supplied: str, supplied_key: str, key: str, n: pd.DataFrame) -> str | None:
    """Why the supplied name or key differs from the one the record is held under, or None."""
    in_index = n.index
    if supplied_key and supplied_key != key:
        if supplied_key not in in_index or str(n.at[supplied_key, "found"]).lower() != "true":
            return "SUPPLIED_KEY_NOT_IN_UKSI"
        if str(n.at[supplied_key, "taxonomicStatus"]) == "synonym":
            if key in in_index and same_name(supplied or n.at[supplied_key, "nameString"], n.at[key, "nameString"]):
                return "SUPPLIED_KEY_SUPERSEDED"
            return "NAME_SUPPLIED_AS_SYNONYM"
    if not supplied or key not in in_index:
        return None
    matched = n.at[key, "nameString"]
    if same_name(supplied, matched):
        return None
    if canonical(supplied).split(" (")[0] in _synonym_names(n.at[key, "synonyms"]) or any(
            same_name(supplied, x) for x in _synonym_names(n.at[key, "synonyms"])):
        return "NAME_SUPPLIED_AS_SYNONYM"
    if str(n.at[key, "rankString"]) in ("species aggregate", "species sensu lato") and \
            canonical(supplied).split()[:2] == canonical(matched).replace("/", " ").split()[:2]:
        return None  # mapped to the aggregate that contains it, as recording schemes do
    rank = pd.to_numeric(n.at[key, "rankID"], errors="coerce")
    if re.search(r"\bspp?\.?$", canonical(supplied)) and pd.notna(rank) and rank < 6950:
        return None  # "vole spp" held at subfamily level: vague, but consistent
    if supplied_key and supplied_key == key:
        return "NAME_AND_KEY_DISAGREE"
    return "NAME_MATCHED_TO_OTHER_TAXON"


def check_names(df: pd.DataFrame, names: pd.DataFrame, issues: pd.Series) -> tuple[pd.DataFrame, pd.Series]:
    n = names.set_index("requested")
    found = n["found"].astype(str).str.lower().eq("true")
    key = df["taxonConceptID"].fillna("")
    matched_ok = key.map(found).fillna(False).astype(bool)
    issues = _add(issues, ~matched_ok, "NAME_NOT_IN_UKSI")

    supplied = df["raw_scientificName"].fillna("")
    supplied_key = df["raw_taxonId"].fillna("")
    combos = pd.DataFrame({"s": supplied, "sk": supplied_key, "k": key}).drop_duplicates()
    combos["why"] = [classify_name(a, b, c, n) for a, b, c in combos.itertuples(index=False)]
    why = pd.DataFrame({"s": supplied, "sk": supplied_key, "k": key}).merge(
        combos, on=["s", "sk", "k"], how="left")["why"].to_numpy()
    for code in ("NAME_AND_KEY_DISAGREE", "NAME_MATCHED_TO_OTHER_TAXON", "NAME_SUPPLIED_AS_SYNONYM",
                 "SUPPLIED_KEY_SUPERSEDED", "SUPPLIED_KEY_NOT_IN_UKSI"):
        issues = _add(issues, matched_ok & (why == code), code)

    status = key.map(n["taxonomicStatus"]).fillna("")
    issues = _add(issues, matched_ok & status.ne("") & status.ne("accepted"), "NAME_NOT_ACCEPTED_NOW")
    rank_id = pd.to_numeric(key.map(n["rankID"]), errors="coerce")
    issues = _add(issues, matched_ok & (rank_id < 6950), "NAME_ABOVE_SPECIES")
    issues = _add(issues, supplied.str.contains(_MOJIBAKE), "NAME_ENCODING_DAMAGED")

    out = pd.DataFrame({
        "uksi_key": key.replace("", np.nan),
        "uksi_name": key.map(n["nameString"]),
        "uksi_author": key.map(n["author"]),
        "uksi_rank": key.map(n["rankString"]),
        "common_name": key.map(n["commonName"]),
        "taxon_group": key.map(n["taxonGroup"]),
        "establishment": key.map(n["establishmentMeans"]),
        "supplied_name": df["raw_scientificName"].str.strip(),
        "supplied_common_name": df["raw_vernacularName"],
        "supplied_key": df["raw_taxonId"],
        "supplied_key_name": supplied_key.map(n["nameString"]),
    }, index=df.index)
    return out, issues


# ---------------------------------------------------------------- location
def place(df: pd.DataFrame) -> pd.DataFrame:
    """Square (south-west corner and size, metres) for every record that can be placed."""
    e = np.full(len(df), np.nan)
    nn = np.full(len(df), np.nan)
    size = np.full(len(df), np.nan)
    method = np.array([""] * len(df), dtype=object)
    bad = np.zeros(len(df), dtype=bool)
    for i, g in enumerate(df["gridReference"].fillna("").to_numpy()):
        if not g:
            continue
        try:
            sq = parse_gridref(g)
        except ValueError:
            bad[i] = True
            continue
        e[i], nn[i], size[i], method[i] = sq.easting, sq.northing, sq.size, "grid reference"

    lat = pd.to_numeric(df["decimalLatitude"], errors="coerce").to_numpy()
    lon = pd.to_numeric(df["decimalLongitude"], errors="coerce").to_numpy()
    has_ll = ~np.isnan(lat) & ~np.isnan(lon)
    x = np.full(len(df), np.nan)
    y = np.full(len(df), np.nan)
    x[has_ll], y[has_ll] = _TO_BNG.transform(lon[has_ll], lat[has_ll])

    # records without a grid reference: use the coordinates, as a square if the uncertainty is one
    need = np.isnan(e) & ~bad & has_ll
    for i in np.flatnonzero(need):
        s = size_from_uncertainty(pd.to_numeric(df["coordinateUncertaintyInMeters"].iloc[i], errors="coerce"))
        if s:
            e[i], nn[i], size[i] = (x[i] // s) * s, (y[i] // s) * s, s
            method[i] = "coordinates (grid square)"
        else:
            u = pd.to_numeric(df["coordinateUncertaintyInMeters"].iloc[i], errors="coerce")
            r = float(u) if pd.notna(u) and u > 0 else 1.0
            e[i], nn[i], size[i] = x[i] - r, y[i] - r, 2 * r
            method[i] = "coordinates (point with radius)"
    return pd.DataFrame({"sq_e": e, "sq_n": nn, "sq_size": size, "place_method": method, "gridref_bad": bad,
                         "x_from_coords": x, "y_from_coords": y}, index=df.index)


def check_location(df: pd.DataFrame, pl: pd.DataFrame, boundary: gpd.GeoDataFrame,
                   issues: pd.Series) -> tuple[gpd.GeoSeries, pd.Series]:
    issues = _add(issues, pl["gridref_bad"], "GRIDREF_INVALID")
    placed = pl["sq_e"].notna()
    issues = _add(issues, ~placed & ~pl["gridref_bad"], "NO_LOCATION")

    squares = gpd.GeoSeries(
        [box(e, n, e + s, n + s) if pd.notna(e) else None for e, n, s in zip(pl["sq_e"], pl["sq_n"], pl["sq_size"])],
        index=df.index, crs=27700)

    # coordinates should fall inside the named square (5 m allowed for datum shifts)
    from_ref = pl["place_method"].eq("grid reference")
    xe, yn = pl["x_from_coords"], pl["y_from_coords"]
    tol = 5.0
    outside_sq = from_ref & xe.notna() & (
        (xe < pl["sq_e"] - tol) | (xe > pl["sq_e"] + pl["sq_size"] + tol)
        | (yn < pl["sq_n"] - tol) | (yn > pl["sq_n"] + pl["sq_size"] + tol))
    issues = _add(issues, outside_sq, "GRIDREF_COORDS_DISAGREE")

    area = boundary.geometry.union_all()
    inside = squares.within(area)
    touches = squares.intersects(area)
    issues = _add(issues, placed & ~touches, "OUTSIDE_AREA")
    issues = _add(issues, placed & touches & ~inside, "SQUARE_CROSSES_BOUNDARY")
    issues = _add(issues, placed & (pl["sq_size"] >= 10_000), "PRECISION_10KM_OR_COARSER")
    issues = _add(issues, pl["place_method"].eq("coordinates (point with radius)"), "PRECISION_NOT_A_SQUARE")
    return squares, issues


# ---------------------------------------------------------------- dates and verification
def check_dates(df: pd.DataFrame, fetched: date, first_year: int, issues: pd.Series) -> tuple[pd.Series, pd.Series]:
    ms = pd.to_numeric(df["eventDate"], errors="coerce")
    d = pd.to_datetime(ms, unit="ms", utc=True).dt.date
    year = pd.to_numeric(df["year"], errors="coerce")
    no_date = d.isna() & year.isna()
    issues = _add(issues, no_date, "NO_DATE")
    future = d.notna() & (d > fetched)
    issues = _add(issues, future, "DATE_IN_FUTURE")
    issues = _add(issues, ~no_date & df["month"].fillna("").eq(""), "DATE_YEAR_ONLY")
    return d, issues


def check_verification(df: pd.DataFrame, issues: pd.Series) -> pd.Series:
    v = df["identificationVerificationStatus"].fillna("")
    return _add(issues, v.eq("") | v.str.startswith("Unconfirmed"), "NOT_VERIFIED")


# ---------------------------------------------------------------- duplicates
def check_duplicates(df: pd.DataFrame, pl: pd.DataFrame, event_date: pd.Series,
                     issues: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Same taxon, date, square and a named recorder.

    Different recorders are separate observations, and a placeholder such as "Withheld"
    can't show that two records are the same one. Where the recorder is withheld, the only
    thing flagged is the same taxon, date and square turning up in two datasets from the
    same provider, which suggests the records were published twice.
    """
    rec = norm_recorder(df["recordedBy"])
    named = rec.ne("") & ~rec.str.contains(_PLACEHOLDER)
    key = pd.DataFrame({
        "tvk": df["taxonConceptID"].fillna(""), "date": event_date.astype(str),
        "e": pl["sq_e"], "n": pl["sq_n"], "s": pl["sq_size"], "rec": rec,
        "ds": df["dataResourceUid"].fillna(""), "prov": df["dataProviderName"].fillna(""),
    })
    base = key["tvk"].ne("") & event_date.notna() & key["e"].notna()

    k = key[base & named]
    gid = k.groupby(["tvk", "date", "e", "n", "s", "rec"], sort=False).ngroup()
    size = gid.map(gid.value_counts())
    n_ds = k["ds"].groupby(gid).transform("nunique")
    group = pd.Series(np.nan, index=df.index)
    group.loc[k.index] = np.where(size > 1, gid, np.nan)
    same = pd.Series(False, index=df.index)
    other = pd.Series(False, index=df.index)
    same.loc[k.index] = (size > 1) & (n_ds == 1)
    other.loc[k.index] = (size > 1) & (n_ds > 1)
    issues = _add(issues, same, "DUPLICATE_SAME_DATASET")
    issues = _add(issues, other, "DUPLICATE_OTHER_DATASET")

    w = key[base & ~named]
    wid = w.groupby(["tvk", "date", "e", "n", "s", "prov"], sort=False).ngroup()
    w_ds = w["ds"].groupby(wid).transform("nunique")
    twice = pd.Series(False, index=df.index)
    twice.loc[w.index] = w_ds > 1
    issues = _add(issues, twice, "POSSIBLY_PUBLISHED_TWICE")
    return group, issues


def blocking(issues: pd.Series) -> pd.Series:
    codes = {c for c, (b, _) in CODES.items() if b}
    return issues.str.split(";").apply(lambda xs: any(x in codes for x in xs))
