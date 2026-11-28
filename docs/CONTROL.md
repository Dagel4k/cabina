# Control de la Osmo Pocket 4 desde la PC — mapa de comandos

Canal confirmado: **USB-C, interface 4**, host USB **`0x2a`** → cámara **`0x01`** (gimbal `0x04`),
DUML sobre BULK. **Librería:** [`osmo/control.py`](../osmo/control.py) (`Pocket4` + CLI
`python -m osmo.control …`). Herramienta de bajo nivel: [`exploration/usb_duml.py`](../exploration/usb_duml.py).
Requiere WinUSB (Zadig) en la interface 4. Respuesta `0x00` = aceptado/aplicado; `0xee` = combo/param no soportado en el contexto;
`0xe0`/`0xe3`/`0xd9` = rechazos varios (falta payload correcto o modo).

## Patrón de los setters (del SDK, `libdjisdk_jni.so`)

Cada setter arma `dji::core::dji_cmd_base_req<attr=1, cmd_set=2, cmd_id=N, ...>`, **convierte** el
valor de la API al código de protocolo con una función `*ToProtocolType` / `GetParameterBy*`, y lo
manda por `BaseAbstraction::SendSetPack`. Es decir: `payload = [valor_protocolo(convertido), ...estado]`.

## Estado de los comandos

| función | cmd_set/id | payload | estado |
|---------|-----------|---------|--------|
| **Resolución + fps** | `0x02/0x18` | `[res, fps, s2, s3, s4]` (5 B) | ✅ **confirmado en hardware** |
| **Grabar (toggle)** | `0x02/0x02` | `[0x01]` **alterna** grabar/parar (NO es 01=start/00=stop; `[00]` se porta raro) | ✅ confirmado; ⚠️ leer estado antes de togglear |
| **Foto** | `0x02/0x01` | `[tipo]` (1 B). Requiere estar en modo Foto primero | ✅ **confirmado** (con modo Foto) |
| **Perfil de modo (video/foto/slowmo/timelapse)** | `0x02/0xe1` | `[perfil]` 1 B: **`0x01`=Video, `0x00`=SlowMotion, `0x02`=Timelapse, `0x17`=Super Foto** | ✅ **confirmado en pantalla** |
| ~~Modo de trabajo~~ | ~~`0x02/0x10`~~ | rechazado `e0` — NO es la vía en Pocket 4 (usar `0xe1`) | ❌ descartado |
| **Gimbal: velocidad** | `0x04/0x0c` | `[yaw:i16][roll:i16][pitch:i16][0x81][flag]` (deg/s×10), rcv `0x04` | ✅ **confirmado en hardware** (ejes: yaw/roll/pitch) |
| **Modo de exposición** | `0x02/0x1e` | `[modo, 0x00]` (2 B). **modo 4 = MANUAL** (habilita ISO/obturador); 1 y 3 válidos | ✅ **confirmado** |
| **ISO** | `0x02/0x2a` | `[code]` (1 B). **0x02=50**, duplica por paso (`0x07`=1600). Requiere Manual | ✅ **confirmado** (ISO 50/400 en pantalla) |
| **Obturador** | `0x02/0x28` | `[0x01, lo, hi, b16, 0,0,0]` (7 B; code u16 bit0x8000=1/n). Requiere Manual | ✅ **confirmado** (1/120, 1/500) |
| **Balance de blancos** | `0x02/0x2c` | `[0,0]`=auto; `[6, K/100]`=custom (p.ej. 4000K→`[6,0x28]`) | ✅ **confirmado** (4000K/5600K) |
| Compensación EV | `0x02/0x2e` | `[ev]` (1 B). válidos `0x07..0x19`, `0x10`=0.0 EV, 1/3 por paso. Solo FUERA de Manual | ✅ confirmado (rango); en Manual el EV es el medidor |
| Medición | `0x02/0x22` | `[metering]` (1 B); acepta 0..8 (`00`) | ✅ aceptado (mapeo de modos tentativo) |
| Tint (WB) | — | **No hay comando DUML de tint.** `WhiteBalanceTintSet` no emite trama; el wire de WB (`0x2c`) es solo `[modo, temp]`. El tint se maneja fuera de DUML (app-side). | ❌ no settable por este canal |
| Gimbal: ángulo absoluto | `0x04/0x0a` | Attitude (grados) + clamping por rango | ⏳ RE parcial (velocidad ya cubre el uso) |

Códigos ya conocidos: fps `0x01`=24 `0x03`=30 `0x06`=60; res horizontal `0x10`=4K `0x0a`=1080;
res vertical `0x6c`=3K `0x42`=otro. Los `res` dependen de la orientación física (ver PROTOCOL.md §10).

## Uso (librería)

```bash
python -m osmo.control video 4k 30          # 4K 30fps (cámara horizontal)
python -m osmo.control video 3k_vert 30     # 3K vertical 30fps (cámara vertical)
python -m osmo.control gimbal yaw 30 1.0    # pan 30°/s por 1s y frena
python -m osmo.control gimbal pitch -20 0.8 # inclina
python -m osmo.control record               # ALTERNA grabar/parar (verifica pantalla)
python -m osmo.control expmode manual       # modo Manual (habilita ISO/obturador)
python -m osmo.control iso 400              # ISO por valor
python -m osmo.control shutter 1/120        # obturador por nombre
python -m osmo.control wb 5600             # balance de blancos en Kelvin (o 'auto')
python -m osmo.control ev +1.0             # EV (solo fuera de Manual)
```

```python
from osmo.control import Pocket4
with Pocket4() as cam:
    cam.set_exposure_mode("manual"); cam.set_iso(400); cam.set_shutter("1/120")
    cam.set_white_balance(5600); cam.pan(30, 1.0)
```

Bajo nivel: `python exploration/usb_duml.py enum|setvideo|record|send …`

## Siguiente

Cada ajuste pendiente necesita: (1) su conversor de valor (del SDK), (2) a veces el modo correcto
(ISO/obturador piden exposición Manual), (3) prueba live con el oráculo `00`/`ee`. El gimbal necesita
RE del formato de ángulo/velocidad. Con eso, el repo pasa de "control de video" a "control completo".
