"""Permisos, límites y utilidades que comparten las pantallas."""
from functools import wraps

from flask import abort, g, redirect, url_for

from db import get_db


def requiere_rol(*roles):
    def decorador(vista):
        @wraps(vista)
        def envoltura(*args, **kwargs):
            if g.usuario is None:
                return redirect(url_for("login"))
            if roles and g.usuario["rol"] not in roles:
                abort(403)
            return vista(*args, **kwargs)
        return envoltura
    return decorador


def registrar_bloqueo(origen: str, motivo: str):
    db = get_db()
    db.execute("INSERT INTO moderacion_log (usuario_id, origen, motivo) VALUES (?,?,?)",
               (g.usuario["id"], origen, motivo))
    db.commit()


def usos_hoy(tabla: str, columna_autor: str, columna_fecha: str, extra: str = "") -> int:
    sql = (f"SELECT COUNT(*) FROM {tabla} WHERE {columna_autor} = ? "
           f"AND date({columna_fecha}) = date('now','localtime') {extra}")
    return get_db().execute(sql, (g.usuario["id"],)).fetchone()[0]
