"""Puente HiveMQ Cloud <-> SQLite <-> Adafruit IO · Integrante 4.

Flujo:
  1. Recibe lecturas, eventos y resultados de comandos de la Pico (HiveMQ).
  2. Llama a guardar_registro(tipo, registro) (servicio/almacenamiento.py).
  3. Solo si SQLite lo aceptó, publica {"id": ...} en .../confirmaciones.
  4. Aparte (otro hilo), actualiza los feeds de Adafruit IO. Si Adafruit IO
     falla, el historial y la confirmación no se ven afectados.
  5. Al pulsar el botón del dashboard, genera un command_id único y publica
     el comando "activar_ventilacion" en .../comandos (sin retención).

Ejecutar desde la raíz del proyecto:
    python -m servicio.puente

Credenciales: variables de entorno o archivo .env local (ver docs/nube.md).
"""
import json
import logging
import os
import queue
import threading
import time
import uuid

import paho.mqtt.client as mqtt
from dotenv import load_dotenv

try:
    from servicio.almacenamiento import guardar_registro
except ImportError:  # ejecutado como "python servicio/puente.py"
    from almacenamiento import guardar_registro

load_dotenv()
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("puente")


def _env(nombre, defecto=None):
    valor = os.getenv(nombre, defecto)
    if valor in (None, ""):
        raise SystemExit(
            f"Falta la variable de entorno {nombre}. Revisa tu .env (ver docs/nube.md)."
        )
    return valor


# ------------------------------------------------------------- configuración
DEVICE_ID = os.getenv("DEVICE_ID", "mina-01")
HIVEMQ_HOST = _env("HIVEMQ_HOST")
HIVEMQ_PORT = int(os.getenv("HIVEMQ_PORT", "8883"))
HIVEMQ_USER = _env("HIVEMQ_USER")
HIVEMQ_PASSWORD = _env("HIVEMQ_PASSWORD")

AIO_HOST = "io.adafruit.com"
AIO_PORT = 8883
AIO_USER = _env("ADAFRUIT_IO_USERNAME")
AIO_KEY = _env("ADAFRUIT_IO_KEY")

# El plan gratuito de Adafruit IO admite ~30 datos/min; la Pico lee cada 2 s.
INTERVALO_DASHBOARD_S = float(os.getenv("DASHBOARD_INTERVALO_S", "15"))

# ---------------------------------------------------------------- temas MQTT
BASE = f"ds8/{DEVICE_ID}"
TEMA_COMANDOS = f"{BASE}/comandos"
TEMA_CONFIRMACIONES = f"{BASE}/confirmaciones"
TIPO_POR_TEMA = {
    f"{BASE}/lecturas": "lectura",
    f"{BASE}/eventos": "evento",
    f"{BASE}/comandos/resultados": "resultado_comando",
}

FEED_BOTON = "activar-ventilacion"
# Valores que el bloque "Button" de Adafruit IO envía al pulsarse (ver nube.md).
VALORES_PULSACION = {"1", "on", "true", "activar", "activar_ventilacion"}


def feeds_de(tipo, r):
    """Traduce un registro a pares (feed, valor) del dashboard."""
    if tipo == "lectura":
        pares = [
            ("temperatura", r.get("temperatura_c")),
            ("humedad", r.get("humedad_pct")),
            ("presencia", 1 if r.get("presencia") else 0),
            ("gas-simulado", r.get("gas_sim_pct")),
        ]
    elif tipo == "evento":
        pares = [("estado-mina", r.get("estado"))]
    elif tipo == "resultado_comando":
        pares = [("resultado-comando", f"{r.get('resultado')} ({r.get('command_id')})")]
    else:
        pares = []
    return [(feed, valor) for feed, valor in pares if valor is not None]


# ----------------------------------------------------------------- dashboard
class Dashboard:
    """Adafruit IO por MQTT: publica feeds y escucha el botón.

    Corre en su propio hilo y cola para que cualquier fallo quede aislado
    del guardado en SQLite.
    """

    def __init__(self, al_pulsar):
        self.al_pulsar = al_pulsar
        self.cola = queue.Queue(maxsize=500)
        self.ultima_lectura = 0.0
        self.ultimo_boton = 0.0

        self.cliente = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=f"puente-aio-{DEVICE_ID}"
        )
        self.cliente.username_pw_set(AIO_USER, AIO_KEY)
        self.cliente.tls_set()
        self.cliente.reconnect_delay_set(1, 60)
        self.cliente.on_connect = self._on_connect
        self.cliente.on_message = self._on_message

    def _tema(self, feed):
        return f"{AIO_USER}/feeds/{feed}"

    def iniciar(self):
        self.cliente.connect_async(AIO_HOST, AIO_PORT, keepalive=60)
        self.cliente.loop_start()
        threading.Thread(target=self._trabajo, daemon=True).start()

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.error("Adafruit IO rechazó la conexión: %s", reason_code)
            return
        log.info("Adafruit IO conectado")
        client.subscribe(self._tema(FEED_BOTON), qos=0)

    def _on_message(self, client, userdata, msg):
        valor = msg.payload.decode(errors="ignore").strip().lower()
        if valor not in VALORES_PULSACION:
            return
        ahora = time.monotonic()
        if ahora - self.ultimo_boton < 1.0:  # evita dobles pulsaciones
            return
        self.ultimo_boton = ahora
        try:
            self.al_pulsar()
        except Exception:
            log.exception("Error al enviar el comando remoto")

    def encolar(self, tipo, registro):
        """Pone un registro en la cola del dashboard. Nunca bloquea."""
        if tipo == "lectura":
            ahora = time.monotonic()
            if ahora - self.ultima_lectura < INTERVALO_DASHBOARD_S:
                return
            self.ultima_lectura = ahora
        try:
            self.cola.put_nowait((tipo, registro))
        except queue.Full:
            log.warning("Cola del dashboard llena; se descarta un registro")

    def _trabajo(self):
        while True:
            tipo, registro = self.cola.get()
            try:
                for feed, valor in feeds_de(tipo, registro):
                    self.cliente.publish(self._tema(feed), str(valor), qos=0)
            except Exception:
                log.warning("No se pudo actualizar Adafruit IO", exc_info=True)


