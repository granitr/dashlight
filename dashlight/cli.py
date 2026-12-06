"""Dashlight command line (also installed as `obd-diag`).

    dashlight scan                 full report: vehicle, MIL, codes explained, readiness
    dashlight codes [--all]        trouble codes (stored; --all adds pending + permanent)
    dashlight explain P0420 ...    what a code means (offline, no car needed)
    dashlight live [RPM SPEED ..]  current sensor values; --watch N to refresh
    dashlight sensors              which live sensors this car supports
    dashlight freeze               freeze-frame snapshot of the first fault
    dashlight readiness            emission monitor readiness (inspection)
    dashlight vin | info           vehicle identification / adapter + protocol
    dashlight clear                clear codes (asks for confirmation)
    dashlight web                  start the web dashboard (http://127.0.0.1:8765)

Global options: --port URL (default $OBD_PORT or socket://127.0.0.1:35000),
--lang en|de (default $OBD_LANG or en), --json for machine-readable output.
"""
from __future__ import annotations

import argparse
import dataclasses
import json
import os
import sys
import time
from typing import Any

from rich.console import Console
from rich.panel import Panel
from rich.table import Table

from . import __version__, dtcdb
from .vehicle import DEFAULT_PORT, NotConnected, Vehicle

console = Console()
err = Console(stderr=True)

T = {
    "en": {"stored": "Stored codes", "pending": "Pending codes", "permanent": "Permanent codes",
           "none": "none", "mil_on": "ON", "mil_off": "off", "causes": "Likely causes",
           "symptoms": "Symptoms", "repair": "Repair", "connecting": "Connecting to"},
    "de": {"stored": "Gespeicherte Fehler", "pending": "Ausstehende Fehler", "permanent": "Permanente Fehler",
           "none": "keine", "mil_on": "AN", "mil_off": "aus", "causes": "Wahrscheinliche Ursachen",
           "symptoms": "Symptome", "repair": "Reparatur", "connecting": "Verbinde mit"},
}
LIKELIHOOD = {"high": "[red]●[/]", "medium": "[yellow]●[/]", "low": "[dim]●[/]"}


def _dump(obj: Any) -> None:
    def default(o: Any) -> Any:
        if dataclasses.is_dataclass(o):
            return dataclasses.asdict(o)
        return str(o)
    print(json.dumps(obj, indent=2, ensure_ascii=False, default=default))


def _vehicle(args: argparse.Namespace) -> Vehicle:
    if not args.json:
        err.print(f"[dim]{T[args.lang]['connecting']} {args.port} …[/]")
    v = Vehicle(args.port, timeout=args.timeout)
    v.connect()
    return v


# --- rendering -------------------------------------------------------------
def render_code(code: str, lang: str, details: bool = True, ecu: str | None = None) -> None:
    info = dtcdb.lookup(code, lang)
    head = f"[bold]{info['code']}[/]  {info['title'] or ''}"
    if ecu:
        head += f"  [dim]({ecu})[/]"
    if not details:
        console.print("  " + head)
        return
    body = []
    if info["description"]:
        body.append(info["description"])
    if info["causes"]:
        body.append(f"\n[bold]{T[lang]['causes']}[/]")
        body += [f"  {LIKELIHOOD.get(c['likelihood'], '•')} {c['cause']}" for c in info["causes"]]
    if info["symptoms"]:
        body.append(f"\n[bold]{T[lang]['symptoms']}[/]: " + "; ".join(info["symptoms"]))
    r = info.get("repair") or {}
    if r:
        bits = []
        if r.get("difficulty"):
            bits.append(str(r["difficulty"]))
        if r.get("diy") is not None:
            bits.append("DIY ok" if r["diy"] else "workshop")
        if r.get("eur"):
            bits.append("€{}–{}".format(*r["eur"]))
        if r.get("hours"):
            bits.append("{}–{} h".format(*r["hours"]))
        body.append(f"[bold]{T[lang]['repair']}[/]: " + ", ".join(bits))
    flags = info.get("flags") or {}
    warn = [k.replace("_", " ") for k in ("limp_mode_possible", "emissions_relevant") if flags.get(k)]
    if warn:
        body.append("[yellow]" + ", ".join(warn) + "[/]")
    meta = f"{info['system']} · {info['scope']}" + (f" · source: {info['source']}" if info["source"] else "")
    body.append(f"[dim]{meta}[/]")
    console.print(Panel("\n".join(body), title=head, title_align="left", expand=True))


