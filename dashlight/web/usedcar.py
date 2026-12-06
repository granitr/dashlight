"""Used-car check: turn a scan plus a few "since codes cleared" values into findings and a verdict.

Never accusatory: the verdict is "ok" (looks normal), "ask" (worth asking about) or "red" (red flags).
Values the car doesn't report are listed in `not_reported` and never count as passed.
"""
from __future__ import annotations

from typing import Any, Optional

EXTRA_SENSORS = ["DISTANCE_SINCE_DTC_CLEAR", "WARMUPS_SINCE_DTC_CLEAR", "TIME_SINCE_DTC_CLEARED",
                 "DISTANCE_W_MIL", "RUN_TIME_MIL"]

RECENT_KM = 200        # codes cleared less than this many km ago: red flag
RECENT_WARMUPS = 10    # ...or fewer warm-up cycles than this
READINESS_RED = 3      # this many incomplete monitors or more: red flag (1..2: worth asking)
BATTERY_LOW_V = 12.2   # resting voltage below this: info

_SEVERITY_RANK = {"red": 3, "ask": 2, "info": 1, "ok": 0}


def normalize_vin(s: str) -> str:
    """Typed VIN from the papers: drop spaces/dashes, uppercase, and fix letters VINs never contain."""
    s = "".join(ch for ch in s.upper() if ch.isalnum())
    return s.translate(str.maketrans({"O": "0", "Q": "0", "I": "1"}))


def _codes(scan: dict[str, Any], kind: str) -> list[str]:
    return sorted({c for e in scan["codes"].get(kind, []) for c in e["codes"]})


def assess(scan: dict[str, Any], extras: dict[str, Optional[float]], papers_vin: Optional[str]) -> dict[str, Any]:
    findings: list[dict[str, Any]] = []
    not_reported = [n for n in EXTRA_SENSORS if extras.get(n) is None]

    def add(fid: str, severity: str, value: Any = None) -> None:
        findings.append({"id": fid, "severity": severity, "value": value})

    # cleared recently?
    km, warm = extras.get("DISTANCE_SINCE_DTC_CLEAR"), extras.get("WARMUPS_SINCE_DTC_CLEAR")
    if km is not None or warm is not None:
        recent = (km is not None and km < RECENT_KM) or (warm is not None and warm < RECENT_WARMUPS)
        add("recently_cleared", "red" if recent else "ok", {"km": km, "warmups": warm})

    # readiness
    monitors = (scan.get("readiness") or {}).get("monitors") or []
    if monitors:
        n = sum(1 for m in monitors if not m["complete"])
        add("readiness_incomplete", "red" if n >= READINESS_RED else "ask" if n else "ok",
            {"incomplete": n, "total": len(monitors)})
    else:
        not_reported.append("READINESS")

    # codes
    expl = scan.get("explanations") or {}
    if perm := _codes(scan, "permanent"):
        add("permanent_codes", "red", perm)
    if stored := _codes(scan, "stored"):
        limp = any((expl.get(c) or {}).get("flags", {}).get("limp_mode_possible") for c in stored)
        add("stored_codes", "red" if limp else "ask", stored)
    if pending := _codes(scan, "pending"):
        add("pending_codes", "ask", pending)

    # check-engine light
    if (scan.get("status") or {}).get("mil_on"):
        add("mil_on", "red")
    mil_km = extras.get("DISTANCE_W_MIL")
    if mil_km is not None and mil_km > 0:
        add("mil_distance", "ask", mil_km)

    # VIN
    vin_info = scan.get("vin") or {}
    car_vin = vin_info.get("vin")
    if not car_vin:
        add("vin_unreadable", "ask")
    else:
        if papers_vin and papers_vin.strip():
            typed = normalize_vin(papers_vin)
            add("vin_match" if typed == car_vin else "vin_mismatch", "ok" if typed == car_vin else "red",
                {"car": car_vin, "papers": typed})
        if vin_info.get("check_digit_valid") is False:
            add("vin_check_digit", "info")

    # battery
    batt = (scan.get("info") or {}).get("battery_voltage")
    if batt is not None and batt < BATTERY_LOW_V:
        add("battery_low", "info", batt)

    findings.sort(key=lambda f: -_SEVERITY_RANK[f["severity"]])
    sev = {f["severity"] for f in findings}
    verdict = "red" if "red" in sev else "ask" if "ask" in sev else "ok"
    return {"verdict": verdict, "findings": findings, "not_reported": not_reported}


# --- wording (the UI has the same texts in web/src/lib/i18n.ts) ---------------------------------
VERDICT = {"en": {"ok": "Looks normal", "ask": "Worth asking about", "red": "Red flags"},
           "de": {"ok": "Sieht normal aus", "ask": "Nachfragen lohnt sich", "red": "Warnzeichen"}}

