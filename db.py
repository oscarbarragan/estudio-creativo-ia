import sqlite3

from flask import g
from werkzeug.security import check_password_hash, generate_password_hash

from config import CLAVE_DEMO, DB_PATH

ESQUEMA = """
CREATE TABLE IF NOT EXISTS usuarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario TEXT UNIQUE NOT NULL,
    nombre TEXT NOT NULL,
    rol TEXT NOT NULL,
    clave_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS imagenes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    autor_id INTEGER NOT NULL REFERENCES usuarios(id),
    prompt TEXT NOT NULL,
    estilo TEXT NOT NULL,
    formato TEXT NOT NULL,
    archivo TEXT NOT NULL,
    estado TEXT NOT NULL DEFAULT 'pendiente',
    creada TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS documentos (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo TEXT NOT NULL,
    autor_id INTEGER NOT NULL REFERENCES usuarios(id),
    estado TEXT NOT NULL DEFAULT 'pendiente',
    creado TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS versiones (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    documento_id INTEGER NOT NULL REFERENCES documentos(id),
    numero INTEGER NOT NULL,
    contenido TEXT NOT NULL,
    operacion TEXT NOT NULL,
    autor_id INTEGER NOT NULL REFERENCES usuarios(id),
    creada TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE (documento_id, numero)
);
CREATE TABLE IF NOT EXISTS comentarios (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo TEXT NOT NULL CHECK (tipo IN ('imagen','documento')),
    item_id INTEGER NOT NULL,
    autor_id INTEGER NOT NULL REFERENCES usuarios(id),
    texto TEXT NOT NULL,
    creado TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS mensajes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER NOT NULL REFERENCES usuarios(id),
    rol TEXT NOT NULL,
    contenido TEXT NOT NULL,
    prompt TEXT,
    estilo TEXT,
    formato TEXT,
    imagen_id INTEGER REFERENCES imagenes(id),
    activa INTEGER NOT NULL DEFAULT 1,
    creado TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE TABLE IF NOT EXISTS ajustes (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS moderacion_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario_id INTEGER,
    origen TEXT NOT NULL,
    motivo TEXT NOT NULL,
    fecha TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
"""

USUARIOS_DEMO = [
    ("ana", "Ana Torres", "disenador"),
    ("luis", "Luis Ramírez", "redactor"),
    ("marta", "Marta Gómez", "aprobador"),
    ("diego", "Diego Herrera", "desarrollador"),
]


def conectar() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA journal_mode = WAL")
    return con


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        g.db = conectar()
    return g.db


def cerrar_db(_error=None):
    con = g.pop("db", None)
    if con is not None:
        con.close()


def _quitar_restriccion_de_rol(con):
    # Bases creadas antes no admitían el rol desarrollador; se reconstruye la tabla
    fila = con.execute("SELECT sql FROM sqlite_master WHERE name = 'usuarios'").fetchone()
    if not fila or "CHECK" not in fila["sql"]:
        return
    con.commit()
    con.executescript("""
        PRAGMA foreign_keys = OFF;
        CREATE TABLE usuarios_nueva (id INTEGER PRIMARY KEY AUTOINCREMENT, usuario TEXT UNIQUE NOT NULL,
            nombre TEXT NOT NULL, rol TEXT NOT NULL, clave_hash TEXT NOT NULL);
        INSERT INTO usuarios_nueva SELECT id, usuario, nombre, rol, clave_hash FROM usuarios;
        DROP TABLE usuarios;
        ALTER TABLE usuarios_nueva RENAME TO usuarios;
        PRAGMA foreign_keys = ON;
    """)


def _agregar_columnas(con):
    columnas = [c["name"] for c in con.execute("PRAGMA table_info(imagenes)")]
    if "modelo" not in columnas:
        con.execute("ALTER TABLE imagenes ADD COLUMN modelo TEXT")


def iniciar_db():
    con = conectar()
    con.executescript(ESQUEMA)
    _quitar_restriccion_de_rol(con)
    _agregar_columnas(con)
    for usuario, nombre, rol in USUARIOS_DEMO:
        fila = con.execute("SELECT clave_hash FROM usuarios WHERE usuario = ?", (usuario,)).fetchone()
        if fila is None:
            con.execute("INSERT INTO usuarios (usuario, nombre, rol, clave_hash) VALUES (?,?,?,?)",
                        (usuario, nombre, rol, generate_password_hash(CLAVE_DEMO)))
        elif not check_password_hash(fila["clave_hash"], CLAVE_DEMO):
            # Si cambia CLAVE_DEMO en el .env, los usuarios de prueba se actualizan
            con.execute("UPDATE usuarios SET clave_hash = ? WHERE usuario = ?",
                        (generate_password_hash(CLAVE_DEMO), usuario))
    con.commit()
    con.close()
