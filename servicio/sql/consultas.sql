-- Lecturas de sensores en el período elegido.
SELECT id, device_id, timestamp, temperatura_c, humedad_pct, presencia, gas_sim_pct
FROM lecturas
WHERE device_id = :device_id AND timestamp >= :desde AND timestamp < :hasta
ORDER BY timestamp, id;

-- Cambios de estado de la mina.
SELECT id, device_id, timestamp, estado_anterior, estado, motivo
FROM eventos
WHERE device_id = :device_id AND timestamp >= :desde AND timestamp < :hasta
ORDER BY timestamp, id;

-- Resultados de las órdenes remotas.
SELECT id, device_id, timestamp, command_id, accion, resultado, motivo
FROM comandos_ejecutados
WHERE device_id = :device_id AND timestamp >= :desde AND timestamp < :hasta
ORDER BY timestamp, id;