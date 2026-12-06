"""The hub owns the one adapter connection and fans data out to browser tabs.

- All adapter I/O goes through Vehicle (which serialises requests with a lock).
- A background thread polls the sensors that any open tab subscribed to and
  pushes each reading to every tab's queue (and into a recording, if active).
- Connection-state changes are broadcast too, so all tabs stay in sync.
"""
from __future__ import annotations

import asyncio
import threading
import time
from typing import Any, Optional

from .. import dtcdb
from ..vehicle import NotConnected, Vehicle
from . import repair, usedcar
from .store import Store
from .trips import TripDetector

# Sensors an automatic drive recording uses (those the car supports).
AUTO_RECORD_SENSORS = ["SPEED", "RPM", "ENGINE_LOAD", "COOLANT_TEMP", "OIL_TEMP", "CONTROL_MODULE_VOLTAGE",
                       "MAF", "INTAKE_PRESSURE", "ACCELERATOR_POS_D"]
MIN_DRIVE_S = 60          # shorter automatic recordings are discarded
CODE_CHECK_EVERY_S = 120  # light code check while driving during a repair check
CLEAR_EVENTS = ["clear", "clear_detected"]


def background_retry_interval(seconds_since_car_seen: float) -> float:
    """Reconnect interval when only auto-record / repair check want the car: quick right after a
    drive, then backing off so a parked car isn't woken up every few seconds all night."""
    if seconds_since_car_seen < 600:
        return 15
    if seconds_since_car_seen < 3600:
        return 60
    return 120

# Display metadata for common sensors: gauge range, warning thresholds, decimals.
# Units are what python-OBD reports (metric); the UI converts for imperial.
SENSOR_META: dict[str, dict[str, Any]] = {
    "RPM": {"label": "Engine speed", "min": 0, "max": 6000, "warn": 4500, "decimals": 0, "group": "engine"},
    "SPEED": {"label": "Vehicle speed", "min": 0, "max": 260, "decimals": 0, "group": "engine"},
    "ENGINE_LOAD": {"label": "Engine load", "min": 0, "max": 100, "decimals": 0, "group": "engine"},
    "ABSOLUTE_LOAD": {"label": "Absolute load", "min": 0, "max": 100, "decimals": 0, "group": "engine"},
    "THROTTLE_POS": {"label": "Throttle", "min": 0, "max": 100, "decimals": 0, "group": "engine"},
    "RELATIVE_THROTTLE_POS": {"label": "Relative throttle", "min": 0, "max": 100, "decimals": 0, "group": "engine"},
    "ACCELERATOR_POS_D": {"label": "Pedal D", "min": 0, "max": 100, "decimals": 0, "group": "engine"},
    "ACCELERATOR_POS_E": {"label": "Pedal E", "min": 0, "max": 100, "decimals": 0, "group": "engine"},
    "TIMING_ADVANCE": {"label": "Timing advance", "min": -64, "max": 64, "decimals": 1, "group": "engine"},
    "RUN_TIME": {"label": "Engine run time", "min": 0, "max": 7200, "decimals": 0, "group": "engine"},
    "COOLANT_TEMP": {"label": "Coolant", "min": -40, "max": 130, "warn": 110, "decimals": 0, "group": "temps"},
    "OIL_TEMP": {"label": "Oil", "min": -40, "max": 150, "warn": 130, "decimals": 0, "group": "temps"},
    "INTAKE_TEMP": {"label": "Intake air", "min": -40, "max": 80, "warn": 60, "decimals": 0, "group": "temps"},
    "AMBIANT_AIR_TEMP": {"label": "Ambient", "min": -30, "max": 50, "decimals": 0, "group": "temps"},
    "CATALYST_TEMP_B1S1": {"label": "Catalyst B1S1", "min": 0, "max": 1000, "warn": 850, "decimals": 0, "group": "temps"},
    "MAF": {"label": "Air flow (MAF)", "min": 0, "max": 250, "decimals": 1, "group": "air"},
    "INTAKE_PRESSURE": {"label": "Intake pressure", "min": 0, "max": 300, "decimals": 0, "group": "air"},
    "BAROMETRIC_PRESSURE": {"label": "Barometric", "min": 80, "max": 110, "decimals": 0, "group": "air"},
    "FUEL_LEVEL": {"label": "Fuel level", "min": 0, "max": 100, "warn_low": 10, "decimals": 0, "group": "fuel"},
    "FUEL_RATE": {"label": "Fuel rate", "min": 0, "max": 40, "decimals": 1, "group": "fuel"},
    "FUEL_RAIL_PRESSURE_DIRECT": {"label": "Rail pressure", "min": 0, "max": 2000000, "decimals": 0, "group": "fuel"},
    "CONTROL_MODULE_VOLTAGE": {"label": "Battery", "min": 10, "max": 16, "warn_low": 11.8, "warn": 15, "decimals": 2, "group": "electrical"},
    "ELM_VOLTAGE": {"label": "Adapter voltage", "min": 10, "max": 16, "warn_low": 11.8, "decimals": 1, "group": "electrical"},
    "DISTANCE_W_MIL": {"label": "Distance with MIL on", "min": 0, "max": 10000, "decimals": 0, "group": "diagnostics"},
    "DISTANCE_SINCE_DTC_CLEAR": {"label": "Distance since codes cleared", "min": 0, "max": 50000, "decimals": 0, "group": "diagnostics"},
    "WARMUPS_SINCE_DTC_CLEAR": {"label": "Warm-ups since codes cleared", "min": 0, "max": 255, "decimals": 0, "group": "diagnostics"},
    "RUN_TIME_MIL": {"label": "Run time with MIL on", "min": 0, "max": 6000, "decimals": 0, "group": "diagnostics"},
    "TIME_SINCE_DTC_CLEARED": {"label": "Time since codes cleared", "min": 0, "max": 6000, "decimals": 0, "group": "diagnostics"},
}


