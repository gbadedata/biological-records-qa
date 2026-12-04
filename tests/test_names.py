import pandas as pd
import pytest

from brqa.checks import canonical, classify_name, same_name


@pytest.mark.parametrize("supplied, matched", [
    ("Pieris rapae (Linnaeus, 1758)", "Pieris rapae"),                       # author added
    ("Bombus (Bombus) terrestris", "Bombus terrestris"),                     # subgenus
    ("Trachemys scripta elegans", "Trachemys scripta subsp. elegans"),       # rank marker
    ("Tilia platyphyllos x cordata = T. x europaea", "Tilia cordata x platyphyllos = T. x europaea"),  # hybrid order
    ("  pieris   RAPAE ", "Pieris rapae"),                                   # spacing and case
])
def test_same_name(supplied, matched):
    assert same_name(supplied, matched)


@pytest.mark.parametrize("supplied, matched", [
    ("Oryctolagus cuniculus", "Sorex minutus"),
    ("Anas platyrhynchos", "Anas platyrhynchos x"),
    ("Natrix natrix", "Natrix helvetica"),
])
def test_different_name(supplied, matched):
    assert not same_name(supplied, matched)


def test_canonical_hybrid_is_order_free():
    assert canonical("Crataegus monogyna x laevigata = C. x media") == canonical("Crataegus laevigata x monogyna")


NAMES = pd.DataFrame([
    # key, found, name, status, rank, rankID, synonyms
    ("NBNSYS0000005082", "True", "Sorex minutus", "accepted", "species", "7000", None),
    ("NHMSYS0021084620", "True", "Natrix helvetica", "accepted", "species", "7000", "Natrix natrix=None"),
    ("NBNSYS0000005125", "True", "Vulpes vulpes", "synonym", "species", "7000", None),
    ("NHMSYS0000080188", "True", "Vulpes vulpes", "accepted", "species", "7000", None),
    ("NHMSYS0000376154", "True", "Soricidae", "accepted", "family", "5000", None),
], columns=["requested", "found", "nameString", "taxonomicStatus", "rankString", "rankID", "synonyms"]).set_index(
    "requested")


def test_name_and_key_disagree():
    # the Living with Mammals case: name says Rabbit, key says Pygmy Shrew
    assert classify_name("Oryctolagus cuniculus", "NBNSYS0000005082", "NBNSYS0000005082", NAMES) == \
        "NAME_AND_KEY_DISAGREE"


def test_synonym_name():
    assert classify_name("Natrix natrix", "", "NHMSYS0021084620", NAMES) == "NAME_SUPPLIED_AS_SYNONYM"


def test_superseded_key_same_name():
    assert classify_name("Vulpes vulpes", "NBNSYS0000005125", "NHMSYS0000080188", NAMES) == "SUPPLIED_KEY_SUPERSEDED"


def test_unknown_supplied_key():
    assert classify_name("Sorex minutus", "NBNSYS9999999999", "NBNSYS0000005082", NAMES) == "SUPPLIED_KEY_NOT_IN_UKSI"


def test_vague_name_held_at_higher_rank_is_fine():
    assert classify_name("shrew spp", "", "NHMSYS0000376154", NAMES) is None
