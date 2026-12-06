"""Repair check: after codes are cleared, watch whether they come back.

A watch is the JSON `data` of a `clear` / `clear_detected` event. All functions are pure:
they take the data dict and return an updated copy.
"""
from __future__ import annotations

import copy
from typing import Any, Optional

PASS_ENGINE_S = 600   # "repair looks good" after >= 2 drives with >= 10 min engine time in total...
PASS_DRIVES = 2
PASS_KM = 50          # ...or after 50 km since the clear (when the car reports it)
MAX_CHECKS = 200      # keep the timeline bounded (a check runs every 2 min while driving)

FINAL = ("returned", "passed", "superseded")


def new_watch(codes_before: list[str], source: str) -> dict[str, Any]:
    """source: "dashlight" (cleared here) or "detected" (cleared elsewhere, found by comparing scans)."""
    return {"codes_before": list(codes_before), "source": source, "checks": [], "drives": 0, "engine_s": 0.0,
            "verdict": "watching", "verdict_ts": None, "returned": []}


def add_check(data: dict[str, Any], t: float, codes: dict[str, list[str]],
              km_since_clear: Optional[float]) -> dict[str, Any]:
    """Record one code check. codes maps code -> kinds (stored/pending), empty when clean."""
    d = copy.deepcopy(data)
    if d["verdict"] in FINAL:
        return d
    d["checks"] = (d["checks"] + [{"t": t, "codes": codes, "km": km_since_clear}])[-MAX_CHECKS:]
    seen = {r["code"] for r in d["returned"]}
    for code, kinds in sorted(codes.items()):
        if code not in seen:
            d["returned"].append({"code": code, "kinds": list(kinds), "t": t, "km": km_since_clear})
    return evaluate(d, t)


def add_drive(data: dict[str, Any], engine_s: float, t: Optional[float] = None) -> dict[str, Any]:
    d = copy.deepcopy(data)
    if d["verdict"] in FINAL:
        return d
    d["drives"] += 1
    d["engine_s"] += float(engine_s)
    return evaluate(d, t)


def evaluate(data: dict[str, Any], t: Optional[float] = None) -> dict[str, Any]:
    d = copy.deepcopy(data)
    if d["verdict"] in FINAL:
        return d
    when = t if t is not None else (d["checks"][-1]["t"] if d["checks"] else None)
    km = next((c["km"] for c in reversed(d["checks"]) if c["km"] is not None), None)
    if d["returned"]:
        d["verdict"] = "returned"
        when = d["returned"][0]["t"]
    elif (d["drives"] >= PASS_DRIVES and d["engine_s"] >= PASS_ENGINE_S) or (km is not None and km >= PASS_KM):
        d["verdict"] = "passed"
    if d["verdict"] != "watching":
        d["verdict_ts"] = when
    return d


def supersede(data: dict[str, Any], t: float) -> dict[str, Any]:
    """A newer clear replaces this watch."""
    d = copy.deepcopy(data)
    if d["verdict"] == "watching":
        d["verdict"], d["verdict_ts"] = "superseded", t
    return d
