"""Local persistence: settings (JSON) and history (SQLite).

Everything lives in $XDG_DATA_HOME/dashlight (default ~/.local/share/dashlight).
Data from the project's old name (obd-diag) is moved there on first start.
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import sqlite3
import threading
import time
from typing import Any, Optional

_DATA_ROOT = pathlib.Path(os.environ.get("XDG_DATA_HOME", pathlib.Path.home() / ".local/share"))
DATA_DIR = _DATA_ROOT / "dashlight"
LEGACY_DATA_DIR = _DATA_ROOT / "obd-diag"


def migrate_data_dir(old: pathlib.Path, new: pathlib.Path) -> bool:
    """Move the old data dir to the new name. Never overwrites: if `new` exists, nothing happens."""
    if new.exists() or not old.is_dir():
        return False
    new.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(str(old), str(new))
    return True

DEFAULT_SETTINGS: dict[str, Any] = {
    "port": os.environ.get("OBD_PORT", "socket://127.0.0.1:35000"),
    "lang": os.environ.get("OBD_LANG", "en"),
    "units": "metric",          # metric | imperial (converted in the UI)
    "mask_vin": True,           # hide most of the VIN in the UI (screenshots)
    "auto_connect": True,       # connect when the server starts
    "timeout": 5.0,             # seconds per adapter request
    "auto_record": True,        # record + scan every drive automatically
}

SCHEMA = """
CREATE TABLE IF NOT EXISTS scans (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    vin TEXT,
    mil_on INTEGER,
    dtc_count INTEGER,
    codes TEXT NOT NULL,      -- JSON list of {code, kind, ecu}
    data TEXT NOT NULL        -- full scan JSON
);
CREATE TABLE IF NOT EXISTS recordings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    started REAL NOT NULL,
    ended REAL,
    vin TEXT,
    sensors TEXT NOT NULL     -- JSON list of sensor names
);
CREATE TABLE IF NOT EXISTS samples (
    recording_id INTEGER NOT NULL REFERENCES recordings(id) ON DELETE CASCADE,
    t REAL NOT NULL,
    name TEXT NOT NULL,
    value REAL
);
CREATE INDEX IF NOT EXISTS samples_rec ON samples(recording_id, t);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts REAL NOT NULL,
    vin TEXT,
    type TEXT NOT NULL,       -- clear | clear_detected
    data TEXT NOT NULL        -- JSON (repair-check watch state)
);
CREATE INDEX IF NOT EXISTS events_vin ON events(vin, ts);
"""


class Store:
    def __init__(self, data_dir: pathlib.Path | None = None):
        if data_dir is None:  # default location: bring over data from the old name
            migrate_data_dir(LEGACY_DATA_DIR, DATA_DIR)
            data_dir = DATA_DIR
        self.dir = data_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.settings_path = self.dir / "settings.json"
        self._lock = threading.Lock()
        self.db = sqlite3.connect(self.dir / "history.db", check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(SCHEMA)
        cols = {r["name"] for r in self.db.execute("PRAGMA table_info(recordings)")}
        if "auto" not in cols:  # databases from before auto-record
            self.db.execute("ALTER TABLE recordings ADD COLUMN auto INTEGER NOT NULL DEFAULT 0")
            self.db.commit()

    # --- settings ---------------------------------------------------------------
    def settings(self) -> dict[str, Any]:
        s = dict(DEFAULT_SETTINGS)
        if self.settings_path.exists():
            try:
                s.update(json.loads(self.settings_path.read_text()))
            except (OSError, ValueError):
                pass
        return s

    def update_settings(self, changes: dict[str, Any]) -> dict[str, Any]:
        s = self.settings()
        for k, v in changes.items():
            if k in DEFAULT_SETTINGS and v is not None:
                s[k] = type(DEFAULT_SETTINGS[k])(v)
        if s["lang"] not in ("en", "de"):
            s["lang"] = "en"
        if s["units"] not in ("metric", "imperial"):
            s["units"] = "metric"
        self.settings_path.write_text(json.dumps(s, indent=2))
        return s

    # --- scans --------------------------------------------------------------------
    def add_scan(self, scan: dict[str, Any]) -> int:
        codes = [
            {"code": c, "kind": kind, "ecu": e["ecu"]}
            for kind in ("stored", "pending", "permanent")
            for e in scan["codes"].get(kind, [])
            for c in e["codes"]
        ]
        vin = (scan.get("vin") or {}).get("vin")
        with self._lock:
            cur = self.db.execute(
                "INSERT INTO scans (ts, vin, mil_on, dtc_count, codes, data) VALUES (?,?,?,?,?,?)",
                (scan["ts"], vin, int(scan["status"]["mil_on"]), scan["status"]["dtc_count"],
                 json.dumps(codes), json.dumps(scan, default=str)),
            )
            self.db.commit()
            return int(cur.lastrowid)

    def scans(self, limit: int = 200) -> list[dict[str, Any]]:
        rows = self.db.execute(
            "SELECT id, ts, vin, mil_on, dtc_count, codes, json_extract(data, '$.type') AS type"
            " FROM scans ORDER BY ts DESC LIMIT ?", (limit,)
        ).fetchall()
        return [{**dict(r), "mil_on": bool(r["mil_on"]), "codes": json.loads(r["codes"]),
                 "type": r["type"] or "scan"} for r in rows]

    def scan(self, scan_id: int) -> Optional[dict[str, Any]]:
        r = self.db.execute("SELECT data FROM scans WHERE id = ?", (scan_id,)).fetchone()
        return {**json.loads(r["data"]), "id": scan_id} if r else None

    def last_scan(self) -> Optional[dict[str, Any]]:
        r = self.db.execute("SELECT id, data FROM scans ORDER BY ts DESC LIMIT 1").fetchone()
        return {**json.loads(r["data"]), "id": r["id"]} if r else None

    def delete_scan(self, scan_id: int) -> bool:
        with self._lock:
            n = self.db.execute("DELETE FROM scans WHERE id = ?", (scan_id,)).rowcount
            self.db.commit()
        return n > 0

    # --- recordings -----------------------------------------------------------------
    def start_recording(self, name: str, sensors: list[str], vin: Optional[str], auto: bool = False) -> int:
        with self._lock:
            cur = self.db.execute(
                "INSERT INTO recordings (name, started, vin, sensors, auto) VALUES (?,?,?,?,?)",
                (name, time.time(), vin, json.dumps(sensors), int(auto)),
            )
            self.db.commit()
            return int(cur.lastrowid)

    def stop_recording(self, rec_id: int) -> None:
        with self._lock:
            self.db.execute("UPDATE recordings SET ended = ? WHERE id = ?", (time.time(), rec_id))
            self.db.commit()

    def add_samples(self, rec_id: int, rows: list[tuple[float, str, Optional[float]]]) -> None:
        if not rows:
            return
        with self._lock:
            self.db.executemany(
                "INSERT INTO samples (recording_id, t, name, value) VALUES (?,?,?,?)",
                [(rec_id, t, n, v) for t, n, v in rows],
            )
            self.db.commit()

    def recordings(self) -> list[dict[str, Any]]:
        rows = self.db.execute(
            """SELECT r.*, (SELECT COUNT(*) FROM samples s WHERE s.recording_id = r.id) AS sample_count
               FROM recordings r ORDER BY started DESC"""
        ).fetchall()
        return [{**dict(r), "sensors": json.loads(r["sensors"]), "auto": bool(r["auto"])} for r in rows]

    def recording(self, rec_id: int) -> Optional[dict[str, Any]]:
        r = self.db.execute("SELECT * FROM recordings WHERE id = ?", (rec_id,)).fetchone()
        if not r:
            return None
        samples = self.db.execute(
            "SELECT t, name, value FROM samples WHERE recording_id = ? ORDER BY t", (rec_id,)
        ).fetchall()
        series: dict[str, list[list[Optional[float]]]] = {}
        for s in samples:
            series.setdefault(s["name"], []).append([s["t"], s["value"]])
        return {**dict(r), "sensors": json.loads(r["sensors"]), "auto": bool(r["auto"]), "series": series}

    def recording_csv(self, rec_id: int) -> Optional[str]:
        rec = self.recording(rec_id)
        if rec is None:
            return None
        lines = ["time_iso,elapsed_s,sensor,value"]
        for name, points in rec["series"].items():
            for t, v in points:
                iso = time.strftime("%Y-%m-%dT%H:%M:%S", time.localtime(t)) + f".{int((t % 1) * 1000):03d}"
                lines.append(f"{iso},{t - rec['started']:.3f},{name},{'' if v is None else v}")
        lines[1:] = sorted(lines[1:])
        return "\n".join(lines) + "\n"

    def delete_recording(self, rec_id: int) -> bool:
        with self._lock:
            self.db.execute("DELETE FROM samples WHERE recording_id = ?", (rec_id,))
            n = self.db.execute("DELETE FROM recordings WHERE id = ?", (rec_id,)).rowcount
            self.db.commit()
        return n > 0

    # --- events (clears, repair checks) ------------------------------------------
    def add_event(self, type: str, vin: Optional[str], data: dict[str, Any], ts: Optional[float] = None) -> int:
        with self._lock:
            cur = self.db.execute("INSERT INTO events (ts, vin, type, data) VALUES (?,?,?,?)",
                                  (time.time() if ts is None else ts, vin, type, json.dumps(data)))
            self.db.commit()
            return int(cur.lastrowid)

    def update_event(self, event_id: int, data: dict[str, Any]) -> None:
        with self._lock:
            self.db.execute("UPDATE events SET data = ? WHERE id = ?", (json.dumps(data), event_id))
            self.db.commit()

    def events(self, vin: Optional[str] = None, types: Optional[list[str]] = None,
               limit: int = 100) -> list[dict[str, Any]]:
        sql, args = "SELECT * FROM events WHERE 1=1", []
        if vin is not None:
            sql += " AND vin = ?"
            args.append(vin)
        if types:
            sql += f" AND type IN ({','.join('?' * len(types))})"
            args += types
        rows = self.db.execute(sql + " ORDER BY ts DESC, id DESC LIMIT ?", (*args, limit)).fetchall()
        return [{"id": r["id"], "ts": r["ts"], "vin": r["vin"], "type": r["type"], "data": json.loads(r["data"])}
                for r in rows]
