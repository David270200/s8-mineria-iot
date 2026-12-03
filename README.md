# DS8 · Seguridad y ventilación en minas subterráneas

**Proyecto final de Desarrollo de Software VIII · UTP · Escenario 2**

El proyecto simula una estación de monitoreo de una mina subterránea. Una Raspberry Pi Pico W en Wokwi mide temperatura, humedad, presencia y un nivel de gas simulado. Según las lecturas, el sistema cambia el LED de estado, activa la alarma y abre una compuerta de ventilación. Adafruit IO muestra las métricas y permite solicitar la apertura remota de la compuerta. SQLite guarda el historial.

## Estructura del proyecto

```text
ds8-mineria-iot/
├── README.md
├── requirements.txt
├── firmware/
│   ├── config.py                    # Integrante 1
│   ├── diagram.json                 # Integrante 1
│   ├── sensores.py                  # Integrante 1
│   ├── actuadores.py                # Integrante 2
│   ├── control.py                   # Integrante 2
│   ├── main.py                      # Integrante 2
│   ├── cola_local.py                # Integrante 3
│   └── mqtt_cliente.py              # Integrante 4
├── servicio/
│   ├── almacenamiento.py           # Integrante 3
│   ├── puente.py                    # Integrante 4
│   └── sql/
│       ├── schema.sql               # Integrante 3
│       └── consultas.sql            # Integrante 3
├── ejemplos/
│   ├── lectura.json
│   └── comando.json
└── docs/
    ├── circuito/                    # Integrante 1 · Capturas y ZIP
    ├── arquitectura.md              # Integrante 2 · Reglas y diagrama
    ├── flujo-datos.md                # Integrante 3 · Cola e históricos
    └── nube.md                     # Integrante 4 · MQTT y dashboard
```

## Integrante 1 · Sensores y circuito

**Archivos:** `firmware/config.py`, `firmware/diagram.json` y `firmware/sensores.py`.

Monta la Pico W con los tres sensores y los tres actuadores en Wokwi. La lógica de los actuadores la implementa el integrante 2. Define los pines en `config.py` como enteros.

| Componente | Variable | GPIO | Función |
|---|---|---:|---|
| DHT22 | `PIN_DHT22` | `2` | Mide temperatura y humedad. |
| PIR | `PIN_PIR` | `3` | Detecta presencia simulada. |
| Potenciómetro | `PIN_GAS_ADC` | `26` | Simula el nivel de gas. |
| Canal rojo del LED RGB | `PIN_LED_ROJO` | `6` | Señal de estado. |
| Canal verde del LED RGB | `PIN_LED_VERDE` | `7` | Señal de estado. |
| Canal azul del LED RGB | `PIN_LED_AZUL` | `8` | Señal de arranque. |
| Buzzer | `PIN_BUZZER` | `9` | Alarma por PWM. |
| Servomotor | `PIN_SERVO` | `10` | Simula la compuerta de ventilación. |

Usa tierra común y un LED RGB de cátodo común con una resistencia de 220 Ω por canal. Conecta los extremos del potenciómetro a 3V3 y GND y su cursor a GP26.

**Funciones**

- `iniciar_sensores()` configura el DHT22, el ADC y el PIR. Inicializa `presencia_actual` con el estado del pin y actualízala mediante una interrupción en ambos flancos del PIR.
- `leer_sensores()` devuelve un diccionario con `temperatura_c`, `humedad_pct`, `presencia` y `gas_sim_pct`. `presencia` es un booleano. Calcula `gas_sim_pct` con `round(adc.read_u16() * 100 / 65535, 1)`. Si falla el DHT22, informa el error a `main.py` para reintentar en la siguiente lectura.

**Prueba:** imprime los cuatro campos en Wokwi, cambia los valores del DHT22, activa y desactiva el PIR y mueve el potenciómetro de extremo a extremo. Entrega las capturas y el ZIP del circuito.

## Integrante 2 · Control y actuadores

**Archivos:** `firmware/control.py`, `firmware/actuadores.py` y `firmware/main.py`.

| Estado | Condición | LED | Buzzer | Compuerta |
|---|---|---|---|---|
| `CRITICO` | Gas ≥ 80 % **o** temperatura ≥ 45 °C | Rojo | Encendido | Abierta |
| `ALERTA` | Gas ≥ 60 % **o** temperatura ≥ 35 °C, sin condición crítica | Amarillo | Apagado | Abierta |
| `NORMAL` | Gas < 60 % **y** temperatura < 35 °C | Verde | Apagado | Cerrada, salvo apertura remota activa |