# id -> (title for ok, title otherwise, question for the seller or None)
TEXT: dict[str, dict[str, tuple[Optional[str], str, Optional[str]]]] = {
    "en": {
        "recently_cleared": ("Codes were not cleared recently ({since})", "Codes were cleared recently ({since})",
                             "Why was the fault memory cleared recently, and what was repaired?"),
        "readiness_incomplete": ("All {total} readiness monitors complete", "{incomplete} of {total} readiness monitors incomplete",
                                 "Was the battery disconnected or the fault memory cleared recently? Will the car pass an emissions test?"),
        "permanent_codes": (None, "Permanent codes: {codes}", "Which fault caused {codes}, and is there a repair invoice?"),
        "stored_codes": (None, "Stored codes: {codes}", "Is there a repair invoice or quote for {codes}?"),
        "pending_codes": (None, "Pending codes: {codes}", "Is the seller aware of {codes}?"),
        "mil_on": (None, "Check-engine light is on", "Why is the check-engine light on?"),
        "mil_distance": (None, "Driven {km} km with the check-engine light on", "Why was the car driven with the warning light on?"),
        "vin_match": ("VIN matches the papers", "VIN matches the papers", None),
        "vin_mismatch": (None, "VIN in the car ({car}) differs from the papers ({papers})",
                         "Why does the VIN stored in the control unit differ from the papers? (The engine control unit may have been replaced.)"),
        "vin_unreadable": (None, "The car did not report its VIN",
                           "Compare the VIN on the windscreen or door pillar with the papers."),
        "vin_check_digit": (None, "VIN check digit doesn't match (common on European cars)", None),
        "battery_low": (None, "Battery voltage is low ({v} V)", None),
    },
    "de": {
        "recently_cleared": ("Fehlerspeicher nicht kürzlich gelöscht ({since})", "Fehlerspeicher wurde kürzlich gelöscht ({since})",
                             "Warum wurde der Fehlerspeicher kürzlich gelöscht, und was wurde repariert?"),
        "readiness_incomplete": ("Alle {total} Readiness-Tests abgeschlossen", "{incomplete} von {total} Readiness-Tests nicht abgeschlossen",
                                 "Wurde kürzlich die Batterie abgeklemmt oder der Fehlerspeicher gelöscht? Besteht das Auto die AU?"),
        "permanent_codes": (None, "Permanente Codes: {codes}", "Welcher Fehler hat {codes} ausgelöst, und gibt es eine Reparaturrechnung?"),
        "stored_codes": (None, "Gespeicherte Codes: {codes}", "Gibt es eine Rechnung oder einen Kostenvoranschlag für {codes}?"),
        "pending_codes": (None, "Ausstehende Codes: {codes}", "Ist dem Verkäufer {codes} bekannt?"),
        "mil_on": (None, "Motorkontrollleuchte ist an", "Warum leuchtet die Motorkontrollleuchte?"),
        "mil_distance": (None, "{km} km mit Motorkontrollleuchte gefahren", "Warum wurde mit leuchtender Warnlampe gefahren?"),
        "vin_match": ("FIN stimmt mit den Papieren überein", "FIN stimmt mit den Papieren überein", None),
        "vin_mismatch": (None, "FIN im Fahrzeug ({car}) weicht von den Papieren ab ({papers})",
                         "Warum weicht die im Steuergerät gespeicherte FIN von den Papieren ab? (Evtl. wurde das Motorsteuergerät getauscht.)"),
        "vin_unreadable": (None, "Das Fahrzeug hat keine FIN gemeldet",
                           "FIN an Windschutzscheibe oder B-Säule mit den Papieren vergleichen."),
        "vin_check_digit": (None, "FIN-Prüfziffer passt nicht (bei europäischen Autos üblich)", None),
        "battery_low": (None, "Batteriespannung niedrig ({v} V)", None),
    },
}


def _fmt(x: Any, lang: str) -> str:
    if isinstance(x, float):
        s = f"{x:,.0f}" if x >= 10 else f"{x:.1f}"
        return s.replace(",", "X").replace(".", ",").replace("X", ".") if lang == "de" else s
    return str(x)


def describe(finding: dict[str, Any], lang: str) -> tuple[str, Optional[str]]:
    """(title, question for the seller or None) for one finding."""
    lang = "de" if lang == "de" else "en"
    ok_title, title, question = TEXT[lang][finding["id"]]
    v = finding.get("value")
    fields: dict[str, str] = {}
    if isinstance(v, list):
        fields["codes"] = ", ".join(v)
    elif isinstance(v, dict):
        fields.update({k: _fmt(x, lang) for k, x in v.items() if x is not None})
        if finding["id"] == "recently_cleared":
            parts = []
            if v.get("km") is not None:
                parts.append(f"{_fmt(float(v['km']), lang)} km")
            if v.get("warmups") is not None:
                parts.append(f"{int(v['warmups'])} " + ("Warmlaufzyklen" if lang == "de" else "warm-ups"))
            fields["since"] = ", ".join(parts)
    elif isinstance(v, (int, float)):
        fields["km"] = fields["v"] = _fmt(float(v), lang)
    text = (ok_title if finding["severity"] == "ok" and ok_title else title).format(**fields)
    return text, (question.format(**fields) if question and finding["severity"] in ("ask", "red") else None)