# German labels; sensors not listed here keep the English label/description.
LABELS_DE: dict[str, str] = {
    "RPM": "Drehzahl", "SPEED": "Tempo", "ENGINE_LOAD": "Motorlast",
    "ABSOLUTE_LOAD": "Absolute Last", "THROTTLE_POS": "Drosselklappe",
    "RELATIVE_THROTTLE_POS": "Relative Drosselklappe", "THROTTLE_POS_B": "Drosselklappe B",
    "THROTTLE_POS_C": "Drosselklappe C", "THROTTLE_ACTUATOR": "Drosselklappensteller",
    "ACCELERATOR_POS_D": "Fahrpedal D", "ACCELERATOR_POS_E": "Fahrpedal E", "ACCELERATOR_POS_F": "Fahrpedal F",
    "RELATIVE_ACCEL_POS": "Relatives Fahrpedal", "TIMING_ADVANCE": "Zündzeitpunkt",
    "RUN_TIME": "Motorlaufzeit", "COOLANT_TEMP": "Kühlmittel", "OIL_TEMP": "Öl",
    "INTAKE_TEMP": "Ansaugluft", "AMBIANT_AIR_TEMP": "Außentemperatur",
    "CATALYST_TEMP_B1S1": "Katalysator B1S1", "CATALYST_TEMP_B2S1": "Katalysator B2S1",
    "CATALYST_TEMP_B1S2": "Katalysator B1S2", "CATALYST_TEMP_B2S2": "Katalysator B2S2",
    "MAF": "Luftmasse (MAF)", "INTAKE_PRESSURE": "Saugrohrdruck", "BAROMETRIC_PRESSURE": "Luftdruck",
    "FUEL_LEVEL": "Tankfüllstand", "FUEL_RATE": "Verbrauch", "FUEL_PRESSURE": "Kraftstoffdruck",
    "FUEL_RAIL_PRESSURE_VAC": "Raildruck (relativ)", "FUEL_RAIL_PRESSURE_DIRECT": "Raildruck",
    "FUEL_RAIL_PRESSURE_ABS": "Raildruck (absolut)", "FUEL_TYPE": "Kraftstoffart", "FUEL_STATUS": "Gemischregelung",
    "FUEL_INJECT_TIMING": "Einspritzzeitpunkt", "ETHANOL_PERCENT": "Ethanolanteil",
    "SHORT_FUEL_TRIM_1": "Kurzzeit-Gemischkorrektur B1", "LONG_FUEL_TRIM_1": "Langzeit-Gemischkorrektur B1",
    "SHORT_FUEL_TRIM_2": "Kurzzeit-Gemischkorrektur B2", "LONG_FUEL_TRIM_2": "Langzeit-Gemischkorrektur B2",
    "COMMANDED_EGR": "AGR Sollwert", "EGR_ERROR": "AGR Abweichung", "EVAPORATIVE_PURGE": "Tankentlüftung",
    "EVAP_VAPOR_PRESSURE": "Tankdampfdruck", "COMMANDED_EQUIV_RATIO": "Lambda Sollwert",
    "CONTROL_MODULE_VOLTAGE": "Batterie", "ELM_VOLTAGE": "Adapterspannung",
    "DISTANCE_W_MIL": "Strecke mit Leuchte an", "DISTANCE_SINCE_DTC_CLEAR": "Strecke seit Löschen",
    "WARMUPS_SINCE_DTC_CLEAR": "Warmläufe seit Löschen", "RUN_TIME_MIL": "Laufzeit mit Leuchte an",
    "TIME_SINCE_DTC_CLEARED": "Zeit seit Löschen", "OBD_COMPLIANCE": "OBD-Norm",
    "HYBRID_BATTERY_REMAINING": "Hybridbatterie",
}


