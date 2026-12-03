DS8 · Seguridad y ventilación en minas subterráneas
Proyecto final de Desarrollo de Software VIII, UTP · Escenario 2

El sistema simula una estación de monitoreo de una mina subterránea. Una Raspberry Pi Pico W en Wokwi lee tres sensores y controla el LED, la alarma y la compuerta de ventilación. Adafruit IO muestra las métricas y permite solicitar la apertura de la compuerta. SQLite conserva las lecturas, los eventos y los resultados de los comandos.
Estructura del proyecto
ds8-mineria-iot/
├── README.md
├── requirements.txt
├── firmware/                       # MicroPython en Wokwi
│   ├── config.py                    # Integrante 1 · Pines y parámetros
│   ├── diagram.json                 # Integrante 1 · Circuito
│   ├── sensores.py                  # Integrante 1 · Lecturas e interrupción PIR
│   ├── actuadores.py                # Integrante 2 · LED, buzzer y servomotor
│   ├── control.py                   # Integrante 2 · Estados y comandos
│   ├── main.py                      # Integrante 2 · Arranque e integración
│   ├── cola_local.py                # Integrante 3 · Registros pendientes
│   └── mqtt_cliente.py              # Integrante 4 · Comunicación de la Pico W
├── servicio/                        # Python en la computadora
│   ├── almacenamiento.py           # Integrante 3 · SQLite
│   ├── puente.py                    # Integrante 4 · MQTT y Adafruit IO
│   └── sql/
│       ├── schema.sql               # Integrante 3 · Tablas
│       └── consultas.sql            # Integrante 3 · Históricos
├── ejemplos/
│   ├── lectura.json
│   └── comando.json
└── docs/
    ├── circuito/                    # Integrante 1 · Capturas y ZIP de Wokwi
    ├── arquitectura.md              # Integrante 2 · Diagrama y reglas
    ├── flujo-datos.md                # Integrante 3 · Cola, guardado y consulta
    └── nube.md                     # Integrante 4 · Broker, dashboard y arranque

Integrante 1 · Sensores y circuito
Archivos: firmware/config.py, firmware/sensores.py y firmware/diagram.json.

Monta el circuito completo en Wokwi con los siguientes pines. En config.py se escriben como enteros, por ejemplo PIN_DHT22 = 2.
Componente	Variable	GPIO	Uso
DHT22	PIN_DHT22	GP2	Temperatura y humedad
PIR	PIN_PIR	GP3	Presencia simulada
Potenciómetro	PIN_GAS_ADC	GP26	Nivel de gas simulado
LED RGB rojo	PIN_LED_ROJO	GP6	Canal rojo
LED RGB verde	PIN_LED_VERDE	GP7	Canal verde
LED RGB azul	PIN_LED_AZUL	GP8	Canal azul
Buzzer	PIN_BUZZER	GP9	Alarma por PWM
Servomotor	PIN_SERVO	GP10	Apertura y cierre de la compuerta


Usa tierra común, un LED RGB de cátodo común y una resistencia de 220 Ω por canal. Conecta los extremos del potenciómetro a 3V3 y GND y el cursor a GP26.

Funciones que debes entregar
- iniciar_sensores() configura el DHT22, el ADC y el PIR. La interrupción del PIR actualiza presencia_actual al cambiar la señal.
- leer_sensores() devuelve un diccionario con temperatura_c, humedad_pct, presencia y gas_sim_pct. Devuelve presencia como booleano y convierte el ADC a un valor de 0 a 100 mediante round(adc.read_u16() * 100 / 65535, 1). Si falla la medición del DHT22, informa el error a main.py para que reintente en el siguiente intervalo.
Prueba independiente: muestra los cuatro campos por consola. Cambia el DHT22, activa el PIR y mueve el potenciómetro entre sus extremos. Entrega las capturas del circuito y el ZIP de Wokwi.
Integrante 2 · Control autónomo y actuadores
Archivos: firmware/control.py, firmware/actuadores.py y firmware/main.py.
Estado	Condición	LED	Buzzer	Compuerta
NORMAL	Gas < 60 % y temperatura < 35 °C	Verde	Apagado	Cerrada, salvo apertura remota activa
ALERTA	Gas ≥ 60 % o temperatura ≥ 35 °C, sin condición crítica	Amarillo	Apagado	Abierta
CRITICO	Gas ≥ 80 % o temperatura ≥ 45 °C	Rojo	Encendido	Abierta


