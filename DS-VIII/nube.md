# Nube · MQTT y dashboard (Integrante 4)

Este documento describe cómo se configuran **HiveMQ Cloud** (broker MQTT) y **Adafruit IO** (dashboard), y cómo se conectan con la Pico W y con SQLite.

## Arquitectura

```
Pico W (Wokwi)                 PC / servidor                       Nube
┌──────────────┐  lecturas    ┌──────────────┐  guardar_registro  ┌────────┐
│ mqtt_cliente │ ───────────► │              │ ─────────────────► │ SQLite │
│              │  eventos     │  puente.py   │                    └────────┘
│              │  resultados  │              │ ── feeds ────────► Adafruit IO
│              │ ◄─────────── │              │ ◄── botón ───────  (dashboard)
└──────────────┘ comandos /   └──────────────┘
        ▲        confirmaciones      ▲
        └──────── HiveMQ Cloud ──────┘
```

1. La Pico publica cada registro en HiveMQ Cloud.
2. El puente lo guarda con `guardar_registro(tipo, registro)`.
3. **Solo después** de que SQLite lo acepta, el puente publica la confirmación `{"id": ...}`.
4. En un hilo aparte, el puente actualiza los feeds de Adafruit IO. Si Adafruit IO falla, el historial y la confirmación no se ven afectados.
5. Al pulsar el botón del dashboard, el puente genera un `command_id` único y publica el comando. La Pico responde con un resultado que el puente guarda en SQLite y muestra en el dashboard.

## Temas MQTT

| Tema | Dirección | Contenido | Tipo en SQLite |
|---|---|---|---|
| `ds8/mina-01/lecturas` | Pico → puente | `temperatura_c`, `humedad_pct`, `presencia`, `gas_sim_pct` | `lectura` |
| `ds8/mina-01/eventos` | Pico → puente | `estado_anterior`, `estado`, `motivo` | `evento` |
| `ds8/mina-01/comandos` | Puente → Pico | `command_id`, `accion` | — |
| `ds8/mina-01/comandos/resultados` | Pico → puente | `command_id`, `accion`, `resultado`, `motivo` | `resultado_comando` |
| `ds8/mina-01/confirmaciones` | Puente → Pico | `id` del registro guardado | — |

Todos los registros de la Pico incluyen `id`, `device_id` y `timestamp` (UTC, ISO 8601). Calidad de servicio: **QoS 1** en todo. Los comandos se envían **sin retención** (`retain=False`) para que un comando viejo no se ejecute al reconectar.

La Pico se suscribe a `comandos` y `confirmaciones`; el puente, a `lecturas`, `eventos` y `comandos/resultados`. Ambos restablecen sus suscripciones en cada reconexión.

## 1. HiveMQ Cloud

1. Crea una cuenta en <https://www.hivemq.com/mqtt-cloud-broker/> y un clúster **Serverless** (gratuito).
2. En **Access Management** crea credenciales (usuario y contraseña) con permiso de *Publish and Subscribe*.
3. Anota el **hostname** del clúster (algo como `abc123.s1.eu.hivemq.cloud`). El puerto MQTT con TLS es **8883**.
4. (Opcional) Usa el **Web Client** del clúster para probar publicaciones y suscripciones.

## 2. Adafruit IO

1. Crea una cuenta en <https://io.adafruit.com> y copia tu **usuario** y tu **AIO Key** (icono de llave).
2. Crea estos siete feeds. La **clave del feed** debe coincidir exactamente:

| Feed | Dato | Bloque sugerido en el dashboard |
|---|---|---|
| `temperatura` | °C | Line Chart / Gauge |
| `humedad` | % | Line Chart / Gauge |
| `presencia` | 1 = hay presencia, 0 = no | Indicator |
| `gas-simulado` | % | Line Chart / Gauge |
| `estado-mina` | `NORMAL`, `ALERTA` o `CRITICO` | Text |
| `activar-ventilacion` | pulsación del botón | **Momentary Button** (*Button Value* = `1`, *Release Value* vacío) |
| `resultado-comando` | `APLICADO (cmd-...)`, `YA_ACTIVA (...)` o `RECHAZADO (...)` | Text |

3. Crea un dashboard y añade los bloques anteriores enlazados a cada feed.

> **Límite de velocidad:** el plan gratuito admite unos 30 datos por minuto. La Pico lee cada 2 s, así que el puente envía lecturas al dashboard como máximo cada `DASHBOARD_INTERVALO_S` segundos (15 por defecto → 16 datos/min). El historial en SQLite sí guarda todas las lecturas. Los eventos de estado y resultados de comandos se envían siempre.

## 3. Credenciales (solo locales)

**Nunca** subas credenciales a GitHub. Añade esto a `.gitignore`:

```
.env
firmware/secretos.py
```

### Puente (PC): archivo `.env` en la raíz del proyecto

