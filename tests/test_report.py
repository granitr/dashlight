import time

from dashlight.web.hub import with_explanations
from dashlight.web.report import build_report, probably_cleared

ECM = "Engine (ECM)"


def scan(ts, stored=(), pending=(), mil=False, ready=(True, True, False)):
    return {
        "ts": ts,
        "info": {"protocol": "ISO 15765-4 (CAN 11/500)", "adapter": "ELM327 v1.5", "battery_voltage": 12.6},
        "vin": {"vin": "1MCAN00S0SM000042", "manufacturer": None},
        "status": {"mil_on": mil, "engine_type": "spark", "per_ecu": [{"ecu": ECM, "dtc_count": len(stored)}]},
        "codes": {"stored": [{"ecu": ECM, "codes": list(stored)}], "pending": [{"ecu": ECM, "codes": list(pending)}],
                  "permanent": []},
        "readiness": {"monitors": [{"monitor": m, "complete": c} for m, c in zip(("Misfire", "Catalyst", "EGR/VVT System"), ready)]},
        "freeze_frame": None,
    }


def test_healthy_car_report_en_and_de():
    for lang in ("en", "de"):
        pdf = build_report(with_explanations(scan(time.time()), lang), [], lang)
        assert pdf.startswith(b"%PDF") and len(pdf) > 2000


def test_report_with_codes_history_and_recording():
    t0 = time.time() - 3600
    old = scan(t0, stored=["P0300"], pending=["P0300"], mil=True)
    cur = scan(t0 + 600, pending=["P0300"], ready=(True, False, False))
    rec = {"name": "drive", "started": t0, "ended": t0 + 60,
           "series": {"RPM": [[t0 + i, 800 + i * 10] for i in range(60)], "SPEED": [[t0 + i, None] for i in range(5)]}}
    pdf = build_report(with_explanations(cur, "de"), [old], "de", rec, full_vin=True)
    assert pdf.startswith(b"%PDF")


def test_probably_cleared():
    before = scan(0, stored=["P0300"], mil=True, ready=(True, True, True))
    assert probably_cleared(before, scan(1, ready=(True, False, False)))
    assert not probably_cleared(before, scan(1, ready=(True, True, True)))      # monitors not reset
    assert not probably_cleared(scan(0), scan(1, ready=(True, False, False)))  # nothing was stored


def test_report_is_branded_dashlight():
    pdf = build_report(with_explanations(scan(time.time()), "en"), [], "en")
    assert b"Dashlight" in pdf and b"obd-diag" not in pdf
    assert b"/Subtype /Image" in pdf  # logo in the header


def _plain_pdf(*args, **kw):
    from reportlab import rl_config
    old = rl_config.pageCompression
    rl_config.pageCompression = 0
    try:
        return build_report(*args, **kw)
    finally:
        rl_config.pageCompression = old


def test_history_lists_clear_events():
    now = time.time()
    old, cur = scan(now - 3600, stored=["P0420"]), scan(now)
    events = [{"id": 1, "ts": now - 1800, "vin": "1MCAN00S0SM000042", "type": "clear",
               "data": {"codes_before": ["P0420"], "verdict": "watching"}}]
    pdf = _plain_pdf(with_explanations(cur, "en"), [old], "en", events=events)
    assert b"Codes cleared with" in pdf  # wraps in the narrow note column


def test_used_car_section():
    cur = scan(time.time(), pending=["P0300"])
    cur["type"] = "used_car"
    cur["used_car"] = {"extras": {"DISTANCE_SINCE_DTC_CLEAR": 12.0}, "papers_vin": None, "assessment": {
        "verdict": "red", "not_reported": ["RUN_TIME_MIL"],
        "findings": [{"id": "recently_cleared", "severity": "red", "value": {"km": 12.0, "warmups": None}},
                     {"id": "pending_codes", "severity": "ask", "value": ["P0300"]}]}}
    en = _plain_pdf(with_explanations(cur, "en"), [], "en")
    assert b"Used-car check" in en and b"Red flags" in en and b"Questions for the seller" in en
    de = _plain_pdf(with_explanations(cur, "de"), [], "de")
    assert b"Gebrauchtwagen-Check" in de and b"Warnzeichen" in de


def test_used_car_section_masks_vin_unless_full_vin():
    cur = scan(time.time())
    cur["used_car"] = {"extras": {}, "papers_vin": "WDD2120001A000001", "assessment": {
        "verdict": "red", "not_reported": [],
        "findings": [{"id": "vin_mismatch", "severity": "red",
                      "value": {"car": "1MCAN00S0SM000042", "papers": "WDD2120001A000001"}}]}}
    masked = _plain_pdf(with_explanations(cur, "en"), [], "en")
    assert b"1MCAN00S0SM000042" not in masked and b"WDD2120001A000001" not in masked
    full = _plain_pdf(with_explanations(cur, "en"), [], "en", full_vin=True)
    assert b"1MCAN00S0SM000042" in full
