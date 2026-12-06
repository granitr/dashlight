"""PDF diagnosis report for one scan, built with reportlab (no other dependencies).

Generic for any car: the summary and next steps are derived from the scan data.
Optionally includes earlier scans of the same vehicle, a readiness comparison,
the freeze frame and a recorded drive (stats + charts).
"""
from __future__ import annotations

import datetime as dt
import io
import pathlib
from typing import Any, Callable, Optional

from reportlab.graphics.charts.lineplots import LinePlot
from reportlab.graphics.shapes import Drawing, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

from .. import __version__

LOGO = pathlib.Path(__file__).parent / "assets" / "icon.png"

KINDS = ("permanent", "stored", "pending")

T: dict[str, dict[str, str]] = {
    "en": {
        "title": "Diagnostic report", "created": "created", "mil_short": "MIL", "vehicle": "Vehicle", "make": "Make", "engine": "Engine",
        "vin": "VIN", "protocol": "Protocol", "adapter": "Adapter", "ecus": "Control units", "scan_time": "Scan",
        "battery": "Battery voltage", "unknown": "unknown", "diesel": "Diesel (compression ignition)",
        "petrol": "Petrol (spark ignition)", "summary": "Summary", "mil": "Check-engine light", "on": "on", "off": "off",
        "codes_now": "Trouble codes", "code": "Code", "meaning": "Meaning", "status": "Status", "ecu": "Control unit",
        "stored": "stored", "pending": "pending", "permanent": "permanent",
        "kinds_hint": "Stored = confirmed fault. Pending = detected in the current drive cycle, not yet confirmed. "
                      "Permanent = cannot be cleared with a scan tool; clears itself once the car verifies the repair.",
        "details": "What the codes mean",
        "details_hint": "Generic OBD-II meanings; manufacturer-specific definitions can differ. Costs are rough guides.",
        "cause": "Possible cause", "likelihood": "Likelihood", "high": "high", "medium": "medium", "low": "low",
        "symptoms": "Symptoms", "repair": "Repair", "difficulty": "difficulty", "easy": "easy", "hard": "hard",
        "cost": "typical cost", "hours": "labour", "diy": "DIY possible", "related": "Related codes",
        "limp": "can trigger limp mode", "emissions": "emissions-relevant",
        "freeze": "Freeze frame", "freeze_hint": "Engine conditions at the moment code {code} was set.",
        "history": "History of this vehicle", "time": "Time", "codes": "Codes", "note": "Note",
        "cleared": "codes probably cleared", "cleared_here": "Codes cleared with Dashlight",
        "uc": "Used-car check", "uc_findings": "Findings", "uc_not_reported": "Not reported by this car (not checked): {names}",
        "uc_questions": "Questions for the seller", "uc_hint": "Signs worth a closer look, not proof of a problem. "
        "OBD-II cannot see accident damage, rust or mileage tampering in the instrument cluster.", "this_scan": "this report", "legend": "S = stored, P = pending, X = permanent",
        "readiness": "Readiness monitors", "monitor": "Monitor", "complete": "complete", "incomplete": "incomplete",
        "before": "Previous scan", "now": "This scan",
        "ready_hint": "{n} of {m} complete. An emissions inspection usually needs all (or all but one) complete.",
        "no_monitors": "The vehicle did not report readiness monitors.",
        "drive": "Recorded drive", "drive_hint": "Recording “{name}”, {start}, duration {dur}.",
        "sensor": "Sensor", "min": "min", "avg": "avg", "max": "max", "samples": "samples",
        "next": "Suggested next steps", "disclaimer": "Created with Dashlight {v} (open source) via an ELM327 adapter and "
        "standard OBD-II. Code explanations: OBDex (CC0), generic definitions. This report does not replace a "
        "manufacturer-specific diagnosis at a workshop.", "page": "Page",
        "h_ok": "No trouble codes", "h_codes": "{n} trouble code(s)", "h_mil": "Check-engine light on",
        "s_counts": "{s} stored, {p} pending, {x} permanent.", "s_limp": "{codes} can trigger limp mode (reduced power).",
        "s_ready": "Readiness: {n} of {m} monitors complete.", "s_none": "No fault is stored in any control unit that answered.",
        "s_battery_low": "Battery voltage was low ({v} V): charge or test the battery before further diagnosis.",
        "n_fix": "<b>{code}</b>: check first: {cause}.",
        "n_clear": "After repairing, clear the codes and drive. If a code does not return as pending, the repair worked.",
        "n_ready": "Incomplete readiness monitors finish after a few days of normal mixed driving.",
        "n_limp": "Avoid long drives while the car is in limp mode; have it repaired soon.",
        "n_ok": "No action needed. Re-scan if a warning light comes on or the car behaves differently.",
    },
    "de": {
        "title": "Diagnosebericht", "created": "erstellt am", "mil_short": "Leuchte", "vehicle": "Fahrzeug", "make": "Hersteller", "engine": "Motor",
        "vin": "FIN / VIN", "protocol": "Protokoll", "adapter": "Adapter", "ecus": "Steuergeräte", "scan_time": "Scan",
        "battery": "Bordspannung", "unknown": "unbekannt", "diesel": "Diesel (Selbstzünder)",
        "petrol": "Benzin (Fremdzünder)", "summary": "Zusammenfassung", "mil": "Motorkontrollleuchte", "on": "an",
        "off": "aus", "codes_now": "Fehlercodes", "code": "Code", "meaning": "Bedeutung", "status": "Status",
        "ecu": "Steuergerät", "stored": "gespeichert", "pending": "ausstehend", "permanent": "permanent",
        "kinds_hint": "Gespeichert = bestätigter Fehler. Ausstehend = im aktuellen Fahrzyklus erkannt, noch nicht "
                      "bestätigt. Permanent = nicht per Diagnosegerät löschbar; erlischt, wenn das Fahrzeug die "
                      "Reparatur bestätigt.",
        "details": "Erläuterung der Codes",
        "details_hint": "Generische OBD-II-Bedeutung; herstellerspezifische Definitionen können abweichen. "
                        "Kosten sind grobe Richtwerte.",
        "cause": "Mögliche Ursache", "likelihood": "Wahrscheinlichkeit", "high": "hoch", "medium": "mittel",
        "low": "niedrig", "symptoms": "Symptome", "repair": "Reparatur", "difficulty": "Schwierigkeit",
        "easy": "einfach", "hard": "schwer", "cost": "typische Kosten", "hours": "Arbeitszeit",
        "diy": "selbst machbar", "related": "Verwandte Codes", "limp": "kann Notlauf auslösen",
        "emissions": "abgasrelevant", "freeze": "Freeze Frame",
        "freeze_hint": "Betriebsdaten im Moment, als Code {code} gesetzt wurde.",
        "history": "Verlauf dieses Fahrzeugs", "time": "Zeit", "codes": "Codes", "note": "Bemerkung",
        "cleared": "Codes vermutlich gelöscht", "cleared_here": "Codes mit Dashlight gelöscht",
        "uc": "Gebrauchtwagen-Check", "uc_findings": "Befunde", "uc_not_reported": "Von diesem Fahrzeug nicht gemeldet (nicht geprüft): {names}",
        "uc_questions": "Fragen an den Verkäufer", "uc_hint": "Hinweise für einen genaueren Blick, kein Beweis für einen Mangel. "
        "OBD-II erkennt keine Unfallschäden, keinen Rost und keine Tachomanipulation im Kombiinstrument.", "this_scan": "dieser Bericht",
        "legend": "G = gespeichert, A = ausstehend, P = permanent",
        "readiness": "Readiness (Abgas-Selbsttests)", "monitor": "Test", "complete": "abgeschlossen",
        "incomplete": "offen", "before": "Vorheriger Scan", "now": "Dieser Scan",
        "ready_hint": "{n} von {m} abgeschlossen. Für die Abgasuntersuchung (AU) müssen meist alle (oder alle bis auf "
                      "einen) abgeschlossen sein.",
        "no_monitors": "Das Fahrzeug hat keine Readiness-Monitore gemeldet.",
        "drive": "Aufgezeichnete Fahrt", "drive_hint": "Aufzeichnung „{name}“, {start}, Dauer {dur}.",
        "sensor": "Sensor", "min": "min.", "avg": "Ø", "max": "max.", "samples": "Messwerte",
        "next": "Empfohlene Schritte", "disclaimer": "Erstellt mit Dashlight {v} (Open Source) über einen "
        "ELM327-Adapter und Standard-OBD-II. Code-Erläuterungen: OBDex (CC0), generische Definitionen. Dieser Bericht "
        "ersetzt keine herstellerspezifische Diagnose in der Werkstatt.", "page": "Seite",
        "h_ok": "Keine Fehlercodes", "h_codes": "{n} Fehlercode(s)", "h_mil": "Motorkontrollleuchte an",
        "s_counts": "{s} gespeichert, {p} ausstehend, {x} permanent.",
        "s_limp": "{codes} kann/können den Notlauf (Leistungsreduzierung) auslösen.",
        "s_ready": "Readiness: {n} von {m} Tests abgeschlossen.",
        "s_none": "In keinem antwortenden Steuergerät ist ein Fehler gespeichert.",
        "s_battery_low": "Die Bordspannung war niedrig ({v} V): Batterie vor weiterer Diagnose laden oder prüfen.",
        "n_fix": "<b>{code}</b>: zuerst prüfen: {cause}.",
        "n_clear": "Nach der Reparatur Codes löschen und fahren. Kehrt ein Code nicht als „ausstehend“ zurück, "
                   "war die Reparatur erfolgreich.",
        "n_ready": "Offene Readiness-Tests schließen sich nach einigen Tagen normaler, gemischter Fahrt ab.",
        "n_limp": "Im Notlauf keine langen Fahrten; zeitnah reparieren lassen.",
        "n_ok": "Kein Handlungsbedarf. Erneut scannen, wenn eine Warnleuchte angeht oder sich das Fahrzeug anders "
                "verhält.",
    },
}

