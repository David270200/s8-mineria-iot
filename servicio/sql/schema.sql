CREATE TABLE IF NOT EXISTS lecturas (
    id            TEXT NOT NULL PRIMARY KEY,
    device_id     TEXT NOT NULL,
    timestamp     TEXT NOT NULL,
    temperatura_c REAL NOT NULL,
    humedad_pct   REAL NOT NULL CHECK (humedad_pct BETWEEN 0 AND 100),
    presencia     INTEGER NOT NULL CHECK (presencia IN (0, 1)),
    gas_sim_pct   REAL NOT NULL CHECK (gas_sim_pct BETWEEN 0 AND 100)
);

CREATE TABLE IF NOT EXISTS eventos (
    id              TEXT NOT NULL PRIMARY KEY,
    device_id       TEXT NOT NULL,
    timestamp       TEXT NOT NULL,
    estado_anterior TEXT NOT NULL,
    estado          TEXT NOT NULL CHECK (estado IN ('NORMAL', 'ALERTA', 'CRITICO')),
    motivo          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS comandos_ejecutados (
    id         TEXT NOT NULL PRIMARY KEY,
    device_id  TEXT NOT NULL,
    timestamp  TEXT NOT NULL,
    command_id TEXT NOT NULL,
    accion     TEXT NOT NULL,
    resultado  TEXT NOT NULL CHECK (resultado IN ('APLICADO', 'YA_ACTIVA', 'RECHAZADO')),
    motivo     TEXT NOT NULL
);

-- Los históricos se consultan por dispositivo y rango de tiempo.
CREATE INDEX IF NOT EXISTS idx_lecturas_dispositivo_fecha
    ON lecturas (device_id, timestamp);

CREATE INDEX IF NOT EXISTS idx_eventos_dispositivo_fecha
    ON eventos (device_id, timestamp);

CREATE INDEX IF NOT EXISTS idx_comandos_dispositivo_fecha
    ON comandos_ejecutados (device_id, timestamp);