Evalúa primero CRITICO. El amarillo se obtiene encendiendo rojo y verde. La humedad y la presencia se publican y almacenan. Los umbrales de la tabla corresponden a la simulación académica.

Funciones que debes entregar
- evaluar_estado(lectura) devuelve NORMAL, ALERTA o CRITICO.
- actualizar_lectura(lectura) conserva la última lectura válida.
- actualizar_control() aplica las reglas y el temporizador remoto. Si el estado cambia, devuelve estado_anterior, estado y motivo. En los demás ciclos devuelve None.
- aplicar_salidas(estado, compuerta_abierta) actualiza el LED, el buzzer y el servo.
- procesar_comando(comando) recibe activar_ventilacion y devuelve command_id, accion, resultado y motivo. Usa APLICADO si abre la compuerta, YA_ACTIVA si ya está abierta y RECHAZADO si la acción es desconocida. Si se repite el mismo command_id durante la sesión, devuelve el resultado previo sin volver a iniciar el temporizador.
Usa estado_actual, estado_anterior, compuerta_abierta y ventilacion_remota_hasta_ms para el estado del controlador. En main.py, inicia el control local antes de intentar conectar MQTT. Al recibir una lectura válida, actualiza el controlador y encola el registro. Encola también los eventos de cambio de estado y los resultados de los comandos. Asigna el id único, device_id y timestamp una sola vez a cada registro. Usa un reloj monotónico para los 15 segundos de ventilación remota y UTC para las marcas de tiempo.

Prueba independiente: con temperatura de 32 °C, prueba gas de 25, 65 y 83 %. Después prueba una orden de ventilación en estado NORMAL. A los 15 segundos la compuerta vuelve a seguir la regla local. Si el estado es CRITICO, debe seguir abierta.
Integrante 3 · Cola local e historial SQLite
Archivos: firmware/cola_local.py, servicio/almacenamiento.py, servicio/sql/schema.sql y servicio/sql/consultas.sql.
Función	Comportamiento esperado
encolar(tipo, registro)	Persiste el registro en el dispositivo. Usa lectura, evento o resultado_comando como tipo.
ver_pendiente()	Devuelve el primer pendiente como {"tipo": "...", "registro": {...}} o None si la cola está vacía.
confirmar(id_registro)	Retira el primer pendiente solo cuando su id coincide con el confirmado por el puente.
guardar_registro(tipo, registro)	Devuelve True después de que SQLite confirme la escritura. Un ID ya guardado también devuelve True sin crear otra fila.


Guarda la cola en pendientes.jsonl para recuperarla al reiniciar. La cola conserva los registros en orden de llegada con sus IDs y timestamps originales. Crea en SQLite las tablas lecturas, eventos y comandos_ejecutados con los campos de la sección Mensajes compartidos. Usa id como clave primaria, conserva command_id en comandos_ejecutados y agrega consultas por device_id y rango de fechas UTC, ordenadas por timestamp.

