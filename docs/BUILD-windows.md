# Construir el ejecutable e instalador de Windows

Para que un creador instale Cabina con doble clic, sin instalar Python.

## 1. Ejecutable (PyInstaller)

```powershell
.venv\Scripts\python -m pip install -r requirements-build.txt
.venv\Scripts\python -m PyInstaller packaging\cabina.spec --noconfirm --distpath dist --workpath build
```

Resultado: `dist\Cabina\Cabina.exe` (carpeta autocontenida, ~32 MB). Doble clic: abre una
ventana de consola ("déjala abierta, ciérrala para salir") y el navegador en
`http://127.0.0.1:8765`. Si Cabina ya está abierta, solo abre el navegador.

El spec incluye a mano lo que PyInstaller no detecta: la DLL de `libusb` (USB), `bleak`/`winrt`
(Bluetooth) y los protocolos de `uvicorn`/`websockets` (sin ellos el gimbal y el estado en vivo
no funcionan).

Verificado (2026-11-28) con la Pocket 4 real: USB, BLE (espejo en vivo), `/ws/gimbal` y
`/ws/state` funcionan dentro del exe; el segundo doble clic abre el navegador y sale.

## 2. Instalador (Inno Setup 6)

```powershell
ISCC.exe installer\cabina.iss
```

Resultado: `installer\Output\Cabina-Setup-0.1.0.exe`. Se instala sin permisos de administrador
(carpeta de programas del usuario), crea acceso directo en Inicio (y en Escritorio si se elige),
un acceso "Cómo conectar la cámara" a la landing, desinstalador, y al final muestra los pasos de
Zadig (`installer\despues.txt`).

Los `.iss` y `.txt` deben quedar en UTF-8 **con BOM** para que Inno Setup lea los acentos.

Verificado (2026-11-28): `Cabina-Setup-0.1.0.exe` (15 MB) instala en silencio
(`/VERYSILENT`) a `%LOCALAPPDATA%\Programs\Cabina`, crea en Inicio "Cabina", "Cómo conectar
la cámara" y "Desinstalar Cabina"; abierto desde el acceso directo de Inicio, conecta USB + BLE
con la Pocket 4 real y los dos WebSockets funcionan.

## Publicar una versión

El instalador **no va en el repo** (`installer/Output/` está ignorado); se sube como asset de un
GitHub Release con nombre fijo, para que el enlace `releases/latest/download/Cabina-Setup.exe`
siempre apunte a la última versión:

```powershell
Copy-Item installer\Output\Cabina-Setup-0.1.0.exe "$env:TEMP\Cabina-Setup.exe"
gh release create v0.1.0 "$env:TEMP\Cabina-Setup.exe" --title "Cabina 0.1.0" --notes-file <notas>
```

## Pendiente / límites

- **Sin firma de código:** Windows SmartScreen mostrará "Windows protegió tu PC" la primera vez
  (Más información → Ejecutar de todas formas). Quitarlo requiere un certificado de firma.
- **Zadig sigue siendo necesario** una vez (driver WinUSB en "BULK Interface (Interface 4)").
- Subir la versión en `installer\cabina.iss` (`AppVersion`) en cada release.
