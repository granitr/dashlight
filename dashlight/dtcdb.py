"""Offline trouble-code knowledge base.

Primary source: OBDex (CC0), bundled as data/dtc.json.gz by tools/build_dtcdb.py.
It covers the generic SAE J2012 code space (P0, P2, P3, B0, C0, U0, U3) with
causes, symptoms and repair estimates in English and German. Codes it doesn't
know fall back to python-OBD's short description table, then to a description
of the code's structure (system, generic vs manufacturer-specific).
"""
from __future__ import annotations

import functools
import gzip
import json
import re
from importlib import resources
from typing import Any, Optional

CODE_RE = re.compile(r"^[PCBU][0-3][0-9A-F]{3}$")

SYSTEMS = {
    "P": {"en": "Powertrain (engine, transmission)", "de": "Antrieb (Motor, Getriebe)"},
    "C": {"en": "Chassis (brakes, steering, suspension)", "de": "Fahrwerk (Bremsen, Lenkung, Federung)"},
    "B": {"en": "Body (airbags, comfort, lighting)", "de": "Karosserie (Airbags, Komfort, Licht)"},
    "U": {"en": "Network / communication between control units", "de": "Netzwerk / Kommunikation zwischen Steuergeräten"},
}

LIKELIHOOD_ORDER = {"high": 0, "medium": 1, "low": 2}


def normalize(code: str) -> str:
    """'p010c' / ' P010C-00 ' -> 'P010C' (the 2-byte OBD-II part)."""
    c = code.strip().upper().replace(" ", "")
    if "-" in c:
        c = c.split("-", 1)[0]
    return c


def is_valid(code: str) -> bool:
    return bool(CODE_RE.match(normalize(code)))


def scope(code: str) -> str:
    """'generic' (same meaning on every car) or 'manufacturer' (maker-defined)."""
    c = normalize(code)
    letter, d1 = c[0], c[1]
    if d1 in "02":
        return "generic"
    if d1 == "1":
        return "manufacturer"
    # d1 == "3": P3000-P33FF manufacturer, P3400-P39FF generic; B3/C3/U3 manufacturer
    # except U3000-U3FFF which SAE has partially assigned (OBDex covers those).
    if letter == "P":
        return "generic" if c[2] in "456789" else "manufacturer"
    return "manufacturer"


@functools.lru_cache(maxsize=1)
def _db() -> dict[str, Any]:
    with resources.files("dashlight.data").joinpath("dtc.json.gz").open("rb") as raw:
        with gzip.open(raw, "rt", encoding="utf-8") as f:
            return json.load(f)


def source() -> str:
    db = _db()
    return f"{db['source']} @ {db['commit'][:10]}"


def _pick(d: Any, lang: str) -> str:
    if isinstance(d, dict):
        return d.get(lang) or d.get("en") or ""
    return d or ""


@functools.lru_cache(maxsize=1)
def _pyobd_table() -> dict[str, str]:
    try:
        from obd.codes import DTC  # python-OBD's description table
        return {k.upper(): v for k, v in DTC.items()}
    except Exception:
        return {}


def lookup(code: str, lang: str = "en") -> dict[str, Any]:
    """Everything known about a code, in the requested language (en|de)."""
    c = normalize(code)
    if not CODE_RE.match(c):
        raise ValueError(f"{code!r} is not an OBD-II trouble code (expected e.g. P0420)")
    out: dict[str, Any] = {
        "code": c,
        "system": _pick(SYSTEMS[c[0]], lang),
        "scope": scope(c),
        "title": None,
        "description": None,
        "causes": [],
        "symptoms": [],
        "repair": None,
        "flags": {},
        "related": [],
        "source": None,
    }
    entry = _db()["codes"].get(c)
    if entry:
        causes = sorted(entry.get("c", []), key=lambda x: LIKELIHOOD_ORDER.get(x.get("l"), 9))
        out.update(
            title=_pick(entry.get("t"), lang),
            description=_pick(entry.get("d"), lang),
            causes=[{"likelihood": x.get("l"), "cause": _pick(x.get("x"), lang)} for x in causes],
            symptoms=[_pick(s, lang) for s in entry.get("s", [])],
            repair=entry.get("r"),
            flags=entry.get("f", {}),
            related=entry.get("rel", []),
            source="OBDex",
        )
        return out
    short = _pyobd_table().get(c)
    if short:
        out.update(title=short, source="python-OBD")
        return out
    if out["scope"] == "manufacturer":
        out["title"] = (
            "Manufacturer-specific code: its meaning depends on the make; check the maker's documentation"
            if lang != "de"
            else "Herstellerspezifischer Code: Bedeutung hängt vom Hersteller ab; Herstellerdokumentation prüfen"
        )
    else:
        out["title"] = "Unknown code" if lang != "de" else "Unbekannter Code"
    return out


def title(code: str, lang: str = "en") -> str:
    try:
        return lookup(code, lang)["title"] or ""
    except ValueError:
        return ""


def search(query: str = "", lang: str = "en", system: str = "", limit: int = 50,
           offset: int = 0) -> dict[str, Any]:
    """Full-text-ish search over the bundled database: code prefix or words in
    the title/description (all words must match). Returns titles only."""
    q = query.strip().lower()
    words = q.split()
    code_like = len(words) == 1 and bool(re.match(r"^[pcbu][0-9a-f]{0,4}$", q))
    hits = []
    for code, entry in _db()["codes"].items():
        if system and not code.startswith(system.upper()):
            continue
        if code_like:
            if not code.lower().startswith(q):
                continue
        elif words:
            hay = (code + " " + _pick(entry.get("t"), lang) + " " + _pick(entry.get("d"), lang)).lower()
            if not all(w in hay for w in words):
                continue
        flags = entry.get("f", {})
        hits.append({"code": code, "title": _pick(entry.get("t"), lang),
                     "limp_mode": bool(flags.get("limp_mode_possible")),
                     "difficulty": (entry.get("r") or {}).get("difficulty")})
    hits.sort(key=lambda h: h["code"])
    return {"total": len(hits), "items": hits[offset: offset + limit]}
