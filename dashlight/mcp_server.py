"""MCP server: lets an assistant read and explain the car's diagnostics.

Run: dashlight-mcp (or the old name obd-diag-mcp)   (stdio). Environment: OBD_PORT, OBD_LANG,
OBD_ALLOW_CLEAR=1 to enable clear_codes (still needs confirm=true per call).

The adapter takes one client at a time, so the server connects on demand and
releases it after OBD_IDLE_RELEASE_S (default 60 s) without requests; the CLI
can be used in between.
"""
from __future__ import annotations

import dataclasses
import os
import threading
import time
from typing import Any, Optional

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import dtcdb
from .vehicle import DEFAULT_PORT, NotConnected, Vehicle

LANG = os.environ.get("OBD_LANG", "en")
ALLOW_CLEAR = os.environ.get("OBD_ALLOW_CLEAR") == "1"
IDLE_RELEASE_S = float(os.environ.get("OBD_IDLE_RELEASE_S", "60"))

mcp = MCPServer(
    "dashlight",
    instructions=(
        "Reads a real car's OBD-II diagnostics through an ELM327 adapter (a live vehicle, not a simulator).\n"
        "- Start with scan_vehicle for an overview (VIN, check-engine light, all codes explained).\n"
        "- read_codes for trouble codes; explain_code works offline for any code.\n"
        "- live_data for sensor values (list_sensors shows what this car supports); freeze_frame shows "
        "conditions when the first fault set; readiness shows emission-monitor status.\n"
        "- The ignition must be on. If a tool reports 'not connected', tell the user what the message says.\n"
        "- clear_codes erases codes, freeze frame and readiness: only call it when the user explicitly asks, "
        "after telling them the consequences, with confirm=true. Never clear codes just to make a warning go away.\n"
        "- Generic code descriptions come from OBDex; manufacturer-specific meanings may differ."
    ),
)

_vehicle = Vehicle(DEFAULT_PORT)
_lock = threading.Lock()


def _idle_reaper() -> None:
    while True:
        time.sleep(5)
        with _lock:
            if _vehicle._conn is not None and time.monotonic() - _vehicle.last_used > IDLE_RELEASE_S:
                _vehicle.close()


threading.Thread(target=_idle_reaper, daemon=True).start()


def _run(fn, *args: Any) -> Any:
    with _lock:
        try:
            _vehicle.connect()
            return fn(*args)
        except NotConnected as e:
            _vehicle.close()
            raise ToolError(f"Not connected: {e}")


def _codes(groups: dict[str, list]) -> dict[str, Any]:
    return {k: [dataclasses.asdict(e) for e in g] for k, g in groups.items()}


def _explanations(groups: dict[str, list], lang: str, brief: bool) -> dict[str, Any]:
    out = {}
    for g in groups.values():
        for e in g:
            for c in e.codes:
                if c not in out:
                    info = dtcdb.lookup(c, lang)
                    out[c] = {k: info[k] for k in ("title", "scope", "system")} if brief else info
    return out


@mcp.tool()
def scan_vehicle(lang: str = LANG) -> dict[str, Any]:
    """Full overview: VIN, protocol, battery voltage, check-engine light per ECU,
    stored/pending/permanent codes with explanations, readiness monitors and freeze frame.
    lang: 'en' or 'de' for the code explanations."""
    def go() -> dict[str, Any]:
        st = _vehicle.status()
        groups = {k: _vehicle.dtcs(k) for k in ("stored", "pending", "permanent")}
        return {
            "info": _vehicle.info(),
            "vin": _vehicle.vin(),
            "status": st,
            "codes": _codes(groups),
            "explanations": _explanations(groups, lang, brief=False),
            "readiness": _vehicle.readiness(),
            "freeze_frame": _vehicle.freeze_frame() if st["dtc_count"] else None,
        }
    return _run(go)


@mcp.tool()
def read_codes(include_pending: bool = True, include_permanent: bool = True,
               lang: str = LANG, brief: bool = False) -> dict[str, Any]:
    """Trouble codes per ECU plus the check-engine light status.
    'stored' = confirmed faults; 'pending' = detected in the current/last drive cycle
    (still occurring); 'permanent' = can't be cleared by tools, only by the car after repair.
    brief=true returns only code titles."""
    kinds = ["stored"] + (["pending"] if include_pending else []) + (["permanent"] if include_permanent else [])
    def go() -> dict[str, Any]:
        groups = {k: _vehicle.dtcs(k) for k in kinds}
        return {"status": _vehicle.status(), "codes": _codes(groups),
                "explanations": _explanations(groups, lang, brief)}
    return _run(go)


@mcp.tool()
def explain_code(code: str, lang: str = LANG) -> dict[str, Any]:
    """Meaning, likely causes (with likelihood), symptoms, repair difficulty/cost and
    flags for a trouble code such as P0420. Works offline, no car needed."""
    try:
        return dtcdb.lookup(code, lang)
    except ValueError as e:
        raise ToolError(str(e))


@mcp.tool()
def list_sensors() -> list[dict[str, str]]:
    """Live sensors (OBD mode 01) this car supports; use the names with live_data."""
    return _run(lambda: [{"name": c.name, "description": c.desc} for c in _vehicle.supported_live()])


@mcp.tool()
def live_data(sensors: Optional[list[str]] = None) -> list[dict[str, Any]]:
    """Current sensor values. sensors: names like ['RPM', 'SPEED', 'COOLANT_TEMP', 'MAF',
    'ENGINE_LOAD', 'INTAKE_PRESSURE', 'CONTROL_MODULE_VOLTAGE']; omit for every supported sensor
    (takes a few seconds)."""
    try:
        return _run(_vehicle.live, sensors)
    except ValueError as e:
        raise ToolError(str(e))


@mcp.tool()
def freeze_frame() -> dict[str, Any]:
    """Sensor snapshot the engine ECU stored when the first emissions-related fault set."""
    return _run(_vehicle.freeze_frame)


@mcp.tool()
def readiness() -> dict[str, Any]:
    """Emission monitor readiness since codes were last cleared (relevant for inspections)."""
    return _run(_vehicle.readiness)


@mcp.tool()
def read_vin() -> Optional[dict[str, Any]]:
    """Vehicle identification number with manufacturer (from the WMI prefix)."""
    return _run(_vehicle.vin)


@mcp.tool()
def clear_codes(confirm: bool = False) -> dict[str, Any]:
    """Clear stored/pending codes (OBD mode 04). Also erases the freeze frame and resets all
    readiness monitors. Only when the user explicitly asked, after explaining that faults still
    present will return. Needs confirm=true and OBD_ALLOW_CLEAR=1 in the server environment."""
    if not ALLOW_CLEAR:
        raise ToolError("Clearing is disabled (set OBD_ALLOW_CLEAR=1 in the MCP server config to allow it). "
                        "Alternatively the user can run: dashlight clear")
    if not confirm:
        raise ToolError("Pass confirm=true after the user has explicitly agreed to clear the codes.")
    def go() -> dict[str, Any]:
        before = [c for e in _vehicle.dtcs("stored") for c in e.codes]
        r = _vehicle.clear_dtcs()
        after = [c for e in _vehicle.dtcs("stored") for c in e.codes]
        return {**r, "codes_before": before, "codes_after": after}
    return _run(go)


def main() -> None:
    mcp.run()


if __name__ == "__main__":
    main()
