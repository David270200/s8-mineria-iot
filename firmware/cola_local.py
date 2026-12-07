import errno
import json
import os


RUTA_COLA = "pendientes.jsonl"
TIPOS_VALIDOS = ("lectura", "evento", "resultado_comando")


def _tiene_id(registro):
    """Comprueba que el registro tenga un ID que pueda confirmarse."""
    if not isinstance(registro, dict):
        return False
    identificador = registro.get("id")
    return isinstance(identificador, str) and bool(identificador.strip())


def _abrir_cola():
    """Abre la cola para leer. Un archivo ausente equivale a una cola vacía."""
    try:
        return open(RUTA_COLA, "rb")
    except OSError as error:
        if error.args and error.args[0] == errno.ENOENT:
            return None
        raise


def _escribir(archivo, datos):
    """Detecta si se escribió solo parte del contenido."""
    if archivo.write(datos) != len(datos):
        raise OSError("Escritura incompleta en la cola local")


def _sincronizar():
    """Solicita escritura al almacenamiento si el entorno la ofrece."""
    sincronizar = getattr(os, "sync", None)
    if sincronizar is not None:
        sincronizar()


def encolar(tipo, registro):
    """Agrega un registro al final de la cola y conserva su ID original."""
    if tipo not in TIPOS_VALIDOS or not _tiene_id(registro):
        raise ValueError("El pendiente necesita un tipo válido y un ID")

    pendiente = {"tipo": tipo, "registro": registro}
    datos = json.dumps(pendiente).encode("utf-8")

    with open(RUTA_COLA, "ab") as archivo:
        # El salto inicial separa el registro de una posible línea truncada.
        _escribir(archivo, b"\n")
        _escribir(archivo, datos)
        _escribir(archivo, b"\n")

    _sincronizar()


def _leer_primer_pendiente(archivo):
    """Busca el primer registro válido y deja el archivo después de él."""
    while True:
        linea = archivo.readline()
        if not linea:
            return None
        if not linea.strip():
            continue

        try:
            pendiente = json.loads(linea.decode("utf-8"))
        except ValueError:
            print("Cola local: línea JSON dañada")
            continue

        if (
            isinstance(pendiente, dict)
            and pendiente.get("tipo") in TIPOS_VALIDOS
            and _tiene_id(pendiente.get("registro"))
        ):
            return pendiente

        print("Cola local: pendiente con formato inválido")


def ver_pendiente():
    """Devuelve el primer pendiente válido o None si la cola está vacía."""
    archivo = _abrir_cola()
    if archivo is None:
        return None

    with archivo:
        return _leer_primer_pendiente(archivo)


def confirmar(id_registro):
    """Retira el primer pendiente si su ID coincide con la confirmación."""
    archivo = _abrir_cola()
    if archivo is None:
        return False

    ruta_temporal = RUTA_COLA + ".tmp"

    with archivo:
        pendiente = _leer_primer_pendiente(archivo)
        if pendiente is None or pendiente["registro"]["id"] != id_registro:
            return False

        # Copiamos lo que queda en bloques pequeños para limitar el uso de RAM.
        with open(ruta_temporal, "wb") as temporal:
            bloque = archivo.read(512)
            while bloque:
                _escribir(temporal, bloque)
                bloque = archivo.read(512)

    _sincronizar()

    # En Windows, replace permite sustituir el archivo existente.
    # Conservamos la cola original hasta que el reemplazo esté listo.
    reemplazar = getattr(os, "replace", os.rename)
    reemplazar(ruta_temporal, RUTA_COLA)

    _sincronizar()
    return True