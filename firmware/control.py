# control.py · Integrante 2
# Reglas de seguridad locales y procesamiento de comandos remotos.
# No depende de WiFi, MQTT ni SQLite: el control local nunca debe detenerse.
import time
import config
import actuadores

NORMAL = "NORMAL"
ALERTA = "ALERTA"
CRITICO = "CRITICO"

# Resultados de comando
APLICADO = "APLICADO"
YA_ACTIVA = "YA_ACTIVA"
RECHAZADO = "RECHAZADO"

ACCION_VENTILACION = "activar_ventilacion"

# Nombres de estado acordados
estado_actual = NORMAL
estado_anterior = NORMAL
compuerta_abierta = False
ventilacion_remota_hasta_ms = None   # ticks_ms de vencimiento, None si no hay apertura remota

_ultima_lectura = None
_resultados = {}      # command_id -> resultado ya devuelto
_orden_resultados = []
_MAX_RESULTADOS = 20


def evaluar_estado(lectura):
    """Devuelve (estado, motivo). Crítico se evalúa primero.
    Solo usa temperatura_c y gas_sim_pct (humedad y presencia no generan alertas)."""
    t = lectura["temperatura_c"]
    g = lectura["gas_sim_pct"]

    if g >= config.GAS_CRITICO_PCT:
        return CRITICO, "gas_sim_pct %.1f >= %s" % (g, config.GAS_CRITICO_PCT)
    if t >= config.TEMPERATURA_CRITICA_C:
        return CRITICO, "temperatura_c %.1f >= %s" % (t, config.TEMPERATURA_CRITICA_C)
    if g >= config.GAS_ALERTA_PCT:
        return ALERTA, "gas_sim_pct %.1f >= %s" % (g, config.GAS_ALERTA_PCT)
    if t >= config.TEMPERATURA_ALERTA_C:
        return ALERTA, "temperatura_c %.1f >= %s" % (t, config.TEMPERATURA_ALERTA_C)
    return NORMAL, "valores bajo los umbrales de alerta"


def _recordar(command_id, resultado):
    _resultados[command_id] = resultado
    _orden_resultados.append(command_id)
    if len(_orden_resultados) > _MAX_RESULTADOS:
        del _resultados[_orden_resultados.pop(0)]


def procesar_comando(comando):
    """comando: {'command_id', 'accion'}.
    Devuelve {'command_id', 'accion', 'resultado', 'motivo'} (main.py agrega id, device_id, timestamp)."""
    global compuerta_abierta, ventilacion_remota_hasta_ms

    if not isinstance(comando, dict):
        return {"command_id": None, "accion": None,
                "resultado": RECHAZADO, "motivo": "comando mal formado"}

    command_id = comando.get("command_id")
    accion = comando.get("accion")

    if not command_id:
        return {"command_id": None, "accion": accion,
                "resultado": RECHAZADO, "motivo": "falta command_id"}

    # Orden repetida: devolver el resultado conocido sin reiniciar el tiempo
    if command_id in _resultados:
        return _resultados[command_id]

    if accion != ACCION_VENTILACION:
        res = {"command_id": command_id, "accion": accion,
               "resultado": RECHAZADO, "motivo": "accion no soportada"}
    elif compuerta_abierta:
        res = {"command_id": command_id, "accion": accion,
               "resultado": YA_ACTIVA,
               "motivo": "compuerta ya abierta (estado %s)" % estado_actual}
    else:
        ventilacion_remota_hasta_ms = time.ticks_add(
            time.ticks_ms(), config.DURACION_VENTILACION_REMOTA_MS)
        compuerta_abierta = True
        actuadores.aplicar_salidas(estado_actual, compuerta_abierta)
        res = {"command_id": command_id, "accion": accion,
               "resultado": APLICADO,
               "motivo": "apertura remota por %d ms" % config.DURACION_VENTILACION_REMOTA_MS}

    _recordar(command_id, res)
    return res


def actualizar_control(lectura=None):
    """Se llama cada INTERVALO_CONTROL_MS (y con cada lectura nueva).
    Devuelve un evento {'estado_anterior','estado','motivo'} si el estado cambió, o None."""
    global estado_actual, estado_anterior, compuerta_abierta
    global ventilacion_remota_hasta_ms, _ultima_lectura

    if lectura is not None:
        _ultima_lectura = lectura

    evento = None
    if _ultima_lectura is not None:
        nuevo, motivo = evaluar_estado(_ultima_lectura)
        if nuevo != estado_actual:
            estado_anterior = estado_actual
            estado_actual = nuevo
            evento = {"estado_anterior": estado_anterior,
                      "estado": estado_actual,
                      "motivo": motivo}

    # Vencimiento de la apertura remota
    if (ventilacion_remota_hasta_ms is not None and
            time.ticks_diff(time.ticks_ms(), ventilacion_remota_hasta_ms) >= 0):
        ventilacion_remota_hasta_ms = None

    # Compuerta: abierta en ALERTA/CRITICO o mientras dure la apertura remota
    compuerta_abierta = (estado_actual != NORMAL or
                         ventilacion_remota_hasta_ms is not None)

    actuadores.aplicar_salidas(estado_actual, compuerta_abierta)
    return evento
