"""Talking to the car: a thin, thread-safe layer over python-OBD.

python-OBD (GPL-2.0, https://github.com/brendan-w/python-OBD) does the
ELM327 init, protocol detection and multi-frame reassembly. It uses the
adapter's normal (CAF1) mode, which cheap ELM327 clones handle fine.
We add: per-ECU results, permanent codes (mode 0A), a correct VIN decode,
freeze frame / readiness summaries and a guarded clear.
"""
from __future__ import annotations

import logging
import os
import threading
import time
from dataclasses import dataclass, field
from typing import Any, Optional

import obd
from obd import OBDCommand, OBDStatus
from obd.protocols import ECU

from . import parsing

DEFAULT_PORT = os.environ.get("OBD_PORT", "socket://127.0.0.1:35000")

# CAN protocol ids as reported by ATDPN; 11-bit vs 29-bit addressing.
CAN_11BIT = {"6", "8"}
CAN_29BIT = {"7", "9"}

_raw = lambda messages: messages  # noqa: E731  decoder that hands back the messages

CMD_DTC = {
    "stored": OBDCommand("RAW_GET_DTC", "Stored DTCs", b"03", 0, _raw, ECU.ALL, False),
    "pending": OBDCommand("RAW_GET_PENDING_DTC", "Pending DTCs", b"07", 0, _raw, ECU.ALL, False),
    "permanent": OBDCommand("RAW_GET_PERMANENT_DTC", "Permanent DTCs", b"0A", 0, _raw, ECU.ALL, False),
}
CMD_VIN = OBDCommand("RAW_VIN", "VIN", b"0902", 0, _raw, ECU.ALL, False)
CMD_STATUS = OBDCommand("RAW_STATUS", "Monitor status, all ECUs", b"0101", 0, _raw, ECU.ALL, False)

# Mode 01 commands that aren't sensor values (bitmaps, status words).
_NOT_LIVE = {"PIDS_A", "PIDS_B", "PIDS_C", "STATUS", "FREEZE_DTC", "OBD_COMPLIANCE",
             "STATUS_DRIVE_CYCLE", "O2_SENSORS", "O2_SENSORS_ALT", "AUX_INPUT_STATUS",
             "FUEL_STATUS", "AIR_STATUS"}


_ACRONYMS = {"EGR", "VVT", "NMHC", "NOX", "SCR", "PM"}


def _monitor_name(name: str) -> str:
    """'EGR_VVT_SYSTEM_MONITORING' -> 'EGR/VVT System'."""
    words = [w if w in _ACRONYMS else w.capitalize() for w in name.removesuffix("_MONITORING").split("_")]
    text = " ".join(words)
    return text.replace("EGR VVT", "EGR/VVT").replace("NOX SCR", "NOx/SCR").replace("PM Filter", "Particulate Filter")


class NotConnected(RuntimeError):
    pass


@dataclass
class EcuCodes:
    ecu: str
    response_id: Optional[str]
    codes: list[str] = field(default_factory=list)


def _quantity(v: Any) -> dict[str, Any]:
    """python-OBD values are pint Quantities, enums, strings... -> JSON-friendly."""
    if v is None:
        return {"value": None, "unit": None, "text": None}
    mag = getattr(v, "magnitude", None)
    if mag is not None:
        unit = f"{v.units:~P}" if str(v.units) != "dimensionless" else ""
        if isinstance(mag, float):
            mag = round(mag, 2)
        return {"value": mag, "unit": unit, "text": f"{mag} {unit}".strip()}
    return {"value": str(v), "unit": None, "text": str(v)}