Evalúa primero `CRITICO`. Para amarillo, enciende los canales rojo y verde. La humedad y la presencia se guardan y se muestran en el dashboard. Los umbrales son valores de la simulación académica.

**Funciones**

- `evaluar_estado(lectura)` devuelve `NORMAL`, `ALERTA` o `CRITICO`.
- `actualizar_lectura(lectura)` guarda la última lectura válida para el controlador.
- `actualizar_control()` evalúa la última lectura y el temporizador remoto. Devuelve `None` si el estado se mantiene. Cuando cambia, devuelve `estado_anterior`, `estado` y `motivo`.
- `aplicar_salidas(estado, compuerta_abierta)` actualiza el LED, el buzzer y el servo.
- `procesar_comando(comando)` devuelve `command_id`, `accion`, `resultado` y `motivo`. Si recibe `activar_ventilacion` y la compuerta está cerrada, abre por 15 segundos y devuelve `APLICADO`. Si ya está abierta, devuelve `YA_ACTIVA`. Si la acción es desconocida, devuelve `RECHAZADO`. Durante la sesión, un `command_id` repetido devuelve el resultado previo sin reiniciar el temporizador.

Usa `estado_actual`, `estado_anterior`, `compuerta_abierta` y `ventilacion_remota_hasta_ms`. En `main.py`, inicia el control local antes de conectar MQTT. Lee los sensores cada 2 segundos y evalúa el control cada 100 ms con una tarea asíncrona. Antes de la primera lectura válida, usa LED azul, buzzer apagado y compuerta cerrada.

`main.py` agrega `id`, `device_id` y `timestamp` a las lecturas, eventos y resultados que encola. Asigna estos valores una sola vez. Usa UTC para las marcas de tiempo y un reloj monotónico para el plazo de apertura remota. Si falla una lectura, conserva la última válida para el control. Si se pierde MQTT, el control local sigue funcionando.

**Prueba:** con temperatura de 32 °C, inyecta `gas_sim_pct` de `25`, `65` y `83`. Después envía el comando de ejemplo en `NORMAL`. La compuerta debe abrirse por 15 segundos y volver a aplicar la regla local. Si el sistema pasa a `CRITICO`, la compuerta sigue abierta al vencer el plazo.

## Integrante 3 · Cola local y SQLite

**Archivos:** `firmware/cola_local.py`, `servicio/almacenamiento.py`, `servicio/sql/schema.sql` y `servicio/sql/consultas.sql`.

| Función | Qué debe hacer |
|---|---|
| `encolar(tipo, registro)` | Persiste el registro en la Pico. Los tipos son `lectura`, `evento` y `resultado_comando`. |
| `ver_pendiente()` | Devuelve el primer pendiente como `{"tipo": "...", "registro": {...}}` o `None` si la cola está vacía. |
| `confirmar(id_registro)` | Retira el primer pendiente cuando su `id` coincide con el que confirmó el puente. |
| `guardar_registro(tipo, registro)` | Devuelve `True` después de confirmar la escritura en SQLite. Si el ID ya existe, devuelve `True` y conserva una sola fila. |

Guarda la cola en `pendientes.jsonl` y recupérala al reiniciar. Mantén el orden de llegada y conserva el ID y timestamp originales. Crea las tablas `lecturas`, `eventos` y `comandos_ejecutados` con los campos de la sección **Mensajes compartidos**. Usa `id` como clave primaria y conserva `command_id` en `comandos_ejecutados`. Agrega una consulta por tabla que filtre por `device_id` y rango de fechas UTC y ordene por `timestamp`.

**Prueba:** encola la lectura de ejemplo, reinicia y verifica que siga pendiente. Envía la misma lectura dos veces a SQLite y verifica que quede una sola fila. Confirma el `id` y comprueba que la lectura sale de la cola.

## Integrante 4 · MQTT y dashboard

**Archivos:** `firmware/mqtt_cliente.py`, `servicio/puente.py` y `docs/nube.md`. Consolida las dependencias en `requirements.txt`.

- Usa **HiveMQ Cloud** como broker MQTT y **Adafruit IO** como dashboard. Configura las credenciales de forma local.
- Implementa `conectar_mqtt()`, `publicar_registro(tipo, registro)` y `procesar_mensajes()`. La Pico se suscribe a comandos y confirmaciones. `procesar_mensajes()` devuelve una lista de pares `(tema, mensaje)` con el JSON decodificado. Al reconectar, restablece ambas suscripciones.
- En `puente.py`, recibe cada registro, llama a `guardar_registro(tipo, registro)` y publica la confirmación después de que SQLite acepte el guardado. La actualización del dashboard se ejecuta por separado para que un fallo de Adafruit IO no impida guardar el historial.
- Crea los feeds `temperatura`, `humedad`, `presencia`, `gas-simulado`, `estado-mina`, `activar-ventilacion` y `resultado-comando`. Al pulsar el botón, genera un `command_id` único y envía `activar_ventilacion` por MQTT. Publica el resultado que devuelva la Pico y guárdalo en SQLite. Envía los comandos sin retención.

