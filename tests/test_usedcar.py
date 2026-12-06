from dashlight.web.usedcar import EXTRA_SENSORS, assess, normalize_vin

VIN = "WDD2120001A000001"
GOOD = {"DISTANCE_SINCE_DTC_CLEAR": 4200.0, "WARMUPS_SINCE_DTC_CLEAR": 255.0, "TIME_SINCE_DTC_CLEARED": 9000.0,
        "DISTANCE_W_MIL": 0.0, "RUN_TIME_MIL": 0.0}


def scan(stored=(), pending=(), permanent=(), mil=False, ready=(True, True, True), vin=VIN, batt=12.6, limp=()):
    ecm = "Engine (ECM)"
    expl = {c: {"flags": {"limp_mode_possible": c in limp}} for c in (*stored, *pending, *permanent)}
    return {
        "info": {"battery_voltage": batt},
        "vin": {"vin": vin} if vin else None,
        "status": {"mil_on": mil},
        "codes": {"stored": [{"ecu": ecm, "codes": list(stored)}], "pending": [{"ecu": ecm, "codes": list(pending)}],
                  "permanent": [{"ecu": ecm, "codes": list(permanent)}]},
        "readiness": {"monitors": [{"monitor": f"M{i}", "complete": c} for i, c in enumerate(ready)]},
        "explanations": expl,
    }


def ids(result, severity=None):
    return {f["id"] for f in result["findings"] if severity is None or f["severity"] == severity}


def test_clean_car_looks_normal():
    r = assess(scan(), GOOD, VIN)
    assert r["verdict"] == "ok" and r["not_reported"] == []
    assert {"recently_cleared", "readiness_incomplete", "vin_match"} <= ids(r, "ok")


def test_recently_cleared_by_distance_is_red():
    r = assess(scan(), {**GOOD, "DISTANCE_SINCE_DTC_CLEAR": 12.0}, None)
    assert r["verdict"] == "red" and "recently_cleared" in ids(r, "red")


def test_recently_cleared_by_warmups_is_red():
    r = assess(scan(), {**GOOD, "WARMUPS_SINCE_DTC_CLEAR": 3.0}, None)
    assert "recently_cleared" in ids(r, "red")


def test_unknown_extras_are_not_reported_never_passed():
    r = assess(scan(), {n: None for n in EXTRA_SENSORS}, None)
    assert "recently_cleared" not in ids(r)
    assert set(EXTRA_SENSORS) <= set(r["not_reported"])
    assert r["verdict"] == "ok"


def test_readiness_thresholds():
    assert "readiness_incomplete" in ids(assess(scan(ready=(False, True, True)), GOOD, None), "ask")
    assert "readiness_incomplete" in ids(assess(scan(ready=(False, False, False, True)), GOOD, None), "red")
    r = assess(scan(ready=()), GOOD, None)
    assert "READINESS" in r["not_reported"] and "readiness_incomplete" not in ids(r)


def test_permanent_code_is_red():
    r = assess(scan(permanent=["P0420"]), GOOD, None)
    f = next(f for f in r["findings"] if f["id"] == "permanent_codes")
    assert f["severity"] == "red" and f["value"] == ["P0420"]


def test_stored_codes_ask_or_red_with_limp():
    assert "stored_codes" in ids(assess(scan(stored=["P0420"]), GOOD, None), "ask")
    assert "stored_codes" in ids(assess(scan(stored=["P010C"], limp=["P010C"]), GOOD, None), "red")
    assert "pending_codes" in ids(assess(scan(pending=["P0300"]), GOOD, None), "ask")


def test_mil():
    assert "mil_on" in ids(assess(scan(mil=True), GOOD, None), "red")
    assert "mil_distance" in ids(assess(scan(), {**GOOD, "DISTANCE_W_MIL": 40.0}, None), "ask")


def test_normalize_vin():
    assert normalize_vin(" wdd2120001a000001 ") == VIN
    assert normalize_vin("WDD212OOO1A0OOOOI") == VIN
    assert normalize_vin("WDD-2120 001A 000001") == VIN


def test_vin_mismatch_red_and_typed_variants_match():
    assert "vin_mismatch" in ids(assess(scan(), GOOD, "WDD2120001A999999"), "red")
    assert "vin_match" in ids(assess(scan(), GOOD, "wdd 212000 1a000001"), "ok")


def test_vin_unreadable_is_ask():
    assert "vin_unreadable" in ids(assess(scan(vin=None), GOOD, None), "ask")


def test_low_battery_info_only():
    r = assess(scan(batt=11.9), GOOD, None)
    assert "battery_low" in ids(r, "info") and r["verdict"] == "ok"


def test_invalid_check_digit_is_info():
    s = scan()
    s["vin"]["check_digit_valid"] = False
    r = assess(s, GOOD, None)
    assert "vin_check_digit" in ids(r, "info") and r["verdict"] == "ok"
