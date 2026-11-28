# Estado del proyecto — qué funciona, qué está descartado, y la frontera real

> Ledger vivo para no repetir callejones ya cerrados. Si vas a proponer un paso,
> primero mira la sección "Descartado / ya intentado". Última actualización: 2026-11-28.

## ✅ Resuelto / funciona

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

## 🚧 Frontera real (lo que de verdad falta para control de video / descapado)

El control moderno de video **no** está en el path BLE DUMLv1. Vive en el setter
**`DjiMsgCameraExtendCmdSetCtrl` (`0x02/0xde`)**, un struct `DjiValue` armado por reflexión a
través de varias capas de `libdjisdk_jni.so`. Para avanzar hace falta **una** de estas, y ninguna
es trivial:

1. **RE del request `0x02/0xde`**: reconstruir el formato del body (constructores en `gproj2`/djisdk
   `0x19f7210` y `0x19f72a8`). Sin esto no hay qué mandar, ni por BLE ni por Wi-Fi.
2. **Handshake de sesión del 7001**: averiguar por qué 7001 ignora comandos (falta un register/subscribe).
3. **FTP (`:21`)**: crackear credenciales para leer/editar config en la cámara.

Captura de Mimo = la vía que atajaría todo, pero está bloqueada (ver tabla).

## Pivote viable (si se prefiere entregable sobre descapado)

Software de PC que **lee todo** el estado + controla lo que el path BLE sí permite (gimbal, etc.).
Es lo más cercano a un repo publicable; el descapado queda como *stretch goal* de investigación.
