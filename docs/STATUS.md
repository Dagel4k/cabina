# Estado del proyecto — qué funciona, qué está descartado, y la frontera real

> Ledger vivo para no repetir callejones ya cerrados. Si vas a proponer un paso,
> primero mira la sección "Descartado / ya intentado". Última actualización: 2026-11-28.

## ✅ Resuelto / funciona

- **🪞 ESPEJO REAL (BLE lee + USB controla) — VIABLE, PROBADO EN HARDWARE (2026-11-28).**
  Test `exploration/coexist.py`: con BLE conectado y empujando estado, abrir USB y mandar un
  comando (gimbal_stop) **NO corta el push BLE** (Fase A 97 frames/3s → Fase B post-USB 101 frames/3s,
  fps=60 estable, BLE vivo todo el tiempo). ⇒ los dos transportes coexisten de verdad.
  - **Receta de LECTURA fiable por BLE** (`exploration/read_ble.py`): escanear por nombre
    (`OsmoPocket4-XXXX`), conectar, `start_notify(fff4)` + `start_notify(fff5)`, `write fff4 [01,00]`,
    auth **simple** = `0x07/0x45` con `PackString("000000000000000")+PackString("0000")` **(SIN el paso
    `0x07/0x39 f6`)**. Entonces la cámara empuja ~32 frames/s con `flag=0x00`: `0x02/0x81` (shot params,
    **fps real = byte14**: 01=24 03=30 06=60), `0x02/0x87` (metering), `0x02/0xdc` (estado), `0x04/*` (gimbal).
  - **GOTCHA**: el paso `0x07/0x39 f6` (que hacía `pair_replicate.py`) **CALLA el push** → no usarlo para leer.
  - El push llega aun con PairingStatus `0002` (sin autorizar); con `0001` llegan más frames.
  - Nota USB: usar **un handle USB persistente** (no abrir/cerrar por comando); dos `try_open` seguidos
    muy rápido dieron un fallo transitorio (la Fase C falló al reclamar), pero el push BLE siguió igual.
  - **MAC**: no está fija en el repo (placeholder `AA:BB:..`); se descubre por nombre. La de Daniel hoy:
    `OsmoPocket4-XXXX` / `XX:XX:XX:XX:XX:XX`.
  - Entorno: venv del proyecto en `.venv` (bleak 3.1, pyusb 1.3, fastapi/uvicorn). Correr con `.venv\Scripts\python`.

- **🎚️ CÓDIGOS DE VIDEO VERIFICADOS por readback BLE (byte13/byte14), 2026-11-28:**
  - **fps (byte14) = enum SDK**: `0x01`=24 `0x02`=25 `0x03`=30 `0x04`=48 `0x05`=50 `0x06`=60; `0x07+` rechazados a 4K.
    (24/30/60 confirmados en pantalla; 25/48/50 por orden del enum + aceptados con readback.)
  - **resolución (byte13) — MAPEO COMPLETO, CONFIRMADO EN PANTALLA por Daniel ciclando el menú:**
    `0x10` = **4K horizontal** (3840x2160) · `0x0a` = **1080 horizontal** (1920x1080) ·
    `0x6c` = **3K vertical** (1728x3072) · `0x42` = **1080 vertical** (1080x1920).
    Cada una soporta los 6 fps (24/25/30/48/50/60). La orientación va EN el código.
  - **La orientación FÍSICA gatea**: con la cámara física en vertical, los códigos horizontales se
    rechazan (`ee`) y viceversa. Por eso un barrido anterior (cámara en vertical) solo aceptaba `0x6c`/`0x42`.
  - **CORRECCIÓN de un error mío (2026-11-28)**: por un rato el decoder etiquetaba `0x6c` como "4K
    horizontal" (diccionario `duml.RESOLUTION` con etiquetas cruzadas de los docs) y "corregí" mal
    `control.RES` a `4k=0x6c`. El mapeo ORIGINAL de los docs era el correcto. Ya arreglado arriba.
  - **GOTCHA rate-limit**: mandar muchos `set_video` inválidos seguidos **bloquea** la cámara (todo `ee`,
    incluso combos válidos). El barrido debe ser gentil (pocos, con pausa, volviendo a un modo bueno).

- **💤 AUTO-APAGADO — SOLUCIÓN REAL: ajuste de la cámara, NO software (2026-11-28):**
  - La cámara se auto-apaga tras ~minutos sin actividad. **El keep-alive por software NO lo evita:**
    - `heartbeat() 0x00/0x0e` (rcv=0x00): mantiene el ENLACE vivo pero NO resetea el temporizador. Se apagó igual.
    - reaplicar el modo de video (set_video con el MISMO valor): la cámara lo ignora (no-op), tampoco resetea. Se apagó.
    - (En los barridos despertaba porque **cambiaba** de modo seguido = disruptivo, no sirve de keep-alive silencioso.)
  - **ERROR de método mío**: un watcher que medía /api/status "vivo" dio falso ✅ — medía el enlace, no la pantalla.
  - **SOLUCIÓN (Daniel lo hizo)**: poner **"Auto apagado = Nunca"** en el MENÚ de la cámara. Una sola vez, limpio.
  - `start_heartbeat()` se queda como ping ligero `0x00/0x0e` cada 60s **solo para que Windows no suspenda el USB**
    (las interfaces pasaban a "Unknown" por USB selective suspend), no para el auto-apagado.
  - Ojo: tras matar el servidor, el BLE de la cámara tarda ~8s en re-anunciarse (dar margen antes de reconectar).


