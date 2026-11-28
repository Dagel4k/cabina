# Control de la Osmo Pocket 4 desde la PC — mapa de comandos

Canal confirmado: **USB-C, interface 4**, host USB **`0x2a`** → cámara **`0x01`**, DUML sobre BULK.
Herramienta: [`exploration/usb_duml.py`](../exploration/usb_duml.py). Requiere WinUSB (Zadig) en la
interface 4. Respuesta `0x00` = aceptado/aplicado; `0xee` = combo/param no soportado en el contexto;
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
| Foto | `0x02/0x01` | — (necesita modo foto + payload correcto) | ⏳ pendiente (dio `e3`/`d9`) |
| Modo de trabajo (foto/video) | `0x02/0x10` | enum (el byte simple dio `e0`) | ⏳ pendiente |
| ISO | `0x02/0x2a` | `[GetISOParameterByISOType(iso)]` (1 B) + modo Manual | ⏳ RE hecho, falta probar |
| Obturador | `0x02/0x28` | valor convertido + modo Manual | ⏳ RE hecho, falta probar |
| Compensación EV | `0x02/0x2e` | valor convertido | ⏳ RE hecho, falta probar |
| Modo de exposición | `0x02/0x1e` | enum (Auto/M/…) | ⏳ pendiente |
| Balance de blancos | `0x02/0x2c` | enum/temperatura | ⏳ pendiente |
| Medición | `0x02/0x22` | enum | ⏳ pendiente |
| Gimbal: ángulo absoluto | `0x04/0x0a` | yaw/pitch/roll + ctrl (RE pendiente) | ⏳ pendiente |
| Gimbal: velocidad | `0x04/0x0c` | velocidades + ctrl | ⏳ pendiente |
| Gimbal: recenter/on-off | `0x04/0x0d` | — | ⏳ pendiente |

Códigos ya conocidos: fps `0x01`=24 `0x03`=30 `0x06`=60; res horizontal `0x10`=4K `0x0a`=1080;
res vertical `0x6c`=3K `0x42`=otro. Los `res` dependen de la orientación física (ver PROTOCOL.md §10).

## Uso

```bash
python exploration/usb_duml.py enum                 # mapa de interfaces USB
python exploration/usb_duml.py setvideo 10 03       # 4K 30fps (horizontal)
python exploration/usb_duml.py setvideo 6c 03       # 3K vertical 30fps
python exploration/usb_duml.py record               # ALTERNA grabar/parar (toggle) — verifica pantalla
python exploration/usb_duml.py send 02 2a 00        # DUML arbitrario (para probar setters)
```

## Siguiente

Cada ajuste pendiente necesita: (1) su conversor de valor (del SDK), (2) a veces el modo correcto
(ISO/obturador piden exposición Manual), (3) prueba live con el oráculo `00`/`ee`. El gimbal necesita
RE del formato de ángulo/velocidad. Con eso, el repo pasa de "control de video" a "control completo".