def render_codes(groups: dict[str, list], lang: str, details: bool) -> None:
    for kind, ecus in groups.items():
        all_codes = [(c, e.ecu) for e in ecus for c in e.codes]
        console.print(f"\n[bold underline]{T[lang][kind]}[/]")
        if not ecus:
            console.print(f"  [dim]{T[lang]['none']} (no ECU answered)[/]")
            continue
        for e in ecus:
            if not e.codes:
                console.print(f"  [green]{e.ecu} {e.response_id or ''}: {T[lang]['none']}[/]")
        seen = set()
        for code, ecu in all_codes:
            if (code, ecu) in seen:
                continue
            seen.add((code, ecu))
            render_code(code, lang, details=details and kind == "stored", ecu=ecu)


# --- commands --------------------------------------------------------------
def cmd_explain(args: argparse.Namespace) -> int:
    results = []
    for code in args.codes:
        try:
            results.append(dtcdb.lookup(code, args.lang))
        except ValueError as e:
            err.print(f"[red]{e}[/]")
            return 2
    if args.json:
        _dump(results if len(results) > 1 else results[0])
    else:
        for r in results:
            render_code(r["code"], args.lang)
    return 0


def cmd_codes(args: argparse.Namespace) -> int:
    kinds = ["stored", "pending", "permanent"] if args.all else ["stored"]
    with _vehicle(args) as v:
        st = v.status()
        groups = {k: v.dtcs(k) for k in kinds}
    if args.json:
        _dump({"status": st, **{k: [dataclasses.asdict(e) for e in g] for k, g in groups.items()},
               "explanations": {c: dtcdb.lookup(c, args.lang)
                                for g in groups.values() for e in g for c in e.codes}})
        return 0
    mil = f"[bold red]{T[args.lang]['mil_on']}[/]" if st["mil_on"] else f"[green]{T[args.lang]['mil_off']}[/]"
    console.print(f"Check-engine light (MIL): {mil}   reported codes: {st['dtc_count']}")
    render_codes(groups, args.lang, details=not args.short)
    return 0


def cmd_scan(args: argparse.Namespace) -> int:
    with _vehicle(args) as v:
        info, vin, st = v.info(), v.vin(), v.status()
        groups = {k: v.dtcs(k) for k in ("stored", "pending", "permanent")}
        ready = v.readiness()
        freeze = v.freeze_frame() if st["dtc_count"] else {"trigger_code": None, "values": []}
    if args.json:
        _dump({"info": info, "vin": vin, "status": st,
               **{k: [dataclasses.asdict(e) for e in g] for k, g in groups.items()},
               "readiness": ready, "freeze_frame": freeze,
               "explanations": {c: dtcdb.lookup(c, args.lang)
                                for g in groups.values() for e in g for c in e.codes}})
        return 0
    t = Table(show_header=False, box=None)
    t.add_row("VIN", f"{vin['vin']}  [dim]{vin['manufacturer'] or ''}[/]" if vin else "[dim]not reported[/]")
    t.add_row("Protocol", info["protocol"])
    t.add_row("Adapter", f"{info['adapter']}  ({info['battery_voltage']} V)")
    t.add_row("Engine", st["engine_type"] or "?")
    mil = f"[bold red]{T[args.lang]['mil_on']}[/]" if st["mil_on"] else f"[green]{T[args.lang]['mil_off']}[/]"
    t.add_row("MIL", f"{mil}  ({st['dtc_count']} codes)")
    for e in st["per_ecu"]:
        t.add_row("", f"[dim]{e['ecu']} {e['response_id']}: {e['dtc_count']} codes, MIL {'on' if e['mil_on'] else 'off'}[/]")
    console.print(Panel(t, title="Vehicle", title_align="left"))
    render_codes(groups, args.lang, details=True)
    if freeze["trigger_code"]:
        console.print(f"\n[bold underline]Freeze frame[/] (set by {freeze['trigger_code']})")
        ft = Table(box=None)
        for x in freeze["values"]:
            ft.add_row(x["description"], x["text"])
        console.print(ft)
    if ready["monitors"]:
        console.print("\n[bold underline]Readiness monitors[/]")
        rt = Table(box=None)
        for m in ready["monitors"]:
            rt.add_row(m["monitor"], "[green]complete[/]" if m["complete"] else "[yellow]incomplete[/]")
        console.print(rt)
    return 0


