# main.py · Integrante 2
# Arranca tareas, crea registros (id + timestamp) y conecta los módulos.
# El control local corre aunque falle WiFi/MQTT/cola.
import time
import os
import ubinascii
import uasyncio as asyncio

import config
import sensores
import actuadores
import control
import cola_local
import mqtt_cliente

REINTENTO_PUBLICACION_MS = 5000

# Tipos de registro (acordar con integrantes 3 y 4)
T_LECTURA = "lectura"
T_EVENTO = "evento"
T_RESULTADO = "resultado"

_envio_id = None      # id del registro publicado esperando confirmación
_envio_t = 0
_contador = 0


# ---------- reloj y registros ----------
def reloj_ok():
    return time.gmtime()[0] >= 2026   # NTP ya sincronizó


def sincronizar_reloj():
    try:
        import ntptime
        ntptime.settime()
    except Exception as e:
        print("NTP fallo:", e)
    return reloj_ok()


def timestamp_utc():
    t = time.gmtime()
    return "%04d-%02d-%02dT%02d:%02d:%02dZ" % t[:6]


def nuevo_id(prefijo):
    """Único aunque la Pico se reinicie: timestamp + contador + 2 bytes aleatorios."""
    global _contador
    _contador += 1
    ts = timestamp_utc().replace("-", "").replace(":", "")
    azar = ubinascii.hexlify(os.urandom(2)).decode()
    return "%s-%s-%s-%d-%s" % (config.DEVICE_ID, prefijo, ts, _contador, azar)


def crear_registro(prefijo, datos):
    """Agrega id, device_id y timestamp UNA sola vez. Devuelve None si el reloj no está listo."""
    if not reloj_ok():
        return None
    reg = {"id": nuevo_id(prefijo),
           "device_id": config.DEVICE_ID,
           "timestamp": timestamp_utc()}
    reg.update(datos)
    return reg


def registrar(tipo, datos):
    reg = crear_registro(tipo, datos)
    if reg is None:
        print("reloj sin sincronizar, registro omitido:", tipo)
        return
    try:
        cola_local.encolar(tipo, reg)
    except Exception as e:
        print("cola fallo:", e)


# ---------- tareas ----------
async def tarea_lectura():
    while True:
        try:
            lectura = sensores.leer_sensores()
            evento = control.actualizar_control(lectura)   # reacciona de inmediato
            registrar(T_LECTURA, lectura)
            if evento:
                registrar(T_EVENTO, evento)
        except Exception as e:
            print("lectura fallo:", e)
        await asyncio.sleep_ms(config.INTERVALO_LECTURA_MS)


async def tarea_control():
    while True:
        try:
            evento = control.actualizar_control()
            if evento:
                registrar(T_EVENTO, evento)
        except Exception as e:
            print("control fallo:", e)
        await asyncio.sleep_ms(config.INTERVALO_CONTROL_MS)


def manejar_comando(comando):
    resultado = control.procesar_comando(comando)
    registrar(T_RESULTADO, resultado)


def manejar_confirmacion(dato):
    global _envio_id
    id_reg = dato.get("id") if isinstance(dato, dict) else dato
    try:
        cola_local.confirmar(id_reg)
    except Exception as e:
        print("confirmar fallo:", e)
    if id_reg == _envio_id:
        _envio_id = None


def enviar_pendiente():
    global _envio_id, _envio_t
    item = cola_local.ver_pendiente()
    if item is None:
        return
    reg = item["registro"]
    ahora = time.ticks_ms()
    if reg["id"] != _envio_id or time.ticks_diff(ahora, _envio_t) >= REINTENTO_PUBLICACION_MS:
        mqtt_cliente.publicar_registro(item["tipo"], reg)   # mismo id y timestamp en reintentos
        _envio_id = reg["id"]
        _envio_t = ahora


async def tarea_comunicacion():
    conectado = False
    while True:
        try:
            if not conectado:
                conectado = bool(mqtt_cliente.conectar_mqtt())
            if conectado and not reloj_ok():
                sincronizar_reloj()
            if conectado:
                for tipo, dato in mqtt_cliente.procesar_mensajes():
                    if tipo == "comando":
                        manejar_comando(dato)
                    elif tipo == "confirmacion":
                        manejar_confirmacion(dato)
                enviar_pendiente()
        except Exception as e:
            print("comunicacion fallo:", e)
            conectado = False
        await asyncio.sleep_ms(200)


async def principal():
    sensores.iniciar_sensores()
    actuadores.iniciar_actuadores()
    control.actualizar_control()   # salidas iniciales (NORMAL)
    asyncio.create_task(tarea_control())
    asyncio.create_task(tarea_lectura())
    asyncio.create_task(tarea_comunicacion())
    while True:
        await asyncio.sleep(3600)


asyncio.run(principal())