MONITOR_DE = {
    "Misfire": "Zündaussetzer", "Fuel System": "Kraftstoffsystem", "Component": "Komponenten",
    "Catalyst": "Katalysator", "Heated Catalyst": "Katalysatorheizung", "Evaporative System": "Tankentlüftung",
    "Secondary Air System": "Sekundärluft", "Oxygen Sensor": "Lambdasonde",
    "Oxygen Sensor Heater": "Lambdasondenheizung", "EGR/VVT System": "Abgasrückführung (AGR) / Nockenwellenverst.",
    "NMHC Catalyst": "Oxidationskatalysator (NMHC)", "NOx/SCR Aftertreatment": "NOx-/SCR-Nachbehandlung",
    "Boost Pressure": "Ladedruck", "Exhaust Gas Sensor": "Abgassensor", "Particulate Filter": "Partikelfilter",
}
ECU_DE = {"Engine": "Motor", "Transmission": "Getriebe", "Hybrid": "Hybrid", "ABS": "ABS"}

UNITS = {
    "RPM": "1/min", "SPEED": "km/h", "ENGINE_LOAD": "%", "ABSOLUTE_LOAD": "%", "THROTTLE_POS": "%",
    "ACCELERATOR_POS_D": "%", "ACCELERATOR_POS_E": "%", "FUEL_LEVEL": "%", "COOLANT_TEMP": "°C",
    "OIL_TEMP": "°C", "INTAKE_TEMP": "°C", "AMBIANT_AIR_TEMP": "°C", "CONTROL_MODULE_VOLTAGE": "V",
    "ELM_VOLTAGE": "V", "MAF": "g/s", "INTAKE_PRESSURE": "kPa", "BAROMETRIC_PRESSURE": "kPa",
    "TIMING_ADVANCE": "°", "DISTANCE_W_MIL": "km", "DISTANCE_SINCE_DTC_CLEAR": "km", "RUN_TIME": "s",
    "FUEL_RATE": "l/h",
}

