import os

from cryptography.fernet import Fernet

from config import DATA_DIR

_RUTA_CLAVE = DATA_DIR / "clave.key"


def _cargar_clave() -> bytes:
    # Prioridad: variable de entorno; si no existe, se crea un archivo local
    desde_env = os.getenv("CLAVE_CIFRADO")
    if desde_env:
        return desde_env.encode()
    if not _RUTA_CLAVE.exists():
        _RUTA_CLAVE.write_bytes(Fernet.generate_key())
    return _RUTA_CLAVE.read_bytes()


_fernet = Fernet(_cargar_clave())


def cifrar(datos: bytes) -> bytes:
    return _fernet.encrypt(datos)


def descifrar(datos: bytes) -> bytes:
    return _fernet.decrypt(datos)


def cifrar_texto(texto: str) -> str:
    return cifrar(texto.encode("utf-8")).decode("ascii")


def descifrar_texto(token: str) -> str:
    return descifrar(token.encode("ascii")).decode("utf-8")