- **🎉 CONTROL DE VIDEO DESDE LA PC — CONFIRMADO EN HARDWARE (2026-11-28).** Mandando
  `0x02/0x18` por **USB-C, iface 4** (host USB `0x2a` → cámara `0x01`), con payload de **5 bytes
  `[res_code, fps_code, 0, 0, 0]`**, la cámara **cambia de modo de grabación** (Daniel confirmó el
  cambio en pantalla). Respuesta `0x00` = combo (res,fps) soportado y aplicado; `0xee` = combo no
  soportado/ inválido en el contexto actual. Herramienta: `exploration/usb_duml.py setvideo <res> <fps>`.
  Requiere WinUSB (Zadig) en la iface 4 (y 5–7). fps = identidad (`0x03`=30, `0x01`=24).
  **Mapa de códigos (confirmado en pantalla):** fps `0x01`/`0x03`/`0x06` = 24/30/60; res horizontal
  `0x10`=**4K**, `0x0a`=1080(por confirmar); res vertical `0x6c`=**3K vertical**, `0x42`=otro vertical.
  Los `res_code` del SET NO son los del status byte13; dependen de la orientación física.

- **🔒 VEREDICTO DESCAPADO (2026-11-28):** el tope lo impone el **FIRMWARE**, no solo el menú. La cámara
  valida la tupla (res,fps,estado) y responde `0xee` a lo no soportado, aun mandando el comando directo
  por DUML saltándose la app. En vertical, 4K (`0x10`) se rechaza y el máximo que valida es 3K (`0x6c`);
  el byte de estado `s2` solo acepta `0x00`. ⇒ **no hay "candado de software" que quitar** como en el
  hack de Sony (que removió un chequeo de la app). Forzar 4K-vertical / 3:2 open-gate requeriría tocar
  firmware firmado (fuera de alcance / riesgo de brick). Lo que SÍ queda desbloqueado: **control total
  de los modos soportados desde la PC** (y, siguiente, el resto de ajustes) = el entregable publicable.
- **BLE sin emparejar en el SO** (servicio `fff0`; `fff5` write, `fff4` notify).
- **Auth/pairing replicado** como Mimo → `PairingStatus 0x0001` (autorizado).
- **Lectura de estado en vivo**: `0x02/0x81` (shot params), `0x02/0x87` (metering),
  `0x02/0xdc` (estado cámara), gimbal `0x04/*`, device info. Decodificado parcial.
- **fps real = `0x02/0x81` byte 14**: `0x01`=24, `0x03`=30, `0x06`=60. Fiable (sigue el menú).
- **PC se une al Wi-Fi de la cámara** (SSID `OsmoPocket4-XXXX`, WPA2, `192.168.2.1`); AP efímero,
  se mantiene con sesión BLE abierta. Puerto de control **7001 (DUML-over-TCP)** localizado.
- **Tabla DUML de 320 comandos** extraída del SDK (`docs/DUML_COMMANDS.md`).
- **Formato de cable del modo de video** (del SDK): `[u32 resolution LE][u32 frameRate LE]`.
  La lista de modos soportados: `[u32 count][(u32 res, u32 fps) × count]`. Enum = enteros planos.

## ❌ Descartado / ya intentado (NO re-proponer sin algo nuevo)

| Idea | Qué pasó | Fecha |
|------|----------|-------|
| `0x02/0x18` (set_camera_video_format) por **BLE** | **Inerte.** Ack `00` a los 64 valores, y re-test con el detector fiable (fps/byte14): nunca cambia. No se enruta al pipeline. | 11-27 / 11-28 |
| `0x02/0x18` por **Wi-Fi 7001** | **7001 lo ignora** (sin respuesta). Solo empuja `cmd_set 0x21` (= *health*, no topics/control). Falta el handshake/registro de sesión del 7001. | 11-27 |
| `0x02/0xe0` (capability get) | Rechaza body vacío (`0xe0`) y todo body adivinado. Necesita struct de request DjiValue. | 11-28 |
| `0x02/0x8e` (parameter_option) con bodies adivinados | Devuelve estructuras fijas (`01000100000100`), no la lista de modos. | 11-28 |
| `byte 13` de `0x02/0x81` como resolución de grabación | Es **preview**: no cambia al pasar 1080↔4K. `byte 24` es ruido (AE). | 11-28 |
| Emulador Android + Frida | Emulador sin radio BT/Wi-Fi real y DJI lo bloquea. | 11-27 |
| Captura de Mimo (MITM Wi-Fi / Frida) | Sin 2º teléfono; Mimo es Flutter (lógica en `libapp.so` nativo, no legible en jadx); PairIP/AppGuard bloquean Frida; SoftAP acepta 1 cliente. | 11-27 |
| `OP-041.db` como tabla de capacidades | Es metadata de **clips grabados**, no la lista de modos soportados. | 11-27/28 |