class Vehicle:
    """One connection to the adapter. Safe to share between threads."""

    def __init__(self, port: str = DEFAULT_PORT, timeout: float = 5.0):
        self.port = port
        self.timeout = timeout
        self._conn: Optional[obd.OBD] = None
        self._lock = threading.RLock()
        self.last_used = 0.0

    # --- connection ---------------------------------------------------------
    def connect(self) -> None:
        with self._lock:
            if self._conn is not None and self._conn.status() == OBDStatus.CAR_CONNECTED:
                return
            self.close()
            logging.getLogger("obd").setLevel(logging.CRITICAL)
            # baudrate given -> python-OBD skips auto-baud probing (meaningless on a socket);
            # fast=False -> never repeat commands via bare CR (the bridge's keep-alive sits between).
            conn = obd.OBD(self.port, baudrate=38400, fast=False, timeout=self.timeout,
                           check_voltage=True)
            status = conn.status()
            if status != OBDStatus.CAR_CONNECTED:
                conn.close()
                hint = {
                    OBDStatus.NOT_CONNECTED: f"adapter not reachable at {self.port}: check that it is "
                    "plugged in and powered (ignition on), paired/connected, and not in use by another app",
                    OBDStatus.ELM_CONNECTED: "adapter answered but no car: plug it in and switch the ignition on",
                    OBDStatus.OBD_CONNECTED: "adapter sees the car but no ECU answered: switch the ignition on",
                }.get(status, str(status))
                raise NotConnected(f"{status}: {hint}")
            self._conn = conn
            self.last_used = time.monotonic()

    def close(self) -> None:
        with self._lock:
            if self._conn is not None:
                try:
                    self._conn.close()
                except Exception:
                    pass
                self._conn = None

    def __enter__(self) -> "Vehicle":
        self.connect()
        return self

    def __exit__(self, *exc: Any) -> None:
        self.close()

    @property
    def conn(self) -> obd.OBD:
        if self._conn is None:
            self.connect()
        assert self._conn is not None
        return self._conn

    def _query(self, cmd: OBDCommand, force: bool = True):
        with self._lock:
            r = self.conn.query(cmd, force=force)
            if self.conn.status() == OBDStatus.NOT_CONNECTED:
                self._conn = None
                raise NotConnected("lost the adapter during the request")
            self.last_used = time.monotonic()
            return r

    # --- helpers ------------------------------------------------------------
    def protocol_id(self) -> str:
        return self.conn.protocol_id()

    def _response_id(self, tx_id: Optional[int]) -> Optional[int]:
        if tx_id is None:
            return None
        pid = self.protocol_id()
        if pid in CAN_11BIT:
            return 0x7E8 + tx_id
        if pid in CAN_29BIT:
            return 0x18DAF100 + tx_id
        return tx_id

    def _ecu_label(self, tx_id: Optional[int]) -> tuple[str, Optional[str]]:
        rid = self._response_id(tx_id)
        if rid is None:
            return "unknown", None
        if self.protocol_id() in CAN_11BIT:
            return parsing.ecu_name(rid), f"0x{rid:03X}"
        return f"ECU 0x{rid:X}", f"0x{rid:X}"

    # --- reads --------------------------------------------------------------
    def info(self) -> dict[str, Any]:
        volt = self._query(obd.commands.ELM_VOLTAGE)
        ver = self._query(obd.commands.ELM_VERSION)
        return {
            "port": self.port,
            "adapter": ver.value,
            "protocol": self.conn.protocol_name(),
            "protocol_id": self.protocol_id(),
            "battery_voltage": _quantity(volt.value)["value"],
        }

    def _status_messages(self) -> list:
        r = self._query(CMD_STATUS)
        return [m for m in (r.messages or []) if len(m.data) >= 6 and m.data[0] == 0x41 and m.data[1] == 0x01]

    def status(self) -> dict[str, Any]:
        """MIL (check-engine light), number of codes per ECU, engine type."""
        msgs = self._status_messages()
        per_ecu = []
        for m in sorted(msgs, key=lambda m: m.tx_id or 0):
            a = m.data[2]
            name, rid = self._ecu_label(m.tx_id)
            per_ecu.append({"ecu": name, "response_id": rid, "mil_on": bool(a & 0x80), "dtc_count": a & 0x7F})
        engine = self._engine_status(msgs)
        return {
            "mil_on": any(e["mil_on"] for e in per_ecu),
            "dtc_count": sum(e["dtc_count"] for e in per_ecu),
            "engine_type": getattr(engine, "ignition_type", None) or None,
            "per_ecu": per_ecu,
        }

    def _engine_status(self, msgs: list):
        """python-OBD's readiness decoder applied to the engine ECU's reply."""
        if not msgs:
            return None
        engine = min(msgs, key=lambda m: m.tx_id if m.tx_id is not None else 99)
        try:
            return obd.decoders.status([engine])
        except Exception:
            return None

    def dtcs(self, kind: str = "stored") -> list[EcuCodes]:
        """kind: stored (mode 03), pending (07) or permanent (0A)."""
        if kind not in CMD_DTC:
            raise ValueError("kind must be stored, pending or permanent")
        r = self._query(CMD_DTC[kind])
        is_can = self.protocol_id() in CAN_11BIT | CAN_29BIT
        out: dict[Optional[int], EcuCodes] = {}
        for m in r.messages or []:
            if not m.data or m.data[0] not in parsing.DTC_SERVICES:
                continue
            name, rid = self._ecu_label(m.tx_id)
            entry = out.setdefault(m.tx_id, EcuCodes(name, rid))
            entry.codes.extend(parsing.decode_dtc_payload(m.data, is_can))
        return sorted(out.values(), key=lambda e: e.response_id or "")

    def vin(self) -> Optional[dict[str, Any]]:
        r = self._query(CMD_VIN)
        vin = parsing.decode_vin(m.data for m in r.messages or [])
        return parsing.describe_vin(vin) if vin else None

    def readiness(self) -> dict[str, Any]:
        """Emission monitors since codes were last cleared (inspection readiness)."""
        v = self._engine_status(self._status_messages())
        if v is None:
            return {"monitors": [], "all_complete": None}
        monitors = []
        for name, test in vars(v).items():
            if hasattr(test, "available") and test.available:
                monitors.append({"monitor": _monitor_name(name),
                                 "complete": bool(test.complete)})
        return {"monitors": monitors, "all_complete": all(m["complete"] for m in monitors) if monitors else None}

    def supported_live(self) -> list[OBDCommand]:
        return sorted(
            (c for c in self.conn.supported_commands
             if c.mode == 1 and c.name not in _NOT_LIVE and not c.name.startswith("PIDS_")),
            key=lambda c: c.pid,
        )

    def live(self, names: Optional[list[str]] = None) -> list[dict[str, Any]]:
        """Current sensor values. names: python-OBD command names (RPM, SPEED, ...)
        or None for every supported mode 01 sensor."""
        if names:
            cmds = []
            for n in names:
                key = n.strip().upper()
                if not obd.commands.has_name(key):
                    raise ValueError(f"unknown sensor {n!r} (try: dashlight sensors)")
                cmds.append(obd.commands[key])
        else:
            cmds = self.supported_live()
        out = []
        for c in cmds:
            r = self._query(c, force=bool(names))
            out.append({"name": c.name, "description": c.desc, **_quantity(r.value)})
        return out

    def freeze_frame(self) -> dict[str, Any]:
        """Snapshot the engine ECU stored when the first emissions fault set."""
        trig = self._query(obd.commands.FREEZE_DTC)
        trigger = trig.value[0] if trig.value else None
        values = []
        if trigger:
            for c in self.conn.supported_commands:
                if c.mode == 2 and c.name != "DTC_FREEZE_DTC" and not c.name.startswith("DTC_PIDS_") \
                        and c.name.removeprefix("DTC_") not in _NOT_LIVE:
                    r = self._query(c, force=True)
                    if r.value is not None:
                        values.append({"name": c.name.removeprefix("DTC_"), "description": c.desc,
                                       **_quantity(r.value)})
        return {"trigger_code": trigger.upper() if isinstance(trigger, str) else trigger,
                "values": sorted(values, key=lambda x: x["name"])}

    # --- write --------------------------------------------------------------
    def clear_dtcs(self) -> dict[str, Any]:
        """Mode 04: clears stored/pending codes, freeze frame and readiness monitors.
        Callers must confirm with the user first."""
        r = self._query(obd.commands.CLEAR_DTC)
        acks = [m for m in (r.messages or []) if m.data and m.data[0] == 0x44]
        return {"acknowledged_by": [self._ecu_label(m.tx_id)[0] for m in acks], "ok": bool(acks)}
