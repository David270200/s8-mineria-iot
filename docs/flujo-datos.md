# Flujo de datos y recuperación de pendientes

## Recorrido de un registro

`main.py` asigna a cada lectura, evento o resultado de comando un `id`,
un `device_id` y un `timestamp` UTC. La Pico conserva esos valores cuando
reenvía un registro.

```mermaid
flowchart TD
    A["Pico genera el registro"] --> B["Cola local guarda el pendiente"]
    B --> C["Puente recibe el registro por MQTT"]
    C --> D{"¿SQLite guardó el registro o ya tiene una copia idéntica?"}
    D -->|Sí| E["Puente confirma el ID por MQTT"]
    D -->|Error o conflicto| F["El registro sigue pendiente"]
    E --> G{"¿El ID coincide con el primer pendiente?"}
    G -->|Sí| H["La Pico retira el primer pendiente"]
    G -->|No| F
```

Si se pierde la confirmación después de guardar en SQLite, la Pico vuelve
a enviar el mismo registro. SQLite conserva una sola fila y el puente
puede volver a confirmar ese ID. Si llega el mismo ID con datos distintos,
`guardar_registro` devuelve `False` y conserva la fila original.

## Históricos

SQLite guarda los registros en `lecturas`, `eventos` y
`comandos_ejecutados`. En cada tabla, `id` identifica el registro. En
`comandos_ejecutados`, `command_id` lo relaciona con la orden remota.

Las consultas de `servicio/sql/consultas.sql` filtran por dispositivo y
rango UTC. Incluyen el inicio y excluyen el cierre del rango. Así, un
registro de medianoche aparece en un solo día al consultar días consecutivos.

## Pruebas realizadas

| Entorno | Prueba | Resultado |
| --- | --- | --- |
| Thonny y SQLite | Cerrar y volver a abrir la base | La lectura conservó el ID, la hora y la temperatura. |
| Thonny y SQLite | Reenviar un registro idéntico y luego cambiar sus datos con el mismo ID | El reenvío devolvió `True`, el conflicto devolvió `False` y quedó una sola fila. |
| Thonny | Leer una cola con una línea JSON truncada | Se mostró un aviso y se recuperó el registro válido que llegó después. |
| Wokwi con MicroPython | Ejecutar `machine.soft_reset()` | Se recuperó `pico-001` con su hora `2026-11-30T22:00:00Z`. |
| Wokwi con MicroPython | Confirmar `pico-001` con `pico-002` en espera | La confirmación devolvió `True` y `pico-002` quedó al frente. |

## Verificación pendiente con el equipo

La prueba de Wokwi comprobó la recuperación tras un reinicio suave dentro
de la misma simulación. Al iniciar una nueva ejecución con el botón
verde, la cola apareció vacía.

Falta conectar la Pico y el puente MQTT del equipo para probar la
desconexión y el reenvío de extremo a extremo. La prueba debe comprobar
que el puente confirma después del guardado en SQLite, que el histórico
mantiene una sola fila y que un fallo de Adafruit IO permite seguir
guardando registros.