```
HIVEMQ_HOST=abc123.s1.eu.hivemq.cloud
HIVEMQ_PORT=8883
HIVEMQ_USER=tu_usuario
HIVEMQ_PASSWORD=tu_contraseña
ADAFRUIT_IO_USERNAME=tu_usuario_aio
ADAFRUIT_IO_KEY=tu_aio_key
DEVICE_ID=mina-01
DASHBOARD_INTERVALO_S=15
```

### Pico (Wokwi): archivo `firmware/secretos.py`

```python
WIFI_SSID = "Wokwi-GUEST"
WIFI_PASSWORD = ""
MQTT_HOST = "abc123.s1.eu.hivemq.cloud"
MQTT_PORT = 8883
MQTT_USER = "tu_usuario"
MQTT_PASSWORD = "tu_contraseña"
```

Como Wokwi no guarda archivos fuera del proyecto, crea `secretos.py` en tu copia local del proyecto Wokwi y **no lo incluyas en el ZIP que se entrega** (o entrégalo con valores de ejemplo).

## 4. Dependencias

```bash
pip install -r requirements.txt
```

Para el puente se necesitan `paho-mqtt` (2.x) y `python-dotenv`. En la Pico se usa `umqtt.simple` (MicroPython): en Wokwi agrégalo en `libraries.txt`, o instálalo con `mip.install("umqtt.simple")`.

## 5. Ejecución

```bash
# Desde la raíz del proyecto
python -m servicio.puente
```

El puente debe estar corriendo antes de iniciar la simulación en Wokwi, o los registros quedarán pendientes en la cola de la Pico hasta que él conecte (que es justo el comportamiento esperado).

## 6. Cómo en `main.py` se usa el cliente (guía para Integrantes 2 y 3)

```python
from mqtt_cliente import conectar_mqtt, publicar_registro, procesar_mensajes
import cola_local

conectar_mqtt()   # después de iniciar el control local

# En la tarea de comunicaciones:
pendiente = cola_local.ver_pendiente()
if pendiente:
    publicar_registro(pendiente["tipo"], pendiente["registro"])

for tema, mensaje in procesar_mensajes():
    if tema.endswith("/confirmaciones"):
        cola_local.confirmar(mensaje["id"])
    elif tema.endswith("/comandos"):
        resultado = procesar_comando(mensaje)   # Integrante 2
        cola_local.encolar("resultado_comando", resultado)
```

- `publicar_registro` devuelve `True` cuando el broker recibió el mensaje, **no** cuando SQLite lo guardó. El registro solo sale de la cola con `confirmar(id)` al llegar la confirmación.
- Si MQTT está caído, las funciones devuelven `False` o una lista vacía y reintentan cada 10 s. El control local no se interrumpe.

## 7. Pruebas

**Lectura de prueba → Adafruit IO** (usa `mosquitto_pub`, o el Web Client de HiveMQ):

```bash
mosquitto_pub -h $HIVEMQ_HOST -p 8883 -u $HIVEMQ_USER -P $HIVEMQ_PASSWORD \
  --capath /etc/ssl/certs -q 1 -t ds8/mina-01/lecturas -f ejemplos/lectura.json
```

Verifica que: (a) el puente registra `Confirmado mina-01-prueba-001`, (b) aparece una fila en `lecturas`, (c) los feeds de Adafruit IO se actualizan, y (d) si repites el comando, sigue habiendo una sola fila y se vuelve a confirmar.

**Comando remoto → suscriptor de prueba:**

```bash
mosquitto_sub -h $HIVEMQ_HOST -p 8883 -u $HIVEMQ_USER -P $HIVEMQ_PASSWORD \
  --capath /etc/ssl/certs -t "ds8/mina-01/#" -v
```

Pulsa el botón del dashboard: debe llegar a `ds8/mina-01/comandos` un JSON con `command_id` nuevo (por ejemplo `cmd-3f9a1c2b7d04`) y `"accion": "activar_ventilacion"`. Al volver a pulsar, el `command_id` es distinto.

**Comando completo con la Pico:** con el estado en `NORMAL`, pulsa el botón. La compuerta se abre 15 s, el feed `resultado-comando` muestra `APLICADO (cmd-...)` y el resultado queda en `comandos_ejecutados`.

**Desconexión:** detén el puente (o corta MQTT), deja que la Pico acumule lecturas y vuelve a iniciarlo. Los pendientes deben llegar con sus `id` y `timestamp` originales y confirmarse uno a uno.

## 8. Problemas frecuentes

| Síntoma | Causa probable |
|---|---|
| `Falta la variable de entorno ...` | No existe `.env` o falta una variable. |
| HiveMQ rechaza la conexión (`Not authorized`) | Usuario/contraseña incorrectos o sin permiso de publicar/suscribir. |
| La Pico no conecta | Revisa `secretos.py`, el puerto 8883 y que `umqtt.simple` esté disponible. |
| Adafruit IO no muestra datos | La clave del feed no coincide, o se superó el límite de 30 datos/min. |
| El botón no genera comandos | El *Button Value* no es `1`, o el feed `activar-ventilacion` no existe. |
| El mismo comando llega dos veces | Dos instancias del puente corriendo a la vez. |