def cmd_live(args: argparse.Namespace) -> int:
    with _vehicle(args) as v:
        while True:
            rows = v.live(args.sensors or None)
            if args.json:
                _dump({"time": time.time(), "values": rows})
            else:
                t = Table(title=time.strftime("%H:%M:%S"), title_justify="left")
                t.add_column("Sensor"); t.add_column("Value", justify="right"); t.add_column("Name", style="dim")
                for r in rows:
                    t.add_row(r["description"], r["text"] or "[dim]—[/]", r["name"])
                console.print(t)
            if not args.watch:
                return 0
            time.sleep(args.watch)


def cmd_sensors(args: argparse.Namespace) -> int:
    with _vehicle(args) as v:
        cmds = v.supported_live()
    if args.json:
        _dump([{"name": c.name, "description": c.desc, "pid": c.command.decode()} for c in cmds])
    else:
        t = Table()
        t.add_column("Name"); t.add_column("Description"); t.add_column("PID", style="dim")
        for c in cmds:
            t.add_row(c.name, c.desc, c.command.decode())
        console.print(t)
    return 0


def cmd_freeze(args: argparse.Namespace) -> int:
    with _vehicle(args) as v:
        f = v.freeze_frame()
    if args.json:
        _dump(f); return 0
    if not f["trigger_code"]:
        console.print("No freeze frame stored."); return 0
    console.print(f"Freeze frame set by [bold]{f['trigger_code']}[/]: {dtcdb.title(f['trigger_code'], args.lang)}")
    t = Table(box=None)
    for x in f["values"]:
        t.add_row(x["description"], x["text"])
    console.print(t)
    return 0


def cmd_readiness(args: argparse.Namespace) -> int:
    with _vehicle(args) as v:
        r = v.readiness()
    if args.json:
        _dump(r); return 0
    t = Table(box=None)
    for m in r["monitors"]:
        t.add_row(m["monitor"], "[green]complete[/]" if m["complete"] else "[yellow]incomplete[/]")
    console.print(t)
    return 0


def cmd_vin(args: argparse.Namespace) -> int:
    with _vehicle(args) as v:
        r = v.vin()
    if args.json:
        _dump(r); return 0
    console.print(f"{r['vin']}  [dim]{r['manufacturer'] or 'unknown manufacturer'}[/]" if r else "VIN not reported")
    return 0


def cmd_info(args: argparse.Namespace) -> int:
    with _vehicle(args) as v:
        r = v.info()
    if args.json:
        _dump(r); return 0
    for k, val in r.items():
        console.print(f"{k:16} {val}")
    return 0