INK = colors.HexColor("#111827")
MUTED = colors.HexColor("#6b7280")
LINE = colors.HexColor("#e5e7eb")
SOFT = colors.HexColor("#f3f4f6")
ACCENT = colors.HexColor("#0e7490")
TONES = {
    "bad": (colors.HexColor("#b91c1c"), colors.HexColor("#fef2f2"), colors.HexColor("#fecaca")),
    "warn": (colors.HexColor("#b45309"), colors.HexColor("#fffbeb"), colors.HexColor("#fde68a")),
    "ok": (colors.HexColor("#15803d"), colors.HexColor("#f0fdf4"), colors.HexColor("#bbf7d0")),
}
CHART_COLORS = [colors.HexColor(c) for c in ("#0e7490", "#c2410c", "#7c3aed", "#15803d")]

_base = ParagraphStyle("base", fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=INK)
ST = {
    "base": _base,
    "small": ParagraphStyle("small", parent=_base, fontSize=8, leading=11, textColor=MUTED),
    "h1": ParagraphStyle("h1", parent=_base, fontName="Helvetica-Bold", fontSize=20, leading=24, spaceAfter=2),
    "h2": ParagraphStyle("h2", parent=_base, fontName="Helvetica-Bold", fontSize=12.5, leading=16, spaceBefore=14,
                         spaceAfter=6, textColor=ACCENT),
    "h3": ParagraphStyle("h3", parent=_base, fontName="Helvetica-Bold", fontSize=10.5, leading=14, spaceAfter=2),
    "cell": ParagraphStyle("cell", parent=_base, fontSize=8.8, leading=12),
    "bullet": ParagraphStyle("bullet", parent=_base, leftIndent=12, bulletIndent=2, spaceAfter=2),
}
WIDTH = A4[0] - 36 * mm


def _p(text: str, style: str = "base") -> Paragraph:
    return Paragraph(text, ST[style])