## 🧩 Comando y payload RESUELTOS (RE del SDK, 2026-11-28) — ver PROTOCOL.md §9

Descompilando `CameraVideoModule::SetVideoResolutionFrameRate` y `VideoResolutionFrameRateSet` en
`libdjisdk_jni.so` quedó claro cómo el SDK oficial setea el modo de video:

- **Comando = `0x02/0x18`** (el SDK arma `dji_cmd_base_req<1,2,24,set_camera_video_format_req,...>`).
  Era el comando correcto desde el día 1; lo que fallaba era el payload y el transporte.
- **Payload = `[res_code, fps_code, s2, s3, s4]`** (bytes, NO `[u32][u32]`). `s2..s4` = estado actual
  del módulo (fov/ratio/encode acoplados). El path de Key API manda solo `[res_code, fps_code]`.
- **fps_code = identidad** = enum fps del SDK = código del status byte14: `0x01`=24, `0x03`=30, `0x06`=60.
- **res_code = `DJI_CAMERA_VIDEO_RESOLUTION`** (enum público DUML) = códigos del status byte13:
  `0x10`=1080h, `0x6c`=4Kh, `0x42`=3Kv, `0x0a`=1080v (pasa por un remap que casi todo deja igual).

## 🚧 Frontera real (ahora es SOLO el transporte)

El comando y el payload ya se saben. Lo único que falta es **el transporte que de verdad aplica el
`0x18`**: el SDK lo manda por `BaseAbstraction::SendSetPack` = el enlace principal (USB BULK o la
sesión Wi-Fi), NO el endpoint BLE `fff5`/DM36X (que solo ack-ea `00`).

### Recon USB hecho (2026-11-28) — `exploration/usb_duml.py`

Con la cámara por USB-C, `usb_duml.py enum` mapeó `2CA3:0020`, config 1, 9 interfaces:

- **5 interfaces DUML BULK** vendor: iface **3,4,5,6,7** (clase `0xff` / sub `0x43` / proto `0x01`),
  cada una con BULK OUT + BULK IN.
- Otras: iface0 (HID intr), iface1 (CDC 0x0a), iface2 e iface8 (mass-storage 0x08 / MTP).
- **Solo la iface 3 tiene WinUSB** (reclamable con libusb); 4–7 dan "Operation not supported"
  (sin driver WinUSB). La iface 3 **no empuja nada** (3s mudo) y **el BULK OUT hace timeout**
  (`10060`) → no es el canal activo, o requiere una activación/handshake previa que no tenemos.
- **RNDIS**: la cámara monta "Remote NDIS based Internet Sharing Device" (ifIndex 27) pero NO da lease
  DHCP y **no responde IPv4/IPv6 en link-local** → el control por USB no va por IP/RNDIS.
- **Corrección:** el mDNS `_oculusal_sp` NO es de la cámara — es **Oculus/Meta Air Link**
  (`OVRServer_x64.exe`) en la PC. Notas viejas lo atribuían a la cámara: falso positivo.
- Almacenamiento: E: es una USB de música del usuario, NO la cámara; el MTP "Pocket4" no está
  montado como unidad navegable → editar config por storage no está disponible ahora.

**Transporte USB = Android AOA / fd (RE de `UsbDeviceServicePort`):** el SDK loguea
`"[AOA]onUsbConnected fd = N"` → la conexión USB es **Android Open Accessory basada en file
descriptor**: la capa Java (Android `UsbManager`) abre el dispositivo, elige interfaz/endpoints y pasa
el `fd` al nativo; el nativo solo hace bulk transfers sobre ese fd. **No hay handshake de aplicación
especial antes de los comandos.** ⇒ la iface 3 hace timeout porque **es la interfaz equivocada**, no
por falta de handshake; el canal de comandos es otra de las BULK (4–7). La selección exacta vive en
Java/Android (no en el nativo legible) → en PC toca probar cada interfaz.

Pendiente, por prioridad:

1. **WinUSB (Zadig) en las ifaces 4,5,6,7** (requiere la GUI admin del usuario, ~2 min) → reclamarlas
   y `usb_duml.py probe` + `setvideo` para hallar y usar el canal DUML correcto. ← **desbloqueo principal.**
   (iface 3 ya se descartó: es la equivocada.)
2. **Sesión Wi-Fi `7001`**: reintentar `0x18` con el payload correcto `[res,fps,s2,s3,s4]` (antes se
   probó con payloads equivocados); entender su register/subscribe si sigue ignorando.
3. **FTP (`:21`)**: crackear credenciales para leer/editar config.

Nota: el `0xde` (`DjiMsgCameraExtendCmdSetCtrl`) resultó NO ser el setter de resolución; el setter
es `0x18`. (Dato corregido respecto a notas previas.)

## Pivote viable (si se prefiere entregable sobre descapado)

Software de PC que **lee todo** el estado + controla lo que el path BLE sí permite (gimbal, etc.).
Es lo más cercano a un repo publicable; el descapado queda como *stretch goal* de investigación.