Prueba independiente: encola una lectura de ejemplo, reinicia y verifica que siga pendiente. Guárdala dos veces en SQLite y comprueba que aparece una sola fila. Confirma su id y verifica que sale de la cola.
Integrante 4 · MQTT, puente y dashboard
Archivos: firmware/mqtt_cliente.py, servicio/puente.py y docs/nube.md. Consolida las dependencias del servicio en requirements.txt.
- Usa HiveMQ Cloud como broker MQTT y Adafruit IO para el dashboard. Mantén las credenciales en la configuración local del equipo.
- Implementa conectar_mqtt(), publicar_registro(tipo, registro) y procesar_mensajes(). La Pico se suscribe a comandos y confirmaciones. procesar_mensajes() devuelve pares (tema, mensaje) con el JSON decodificado. Al reconectar, restablece las suscripciones. El procesamiento de red debe dejar que el control local siga ejecutándose.
- En puente.py, recibe cada registro, llama a guardar_registro(tipo, registro) y publica la confirmación cuando SQLite haya guardado el ID. Actualiza Adafruit IO por separado para que un fallo del dashboard no bloquee el histórico.
- Crea los feeds temperatura, humedad, presencia, gas-simulado, estado-mina, activar-ventilacion y resultado-comando. El botón de ventilación genera un comando con command_id único. El resultado que devuelva la Pico se muestra en el dashboard y se guarda en SQLite.
Prueba independiente: publica la lectura de ejemplo desde un cliente MQTT y comprueba que se vea en el dashboard. Pulsa el botón y comprueba con un suscriptor de prueba que llegue el comando JSON.
Parámetros compartidos
Estos valores van en firmware/config.py. Cualquier integrante puede usarlos desde el primer día en su prueba.
Variable	Valor
DEVICE_ID	"mina-01"
INTERVALO_LECTURA_MS	2000
INTERVALO_CONTROL_MS	100
GAS_ALERTA_PCT	60
GAS_CRITICO_PCT	80
TEMPERATURA_ALERTA_C	35
TEMPERATURA_CRITICA_C	45
ANGULO_COMPUERTA_CERRADA	0
ANGULO_COMPUERTA_ABIERTA	90
DURACION_VENTILACION_REMOTA_MS	15000


Mensajes compartidos
Los registros que genera la Pico incluyen id, device_id y timestamp. El timestamp usa UTC en formato ISO 8601, por ejemplo 2026-11-30T22:00:00Z. Los comandos se identifican mediante command_id.
Tema MQTT	Dirección	Campos específicos
ds8/mina-01/lecturas	Pico → puente	temperatura_c, humedad_pct, presencia, gas_sim_pct
ds8/mina-01/eventos	Pico → puente	estado_anterior, estado, motivo
ds8/mina-01/comandos	Puente → Pico	command_id, accion
ds8/mina-01/comandos/resultados	Pico → puente	command_id, accion, resultado, motivo
ds8/mina-01/confirmaciones	Puente → Pico	id del registro confirmado en SQLite


Lectura de prueba para control, almacenamiento y MQTT (ejemplos/lectura.json).
{
  "id": "mina-01-prueba-001",
  "device_id": "mina-01",
  "timestamp": "2026-11-30T22:00:00Z",
  "temperatura_c": 32.0,
  "humedad_pct": 68.5,
  "presencia": true,
  "gas_sim_pct": 83.0
}

Comando de prueba (ejemplos/comando.json).
{
  "command_id": "cmd-prueba-001",
  "accion": "activar_ventilacion"
}

Si una publicación queda sin confirmación, la Pico reenvía el primer pendiente con el mismo ID y timestamp. El puente confirma también los IDs que SQLite ya tiene guardados.
Integración y entrega
Etapa	Integrantes	Resultado esperado
1. Circuito y control	1 y 2	Cambiar el gas simulado activa las salidas de NORMAL, ALERTA y CRITICO.
2. Registro y nube	3 y 4	Una lectura llega a SQLite y aparece en Adafruit IO. Reenviarla conserva una sola fila.
3. Control remoto	2 y 4	El botón abre la compuerta en estado normal y el resultado aparece en el dashboard y en SQLite.
4. Recuperación	Los cuatro	Al desconectar MQTT, la alarma sigue respondiendo en Wokwi. Al reconectar, los registros llegan con sus timestamps originales.
