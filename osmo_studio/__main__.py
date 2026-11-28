"""Arranca Osmo Studio: servidor local + abre el navegador.

Uso:  python -m osmo_studio   [--host 127.0.0.1] [--port 8765] [--no-browser]
"""

import argparse
import threading
import webbrowser

import uvicorn

from .camera_service import CameraService
from .presets import PresetStore
from .server import create_app


def main():
    ap = argparse.ArgumentParser(description="Osmo Studio")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()

    service = CameraService()
    service.connect()
    service.start_ble()  # espejo en vivo del estado real (BLE lee, USB controla)
    service.start_heartbeat()  # latido: mantiene la cámara despierta (no auto-apagado)
    app = create_app(service, PresetStore())

    url = f"http://{a.host}:{a.port}"
    if not a.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    print(f"Osmo Studio en {url}  (Ctrl+C para salir)")
    uvicorn.run(app, host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
