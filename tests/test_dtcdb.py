import pytest
from dashlight import dtcdb


def test_obdex_entry_english_and_german():
    en = dtcdb.lookup("p010c", "en")
    assert en["code"] == "P010C" and en["source"] == "OBDex"
    assert "Air Flow" in en["title"]
    assert en["causes"] and en["causes"][0]["likelihood"] == "high"
    de = dtcdb.lookup("P010C", "de")
    assert "Luftmassen" in de["title"]


def test_dpf_code_present():
    assert "Particulate" in dtcdb.lookup("P2463")["title"]


def test_scope():
    assert dtcdb.scope("P0420") == "generic"
    assert dtcdb.scope("P1234") == "manufacturer"
    assert dtcdb.scope("P3000") == "manufacturer"
    assert dtcdb.scope("P3400") == "generic"
    assert dtcdb.scope("B1000") == "manufacturer"


def test_manufacturer_fallback():
    r = dtcdb.lookup("P1FFF")
    assert r["source"] is None and "Manufacturer-specific" in r["title"]


def test_normalize_suffix():
    assert dtcdb.normalize(" p2463-00 ") == "P2463"


def test_invalid():
    with pytest.raises(ValueError):
        dtcdb.lookup("X1234")
