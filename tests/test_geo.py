import pytest

from brqa.geo import Square, format_gridref, parse_gridref, size_from_uncertainty


@pytest.mark.parametrize("ref, square", [
    ("TM1956143153", Square(619561, 243153, 1)),   # a 1 m record from the Ipswich data
    ("TM1643", Square(616000, 243000, 1000)),
    ("TM14", Square(610000, 240000, 10_000)),
    ("TM14L", Square(614000, 242000, 2000)),       # DINTY tetrad: L is the third column, second row
    ("TM14NW", Square(610000, 245000, 5000)),
    ("SV0000", Square(0, 0, 1000)),                # grid origin
    ("HP6121", Square(461000, 1221000, 1000)),     # Shetland, top of the grid
    ("tm 16 43", Square(616000, 243000, 1000)),    # spaces and lower case are tidied
])
def test_parse(ref, square):
    assert parse_gridref(ref) == square


@pytest.mark.parametrize("bad", ["", "TM1", "TM123", "IA1234", "TM12345678901", "TM1643L", "XX1234", "1234"])
def test_parse_rejects(bad):
    with pytest.raises(ValueError):
        parse_gridref(bad)


@pytest.mark.parametrize("size", [1, 10, 100, 1000, 10_000, 100_000])
def test_round_trip(size):
    e, n = 619_561, 243_153
    sq = parse_gridref(format_gridref(e, n, size))
    assert sq.size == size
    assert sq.easting <= e < sq.easting + size and sq.northing <= n < sq.northing + size


def test_uncertainty_is_half_diagonal():
    assert size_from_uncertainty(707.1) == 1000
    assert size_from_uncertainty(1414.2) == 2000
    assert size_from_uncertainty(7071.1) == 10_000
    assert size_from_uncertainty(50.0) is None
    assert size_from_uncertainty(None) is None