def _label_de(name: str) -> str | None:
    if name in LABELS_DE:
        return LABELS_DE[name]
    # O2_S1_WR_VOLTAGE, O2_B1S2, O2_S1_WR_CURRENT ... -> Lambdasonde S1 (Spannung)
    if name.startswith("O2_"):
        sensor = next((part for part in name.split("_")[1:] if part[:1] in "SB" and part[1:2].isdigit()), "")
        kind = " (Strom)" if name.endswith("CURRENT") else " (Spannung)" if "VOLTAGE" in name else ""
        return f"Lambdasonde {sensor}{kind}".replace("  ", " ").strip()
    return None


def localize(meta: dict[str, Any], lang: str) -> dict[str, Any]:
    if lang == "de" and (label := _label_de(meta["name"])):
        return {**meta, "label": label}
    return meta


def sensor_meta(name: str, desc: str) -> dict[str, Any]:
    m = SENSOR_META.get(name, {})
    return {"name": name, "description": desc, "label": m.get("label", desc), "min": m.get("min"),
            "max": m.get("max"), "warn": m.get("warn"), "warn_low": m.get("warn_low"),
            "decimals": m.get("decimals", 1), "group": m.get("group", "other")}


class Hub:
    def __init__(self, store: Store):
        self.store = store
        s = store.settings()
        self.vehicle = Vehicle(s["port"], timeout=s["timeout"])
        self.state: dict[str, Any] = {"connection": "disconnected", "message": None, "info": None,
                                      "vin": None, "connected_at": None, "busy": None, "events_rev": 0,
                                      "driving": False}
        self._sensors_cache: Optional[list[dict[str, Any]]] = None
        self._clients: dict[int, dict[str, Any]] = {}   # id -> {queue, sensors}
        self._clients_lock = threading.Lock()
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._stop = threading.Event()
        self._connect_lock = threading.Lock()
        self.recording: Optional[dict[str, Any]] = None
        self._rec_buffer: list[tuple[float, str, Optional[float]]] = []
        self._rate = {"count": 0, "since": time.monotonic(), "hz": 0.0}
        self.trip = TripDetector()
        self._last_check = 0.0
        self._watch_lock = threading.RLock()
        self._rec_lock = threading.RLock()
        self._trip_vin: Optional[str] = None
        self._car_seen = time.monotonic()   # last time the car was connected
        self._spawn = lambda fn: threading.Thread(target=fn, daemon=True).start()
        self._poller = threading.Thread(target=self._poll_loop, name="obd-poller", daemon=True)

    # --- lifecycle --------------------------------------------------------------
    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._poller.start()
        if self.store.settings()["auto_connect"]:
            threading.Thread(target=self.safe_connect, daemon=True).start()

    def shutdown(self) -> None:
        self._stop.set()
        if self.recording:
            self.stop_recording()
        self.vehicle.close()

    # --- broadcasting -------------------------------------------------------------
    def register(self) -> tuple[int, asyncio.Queue]:
        q: asyncio.Queue = asyncio.Queue(maxsize=500)
        with self._clients_lock:
            cid = id(q)
            self._clients[cid] = {"queue": q, "sensors": []}
        return cid, q

    def unregister(self, cid: int) -> None:
        with self._clients_lock:
            self._clients.pop(cid, None)

    def subscribe(self, cid: int, sensors: list[str]) -> None:
        with self._clients_lock:
            if cid in self._clients:
                self._clients[cid]["sensors"] = [s.upper() for s in sensors][:24]

    def _wanted(self) -> list[str]:
        with self._clients_lock:
            names: list[str] = []
            for c in self._clients.values():
                for s in c["sensors"]:
                    if s not in names:
                        names.append(s)
        if self.recording:
            for s in self.recording["sensors"]:
                if s not in names:
                    names.append(s)
        return names

    def broadcast(self, msg: dict[str, Any]) -> None:
        if self._loop is None:
            return
        with self._clients_lock:
            queues = [c["queue"] for c in self._clients.values()]
        for q in queues:
            self._loop.call_soon_threadsafe(self._offer, q, msg)

    @staticmethod
    def _offer(q: asyncio.Queue, msg: dict[str, Any]) -> None:
        if q.full():  # slow tab: drop the oldest reading rather than block the poller
            try:
                q.get_nowait()
            except asyncio.QueueEmpty:
                pass
        q.put_nowait(msg)

    def _set_state(self, **changes: Any) -> None:
        self.state.update(changes)
        self.broadcast({"type": "state", "state": self.public_state()})

    def public_state(self) -> dict[str, Any]:
        return {**self.state, "settings": self.store.settings(),
                "recording": self.recording,
                "rate_hz": round(self._rate["hz"], 1)}

    # --- connection ---------------------------------------------------------------
    def connect(self, port: Optional[str] = None) -> dict[str, Any]:
        with self._connect_lock:
            s = self.store.settings()
            if port and port != s["port"]:
                s = self.store.update_settings({"port": port})
            self.vehicle.close()
            self.vehicle.port, self.vehicle.timeout = s["port"], s["timeout"]
            self._sensors_cache = None
            self._set_state(connection="connecting", message=f"Connecting to {s['port']}…")
            try:
                self.vehicle.connect()
                info = self.vehicle.info()
                vin = self.vehicle.vin()
            except NotConnected as e:
                self._set_state(connection="error", message=str(e), info=None, vin=None)
                raise
            except Exception as e:  # serial errors, bad URLs, ...
                self.vehicle.close()
                self._set_state(connection="error", message=f"{type(e).__name__}: {e}", info=None, vin=None)
                raise NotConnected(str(e)) from e
            self._set_state(connection="connected", message=None, info=info, vin=vin, connected_at=time.time())
            return self.public_state()

    def safe_connect(self) -> None:
        try:
            self.connect()
        except NotConnected:
            pass

    def disconnect(self) -> None:
        with self._connect_lock:
            self.vehicle.close()
            self._sensors_cache = None
            self._set_state(connection="disconnected", message=None, info=None, vin=None, connected_at=None)

    def require(self) -> Vehicle:
        if self.state["connection"] != "connected":
            raise NotConnected(self.state.get("message") or "not connected: connect to the adapter first")
        return self.vehicle

    def run(self, label: str, fn, *args: Any) -> Any:
        """Run an adapter operation, reflecting 'busy' in the UI and dropping
        to 'error' if the adapter disappears."""
        v = self.require()
        self._set_state(busy=label)
        try:
            return fn(v, *args)
        except NotConnected as e:
            self.vehicle.close()
            self._set_state(connection="error", message=str(e))
            raise
        finally:
            self._set_state(busy=None)

    # --- operations ---------------------------------------------------------------
    def sensors(self, lang: str = "en") -> list[dict[str, Any]]:
        if self._sensors_cache is None:
            cmds = self.run("Reading supported sensors", lambda v: v.supported_live())
            items = [sensor_meta(c.name, c.desc) for c in cmds]
            items.append(sensor_meta("ELM_VOLTAGE", "Voltage detected by OBD-II adapter"))
            self._sensors_cache = items
        return [localize(m, lang) for m in self._sensors_cache]

    def scan(self, lang: str, used_car: bool = False, papers_vin: Optional[str] = None) -> dict[str, Any]:
        def go(v: Vehicle) -> dict[str, Any]:
            started = time.time()
            status = v.status()
            codes = {k: [e.__dict__ for e in v.dtcs(k)] for k in ("stored", "pending", "permanent")}
            extras = self._read_extras(v, usedcar.EXTRA_SENSORS if used_car else
                                       ["DISTANCE_SINCE_DTC_CLEAR", "WARMUPS_SINCE_DTC_CLEAR"])
            return {
                "ts": time.time(),
                "type": "used_car" if used_car else "scan",
                "info": v.info(),
                "vin": v.vin(),
                "status": status,
                "codes": codes,
                "readiness": v.readiness(),
                "freeze_frame": v.freeze_frame() if status["dtc_count"] else None,
                "since_clear": {"km": extras.get("DISTANCE_SINCE_DTC_CLEAR"),
                                "warmups": extras.get("WARMUPS_SINCE_DTC_CLEAR")},
                "_extras": extras,
                "_started": started,
            }
        scan = self.run("Running used-car check" if used_car else "Scanning vehicle", go)
        extras = scan.pop("_extras")
        started = scan.pop("_started")
        if used_car:
            scan["used_car"] = {"extras": extras, "papers_vin": papers_vin or None,
                                "assessment": usedcar.assess(with_explanations(scan, "en"), extras, papers_vin)}
        prev = self._previous_scan((scan.get("vin") or {}).get("vin"))
        scan["id"] = self.store.add_scan(scan)
        self._after_scan(prev, scan, started)
        return with_explanations(scan, lang)

    def used_car(self, papers_vin: Optional[str], lang: str) -> dict[str, Any]:
        scan = self.scan(lang, used_car=True, papers_vin=papers_vin)
        return {"scan_id": scan["id"], "used_car": scan["used_car"], "scan": scan}

    def _read_extras(self, v: Vehicle, names: list[str]) -> dict[str, Optional[float]]:
        """Read a few mode 01 values; unsupported ones come back as None ("not reported")."""
        supported = {c.name for c in v.supported_live()}
        out: dict[str, Optional[float]] = {}
        for n in names:
            value = None
            if n in supported:
                try:
                    value = v.live([n])[0].get("value")
                except NotConnected:
                    raise
                except Exception:
                    value = None
            out[n] = float(value) if isinstance(value, (int, float)) else None
        return out

    def _previous_scan(self, vin: Optional[str]) -> Optional[dict[str, Any]]:
        for row in self.store.scans(limit=50):
            if row["vin"] == vin:
                return self.store.scan(row["id"])
        return None

    # --- repair check -------------------------------------------------------------
    def _vin(self) -> Optional[str]:
        return (self.state.get("vin") or {}).get("vin")

    def _newest_clear(self, vin: Optional[str]) -> Optional[dict[str, Any]]:
        """Newest clear for this VIN. A car that reports no VIN only matches clears without a VIN."""
        evs = self.store.events(vin=vin, types=CLEAR_EVENTS, limit=1) if vin else \
            [e for e in self.store.events(types=CLEAR_EVENTS, limit=200) if e["vin"] is None][:1]
        return evs[0] if evs else None

    def _open_watch(self, vin: Optional[str]) -> Optional[dict[str, Any]]:
        ev = self._newest_clear(vin)
        return ev if ev and ev["data"]["verdict"] == "watching" else None

    def _save_watch(self, ev: dict[str, Any], data: dict[str, Any]) -> None:
        self.store.update_event(ev["id"], data)
        self._set_state(events_rev=self.state["events_rev"] + 1)

    def _new_watch(self, type: str, vin: Optional[str], codes_before: list[str], source: str,
                   ts: Optional[float] = None) -> int:
        with self._watch_lock:
            if old := self._open_watch(vin):
                self.store.update_event(old["id"], repair.supersede(old["data"], time.time()))
            eid = self.store.add_event(type, vin, repair.new_watch(codes_before, source), ts=ts)
        self._set_state(events_rev=self.state["events_rev"] + 1)
        return eid

    def _record_check(self, codes: dict[str, list[str]], km: Optional[float], vin: Optional[str],
                      started: Optional[float] = None) -> None:
        """started: when the read began. Reads that began before the clear describe the old state."""
        with self._watch_lock:
            ev = self._open_watch(vin)
            if ev and (started is None or started >= ev["ts"]):
                self._save_watch(ev, repair.add_check(ev["data"], time.time(), codes, km))

    def _after_scan(self, prev: Optional[dict[str, Any]], scan: dict[str, Any], started: float) -> None:
        from .report import probably_cleared
        vin = (scan.get("vin") or {}).get("vin")
        if prev and probably_cleared(prev, scan):
            logged = [e for e in self.store.events(vin=vin, types=["clear"], limit=20)
                      if prev["ts"] <= e["ts"] <= scan["ts"]]
            if not logged:
                before = sorted({c for e in prev["codes"].get("stored", []) for c in e["codes"]})
                self._new_watch("clear_detected", vin, before, "detected", ts=scan["ts"])
        self._record_check(scan_codes(scan), (scan.get("since_clear") or {}).get("km"), vin, started)

    def check_codes(self) -> dict[str, list[str]]:
        """Light check (modes 03 + 07 only): code -> kinds."""
        def go(v: Vehicle) -> dict[str, Any]:
            return {"codes": {k: [e.__dict__ for e in v.dtcs(k)] for k in ("stored", "pending")}}
        return scan_codes(self.run("Checking codes", go))

    def _light_check(self) -> None:
        started = time.time()
        try:
            codes = self.check_codes()
            km = self.run("Checking codes", lambda v: self._read_extras(v, ["DISTANCE_SINCE_DTC_CLEAR"]))
        except NotConnected:
            return
        self._record_check(codes, km["DISTANCE_SINCE_DTC_CLEAR"], self._trip_vin, started)

    def repair_check(self) -> dict[str, Any]:
        if self.state["connection"] == "connected":
            return {"event": self._newest_clear(self._vin())}
        evs = self.store.events(types=CLEAR_EVENTS, limit=1)  # offline: show the newest one
        return {"event": evs[0] if evs else None}

    # --- auto-record (engine on/off) ------------------------------------------------
    def _poll_names(self) -> list[str]:
        """What the poller reads this round: tab subscriptions + recording, plus RPM for trip detection."""
        if self.state["connection"] != "connected":
            return []
        names = self._wanted()
        if "RPM" not in names and self._background_wanted():
            names.append("RPM")
        return names

    def _round_pause(self, names: list[str]) -> float:
        """Seconds to wait after a polling round: 1 s when only trip detection needs RPM."""
        return 1.0 if names == ["RPM"] and not self._wanted() else 0

    def _tick_offline(self, t: float) -> None:
        """No link to the car: a running trip counts as engine off."""
        if self.trip.running:
            self._on_rpm(t, None)

    def _background_wanted(self) -> bool:
        """Poll RPM even without open tabs: for auto-record, or while a repair check watches."""
        return bool(self.store.settings().get("auto_record")) or self._open_watch(self._vin()) is not None

    def _on_rpm(self, t: float, rpm: Optional[float]) -> None:
        ev = self.trip.update(t, rpm)
        if ev == "start":
            self._last_check = t
            self._trip_vin = self._vin()
            self._set_state(driving=True)
            self._spawn(self._trip_started)
        elif ev == "end":
            started = self.trip.started_at if self.trip.started_at is not None else t
            engine_s = max(0.0, t - self.trip.off_s - started)
            vin = self._trip_vin
            self._car_seen = time.monotonic()
            self._set_state(driving=False)
            self._spawn(lambda: self._trip_ended(engine_s, vin))
        elif self.trip.running and t - self._last_check >= CODE_CHECK_EVERY_S:
            self._last_check = t
            if self._open_watch(self._trip_vin):
                self._spawn(self._light_check)

    def _trip_started(self) -> None:
        if not self.store.settings().get("auto_record"):
            return
        try:
            if not self.recording:
                supported = {m["name"] for m in self.sensors()}
                sensors = [n for n in AUTO_RECORD_SENSORS if n in supported]
                if sensors:
                    self.start_recording(time.strftime("Drive %Y-%m-%d %H:%M"), sensors, auto=True)
            self.scan(self.store.settings()["lang"])
        except (NotConnected, ValueError):
            pass

    def _trip_ended(self, engine_s: float, vin: Optional[str] = None) -> None:
        if self.recording and self.recording.get("auto"):
            rec_id = self.recording["id"]
            self._flush_recording()
            speeds = [v for _, v in (self.store.recording(rec_id) or {}).get("series", {}).get("SPEED", [])
                      if v is not None]
            self.stop_recording()
            if engine_s < MIN_DRIVE_S or not speeds or max(speeds) <= 0:
                self.store.delete_recording(rec_id)
        if self.store.settings().get("auto_record"):
            try:
                self.scan(self.store.settings()["lang"])
            except NotConnected:
                pass
        with self._watch_lock:
            if ev := self._open_watch(vin):
                self._save_watch(ev, repair.add_drive(ev["data"], engine_s, time.time()))

    def clear(self) -> dict[str, Any]:
        def go(v: Vehicle) -> dict[str, Any]:
            before = [c for e in v.dtcs("stored") for c in e.codes]
            r = v.clear_dtcs()
            after = [c for e in v.dtcs("stored") for c in e.codes]
            return {**r, "codes_before": before, "codes_after": after}
        r = self.run("Clearing codes", go)
        if r.get("ok"):
            vin = self._vin()
            self._new_watch("clear", vin, sorted(set(r["codes_before"])), "dashlight")
            if r["codes_after"]:  # still there right after clearing: a hard fault
                self._record_check({c: ["stored"] for c in r["codes_after"]}, None, vin)
        return r

    # --- recording ------------------------------------------------------------------
    def start_recording(self, name: str, sensors: list[str], auto: bool = False) -> dict[str, Any]:
        with self._rec_lock:
            return self._start_recording(name, sensors, auto)

    def _start_recording(self, name: str, sensors: list[str], auto: bool) -> dict[str, Any]:
        if self.recording:
            raise ValueError("a recording is already running")
        sensors = [s.upper() for s in sensors][:24]
        if not sensors:
            raise ValueError("choose at least one sensor to record")
        vin = (self.state.get("vin") or {}).get("vin")
        rec_id = self.store.start_recording(name or time.strftime("Drive %Y-%m-%d %H:%M"), sensors, vin, auto=auto)
        self._rec_buffer = []  # nothing from an earlier recording may end up in this one
        self.recording = {"id": rec_id, "name": name, "sensors": sensors, "started": time.time(), "auto": auto}
        self._set_state()
        return self.recording

    def stop_recording(self) -> Optional[int]:
        with self._rec_lock:
            if not self.recording:
                return None
            rec_id = self.recording["id"]
            self._flush_recording()
            self.store.stop_recording(rec_id)
            self.recording = None
            self._rec_buffer = []
        self._set_state()
        return rec_id

    def _flush_recording(self) -> None:
        with self._rec_lock:
            rec = self.recording
            if rec and self._rec_buffer:
                rows, self._rec_buffer = self._rec_buffer, []
                self.store.add_samples(rec["id"], rows)

    def _record_sample(self, t: float, name: str, value: Optional[float]) -> None:
        with self._rec_lock:
            rec = self.recording
            if rec and name in rec["sensors"]:
                self._rec_buffer.append((t, name, value))

    # --- live polling -----------------------------------------------------------------
    def _poll_loop(self) -> None:
        import obd

        last_flush = time.monotonic()
        last_state = time.monotonic()
        last_retry = 0.0
        empty_rounds = 0
        answered: set[str] = set()  # sensors that have returned data at least once
        while not self._stop.is_set():
            if self.state["connection"] != "connected":
                self._tick_offline(time.time())
            # Link lost (e.g. the adapter browns out while the engine cranks): keep retrying
            # while something still needs data, unless the user disconnected on purpose.
            # Auto-record / repair check retry less often, to catch the next engine start.
            if self.state["connection"] == "error" and self.store.settings()["auto_connect"]:
                interval = 5 if self._wanted() else \
                    background_retry_interval(time.monotonic() - self._car_seen) if self._background_wanted() else None
                if interval and time.monotonic() - last_retry > interval:
                    last_retry = time.monotonic()
                    self.safe_connect()
                    empty_rounds = 0
                    continue
            names = self._poll_names()
            if not names:
                self._stop.wait(0.25)
                continue
            got_any = False
            rpm: Optional[float] = None
            for name in names:
                if self._stop.is_set() or self.state["connection"] != "connected":
                    break
                if not obd.commands.has_name(name):
                    continue
                try:
                    reading = self.vehicle.live([name])[0]
                except NotConnected as e:
                    self.vehicle.close()
                    self._set_state(connection="error", message=str(e))
                    break
                except Exception as e:  # one bad sensor must not stop the loop
                    reading = {"name": name, "value": None, "unit": None, "text": None, "error": str(e)}
                t = time.time()
                if reading.get("value") is not None or reading.get("text"):
                    got_any = True
                    answered.add(name)
                value = reading["value"] if isinstance(reading["value"], (int, float)) else None
                if name == "RPM":
                    rpm = value
                self.broadcast({"type": "sample", "t": t, "name": name, "value": value,
                                "unit": reading.get("unit"), "text": reading.get("text")})
                self._record_sample(t, name, value)
                self._rate["count"] += 1
            if "RPM" in names:
                self._on_rpm(time.time(), rpm if self.state["connection"] == "connected" else None)
            if self.state["connection"] == "connected":
                self._car_seen = time.monotonic()
            if pause := self._round_pause(names):
                self._stop.wait(pause)
            if self.state["connection"] == "connected":
                expected = any(n in answered for n in names)
                empty_rounds = 0 if got_any or not expected else empty_rounds + 1
                if empty_rounds >= 3:  # adapter stopped answering without raising
                    empty_rounds = 0
                    self.vehicle.close()
                    self._set_state(connection="error", message="lost contact with the car, reconnecting…")
            now = time.monotonic()
            if now - self._rate["since"] >= 2:
                self._rate["hz"] = self._rate["count"] / (now - self._rate["since"])
                self._rate.update(count=0, since=now)
            if now - last_flush > 2:
                self._flush_recording()
                last_flush = now
            if now - last_state > 5:  # refresh rate display
                self._set_state()
                last_state = now


def scan_codes(scan: dict[str, Any]) -> dict[str, list[str]]:
    """Stored + pending codes of a scan as code -> kinds."""
    out: dict[str, list[str]] = {}
    for kind in ("stored", "pending"):
        for e in scan["codes"].get(kind, []):
            for c in e["codes"]:
                if kind not in out.setdefault(c, []):
                    out[c].append(kind)
    return out


def with_explanations(scan: dict[str, Any], lang: str) -> dict[str, Any]:
    codes = {c for kind in scan["codes"].values() for e in kind for c in e["codes"]}
    if scan.get("freeze_frame") and scan["freeze_frame"].get("trigger_code"):
        codes.add(scan["freeze_frame"]["trigger_code"])
    explained = {}
    for c in sorted(codes):
        try:
            explained[c] = dtcdb.lookup(c, lang)
        except ValueError:
            pass
    return {**scan, "explanations": explained}
