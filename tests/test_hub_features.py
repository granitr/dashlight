"""Auto-record, repair check and used-car check, driven through the Hub with a fake car."""
from types import SimpleNamespace

import pytest

from dashlight.vehicle import EcuCodes
from dashlight.web.hub import Hub
from dashlight.web.store import Store

VIN = "WDD2120001A000001"


class FakeVehicle:
    def __init__(self, supported=("RPM", "SPEED", "ENGINE_LOAD")):
        self.supported = list(supported)
        self.codes = {"stored": [], "pending": [], "permanent": []}
        self.ready = [True, True, True]
        self.values = {"SPEED": 30.0, "RPM": 800.0, "ENGINE_LOAD": 20.0}

    def status(self):
        return {"mil_on": False, "dtc_count": len(self.codes["stored"]), "engine_type": "compression",
                "per_ecu": [{"ecu": "Engine (ECM)", "dtc_count": len(self.codes["stored"])}]}

    def dtcs(self, kind="stored"):
        return [EcuCodes("Engine (ECM)", "7E8", list(self.codes[kind]))]

    def info(self):
        return {"protocol": "CAN", "adapter": "fake", "battery_voltage": 12.6}

    def vin(self):
        return {"vin": VIN, "manufacturer": "Mercedes-Benz", "check_digit_valid": None}

    def readiness(self):
        return {"monitors": [{"monitor": f"M{i}", "complete": c} for i, c in enumerate(self.ready)]}

    def freeze_frame(self):
        return {"trigger_code": None, "values": []}

    def supported_live(self):
        return [SimpleNamespace(name=n, desc=n) for n in self.supported]

    def live(self, names=None):
        return [{"name": n, "value": self.values.get(n), "unit": None} for n in names]

    def clear_dtcs(self):
        self.codes = {"stored": [], "pending": [], "permanent": []}
        self.ready = [False, False, True]
        return {"acknowledged_by": ["Engine (ECM)"], "ok": True}

    def close(self):
        pass


@pytest.fixture
def hub(tmp_path):
    h = Hub(Store(tmp_path))
    h.vehicle = FakeVehicle()
    h.state.update(connection="connected", vin={"vin": VIN}, connected_at=1.0)
    h._spawn = lambda fn: fn()  # run trip handlers inline
    return h


def drive(h, start, seconds, rpm=800):
    for t in range(start, start + seconds):
        h._on_rpm(float(t), rpm)
    return start + seconds


def engine_off(h, start):
    for t in range(start, start + 31):
        h._on_rpm(float(t), 0)
    return start + 31


def test_drive_is_recorded_and_scanned(hub):
    drive(hub, 0, 6)
    assert hub.recording and hub.recording["auto"]
    assert len(hub.store.scans()) == 1
    rec_id = hub.recording["id"]
    hub._rec_buffer.append((10.0, "SPEED", 42.0))
    end = drive(hub, 6, 90)
    engine_off(hub, end)
    assert hub.recording is None
    rec = hub.store.recording(rec_id)
    assert rec is not None and rec["auto"] is True and rec["ended"]
    assert set(rec["sensors"]) == {"SPEED", "RPM", "ENGINE_LOAD"}
    assert len(hub.store.scans()) == 2  # start + end


def test_short_trip_recording_is_discarded(hub):
    end = drive(hub, 0, 40)
    rec_id = hub.recording["id"]
    hub._rec_buffer.append((10.0, "SPEED", 12.0))
    engine_off(hub, end)
    assert hub.store.recording(rec_id) is None


def test_idle_without_movement_is_discarded(hub):
    end = drive(hub, 0, 300)
    rec_id = hub.recording["id"]
    hub._rec_buffer.append((10.0, "SPEED", 0.0))
    engine_off(hub, end)
    assert hub.store.recording(rec_id) is None


def test_manual_recording_is_left_alone(hub):
    manual = hub.start_recording("my test", ["RPM"])
    end = drive(hub, 0, 120)
    assert hub.recording["id"] == manual["id"] and not hub.recording.get("auto")
    engine_off(hub, end)
    assert hub.recording and hub.recording["id"] == manual["id"]
    assert len(hub.store.recordings()) == 1


def test_auto_record_off_does_nothing(hub):
    hub.store.update_settings({"auto_record": False})
    end = drive(hub, 0, 120)
    engine_off(hub, end)
    assert hub.store.recordings() == [] and hub.store.scans() == []


def test_clear_logs_event_and_second_clear_supersedes(hub):
    hub.vehicle.codes["stored"] = ["P010C"]
    hub.clear()
    first = hub.store.events(vin=VIN)
    assert len(first) == 1 and first[0]["type"] == "clear"
    assert first[0]["data"]["codes_before"] == ["P010C"] and first[0]["data"]["verdict"] == "watching"
    hub.clear()
    evs = hub.store.events(vin=VIN)
    assert [e["data"]["verdict"] for e in evs] == ["watching", "superseded"]


def test_code_back_after_clear_is_returned(hub):
    hub.vehicle.codes["stored"] = ["P010C"]
    hub.clear()
    hub.vehicle.codes["pending"] = ["P010C"]
    hub.scan("en")
    ev = hub.repair_check()["event"]
    assert ev["data"]["verdict"] == "returned"
    assert ev["data"]["returned"][0]["code"] == "P010C"


def test_two_clean_drives_pass(hub):
    hub.vehicle.codes["stored"] = ["P010C"]
    hub.clear()
    t = 0
    for _ in range(2):
        t = engine_off(hub, drive(hub, t, 400))
    assert hub.repair_check()["event"]["data"]["verdict"] == "passed"


