"""Cliente MQTT de la Pico W · Integrante 4.

Conecta con HiveMQ Cloud (TLS, puerto 8883), publica lecturas, eventos y
resultados de comandos, y recibe comandos y confirmaciones del puente.

Las credenciales NO van en este archivo: se leen de firmware/secretos.py
(local, fuera de Git). Ver docs/nube.md.

Funciones públicas:
    conectar_mqtt()                    -> bool
    publicar_registro(tipo, registro)  -> bool
    procesar_mensajes()                -> [(tema, mensaje_dict), ...]

Ninguna función lanza excepciones por fallos de red: si MQTT se cae, devuelven
False / lista vacía y el control local sigue funcionando.
"""
import json
import time

import network
from umqtt.simple import MQTTClient

try:
    from config import DEVICE_ID
except ImportError:  # valor acordado en "Parámetros compartidos"
    DEVICE_ID = "mina-01"

try:
    import secretos as _secretos
except ImportError:
    _secretos = None

# ---------------------------------------------------------------- temas MQTT
_BASE = "ds8/" + DEVICE_ID
TEMA_COMANDOS = _BASE + "/comandos"                 # puente -> Pico
TEMA_CONFIRMACIONES = _BASE + "/confirmaciones"     # puente -> Pico
TEMAS_PUBLICACION = {                               # Pico -> puente
    "lectura": _BASE + "/lecturas",
    "evento": _BASE + "/eventos",
    "resultado_comando": _BASE + "/comandos/resultados",
}

# ------------------------------------------------------------------ ajustes
_KEEPALIVE_S = 30
_TIMEOUT_CONEXION_S = 5
_REINTENTO_MS = 10000      # espera mínima entre intentos de reconexión
_MAX_ENTRANTES = 20        # tope de mensajes en memoria

# ------------------------------------------------------------------- estado
_cliente = None
_conectado = False
_ultimo_intento = None
_ultimo_ping = 0
_entrantes = []


def _secreto(nombre, defecto=None):
    return getattr(_secretos, nombre, defecto) if _secretos else defecto


# --------------------------------------------------------------------- WiFi
def conectar_wifi(timeout_s=15):
    """Conecta a la red WiFi. En Wokwi: SSID "Wokwi-GUEST", sin contraseña."""
    wlan = network.WLAN(network.STA_IF)
    wlan.active(True)
    if wlan.isconnected():
        return True
    wlan.connect(_secreto("WIFI_SSID", "Wokwi-GUEST"), _secreto("WIFI_PASSWORD", ""))
    inicio = time.ticks_ms()
    while not wlan.isconnected():
        if time.ticks_diff(time.ticks_ms(), inicio) > timeout_s * 1000:
            print("WiFi: sin conexión")
            return False
        time.sleep_ms(200)
    return True


def sincronizar_hora():
    """Opcional: pone el reloj en UTC por NTP (útil para los timestamps)."""
    try:
        import ntptime
        ntptime.settime()
        return True
    except Exception as e:
        print("NTP: no se pudo sincronizar:", e)
        return False


# ---------------------------------------------------------------- callbacks
def _al_recibir(tema, mensaje):
    """Decodifica el JSON y lo deja en la lista para procesar_mensajes()."""
    try:
        tema = tema.decode()
        datos = json.loads(mensaje)
    except Exception as e:
        print("MQTT: mensaje ignorado (JSON inválido):", e)
        return
    if len(_entrantes) < _MAX_ENTRANTES:
        _entrantes.append((tema, datos))


def _cerrar():
    global _cliente, _conectado
    if _cliente is not None:
        try:
            _cliente.disconnect()
        except Exception:
            pass
    _cliente = None
    _conectado = False


def _marcar_caido(error):
    print("MQTT: conexión perdida:", error)
    _cerrar()


# ----------------------------------------------------------------- conexión
def conectar_mqtt():
    """Conecta a HiveMQ Cloud y (re)establece las dos suscripciones.

    Devuelve True si quedó conectado y suscrito, False en caso contrario.
    """
    global _cliente, _conectado, _ultimo_intento, _ultimo_ping
    _ultimo_intento = time.ticks_ms()
    _cerrar()

    host = _secreto("MQTT_HOST")
    if not host:
        print("MQTT: falta MQTT_HOST en firmware/secretos.py")
        return False
    if not conectar_wifi():
        return False

    try:
        cliente = MQTTClient(
            "pico-" + DEVICE_ID,
            host,
            port=_secreto("MQTT_PORT", 8883),
            user=_secreto("MQTT_USER"),
            password=_secreto("MQTT_PASSWORD"),
            keepalive=_KEEPALIVE_S,
            ssl=True,
            ssl_params={"server_hostname": host},
        )
        cliente.set_callback(_al_recibir)
        try:
            cliente.connect(True, _TIMEOUT_CONEXION_S)
        except TypeError:  # versiones antiguas de umqtt sin parámetro timeout
            cliente.connect(True)
        cliente.subscribe(TEMA_COMANDOS, 1)
        cliente.subscribe(TEMA_CONFIRMACIONES, 1)
    except Exception as e:
        print("MQTT: no se pudo conectar:", e)
        return False

    _cliente = cliente
    _conectado = True
    _ultimo_ping = time.ticks_ms()
    print("MQTT: conectado y suscrito")
    return True


def mqtt_conectado():
    return _conectado


def _asegurar_conexion():
    """Reconecta si hace falta, sin reintentar más de una vez cada 10 s."""
    if _conectado:
        return True
    if _ultimo_intento is not None and \
            time.ticks_diff(time.ticks_ms(), _ultimo_intento) < _REINTENTO_MS:
        return False
    return conectar_mqtt()


# ---------------------------------------------------------------- publicar
def publicar_registro(tipo, registro):
    """Publica un registro ("lectura", "evento" o "resultado_comando").

    True significa que el broker recibió el mensaje (QoS 1). NO significa que
    esté guardado: eso lo confirma el puente por el tema /confirmaciones.
    """
    global _ultimo_ping
    tema = TEMAS_PUBLICACION.get(tipo)
    if tema is None:
        print("MQTT: tipo desconocido:", tipo)
        return False
    if not _asegurar_conexion():
        return False
    try:
        _cliente.publish(tema, json.dumps(registro), False, 1)  # retain=False, qos=1
        _ultimo_ping = time.ticks_ms()
        return True
    except Exception as e:
        _marcar_caido(e)
        return False


# ---------------------------------------------------------------- recibir
def procesar_mensajes():
    """Atiende la red sin bloquear y devuelve [(tema, mensaje), ...].

    `mensaje` es el JSON ya decodificado (dict). Ejemplos:
        (".../comandos",        {"command_id": "...", "accion": "..."})
        (".../confirmaciones",  {"id": "..."})
    """
    global _entrantes, _ultimo_ping
    if not _asegurar_conexion():
        return []
    try:
        for _ in range(10):  # drena lo pendiente sin esperar
            _cliente.check_msg()
        ahora = time.ticks_ms()
        if time.ticks_diff(ahora, _ultimo_ping) > _KEEPALIVE_S * 500:
            _cliente.ping()
            _ultimo_ping = ahora
    except Exception as e:
        _marcar_caido(e)
    salida = _entrantes
    _entrantes = []
    return salida
