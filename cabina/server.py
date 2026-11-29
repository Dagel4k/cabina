"""FastAPI: API local de control sobre CameraService + PresetStore.

REST para comandos puntuales; el WebSocket del gimbal se añade en server_ws.
`create_app(service, store)` es inyectable para los tests.
"""

import asyncio
import os

from fastapi import FastAPI, Body, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.concurrency import run_in_threadpool

from .camera_service import CameraService
from .presets import PresetStore, apply_preset
from .shots import ShotStore

STATIC_DIR = os.path.join(os.path.dirname(__file__), "static")


def create_app(service=None, store=None, shots=None):
    service = service or CameraService()
    store = store or PresetStore()
    shots = shots or ShotStore()
    app = FastAPI(title="Cabina")
    app.state.service = service
    app.state.store = store
    app.state.shots = shots

    @app.get("/api/status")
    def status():
        return service.status()

    @app.post("/api/connect")
    def connect():
        return service.connect()

    @app.post("/api/mode")
    def set_mode(body: dict = Body(...)):
        return service.do("set_mode_profile", body["profile"])

    @app.post("/api/video")
    def set_video(body: dict = Body(...)):
        return service.do("set_video", body["resolution"], body["fps"])

    @app.post("/api/exposure")
    def set_exposure(body: dict = Body(...)):
        results = {}
        if "exposure_mode" in body:
            results["exposure_mode"] = service.do(
                "set_exposure_mode", body["exposure_mode"]
            )
        if "iso" in body:
            results["iso"] = service.do("set_iso", body["iso"])
        if "shutter" in body:
            results["shutter"] = service.do("set_shutter", body["shutter"])
        if "ev" in body:
            results["ev"] = service.do("set_ev", body["ev"])
        if "wb" in body:
            results["wb"] = service.do("set_white_balance", body["wb"])
        return {"ok": True, "results": results, "status": service.status()}

    @app.post("/api/record")
    def record(body: dict = Body(...)):
        if body.get("action") == "start":
            return service.record_start()
        return service.record_stop()

    @app.post("/api/photo")
    def photo():
        return service.do("take_photo")

    @app.post("/api/gimbal/center")
    def gimbal_center():
        """Regresa el gimbal al centro, parejo (botón ● del pad)."""
        return service.do("recenter")

    @app.get("/api/presets")
    def list_presets():
        return {"presets": store.list()}

    @app.post("/api/presets")
    def save_preset(body: dict = Body(...)):
        store.save(body["name"], body.get("profile", {}))
        return {"presets": store.list()}

    @app.delete("/api/presets/{name}")
    def delete_preset(name: str):
        store.delete(name)
        return {"presets": store.list()}

    @app.post("/api/presets/{name}/apply")
    def apply_named(name: str):
        prof = store.get(name)
        if prof is None:
            return JSONResponse({"ok": False, "reason": "not_found"}, status_code=404)
        return apply_preset(service, prof)

    # ---- shot-list (secuencia de planos de un rodaje) ----
    @app.get("/api/shots")
    def list_shots():
        return {"shots": shots.list()}

    @app.post("/api/shots")
    def add_shot(body: dict = Body(...)):
        shots.add(body["name"], body.get("profile", {}), body.get("note", ""))
        return {"shots": shots.list()}

    @app.delete("/api/shots/{sid}")
    def delete_shot(sid: str):
        shots.delete(sid)
        return {"shots": shots.list()}

    @app.post("/api/shots/{sid}/done")
    def done_shot(sid: str, body: dict = Body(...)):
        shots.set_done(sid, body.get("done", True))
        return {"shots": shots.list()}

    @app.post("/api/shots/{sid}/apply")
    def apply_shot(sid: str):
        shot = shots.get(sid)
        if shot is None:
            return JSONResponse({"ok": False, "reason": "not_found"}, status_code=404)
        return apply_preset(service, shot.get("profile", {}))

    @app.websocket("/ws/gimbal")
    async def ws_gimbal(ws: WebSocket):
        await ws.accept()
        stopped = True
        try:
            while True:
                try:
                    msg = await asyncio.wait_for(ws.receive_json(), timeout=0.5)
                except asyncio.TimeoutError:
                    if not stopped:  # dead-man: sin órdenes, frena (una vez)
                        await run_in_threadpool(service.do, "gimbal_stop")
                        stopped = True
                    continue
                y, r, p = msg.get("yaw", 0), msg.get("roll", 0), msg.get("pitch", 0)
                if y == 0 and r == 0 and p == 0:
                    await run_in_threadpool(service.do, "gimbal_stop")
                    stopped = True
                else:
                    await run_in_threadpool(
                        service.do, "gimbal_speed", yaw=y, roll=r, pitch=p
                    )
                    stopped = False
        except WebSocketDisconnect:
            await run_in_threadpool(service.do, "gimbal_stop")
        except Exception:
            await run_in_threadpool(service.do, "gimbal_stop")

    @app.websocket("/ws/state")
    async def ws_state(ws: WebSocket):
        await ws.accept()
        try:
            while True:
                st = await run_in_threadpool(service.status)
                await ws.send_json(st)
                await asyncio.sleep(0.5)
        except WebSocketDisconnect:
            return
        except Exception:
            return

    @app.get("/")
    def index():
        idx = os.path.join(STATIC_DIR, "index.html")
        if os.path.exists(idx):
            return FileResponse(idx)
        return JSONResponse({"ok": True, "app": "Cabina", "ui": "pendiente"})

    if os.path.isdir(STATIC_DIR):
        app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    return app
