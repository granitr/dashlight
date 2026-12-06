"""Decoding tests using real frames captured from a Mercedes W212 (ELM327 v2.1 clone)."""
from dashlight import parsing


def hexbytes(s: str) -> list[int]:
    return [int(x, 16) for x in s.split()]


def test_decode_dtc_letters():
    assert parsing.decode_dtc(0x01, 0x0C) == "P010C"
    assert parsing.decode_dtc(0x24, 0x63) == "P2463"
    assert parsing.decode_dtc(0x41, 0x23) == "C0123"
    assert parsing.decode_dtc(0x81, 0x00) == "B0100"
    assert parsing.decode_dtc(0xC1, 0x55) == "U0155"
    assert parsing.decode_dtc(0x00, 0x00) is None


def test_mode03_multiframe_from_engine():
    # 7E8 10 0A 43 04 01 0C 01 0D | 7E8 21 24 63 24 63 AA AA AA -> reassembled payload (10 bytes)
    payload = hexbytes("43 04 01 0C 01 0D 24 63 24 63")
    assert parsing.decode_dtc_payload(payload) == ["P010C", "P010D", "P2463", "P2463"]


def test_mode03_no_codes_and_padding():
    assert parsing.decode_dtc_payload(hexbytes("43 00")) == []
    # count byte limits parsing even if padding follows
    assert parsing.decode_dtc_payload(hexbytes("47 01 03 00 00 00")) == ["P0300"]


def test_legacy_protocol_without_count_byte():
    assert parsing.decode_dtc_payload(hexbytes("43 01 33 00 00 00 00"), is_can=False) == ["P0133"]


def test_vin_from_mode_09_payload():
    # VIN payload of a Mercedes ECU (VIN made up for this test)
    payload = hexbytes("49 02 01 57 44 44 32 31 32 30 30 30 31 41 30 30 30 30 30 31")
    assert parsing.decode_vin([payload]) == "WDD2120001A000001"
    d = parsing.describe_vin("WDD2120001A000001")
    assert d["manufacturer"].startswith("Mercedes-Benz")


def test_vin_check_digit():
    assert parsing.vin_check_digit_ok("1M8GDM9AXKP042788") is True   # textbook example
    assert parsing.vin_check_digit_ok("1M8GDM9A1KP042788") is False
    assert parsing.vin_check_digit_ok("SHORT") is None


def test_monitor_names():
    from dashlight.vehicle import _monitor_name
    assert _monitor_name("EGR_VVT_SYSTEM_MONITORING") == "EGR/VVT System"
    assert _monitor_name("PM_FILTER_MONITORING") == "Particulate Filter"
    assert _monitor_name("NOX_SCR_AFTERTREATMENT_MONITORING") == "NOx/SCR Aftertreatment"
