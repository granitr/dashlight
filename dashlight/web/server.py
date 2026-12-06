"""FastAPI app: REST + WebSocket API, and the built Next.js UI as static files.

Run with `dashlight web` (see cli.py). Binds to 127.0.0.1 by default: the API
can clear trouble codes, so it should not be exposed to the network.
"""
from __future__ import annotations

import asyncio
import contextlib
import pathlib
from typing import Any, Optional

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from .. import __version__, dtcdb
from ..vehicle import NotConnected
from .hub import Hub, localize, sensor_meta, with_explanations
from .store import Store

STATIC_DIR = pathlib.Path(__file__).parent / "static"


class ConnectBody(BaseModel):
    port: Optional[str] = None


class SettingsBody(BaseModel):
    port: Optional[str] = None
    lang: Optional[str] = None
    units: Optional[str] = None
    mask_vin: Optional[bool] = None
    auto_connect: Optional[bool] = None
    timeout: Optional[float] = None
    auto_record: Optional[bool] = None


class UsedCarBody(BaseModel):
    papers_vin: Optional[str] = None


class ClearBody(BaseModel):
    confirm: str = ""


class RecordBody(BaseModel):
    name: str = ""
    sensors: list[str]


def create_app(store: Optional[Store] = None, static_dir: pathlib.Path = STATIC_DIR) -> FastAPI:
    store = store or Store()
    hub = Hub(store)

    @contextlib.asynccontextmanager
    async def lifespan(app: FastAPI):
        hub.start(asyncio.get_running_loop())
        yield
        hub.shutdown()

    app = FastAPI(title="Dashlight", version=__version__, lifespan=lifespan)
    app.state.hub = hub
    # The Next.js dev server (npm run dev) runs on another port.
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"],
                       allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(NotConnected)
    async def not_connected(_, exc: NotConnected):
        return JSONResponse(status_code=409, content={"detail": str(exc), "code": "not_connected"})

    @app.exception_handler(ValueError)
    async def bad_value(_, exc: ValueError):
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    def lang_of(lang: Optional[str]) -> str:
        return lang if lang in ("en", "de") else store.settings()["lang"]

    # --- state & connection -----------------------------------------------------
    @app.get("/api/state")
    def get_state() -> dict[str, Any]:
        return {**hub.public_state(), "version": __version__, "dtc_source": dtcdb.source()}

    @app.post("/api/connect")
    def connect(body: ConnectBody) -> dict[str, Any]:
        return hub.connect(body.port)

    @app.post("/api/disconnect")
    def disconnect() -> dict[str, Any]:
        hub.disconnect()
        return hub.public_state()

    @app.get("/api/settings")
    def get_settings() -> dict[str, Any]:
        return store.settings()

    @app.put("/api/settings")
    def put_settings(body: SettingsBody) -> dict[str, Any]:
        s = store.update_settings(body.model_dump(exclude_none=True))
        hub.broadcast({"type": "state", "state": hub.public_state()})
        return s

    # --- diagnostics ---------------------------------------------------------------
    @app.post("/api/scan")
    def scan(lang: Optional[str] = None) -> dict[str, Any]:
        return hub.scan(lang_of(lang))

    @app.get("/api/scan/latest")
    def latest_scan(lang: Optional[str] = None) -> Optional[dict[str, Any]]:
        last = store.last_scan()
        return with_explanations(last, lang_of(lang)) if last else None

    @app.get("/api/sensors")
    def sensors(lang: str | None = None) -> list[dict[str, Any]]:
        return hub.sensors(lang_of(lang))

    @app.get("/api/live")
    def live_once(names: str) -> list[dict[str, Any]]:
        wanted = [n for n in names.split(",") if n]
        return hub.run("Reading sensors", lambda v: v.live(wanted))

    @app.get("/api/freeze")
    def freeze(lang: Optional[str] = None) -> dict[str, Any]:
        f = hub.run("Reading freeze frame", lambda v: v.freeze_frame())
        code = f.get("trigger_code")
        return {**f, "trigger": dtcdb.lookup(code, lang_of(lang)) if code else None}

    @app.get("/api/readiness")
    def readiness() -> dict[str, Any]:
        return hub.run("Reading readiness", lambda v: v.readiness())

    @app.post("/api/clear")
    def clear(body: ClearBody) -> dict[str, Any]:
        if body.confirm != "CLEAR":
            raise HTTPException(400, "type CLEAR to confirm")
        return hub.clear()

    @app.get("/api/repair-check")
    def repair_check() -> dict[str, Any]:
        """Newest clear (logged or detected) for the connected car, with its watch state."""
        return hub.repair_check()

    @app.get("/api/events")
    def events(vin: Optional[str] = None, limit: int = 100) -> list[dict[str, Any]]:
        return store.events(vin=vin or None, limit=max(1, min(limit, 500)))

    @app.post("/api/used-car")
    def used_car(body: UsedCarBody, lang: Optional[str] = None) -> dict[str, Any]:
        return hub.used_car(body.papers_vin, lang_of(lang))

    # --- code knowledge (offline) ------------------------------------------------------
    @app.get("/api/codes/{code}")
    def explain(code: str, lang: Optional[str] = None) -> dict[str, Any]:
        return dtcdb.lookup(code, lang_of(lang))

    @app.get("/api/library")
    def library(q: str = "", system: str = "", lang: Optional[str] = None,
                limit: int = 50, offset: int = 0) -> dict[str, Any]:
        return dtcdb.search(q, lang_of(lang), system, min(max(limit, 1), 200), max(offset, 0))

    # --- history -----------------------------------------------------------------------
    @app.get("/api/history/scans")
    def scans() -> list[dict[str, Any]]:
        return store.scans()

    @app.get("/api/history/scans/{scan_id}")
    def scan_detail(scan_id: int, lang: Optional[str] = None) -> dict[str, Any]:
        s = store.scan(scan_id)
        if not s:
            raise HTTPException(404, "scan not found")
        return with_explanations(s, lang_of(lang))

    @app.delete("/api/history/scans/{scan_id}")
    def delete_scan(scan_id: int) -> dict[str, bool]:
        return {"deleted": store.delete_scan(scan_id)}

    @app.get("/api/recordings")
    def recordings() -> list[dict[str, Any]]:
        return store.recordings()

    @app.post("/api/recordings/start")
    def start_recording(body: RecordBody) -> dict[str, Any]:
        hub.require()
        return hub.start_recording(body.name, body.sensors)

    @app.post("/api/recordings/stop")
    def stop_recording() -> dict[str, Any]:
        return {"id": hub.stop_recording()}

    @app.get("/api/recordings/{rec_id}")
    def recording(rec_id: int) -> dict[str, Any]:
        r = store.recording(rec_id)
        if not r:
            raise HTTPException(404, "recording not found")
        return r

    @app.get("/api/report")
    def report(scan: Optional[int] = None, lang: Optional[str] = None, recording: Optional[int] = None,
               full_vin: bool = False) -> Response:
        """PDF report for a scan (default: the latest), optionally with a recorded drive."""
        from .report import build_report  # reportlab is only imported when a report is requested

        lg = lang_of(lang)
        data = store.scan(scan) if scan is not None else store.last_scan()
        if not data:
            raise HTTPException(404, "scan not found")
        vin = (data.get("vin") or {}).get("vin")
        earlier = [s for s in store.scans() if s["ts"] < data["ts"] and (s["vin"] == vin)]
        history = [store.scan(s["id"]) for s in reversed(earlier[:14])]
        rec = store.recording(recording) if recording is not None else None
        if recording is not None and not rec:
            raise HTTPException(404, "recording not found")
        first_ts = history[0]["ts"] if history and history[0] else data["ts"]
        clears = [e for e in store.events(vin=vin, types=["clear", "clear_detected"], limit=200)
                  if e["vin"] == vin and first_ts - 30 * 86400 <= e["ts"] <= data["ts"]]
        pdf = build_report(with_explanations(data, lg), [h for h in history if h], lg, rec, full_vin,
                           lambda n: localize(sensor_meta(n, n), lg)["label"], events=clears)
        day = __import__("datetime").datetime.fromtimestamp(data["ts"]).strftime("%Y-%m-%d")
        name = ("Diagnosebericht" if lg == "de" else "diagnostic-report") + f"-{day}.pdf"
        return Response(pdf, media_type="application/pdf",
                        headers={"Content-Disposition": f'attachment; filename="{name}"'})

    @app.get("/api/recordings/{rec_id}/csv")
    def recording_csv(rec_id: int) -> PlainTextResponse:
        csv = store.recording_csv(rec_id)
        if csv is None:
            raise HTTPException(404, "recording not found")
        return PlainTextResponse(csv, media_type="text/csv", headers={
            "Content-Disposition": f'attachment; filename="obd-recording-{rec_id}.csv"'})

    @app.delete("/api/recordings/{rec_id}")
    def delete_recording(rec_id: int) -> dict[str, bool]:
        return {"deleted": store.delete_recording(rec_id)}

    # --- live stream ---------------------------------------------------------------------
    @app.websocket("/api/ws")
    async def ws(socket: WebSocket) -> None:
        await socket.accept()
        cid, queue = hub.register()
        await socket.send_json({"type": "state", "state": hub.public_state()})

        async def pump() -> None:
            while True:
                await socket.send_json(await queue.get())

        sender = asyncio.create_task(pump())
        try:
            while True:
                msg = await socket.receive_json()
                if msg.get("type") == "subscribe":
                    hub.subscribe(cid, list(msg.get("sensors") or []))
        except (WebSocketDisconnect, RuntimeError, ValueError):
            pass
        finally:
            sender.cancel()
            hub.unregister(cid)

    # --- UI ------------------------------------------------------------------------------
    if (static_dir / "index.html").exists():
        app.mount("/", StaticFiles(directory=static_dir, html=True), name="ui")
    else:
        @app.get("/")
        def no_ui() -> PlainTextResponse:
            return PlainTextResponse(
                "Dashlight's web UI is not built (you are running from a source checkout).\n\n"
                "Either install a release, which includes the UI:\n"
                "  https://github.com/granitr/dashlight/releases\n\n"
                "or build it once (needs Node.js 20.9+), then restart `dashlight web`:\n"
                "  cd web && npm ci && npm run export\n\n"
                "The API is running: try /api/state\n")

    return app
