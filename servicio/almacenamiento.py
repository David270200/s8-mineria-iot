import sqlite3
from datetime import datetime
from math import isfinite
from pathlib import Path


# Las rutas parten de este archivo para que el puente pueda ejecutarse
# desde cualquier carpeta.
CARPETA_SERVICIO = Path(__file__).resolve().parent
RUTA_ESQUEMA = CARPETA_SERVICIO / "sql" / "schema.sql"
RUTA_BD = CARPETA_SERVICIO / "historial.sqlite3"

CAMPOS_COMUNES = ("id", "device_id", "timestamp")
CAMPOS_MEDICION = ("temperatura_c", "humedad_pct", "gas_sim_pct")

# Cada tipo del proyecto tiene una tabla y una lista fija de columnas.
TABLAS_Y_CAMPOS = {
    "lectura": (
        "lecturas",
        CAMPOS_COMUNES + CAMPOS_MEDICION + ("presencia",),
    ),
    "evento": (
        "eventos",
        CAMPOS_COMUNES + ("estado_anterior", "estado", "motivo"),
    ),
    "resultado_comando": (
        "comandos_ejecutados",
        CAMPOS_COMUNES + ("command_id", "accion", "resultado", "motivo"),
    ),
}


def inicializar_bd(ruta_bd=RUTA_BD):
    """Crea las tablas y los índices. Acepta otra ruta para las pruebas."""
    esquema = RUTA_ESQUEMA.read_text(encoding="utf-8-sig")
    conexion = sqlite3.connect(ruta_bd)

    try:
        # Tablas e índices se crean dentro de la misma transacción.
        conexion.executescript("BEGIN;\n" + esquema + "\nCOMMIT;")
    finally:
        conexion.close()


def validar_registro(tipo, registro, campos):
    """Comprueba los campos requeridos y el formato de sus valores."""
    if not isinstance(registro, dict):
        raise ValueError("El registro debe ser un diccionario")

    faltantes = [campo for campo in campos if campo not in registro]
    if faltantes:
        raise ValueError(f"Faltan campos: {', '.join(faltantes)}")

    for campo in campos:
        if campo in CAMPOS_MEDICION or campo == "presencia":
            continue
        valor = registro[campo]
        if not isinstance(valor, str) or not valor.strip():
            raise ValueError(f"{campo} debe ser un texto válido")

    # El histórico ordena por texto y usa un formato UTC fijo.
    timestamp = registro["timestamp"]
    fecha = datetime.strptime(timestamp, "%Y-%m-%dT%H:%M:%SZ")
    if fecha.isoformat(timespec="seconds") + "Z" != timestamp:
        raise ValueError("El timestamp debe usar el formato UTC del proyecto")

    if tipo == "lectura":
        validar_mediciones(registro)


def validar_mediciones(registro):
    """Comprueba el booleano de presencia y los valores de los sensores."""
    if type(registro["presencia"]) is not bool:
        raise ValueError("presencia debe ser True o False")

    for campo in CAMPOS_MEDICION:
        valor = registro[campo]
        if type(valor) not in (int, float) or not isfinite(valor):
            raise ValueError(f"{campo} debe ser un número finito")

    for campo in ("humedad_pct", "gas_sim_pct"):
        if not 0 <= registro[campo] <= 100:
            raise ValueError(f"{campo} debe estar entre 0 y 100")


def guardar_registro(tipo, registro):
    """Guarda un registro y devuelve True cuando su ID puede confirmarse."""
    if not isinstance(tipo, str) or tipo not in TABLAS_Y_CAMPOS:
        raise ValueError(f"Tipo de registro desconocido: {tipo!r}")

    tabla, campos = TABLAS_Y_CAMPOS[tipo]
    validar_registro(tipo, registro, campos)

    columnas = ", ".join(campos)
    marcadores = ", ".join("?" for campo in campos)
    valores = tuple(registro[campo] for campo in campos)

    conexion = sqlite3.connect(RUTA_BD)
    try:
        with conexion:
            # Reservamos la escritura antes de buscar el ID para proteger
            # la consulta y la inserción si dos registros llegan a la vez.
            conexion.execute("BEGIN IMMEDIATE")
            fila = conexion.execute(
                f"SELECT {columnas} FROM {tabla} WHERE id = ?",
                (registro["id"],),
            ).fetchone()

            if fila is None:
                conexion.execute(
                    f"INSERT INTO {tabla} ({columnas}) VALUES ({marcadores})",
                    valores,
                )
            elif fila != valores:
                return False

        # Al salir del bloque, SQLite ya confirmó la transacción.
        return True
    finally:
        conexion.close()