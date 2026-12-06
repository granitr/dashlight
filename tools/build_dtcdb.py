"""Build dashlight/data/dtc.json.gz from the OBDex generic DTC data set.

OBDex (https://github.com/foerbsnavi/obdex) publishes its data under CC0 1.0.
We pin a commit so the bundled database is reproducible.

    uv run --with pyyaml python tools/build_dtcdb.py [--commit SHA] [--cache DIR]
"""
import argparse
import gzip
import json
import pathlib
import urllib.request

import yaml

DEFAULT_COMMIT = "9ba1ffa095f3140d9e21b985b322ddea3134bb60"
FAMILIES = ["P0xxx", "P2xxx", "P3xxx", "B0xxx", "C0xxx", "U0xxx", "U3xxx"]
URL = "https://raw.githubusercontent.com/foerbsnavi/obdex/{commit}/data/generic/{family}_enriched.yaml"
OUT = pathlib.Path(__file__).resolve().parent.parent / "dashlight" / "data" / "dtc.json.gz"


def fetch(family: str, commit: str, cache: pathlib.Path) -> str:
    path = cache / f"{commit[:12]}_{family}.yaml"
    if not path.exists():
        url = URL.format(commit=commit, family=family)
        print(f"downloading {url}")
        with urllib.request.urlopen(url, timeout=120) as r:
            path.write_bytes(r.read())
    return path.read_text(encoding="utf-8")


def compact(entry: dict) -> dict:
    """Keep what a diagnostic tool shows; drop source URLs and review metadata."""
    out = {
        "t": entry.get("title", {}),
        "d": entry.get("description", {}),
        "c": [
            {"l": c.get("likelihood"), "x": c.get("label", {})}
            for c in entry.get("common_causes", []) or []
        ],
        "s": entry.get("symptoms", []) or [],
    }
    repair = entry.get("repair") or {}
    if repair:
        out["r"] = {
            "difficulty": repair.get("difficulty"),
            "diy": repair.get("diy_possible"),
            "eur": repair.get("estimated_cost_eur"),
            "hours": repair.get("estimated_hours"),
        }
    flags = entry.get("flags") or {}
    if flags:
        out["f"] = {k: v for k, v in flags.items() if v is not None}
    if entry.get("related_codes"):
        out["rel"] = entry["related_codes"]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--commit", default=DEFAULT_COMMIT)
    ap.add_argument("--cache", default=".obdex-cache")
    args = ap.parse_args()
    cache = pathlib.Path(args.cache)
    cache.mkdir(exist_ok=True)

    db = {}
    for family in FAMILIES:
        entries = yaml.safe_load(fetch(family, args.commit, cache)) or []
        for e in entries:
            code = str(e.get("code", "")).upper()
            if code:
                db[code] = compact(e)
        print(f"{family}: {len(entries)} codes")

    payload = {
        "source": "OBDex https://github.com/foerbsnavi/obdex (data: CC0 1.0)",
        "commit": args.commit,
        "codes": db,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(OUT, "wt", encoding="utf-8", compresslevel=9) as f:
        json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
    print(f"wrote {OUT} ({OUT.stat().st_size // 1024} KiB, {len(db)} codes)")


if __name__ == "__main__":
    main()
