# Arquitectura y reglas de control (Integrante 2)

Los umbrales son parámetros de la simulación académica y viven en `firmware/config.py`.

## Arquitectura del sistema

```mermaid
flowchart LR
    S["sensores.py\nDHT22 · PIR · ADC"] --> M["main.py\ntarea_lectura"]
    M --> C["control.py\nactualizar_control()"]
    C --> A["actuadores.py\nLED RGB · buzzer · servo"]
    M --> Q["cola_local.py"]
    C -- evento --> M
    Q --> MQ["mqtt_cliente.py"]
    MQ --> P["puente.py"]
    P --> DB[("SQLite")]
    P <--> D["Dashboard Adafruit IO"]
    MQ -- comando --> M
    M -- procesar_comando --> C
    C -- resultado --> M
```

El control local (`control.py` + `actuadores.py`) no depende de WiFi, MQTT ni de la cola.
Si la comunicación falla, las alarmas y la compuerta siguen funcionando.

## Tareas asíncronas (main.py)

| Tarea | Intervalo | Qué hace |
|---|---|---|
| `tarea_lectura` | `INTERVALO_LECTURA_MS` (2000 ms) | Lee sensores, actualiza el control y encola la lectura. |
| `tarea_control` | `INTERVALO_CONTROL_MS` (100 ms) | Reevalúa el estado, vence la apertura remota y genera eventos. |
| `tarea_comunicacion` | 200 ms | Reconecta MQTT, recibe comandos y confirmaciones, publica el pendiente de la cola. |

## Tabla de reglas

| Estado | Condición (se evalúa CRITICO primero) | LED | Buzzer | Compuerta |
|---|---|---|---|---|
| CRITICO | `gas_sim_pct >= 80` o `temperatura_c >= 45` | Rojo | Encendido | Abierta |
| ALERTA | `gas_sim_pct >= 60` o `temperatura_c >= 35` | Amarillo | Apagado | Abierta |
| NORMAL | Ninguna de las anteriores | Verde | Apagado | Cerrada, salvo apertura remota activa |

La humedad y la presencia se registran pero no generan alertas.
Cada cambio de estado genera un evento `{estado_anterior, estado, motivo}`.

## Comandos remotos

| Situación | Resultado | Efecto |
|---|---|---|
| `activar_ventilacion` con la compuerta cerrada | `APLICADO` | Abre la compuerta `DURACION_VENTILACION_REMOTA_MS` (15 s). |
| `activar_ventilacion` con la compuerta ya abierta | `YA_ACTIVA` | Sin cambios, no reinicia el tiempo. |
| `command_id` repetido | Resultado anterior | No se reaplica. |
| Acción desconocida, sin `command_id` o mal formado | `RECHAZADO` | Sin cambios. |

Al vencer la apertura remota se vuelve a aplicar la regla del estado actual:
en NORMAL la compuerta se cierra y en ALERTA o CRITICO sigue abierta.
Las reglas locales tienen prioridad durante una condición crítica.

## Registros generados por el firmware

`main.py` asigna `id`, `device_id` y `timestamp` (UTC, ISO 8601) una sola vez al crear
el registro y los conserva en los reintentos. Si el reloj aún no está sincronizado
por NTP, el registro se omite y el control local sigue funcionando.

| Tipo | Origen |
|---|---|
| `lectura` | `tarea_lectura` |
| `evento` | Cambio de estado en `control.py` |
| `resultado` | Resultado de `procesar_comando` |

## Evidencia de pruebas

Ejecutar `firmware/prueba_control.py` en Wokwi y pegar aquí las capturas o la salida de consola:

- [ ] Estados NORMAL, ALERTA y CRITICO (gas 25, 65 y 83)
- [ ] Comando `APLICADO`, repetido, `YA_ACTIVA` y `RECHAZADO`
- [ ] Vencimiento remoto en NORMAL (compuerta se cierra)
- [ ] Vencimiento remoto en CRITICO (compuerta sigue abierta)