def _table(rows: list[list[Any]], widths: list[float], header: bool = True) -> Table:
    t = Table(rows, colWidths=widths, hAlign="LEFT", repeatRows=1 if header else 0)
    st: list[tuple] = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 4),
                       ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("LEFTPADDING", (0, 0), (-1, -1), 6),
                       ("RIGHTPADDING", (0, 0), (-1, -1), 6), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE)]
    if header:
        st += [("BACKGROUND", (0, 0), (-1, 0), SOFT), ("LINEBELOW", (0, 0), (-1, 0), 0.8, MUTED)]
    t.setStyle(TableStyle(st))
    return t


def _box(flowables: list[Any], tone: str) -> Table:
    _, bg, border = TONES[tone]
    t = Table([[flowables]], colWidths=[WIDTH])
    t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), bg), ("BOX", (0, 0), (-1, -1), 0.8, border),
                           ("LEFTPADDING", (0, 0), (-1, -1), 10), ("RIGHTPADDING", (0, 0), (-1, -1), 10),
                           ("TOPPADDING", (0, 0), (-1, -1), 8), ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    return t


def _num(v: float, decimals: int, lang: str) -> str:
    s = f"{v:,.{decimals}f}"
    return s.replace(",", "\0").replace(".", ",").replace("\0", ".") if lang == "de" else s


