from fastapi.testclient import TestClient

from dashlight.web.server import create_app
from dashlight.web.store import Store
from test_hub_features import VIN, FakeVehicle


def client(tmp_path):
    app = create_app(Store(tmp_path))
    hub = app.state.hub
    hub.vehicle = FakeVehicle()
    hub.state.update(connection="connected", vin={"vin": VIN}, connected_at=1.0)
    return TestClient(app), hub


def test_repair_check_and_events_endpoints(tmp_path):
    c, hub = client(tmp_path)
    assert c.get("/api/repair-check").json() == {"event": None}
    hub.vehicle.codes["stored"] = ["P010C"]
    assert c.post("/api/clear", json={"confirm": "CLEAR"}).status_code == 200
    ev = c.get("/api/repair-check").json()["event"]
    assert ev["type"] == "clear" and ev["data"]["verdict"] == "watching"
    assert [e["type"] for e in c.get(f"/api/events?vin={VIN}").json()] == ["clear"]


def test_used_car_endpoint_saves_typed_scan(tmp_path):
    c, _ = client(tmp_path)
    r = c.post("/api/used-car", json={"papers_vin": "WDD2120001A000001"}).json()
    assert r["used_car"]["assessment"]["verdict"] in ("ok", "ask", "red")
    rows = c.get("/api/history/scans").json()
    assert rows[0]["id"] == r["scan_id"] and rows[0]["type"] == "used_car"


def test_auto_record_setting_roundtrip(tmp_path):
    c, _ = client(tmp_path)
    assert c.put("/api/settings", json={"auto_record": False}).json()["auto_record"] is False


def test_report_with_used_car_and_clear_events(tmp_path):
    c, hub = client(tmp_path)
    hub.vehicle.codes["stored"] = ["P0420"]
    c.post("/api/scan")
    c.post("/api/clear", json={"confirm": "CLEAR"})
    sid = c.post("/api/used-car", json={}).json()["scan_id"]
    r = c.get(f"/api/report?scan={sid}&lang=de")
    assert r.status_code == 200 and r.content[:4] == b"%PDF"


def test_report_for_car_without_vin_lists_no_other_cars_clears(tmp_path):
    c, hub = client(tmp_path)
    hub.vehicle.codes["stored"] = ["P0420"]
    c.post("/api/clear", json={"confirm": "CLEAR"})
    hub.state["vin"] = None
    hub.vehicle.vin = lambda: None
    sid = c.post("/api/scan").json()["id"]
    seen = {}
    import dashlight.web.report as rep
    real = rep.build_report

    def spy(*a, **kw):
        seen["events"] = kw.get("events")
        return real(*a, **kw)
    rep.build_report = spy
    try:
        assert c.get(f"/api/report?scan={sid}").status_code == 200
    finally:
        rep.build_report = real
    assert seen["events"] == []


def test_missing_ui_build_explains_how_to_build_it(tmp_path):
    app = create_app(Store(tmp_path), static_dir=tmp_path / "no-ui")
    r = TestClient(app).get("/")
    assert r.status_code == 200 and "npm run export" in r.text