def cmd_clear(args: argparse.Namespace) -> int:
    with _vehicle(args) as v:
        before = [c for e in v.dtcs("stored") for c in e.codes]
        console.print("Stored codes: " + (", ".join(before) or "none"))
        console.print("[yellow]Clearing erases stored + pending codes, the freeze frame and all readiness "
                      "monitors (the car will fail an emissions inspection until it has been driven "
                      "enough to complete them). Codes for faults that still exist come back.[/]")
        if not args.yes:
            if not sys.stdin.isatty():
                err.print("[red]Refusing to clear without --yes in a non-interactive shell.[/]")
                return 2
            if input("Type CLEAR to continue: ").strip() != "CLEAR":
                console.print("Aborted, nothing changed.")
                return 1
        r = v.clear_dtcs()
        after = [c for e in v.dtcs("stored") for c in e.codes]
    if args.json:
        _dump({**r, "before": before, "after": after}); return 0
    console.print(("[green]Cleared[/]" if r["ok"] else "[red]No ECU acknowledged[/]")
                  + f" (acknowledged by: {', '.join(r['acknowledged_by']) or 'none'})")
    console.print("Stored codes now: " + (", ".join(after) or "none"))
    return 0


def cmd_web(args: argparse.Namespace) -> int:
    import threading
    import webbrowser

    import uvicorn

    from .web.server import create_app

    url = f"http://{args.host}:{args.web_port}/"
    if args.host not in ("127.0.0.1", "localhost"):
        err.print("[yellow]Warning: the web UI can clear trouble codes; anyone on your network "
                  "who can reach this address can use it.[/]")
    console.print(f"Dashlight on [bold]{url}[/]  (Ctrl+C to stop)")
    if not args.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    uvicorn.run(create_app(), host=args.host, port=args.web_port, log_level="warning")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="dashlight", description="Dashlight: read and explain OBD-II diagnostics.")
    p.add_argument("--version", action="version", version=f"dashlight {__version__}")
    p.add_argument("--port", default=DEFAULT_PORT, help="adapter URL: socket://host:port, /dev/rfcomm0, /dev/ttyUSB0")
    p.add_argument("--lang", default=os.environ.get("OBD_LANG", "en"), choices=["en", "de"])
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--timeout", type=float, default=5.0, help="seconds to wait per request")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("scan", help="full report").set_defaults(fn=cmd_scan)
    c = sub.add_parser("codes", help="read trouble codes")
    c.add_argument("--all", action="store_true", help="also pending and permanent codes")
    c.add_argument("--short", action="store_true", help="titles only")
    c.set_defaults(fn=cmd_codes)
    e = sub.add_parser("explain", help="explain trouble codes (offline)")
    e.add_argument("codes", nargs="+")
    e.set_defaults(fn=cmd_explain)
    lv = sub.add_parser("live", help="live sensor values")
    lv.add_argument("sensors", nargs="*", help="e.g. RPM SPEED COOLANT_TEMP (default: all supported)")
    lv.add_argument("--watch", type=float, metavar="SECONDS", help="refresh every N seconds")
    lv.set_defaults(fn=cmd_live)
    sub.add_parser("sensors", help="list supported live sensors").set_defaults(fn=cmd_sensors)
    sub.add_parser("freeze", help="freeze-frame data").set_defaults(fn=cmd_freeze)
    sub.add_parser("readiness", help="emission monitor readiness").set_defaults(fn=cmd_readiness)
    sub.add_parser("vin", help="vehicle identification number").set_defaults(fn=cmd_vin)
    sub.add_parser("info", help="adapter, protocol, battery voltage").set_defaults(fn=cmd_info)
    w = sub.add_parser("web", help="start the web dashboard")
    w.add_argument("--host", default="127.0.0.1")
    w.add_argument("--web-port", type=int, default=8765)
    w.add_argument("--no-browser", action="store_true", help="don't open a browser tab")
    w.set_defaults(fn=cmd_web)
    cl = sub.add_parser("clear", help="clear trouble codes (asks first)")
    cl.add_argument("--yes", action="store_true", help="skip the interactive confirmation")
    cl.set_defaults(fn=cmd_clear)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.fn(args)
    except NotConnected as e:
        err.print(f"[red]Not connected:[/] {e}")
        return 3
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
