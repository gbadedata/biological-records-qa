"""British National Grid references: parsing, formatting and precision.

A grid reference names a square, not a point. ``TM14`` is a 10 km square, ``TM1644`` a
1 km square, ``TM14L`` a 2 km tetrad (DINTY lettering) and ``TM14NW`` a 5 km quadrant.
Records are placed and checked as squares, which is how records centres treat them.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

# 500 km squares S, T, N, O, H, J; 100 km letters A-Z without I, in rows of five from the top
_LETTERS = "ABCDEFGHJKLMNOPQRSTUVWXYZ"
_TETRAD = "ABCDEFGHIJKLMNPQRSTUVWXYZ"  # DINTY: no O, columns of five from the south-west

GRIDREF_RE = re.compile(r"^([A-HJ-Z]{2})(\d*)([A-NP-Z]|NE|NW|SE|SW)?$")


@dataclass(frozen=True)
class Square:
    easting: int   # south-west corner, metres
    northing: int
    size: int      # side length, metres

    @property
    def centre(self) -> tuple[float, float]:
        return self.easting + self.size / 2, self.northing + self.size / 2


def _letters_to_100km(pair: str) -> tuple[int, int]:
    l1, l2 = (_LETTERS.index(c) for c in pair)
    e100 = ((l1 - 2) % 5) * 5 + (l2 % 5)
    n100 = (19 - (l1 // 5) * 5) - (l2 // 5)
    if not (0 <= e100 <= 6 and 0 <= n100 <= 12):
        raise ValueError(f"{pair} is not a British National Grid 100 km square")
    return e100, n100


def parse_gridref(ref: str) -> Square:
    """Parse a grid reference into its square. Raises ValueError if it is not valid."""
    s = re.sub(r"\s+", "", str(ref)).upper()
    m = GRIDREF_RE.match(s)
    if not m:
        raise ValueError(f"not a grid reference: {ref!r}")
    pair, digits, suffix = m.groups()
    e100, n100 = _letters_to_100km(pair)
    if len(digits) % 2 or len(digits) > 10:
        raise ValueError(f"odd or too many digits: {ref!r}")
    k = len(digits) // 2
    size = 100_000 // (10 ** k)
    e = e100 * 100_000 + (int(digits[:k]) * size if k else 0)
    n = n100 * 100_000 + (int(digits[k:]) * size if k else 0)
    if suffix:
        if k != 1:
            raise ValueError(f"tetrad or quadrant letter needs a 10 km square: {ref!r}")
        if len(suffix) == 2:  # quadrant
            size = 5000
            e += 5000 if suffix[1] == "E" else 0
            n += 5000 if suffix[0] == "N" else 0
        else:                 # tetrad
            i = _TETRAD.index(suffix)
            size = 2000
            e += (i // 5) * 2000
            n += (i % 5) * 2000
    return Square(e, n, size)


def format_gridref(easting: float, northing: float, size: int) -> str:
    """Grid reference of the square of side ``size`` (1 m to 100 km) containing a point."""
    if size not in (1, 10, 100, 1000, 10_000, 100_000):
        raise ValueError("size must be a power of ten from 1 m to 100 km")
    e, n = int(easting), int(northing)
    e100, n100 = e // 100_000, n // 100_000
    if not (0 <= e100 <= 6 and 0 <= n100 <= 12):
        raise ValueError("outside the British National Grid")
    l1 = (19 - n100) - (19 - n100) % 5 + (e100 + 10) // 5
    l2 = ((19 - n100) * 5) % 25 + e100 % 5
    pair = _LETTERS[l1] + _LETTERS[l2]
    k = int(round(math.log10(100_000 / size)))
    if k == 0:
        return pair
    ee = (e % 100_000) // size
    nn = (n % 100_000) // size
    return f"{pair}{ee:0{k}d}{nn:0{k}d}"


# NBN Atlas gives coordinateUncertaintyInMeters as half the diagonal of the grid square
_UNCERTAINTY_TO_SIZE = {0.7: 1, 7.1: 10, 70.7: 100, 707.1: 1000, 1414.2: 2000, 3535.5: 5000, 7071.1: 10_000}


def size_from_uncertainty(u: float | None) -> int | None:
    """Square size implied by NBN's half-diagonal uncertainty, or None if it is not a grid square."""
    if u is None or (isinstance(u, float) and math.isnan(u)):
        return None
    for k, v in _UNCERTAINTY_TO_SIZE.items():
        if abs(float(u) - k) < 0.06:
            return v
    return None


def precision_label(size: int | None) -> str:
    return {1: "1 m", 10: "10 m", 100: "100 m", 1000: "1 km", 2000: "2 km (tetrad)",
            5000: "5 km", 10_000: "10 km"}.get(size, "not a grid square" if size is None else f"{size} m")