# -------------------------------------------------------------------- puente
class Puente:
    def __init__(self):
        self.entrada = queue.Queue()
        self.dashboard = Dashboard(al_pulsar=self.enviar_comando)

        self.hive = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=f"puente-{DEVICE_ID}"
        )
        self.hive.username_pw_set(HIVEMQ_USER, HIVEMQ_PASSWORD)
        self.hive.tls_set()
        self.hive.reconnect_delay_set(1, 30)
        self.hive.on_connect = self._on_connect
        self.hive.on_disconnect = self._on_disconnect
        self.hive.on_message = self._on_message

    # -- callbacks de HiveMQ (hilo de red de paho): solo encolan, no procesan
    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            log.error("HiveMQ rechazó la conexión: %s", reason_code)
            return
        log.info("HiveMQ conectado")
        # Se suscribe en cada (re)conexión porque la sesión es limpia.
        client.subscribe([(tema, 1) for tema in TIPO_POR_TEMA])

    def _on_disconnect(self, client, userdata, flags, reason_code, properties):
        log.warning("HiveMQ desconectado (%s); reintentando", reason_code)

    def _on_message(self, client, userdata, msg):
        self.entrada.put((msg.topic, msg.payload))

    # -- procesamiento (hilo principal: único que toca SQLite)
    def procesar(self, tema, payload):
        tipo = TIPO_POR_TEMA.get(tema)
        if tipo is None:
            return
        try:
            registro = json.loads(payload)
        except ValueError:
            log.warning("JSON inválido en %s; se ignora", tema)
            return
        if not isinstance(registro, dict) or not registro.get("id"):
            log.warning("Registro sin id en %s; se ignora", tema)
            return

        try:
            guardado = guardar_registro(tipo, registro)
        except Exception:
            log.exception("SQLite falló con %s; sin confirmación (la Pico reenviará)",
                          registro["id"])
            return
        if not guardado:
            log.warning("SQLite no confirmó %s; sin confirmación", registro["id"])
            return

        # Si el id ya existía, guardar_registro también devuelve True: se
        # confirma igual para que la Pico pueda retirarlo de su cola.
        self.confirmar(registro["id"])
        self.dashboard.encolar(tipo, registro)  # aislado: no afecta lo anterior

    def confirmar(self, id_registro):
        self.hive.publish(TEMA_CONFIRMACIONES, json.dumps({"id": id_registro}),
                          qos=1, retain=False)
        log.info("Confirmado %s", id_registro)

    def enviar_comando(self, accion="activar_ventilacion"):
        """Genera un command_id único y publica el comando, sin retención."""
        if not self.hive.is_connected():
            # Sin conexión no se encola: un comando viejo no debe ejecutarse luego.
            log.warning("HiveMQ sin conexión; comando descartado")
            return None
        comando = {"command_id": f"cmd-{uuid.uuid4().hex[:12]}", "accion": accion}
        self.hive.publish(TEMA_COMANDOS, json.dumps(comando), qos=1, retain=False)
        log.info("Comando enviado: %s", comando)
        return comando

    def ejecutar(self):
        self.hive.connect_async(HIVEMQ_HOST, HIVEMQ_PORT, keepalive=30)
        self.hive.loop_start()
        self.dashboard.iniciar()
        log.info("Puente en marcha (Ctrl+C para salir)")
        try:
            while True:
                try:
                    tema, payload = self.entrada.get(timeout=1)
                except queue.Empty:
                    continue
                self.procesar(tema, payload)
        except KeyboardInterrupt:
            log.info("Cerrando puente")
        finally:
            self.hive.loop_stop()
            self.hive.disconnect()
            self.dashboard.cliente.loop_stop()
            self.dashboard.cliente.disconnect()


if __name__ == "__main__":
    Puente().ejecutar()