def test_light_check_runs_every_two_minutes_during_trip(hub):
    hub.clear()
    drive(hub, 0, 6)
    n0 = len(hub.repair_check()["event"]["data"]["checks"])
    drive(hub, 6, 250)
    assert len(hub.repair_check()["event"]["data"]["checks"]) - n0 == 2


def test_clear_with_other_tool_is_detected(hub):
    hub.vehicle.codes["stored"] = ["P0420"]
    hub.scan("en")
    hub.vehicle.codes["stored"] = []
    hub.vehicle.ready = [False, False, True]
    hub.scan("en")
    evs = hub.store.events(vin=VIN)
    assert len(evs) == 1 and evs[0]["type"] == "clear_detected"
    assert evs[0]["data"]["codes_before"] == ["P0420"] and evs[0]["data"]["source"] == "detected"


def test_clear_by_dashlight_is_not_also_detected(hub):
    hub.vehicle.codes["stored"] = ["P0420"]
    hub.scan("en")
    hub.clear()
    hub.scan("en")
    assert [e["type"] for e in hub.store.events(vin=VIN)] == ["clear"]


def test_used_car_without_extra_pids(hub):
    out = hub.used_car(None, "en")
    a = out["used_car"]["assessment"]
    assert "DISTANCE_SINCE_DTC_CLEAR" in a["not_reported"]
    stored = hub.store.scan(out["scan_id"])
    assert stored["type"] == "used_car" and stored["used_car"]["assessment"] == a


def test_used_car_reads_supported_extras(hub):
    hub.vehicle.supported += ["DISTANCE_SINCE_DTC_CLEAR", "WARMUPS_SINCE_DTC_CLEAR"]
    hub.vehicle.values.update(DISTANCE_SINCE_DTC_CLEAR=8.0, WARMUPS_SINCE_DTC_CLEAR=2.0)
    out = hub.used_car("wdd2120001a000001", "en")
    a = out["used_car"]["assessment"]
    assert a["verdict"] == "red"
    assert {"recently_cleared", "vin_match"} <= {f["id"] for f in a["findings"]}
    assert out["used_car"]["extras"]["DISTANCE_SINCE_DTC_CLEAR"] == 8.0


def test_rpm_polled_without_tabs_when_auto_record_on(hub):
    assert hub._poll_names() == ["RPM"]
    hub.store.update_settings({"auto_record": False})
    assert hub._poll_names() == []


def test_rpm_polled_for_open_repair_check_even_without_auto_record(hub):
    hub.store.update_settings({"auto_record": False})
    hub.clear()
    assert hub._poll_names() == ["RPM"]


def test_trip_ends_once_when_car_goes_silent(hub):
    drive(hub, 0, 120)
    hub._rec_buffer.append((10.0, "SPEED", 30.0))
    hub.state["connection"] = "error"   # ignition off: ECU stops answering, link drops
    scans_before = len(hub.store.scans())
    for t in range(120, 400):
        hub._tick_offline(float(t))
    assert hub.recording is None and not hub.trip.running
    assert len(hub.store.recordings()) == 1          # kept, it was a real drive
    assert len(hub.store.scans()) == scans_before     # final scan skipped: car unreachable


# --- final-review fixes ------------------------------------------------------------------------
def test_scan_overlapping_a_clear_does_not_mark_returned(hub):
    hub.vehicle.codes["stored"] = ["P010C"]
    orig, fired = hub.vehicle.dtcs, []

    def dtcs(kind="stored"):
        r = orig(kind)
        if kind == "permanent" and not fired:  # user clicks Clear while the auto-scan is mid-way
            fired.append(1)
            hub.clear()
        return r
    hub.vehicle.dtcs = dtcs
    hub.scan("en")
    assert hub.repair_check()["event"]["data"]["verdict"] == "watching"


def test_car_without_vin_does_not_touch_other_cars_watch(hub):
    hub.vehicle.codes["stored"] = ["P010C"]
    hub.clear()
    hub.state["vin"] = None
    hub.vehicle.vin = lambda: None
    hub.vehicle.codes["pending"] = ["P0300"]
    hub.scan("en")
    ev = hub.store.events(vin=VIN)[0]
    assert ev["data"]["verdict"] == "watching" and ev["data"]["returned"] == []


def test_drive_credited_to_trip_vin_after_link_loss(hub):
    hub.clear()
    drive(hub, 0, 400)
    hub.state.update(connection="error", vin=None)  # failed reconnect at ignition-off clears the VIN
    for t in range(400, 440):
        hub._tick_offline(float(t))
    assert hub.store.events(vin=VIN)[0]["data"]["drives"] == 1


def test_background_reconnect_backs_off():
    from dashlight.web.hub import background_retry_interval
    assert background_retry_interval(60) == 15
    assert background_retry_interval(1200) == 60
    assert background_retry_interval(5 * 3600) == 120


def test_leftover_samples_do_not_leak_into_next_recording(hub):
    hub.start_recording("a", ["RPM"])
    hub.stop_recording()
    hub._rec_buffer.append((1.0, "RPM", 900.0))   # arrived after the final flush
    rec = hub.start_recording("b", ["RPM"])
    hub._flush_recording()
    assert hub.store.recording(rec["id"])["series"] == {}


def test_record_sample_tolerates_recording_stopped_meanwhile(hub):
    hub.recording = None
    hub._record_sample(1.0, "RPM", 800.0)   # must not raise
    assert hub._rec_buffer == []


def test_background_only_rpm_polling_is_throttled(hub):
    assert hub._round_pause(["RPM"]) == 1.0
    hub.start_recording("m", ["RPM"])
    assert hub._round_pause(["RPM"]) == 0