def _duration(seconds: float) -> str:
    seconds = int(max(0, seconds))
    h, rem = divmod(seconds, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def _mask(vin: str) -> str:
    return vin[:3] + "•" * 8 + vin[11:13] + "•" * 4 if len(vin) == 17 else vin


def code_map(scan: dict[str, Any]) -> dict[str, dict[str, list[str]]]:
    """code -> {kinds: [...], ecus: [...]}, de-duplicated across control units."""
    out: dict[str, dict[str, list[str]]] = {}
    for kind in KINDS:
        for e in scan["codes"].get(kind, []):
            for c in e["codes"]:
                m = out.setdefault(c, {"kinds": [], "ecus": []})
                if kind not in m["kinds"]:
                    m["kinds"].append(kind)
                if e["ecu"] not in m["ecus"]:
                    m["ecus"].append(e["ecu"])
    return out


def _ready_count(scan: dict[str, Any]) -> tuple[int, int]:
    mons = (scan.get("readiness") or {}).get("monitors") or []
    return sum(1 for m in mons if m["complete"]), len(mons)


def probably_cleared(prev: dict[str, Any], cur: dict[str, Any]) -> bool:
    """Stored codes vanished and readiness monitors were reset: the typical trace of a clear (mode 04)."""
    prev_stored = any(e["codes"] for e in prev["codes"].get("stored", []))
    cur_stored = any(e["codes"] for e in cur["codes"].get("stored", []))
    return prev_stored and not cur_stored and _ready_count(cur)[0] < _ready_count(prev)[0]


def _line_chart(points: list[tuple[float, float]], label: str, color: colors.Color) -> Drawing:
    if len(points) > 400:  # keep the PDF small
        step = len(points) / 400
        points = [points[int(i * step)] for i in range(400)]
    w, h = WIDTH, 34 * mm
    d = Drawing(w, h + 6 * mm)
    lp = LinePlot()
    lp.x, lp.y, lp.width, lp.height = 12 * mm, 6 * mm, w - 16 * mm, h - 6 * mm
    lp.data = [points]
    lp.lines[0].strokeColor = color
    lp.lines[0].strokeWidth = 1.3
    ys = [p[1] for p in points]
    lo, hi = min(ys), max(ys)
    pad = (hi - lo) * 0.1 or 1
    lp.yValueAxis.valueMin, lp.yValueAxis.valueMax = lo - pad, hi + pad
    lp.xValueAxis.valueMin, lp.xValueAxis.valueMax = 0, max(p[0] for p in points) or 1
    for ax in (lp.xValueAxis, lp.yValueAxis):
        ax.labels.fontName, ax.labels.fontSize, ax.labels.fillColor = "Helvetica", 6.5, MUTED
        ax.strokeColor = colors.HexColor("#9ca3af")
    lp.xValueAxis.labelTextFormat = lambda v: _duration(v)
    lp.yValueAxis.gridStrokeColor = LINE
    lp.yValueAxis.visibleGrid = True
    d.add(lp)
    d.add(String(12 * mm, h + 1.5 * mm, label, fontName="Helvetica-Bold", fontSize=8.5, fillColor=INK))
    return d


def build_report(
    scan: dict[str, Any],
    history: list[dict[str, Any]],
    lang: str = "en",
    recording: Optional[dict[str, Any]] = None,
    full_vin: bool = False,
    sensor_label: Callable[[str], str] = lambda n: n,
    events: Optional[list[dict[str, Any]]] = None,
) -> bytes:
    """Render the report. `scan` must include explanations; `history` = earlier full scans of the same vehicle."""
    t = T["de" if lang == "de" else "en"]
    de = lang == "de"
    tr_ecu = (lambda e: " ".join(ECU_DE.get(w, w) for w in e.split(" "))) if de else (lambda e: e)
    fmt_time = (lambda ts: dt.datetime.fromtimestamp(ts).strftime("%d.%m.%Y %H:%M")) if de else \
        (lambda ts: dt.datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M"))
    expl = scan.get("explanations", {})
    vin_info = scan.get("vin") or {}
    vin = vin_info.get("vin") or ""
    vin_shown = (vin if full_vin else _mask(vin)) if vin else t["unknown"]
    make = vin_info.get("manufacturer") or t["unknown"]
    engine = {"compression": t["diesel"], "spark": t["petrol"]}.get((scan.get("status") or {}).get("engine_type"),
                                                                     t["unknown"])
    info = scan.get("info") or {}
    story: list[Any] = []

    heading = [_p(t["title"], "h1"),
               _p(f"{escape(make)} &nbsp;·&nbsp; {t['created']} {fmt_time(dt.datetime.now().timestamp())}", "small")]
    head = Table([[Image(str(LOGO), 13 * mm, 13 * mm), heading]], colWidths=[17 * mm, None])
    head.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LEFTPADDING", (0, 0), (-1, -1), 0),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 0), ("TOPPADDING", (0, 0), (-1, -1), 0)]))
    story += [head, Spacer(1, 8)]
    ecus = ", ".join(tr_ecu(e["ecu"]) for e in (scan.get("status") or {}).get("per_ecu", [])) or t["unknown"]
    batt = info.get("battery_voltage")
    c = lambda s: _p(s, "cell")
    story.append(_table([
        [c(f"<b>{t['make']}</b>"), c(escape(make)), c(f"<b>{t['vin']}</b>"), c(f"<font name='Courier'>{vin_shown}</font>")],
        [c(f"<b>{t['engine']}</b>"), c(engine), c(f"<b>{t['scan_time']}</b>"), c(fmt_time(scan["ts"]))],
        [c(f"<b>{t['protocol']}</b>"), c(escape(info.get("protocol") or t["unknown"])),
         c(f"<b>{t['adapter']}</b>"), c(escape(info.get("adapter") or t["unknown"]))],
        [c(f"<b>{t['ecus']}</b>"), c(escape(ecus)), c(f"<b>{t['battery']}</b>"),
         c(f"{_num(batt, 1, lang)} V" if isinstance(batt, (int, float)) else "–")],
    ], [28 * mm, 60 * mm, 28 * mm, WIDTH - 116 * mm], header=False))

    # --- summary ---------------------------------------------------------------
    codes = code_map(scan)
    n_kind = {k: sum(1 for m in codes.values() if k in m["kinds"]) for k in KINDS}
    mil = bool((scan.get("status") or {}).get("mil_on"))
    limp = sorted(cd for cd in codes if (expl.get(cd) or {}).get("flags", {}).get("limp_mode_possible"))
    r_done, r_total = _ready_count(scan)
    tone = "bad" if mil or n_kind["stored"] or n_kind["permanent"] else "warn" if codes else "ok"
    headline = t["h_mil"] + " · " + t["h_codes"].format(n=len(codes)) if mil else \
        t["h_codes"].format(n=len(codes)) if codes else t["h_ok"]
    color, _, _ = TONES[tone]
    lines = [_p(f"<b>{headline}</b>", "h3")]
    lines[0].style = ParagraphStyle("hl", parent=ST["h3"], textColor=color)
    if codes:
        lines.append(_p(t["s_counts"].format(s=n_kind["stored"], p=n_kind["pending"], x=n_kind["permanent"])))
    else:
        lines.append(_p(t["s_none"]))
    if limp:
        lines.append(_p(t["s_limp"].format(codes=", ".join(limp))))
    if r_total:
        lines.append(_p(t["s_ready"].format(n=r_done, m=r_total)))
    if isinstance(batt, (int, float)) and batt < 11.8:
        lines.append(_p(t["s_battery_low"].format(v=_num(batt, 1, lang))))
    story += [_p(t["summary"], "h2"), _box(lines, tone)]

    # --- used-car check ----------------------------------------------------------------
    if scan.get("used_car"):
        story += _used_car_section(scan["used_car"], lang, t, (lambda v: v) if full_vin else _mask)

    # --- codes table -------------------------------------------------------------
    order = sorted(codes, key=lambda cd: (min(KINDS.index(k) for k in codes[cd]["kinds"]), cd))
    if codes:
        rows = [[c(f"<b>{t['code']}</b>"), c(f"<b>{t['meaning']}</b>"), c(f"<b>{t['status']}</b>"),
                 c(f"<b>{t['ecu']}</b>")]]
        for cd in order:
            title = (expl.get(cd) or {}).get("title") or ""
            rows.append([c(f"<font name='Courier-Bold' color='#b91c1c'>{cd}</font>"), c(escape(title)),
                         c(", ".join(t[k] for k in codes[cd]["kinds"])),
                         c(escape(", ".join(tr_ecu(e) for e in codes[cd]["ecus"])))])
        story += [_p(t["codes_now"], "h2"), _table(rows, [18 * mm, 84 * mm, 32 * mm, WIDTH - 134 * mm]),
                  Spacer(1, 3), _p(f"{t['mil']}: <b>{t['on'] if mil else t['off']}</b>. {t['kinds_hint']}", "small")]

    # --- next steps ----------------------------------------------------------------
    steps: list[str] = []
    for cd in order:
        causes = (expl.get(cd) or {}).get("causes") or []
        if causes:
            steps.append(t["n_fix"].format(code=cd, cause=escape(causes[0]["cause"])))
    if codes:
        steps.append(t["n_clear"])
    if limp and (mil or n_kind["stored"]):
        steps.append(t["n_limp"])
    if r_total and r_done < r_total:
        steps.append(t["n_ready"])
    if not steps:
        steps.append(t["n_ok"])
    story.append(_p(t["next"], "h2"))
    for i, s in enumerate(steps, 1):
        story.append(Paragraph(s, ST["bullet"], bulletText=f"{i}."))

    # --- code details ----------------------------------------------------------------
    if codes:
        story += [_p(t["details"], "h2"), _p(t["details_hint"], "small"), Spacer(1, 4)]
        for cd in order:
            e = expl.get(cd)
            if not e:
                continue
            flags = []
            if e.get("flags", {}).get("limp_mode_possible"):
                flags.append(f"<font color='#b91c1c'>{t['limp']}</font>")
            if e.get("flags", {}).get("emissions_relevant"):
                flags.append(t["emissions"])
            block: list[Any] = [_p(f"<font name='Courier-Bold' color='#b91c1c'>{cd}</font> &nbsp; {escape(e.get('title') or '')}", "h3")]
            if flags:
                block.append(_p(" · ".join(flags), "small"))
            if e.get("causes"):
                rows = [[c(f"<b>{t['cause']}</b>"), c(f"<b>{t['likelihood']}</b>")]]
                rows += [[c(escape(x["cause"])), c(t.get(x["likelihood"], x["likelihood"]))] for x in e["causes"]]
                block += [Spacer(1, 3), _table(rows, [WIDTH - 34 * mm, 34 * mm])]
            if e.get("symptoms"):
                block.append(Spacer(1, 3))
                block.append(c(f"<b>{t['symptoms']}:</b> {escape(', '.join(e['symptoms']))}"))
            r = e.get("repair") or {}
            if r:
                parts = []
                if r.get("difficulty"):
                    parts.append(f"{t['difficulty']} {t.get(r['difficulty'], r['difficulty'])}")
                if r.get("eur"):
                    parts.append(f"{t['cost']} {r['eur'][0]}–{r['eur'][1]} €")
                if r.get("hours"):
                    parts.append(f"{t['hours']} {_num(r['hours'][0], 1, lang)}–{_num(r['hours'][1], 1, lang)} h")
                if r.get("diy"):
                    parts.append(t["diy"])
                block.append(c(f"<b>{t['repair']}:</b> {', '.join(parts)}"))
            if e.get("related"):
                block.append(c(f"<b>{t['related']}:</b> {', '.join(e['related'])}"))
            if not e.get("causes") and e.get("description"):
                block.append(c(escape(e["description"])))
            block.append(Spacer(1, 10))
            story.append(KeepTogether(block))

    # --- freeze frame -------------------------------------------------------------------
    ff = scan.get("freeze_frame") or {}
    if ff.get("trigger_code") and ff.get("values"):
        rows = [[c(f"<b>{t['sensor']}</b>"), c("<b>Wert</b>" if de else "<b>Value</b>")]]
        for v in ff["values"]:
            val = v.get("value")
            text = f"{_num(val, 1, lang)} {v.get('unit') or ''}" if isinstance(val, (int, float)) else (v.get("text") or "–")
            rows.append([c(escape(v.get("description") or v.get("name") or "")), c(escape(text))])
        story.append(KeepTogether([_p(t["freeze"], "h2"), _p(t["freeze_hint"].format(code=ff["trigger_code"]), "small"),
                                   Spacer(1, 3), _table(rows, [WIDTH - 50 * mm, 50 * mm])]))

    # --- history -------------------------------------------------------------------------
    timeline = sorted(history + [scan], key=lambda s: s["ts"])[-15:]
    # clears done with Dashlight get their own row; detected ones are already marked on the scan row
    clears = [e for e in (events or []) if e["type"] == "clear" and e["ts"] >= timeline[0]["ts"] - 30 * 86400]
    timeline = sorted(timeline + [{"_clear": e, "ts": e["ts"]} for e in clears], key=lambda s: s["ts"])
    if len(timeline) > 1:
        letter = {"stored": "G" if de else "S", "pending": "A" if de else "P", "permanent": "P" if de else "X"}
        rows = [[c(f"<b>{t['time']}</b>"), c(f"<b>{t['mil_short']}</b>"), c(f"<b>{t['codes']}</b>"), c(f"<b>{t['note']}</b>")]]
        prev_scan = None
        for s in timeline:
            if "_clear" in s:
                before = ", ".join(s["_clear"]["data"].get("codes_before") or []) or "–"
                rows.append([c(fmt_time(s["ts"])), c("–"), c(before), c(f"<b>{t['cleared_here']}</b>")])
                continue
            cm = code_map(s)
            txt = ", ".join(f"{cd} ({'/'.join(letter[k] for k in cm[cd]['kinds'])})" for cd in sorted(cm)) or "–"
            notes = []
            if prev_scan is not None and probably_cleared(prev_scan, s):
                notes.append(f"<b>{t['cleared']}</b>")
            prev_scan = s
            if s is scan:
                notes.append(t["this_scan"])
            rows.append([c(fmt_time(s["ts"])), c(t["on"] if (s.get("status") or {}).get("mil_on") else t["off"]),
                         c(txt), c(", ".join(notes))])
        story += [_p(t["history"], "h2"), _table(rows, [30 * mm, 18 * mm, 80 * mm, WIDTH - 128 * mm]),
                  _p(t["legend"], "small")]

    # --- readiness -----------------------------------------------------------------------------
    mons = (scan.get("readiness") or {}).get("monitors") or []
    prev = history[-1] if history else None
    name = (lambda m: MONITOR_DE.get(m, m)) if de else (lambda m: m)
    mark = lambda ok: f"<font color='#15803d'>{t['complete']}</font>" if ok else f"<font color='#b45309'>{t['incomplete']}</font>"
    if mons:
        prev_map = {m["monitor"]: m["complete"] for m in (prev or {}).get("readiness", {}).get("monitors", [])} if prev else {}
        if prev_map:
            rows = [[c(f"<b>{t['monitor']}</b>"), c(f"<b>{t['before']} ({fmt_time(prev['ts'])})</b>"), c(f"<b>{t['now']}</b>")]]
            rows += [[c(name(m["monitor"])), c(mark(prev_map[m["monitor"]]) if m["monitor"] in prev_map else "–"),
                      c(mark(m["complete"]))] for m in mons]
            tbl = _table(rows, [WIDTH - 110 * mm, 60 * mm, 50 * mm])
        else:
            rows = [[c(f"<b>{t['monitor']}</b>"), c(f"<b>{t['status']}</b>")]]
            rows += [[c(name(m["monitor"])), c(mark(m["complete"]))] for m in mons]
            tbl = _table(rows, [WIDTH - 50 * mm, 50 * mm])
        story.append(KeepTogether([_p(t["readiness"], "h2"), tbl,
                                   _p(t["ready_hint"].format(n=r_done, m=r_total), "small")]))
    else:
        story += [_p(t["readiness"], "h2"), _p(t["no_monitors"], "small")]

    # --- recorded drive ------------------------------------------------------------------------
    if recording and recording.get("series"):
        st0 = recording["started"]
        end = recording.get("ended") or max(p[0] for pts in recording["series"].values() for p in pts)
        story += [_p(t["drive"], "h2"),
                  _p(t["drive_hint"].format(name=escape(recording.get("name") or ""), start=fmt_time(st0),
                                            dur=_duration(end - st0)), "small"), Spacer(1, 4)]
        rows = [[c(f"<b>{t['sensor']}</b>"), c(f"<b>{t['min']}</b>"), c(f"<b>{t['avg']}</b>"),
                 c(f"<b>{t['max']}</b>"), c(f"<b>{t['samples']}</b>")]]
        charts: list[tuple[str, list[tuple[float, float]]]] = []
        for sname, pts in recording["series"].items():
            vals = [(p[0] - st0, p[1]) for p in pts if p[1] is not None]
            unit = UNITS.get(sname, "")
            label = sensor_label(sname) + (f" ({unit})" if unit else "")
            if not vals:
                rows.append([c(escape(label)), c("–"), c("–"), c("–"), c("0")])
                continue
            ys = [v for _, v in vals]
            rows.append([c(escape(label)), c(_num(min(ys), 1, lang)), c(_num(sum(ys) / len(ys), 1, lang)),
                         c(_num(max(ys), 1, lang)), c(str(len(ys)))])
            if len(vals) > 1 and max(ys) != min(ys):
                charts.append((label, vals))
        story.append(_table(rows, [WIDTH - 100 * mm, 25 * mm, 25 * mm, 25 * mm, 25 * mm]))
        story.append(Spacer(1, 8))
        for i, (label, vals) in enumerate(charts[:4]):
            story.append(_line_chart(vals, label, CHART_COLORS[i % len(CHART_COLORS)]))

    story += [Spacer(1, 10), _p(t["disclaimer"].format(v=__version__), "small")]

    def footer(canvas: Any, doc: Any) -> None:
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(MUTED)
        left = f"Dashlight · {t['title']} · {t['vin']} {vin_shown} · {fmt_time(scan['ts'])}"
        canvas.drawString(18 * mm, 10 * mm, left)
        canvas.drawRightString(A4[0] - 18 * mm, 10 * mm, f"{t['page']} {doc.page}")
        canvas.restoreState()

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm,
                            bottomMargin=18 * mm, title=f"{t['title']} {make}", author="Dashlight", creator=f"Dashlight {__version__}")
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


_UC_TONE = {"ok": "ok", "ask": "warn", "red": "bad"}
_UC_SEV = {"red": ("#b91c1c", "!"), "ask": ("#b45309", "?"), "info": ("#475569", "i"), "ok": ("#15803d", "✓")}
_UC_NAMES = {"en": {"DISTANCE_SINCE_DTC_CLEAR": "distance since codes cleared", "WARMUPS_SINCE_DTC_CLEAR": "warm-ups since codes cleared",
                    "TIME_SINCE_DTC_CLEARED": "time since codes cleared", "DISTANCE_W_MIL": "distance with warning light on",
                    "RUN_TIME_MIL": "engine time with warning light on", "READINESS": "readiness monitors"},
             "de": {"DISTANCE_SINCE_DTC_CLEAR": "Strecke seit Löschen", "WARMUPS_SINCE_DTC_CLEAR": "Warmlaufzyklen seit Löschen",
                    "TIME_SINCE_DTC_CLEARED": "Zeit seit Löschen", "DISTANCE_W_MIL": "Strecke mit Warnleuchte",
                    "RUN_TIME_MIL": "Motorlaufzeit mit Warnleuchte", "READINESS": "Readiness-Tests"}}


def _used_car_section(uc: dict[str, Any], lang: str, t: dict[str, str], mask: Callable[[str], str]) -> list[Any]:
    from .usedcar import VERDICT, describe
    lg = "de" if lang == "de" else "en"
    a = uc["assessment"]
    tone = _UC_TONE[a["verdict"]]
    head = _p(f"<b>{VERDICT[lg][a['verdict']]}</b>", "h3")
    head.style = ParagraphStyle("uch", parent=ST["h3"], textColor=TONES[tone][0])
    out: list[Any] = [_p(t["uc"], "h2"), _box([head, _p(t["uc_hint"], "small")], tone)]
    c = lambda s: _p(s, "cell")
    rows, questions = [], []
    for f in a["findings"]:
        if isinstance(f.get("value"), dict) and ("car" in f["value"] or "papers" in f["value"]):
            f = {**f, "value": {k: mask(v) if k in ("car", "papers") and isinstance(v, str) else v
                                for k, v in f["value"].items()}}
        title, q = describe(f, lg)
        color, mark = _UC_SEV[f["severity"]]
        rows.append([c(f"<font color='{color}'><b>{mark}</b></font>"), c(escape(title))])
        if q:
            questions.append(q)
    if rows:
        out += [Spacer(1, 6), _p(t["uc_findings"], "h3"), _table(rows, [8 * mm, WIDTH - 8 * mm], header=False)]
    if a.get("not_reported"):
        names = ", ".join(_UC_NAMES[lg].get(n, n) for n in a["not_reported"])
        out.append(_p(t["uc_not_reported"].format(names=escape(names)), "small"))
    if questions:
        out += [_p(t["uc_questions"], "h3")] + [_p(f"{i}. {escape(q)}") for i, q in enumerate(questions, 1)]
    return out
