"""Study area and paths. Change AREA to run the same checks on another place."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW = ROOT / "data" / "raw"
PROCESSED = ROOT / "data" / "processed"
REPORTS = ROOT / "reports"

AREA = {
    "name": "Ipswich Borough, records from 2015",
    # NBN Atlas spatial layer cl131 (districts and boroughs); the label is the Atlas's own
    "nbn_q": 'cl131:"Ipswich District (B)"',
    "nbn_fq": ["year:[2015 TO *]"],
    # ONS Local Authority District code, used for the boundary check
    "lad_code": "E07000202",
    "first_year": 2015,
}
