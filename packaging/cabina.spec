# -*- mode: python ; coding: utf-8 -*-
# Empaqueta Cabina para Windows. Construir desde la raíz del repo:
#   .venv\Scripts\python -m PyInstaller packaging\cabina.spec --noconfirm --distpath dist --workpath build
# Resultado: dist\Cabina\Cabina.exe (carpeta autocontenida, sin Python instalado).
import os

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
)

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))

# Lo que PyInstaller no detecta solo:
#  - uvicorn/websockets: protocolos que se cargan por nombre (sin esto, el WS del gimbal muere)
#  - bleak/winrt: backend Bluetooth de Windows
#  - libusb_package: la DLL de libusb que usa pyusb
hidden = []
for pkg in ("uvicorn", "websockets", "bleak", "winrt", "cabina", "osmo"):
    hidden += collect_submodules(pkg)

datas = [(os.path.join(ROOT, "cabina", "static"), "cabina/static")]
datas += collect_data_files("libusb_package")
binaries = collect_dynamic_libs("libusb_package")

a = Analysis(
    [os.path.join(SPECPATH, "cabina_launcher.py")],
    pathex=[ROOT],
    binaries=binaries,
    datas=datas,
    hiddenimports=hidden,
    excludes=["pytest", "tkinter", "elftools", "httpx"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Cabina",
    console=True,  # ventana visible: "ciérrala para salir"
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="Cabina", upx=False)