**Prueba:** publica la lectura de ejemplo desde un cliente MQTT y verifica que aparezca en Adafruit IO. Pulsa el botón y comprueba con un suscriptor de prueba que llegue el comando con los campos acordados.

## Parámetros compartidos

El integrante 1 deja estos valores en `firmware/config.py`. Los demás pueden usarlos en sus pruebas desde el primer día.

| Variable | Valor |
|---|---:|
| `DEVICE_ID` | `"mina-01"` |
| `INTERVALO_LECTURA_MS` | `2000` |
| `INTERVALO_CONTROL_MS` | `100` |
| `GAS_ALERTA_PCT` | `60` |
| `GAS_CRITICO_PCT` | `80` |
| `TEMPERATURA_ALERTA_C` | `35` |
| `TEMPERATURA_CRITICA_C` | `45` |
| `ANGULO_COMPUERTA_CERRADA` | `0` |
| `ANGULO_COMPUERTA_ABIERTA` | `90` |
| `DURACION_VENTILACION_REMOTA_MS` | `15000` |

## Mensajes compartidos

Cada lectura, evento y resultado generado por la Pico incluye `id`, `device_id` y `timestamp`. Usa UTC en formato ISO 8601, por ejemplo `2026-11-30T22:00:00Z`.

| Tema MQTT | Dirección | Campos específicos |
|---|---|---|
| `ds8/mina-01/lecturas` | Pico → puente | `temperatura_c`, `humedad_pct`, `presencia`, `gas_sim_pct` |
| `ds8/mina-01/eventos` | Pico → puente | `estado_anterior`, `estado`, `motivo` |
| `ds8/mina-01/comandos` | Puente → Pico | `command_id`, `accion` |
| `ds8/mina-01/comandos/resultados` | Pico → puente | `command_id`, `accion`, `resultado`, `motivo` |
| `ds8/mina-01/confirmaciones` | Puente → Pico | `id` del registro confirmado en SQLite |

**Lectura de prueba · `ejemplos/lectura.json`**

```json
{
  "id": "mina-01-prueba-001",
  "device_id": "mina-01",
  "timestamp": "2026-11-30T22:00:00Z",
  "temperatura_c": 32.0,
  "humedad_pct": 68.5,
  "presencia": true,
  "gas_sim_pct": 83.0
}
```

**Comando de prueba · `ejemplos/comando.json`**

```json
{
  "command_id": "cmd-prueba-001",
  "accion": "activar_ventilacion"
}
```

**Confirmación de prueba**

```json
{
  "id": "mina-01-prueba-001"
}
```

Si queda una publicación sin confirmar, la Pico reenvía el primer pendiente con el mismo ID y timestamp. El puente también confirma los IDs que SQLite ya tiene guardados.

## Integración final

| Etapa | Quién conecta | Prueba que debe pasar |
|---|---|---|
| **1. Circuito y control** | Integrantes 1 y 2 | El potenciómetro activa los tres estados y sus respectivas salidas en Wokwi. |
| **2. Datos e historial** | Integrantes 3 y 4 | Una lectura llega a SQLite y aparece en Adafruit IO. Si se reenvía, queda una sola fila. |
| **3. Comando remoto** | Integrantes 2 y 4 | El botón abre la compuerta en estado normal. El resultado se muestra en el dashboard y queda registrado en SQLite. |
| **4. Desconexión y recuperación** | Los cuatro | Se corta MQTT, la alarma sigue funcionando y, al reconectar, llegan los pendientes con sus timestamps originales. |

## Entrega y sustentación

- **Integrante 1:** circuito, capturas y ZIP de Wokwi. Durante la demo cambia las lecturas de los sensores.
- **Integrante 2:** reglas de control y diagrama de arquitectura. Durante la demo explica la respuesta de la alarma y la compuerta.
- **Integrante 3:** scripts SQL y diagrama de flujo de datos. Durante la demo muestra el histórico y la recuperación de un registro pendiente.
- **Integrante 4:** configuración de MQTT y Adafruit IO. Durante la demo ejecuta el comando remoto y muestra su resultado.

La entrega conjunta en GitHub y Teams incluye el código, el README, `requirements.txt` con dependencias y aportes, scripts SQL, diagramas, configuración de nube, capturas y ZIP de Wokwi.
