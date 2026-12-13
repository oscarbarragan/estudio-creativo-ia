import difflib
import io
import os
import secrets

from flask import (Flask, abort, flash, g, redirect, render_template, request,
                   send_file, session, url_for)
from markupsafe import Markup, escape
from werkzeug.security import check_password_hash

import cifrado
import configuracion
import crear
import ia
import moderacion
from comun import registrar_bloqueo, requiere_rol, usos_hoy
from config import CLAVE_DEMO, IMG_DIR, LIMITE_TEXTOS_DIA, MOSTRAR_ACCESOS
from db import cerrar_db, get_db, iniciar_db

app = Flask(__name__)
app.secret_key = os.getenv("SECRET_KEY") or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
                  MAX_CONTENT_LENGTH=1024 * 1024)
app.teardown_appcontext(cerrar_db)
app.register_blueprint(crear.bp)
app.register_blueprint(configuracion.bp)

NOMBRES_ROL = {"disenador": "Diseñador", "redactor": "Redactor", "aprobador": "Aprobador",
               "desarrollador": "Desarrollador"}
# Cada rol entra directo a la pantalla donde hace su trabajo
PANTALLA_INICIAL = {"disenador": "crear.ver", "redactor": "documentos",
                    "aprobador": "galeria", "desarrollador": "configuracion.ver"}


# ---------- Sesión, permisos y CSRF ----------

@app.before_request
def cargar_usuario():
    g.usuario = None
    if "uid" in session:
        g.usuario = get_db().execute(
            "SELECT * FROM usuarios WHERE id = ?", (session["uid"],)).fetchone()
    if request.method == "POST":
        if not secrets.compare_digest(request.form.get("csrf", ""), session.get("csrf", "x")):
            abort(400)


@app.context_processor
def variables_globales():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return {"csrf": session["csrf"], "nombres_rol": NOMBRES_ROL}


@app.errorhandler(403)
def sin_permiso(_e):
    return render_template("error.html", titulo="Sin permiso",
                           mensaje="Tu rol no puede hacer esta acción."), 403


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        fila = get_db().execute("SELECT * FROM usuarios WHERE usuario = ?",
                                (request.form.get("usuario", "").strip().lower(),)).fetchone()
        if fila and check_password_hash(fila["clave_hash"], request.form.get("clave", "")):
            session.clear()
            session["uid"] = fila["id"]
            return redirect(url_for(PANTALLA_INICIAL[fila["rol"]]))
        flash("Usuario o contraseña incorrectos.", "error")
    accesos = []
    if MOSTRAR_ACCESOS:
        accesos = get_db().execute("SELECT usuario, nombre, rol FROM usuarios ORDER BY id").fetchall()
    return render_template("login.html", accesos=accesos, clave_demo=CLAVE_DEMO if accesos else "")


@app.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.route("/")
def inicio():
    if g.usuario is None:
        return redirect(url_for("login"))
    return redirect(url_for(PANTALLA_INICIAL[g.usuario["rol"]]))


# ---------- Utilidades ----------

def comentarios_de(tipo: str, item_id: int):
    return get_db().execute(
        """SELECT c.*, u.nombre, u.rol FROM comentarios c JOIN usuarios u ON u.id = c.autor_id
           WHERE c.tipo = ? AND c.item_id = ? ORDER BY c.id""", (tipo, item_id)).fetchall()


def diferencias(antes: str, despues: str) -> Markup:
    a, b = antes.split(), despues.split()
    partes = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b).get_opcodes():
        if op == "equal":
            partes.append(escape(" ".join(a[i1:i2])))
        else:
            if i2 > i1:
                partes.append(Markup("<del>%s</del>") % " ".join(a[i1:i2]))
            if j2 > j1:
                partes.append(Markup("<ins>%s</ins>") % " ".join(b[j1:j2]))
    return Markup(" ").join(partes)


# ---------- Galería de imágenes ----------

@app.route("/imagenes")
@requiere_rol()
def galeria():
    filtro = request.args.get("estado", "")
    sql = """SELECT i.*, u.nombre AS autor FROM imagenes i
             JOIN usuarios u ON u.id = i.autor_id"""
    params = ()
    if filtro in ("pendiente", "aprobado", "rechazado"):
        sql += " WHERE i.estado = ?"
        params = (filtro,)
    imagenes = get_db().execute(sql + " ORDER BY i.id DESC", params).fetchall()
    coments = {i["id"]: comentarios_de("imagen", i["id"]) for i in imagenes}
    totales = dict(get_db().execute("SELECT estado, COUNT(*) FROM imagenes GROUP BY estado").fetchall())
    return render_template("galeria.html", imagenes=imagenes, coments=coments, filtro=filtro,
                           totales=totales,
                           estilos=ia.ESTILOS)


@app.route("/imagenes/<int:img_id>/archivo")
@requiere_rol()
def archivo_imagen(img_id):
    fila = get_db().execute("SELECT archivo FROM imagenes WHERE id = ?", (img_id,)).fetchone()
    if fila is None:
        abort(404)
    datos = cifrado.descifrar((IMG_DIR / fila["archivo"]).read_bytes())
    return send_file(io.BytesIO(datos), mimetype="image/png",
                     as_attachment=request.args.get("descargar") == "1",
                     download_name=f"imagen_{img_id}.png")


# ---------- Documentos y versiones ----------

def nueva_version(doc_id: int, contenido: str, operacion: str):
    db = get_db()
    numero = db.execute("SELECT COALESCE(MAX(numero),0)+1 FROM versiones WHERE documento_id = ?",
                        (doc_id,)).fetchone()[0]
    db.execute("""INSERT INTO versiones (documento_id, numero, contenido, operacion, autor_id)
                  VALUES (?,?,?,?,?)""",
               (doc_id, numero, cifrado.cifrar_texto(contenido), operacion, g.usuario["id"]))
    # Cada cambio vuelve el documento a pendiente para que se apruebe de nuevo
    db.execute("UPDATE documentos SET estado = 'pendiente' WHERE id = ?", (doc_id,))
    db.commit()
    return numero


@app.route("/documentos")
@requiere_rol()
def documentos():
    docs = get_db().execute(
        """SELECT d.*, u.nombre AS autor,
                  (SELECT MAX(numero) FROM versiones WHERE documento_id = d.id) AS ultima
           FROM documentos d JOIN usuarios u ON u.id = d.autor_id ORDER BY d.id DESC""").fetchall()
    return render_template("documentos.html", docs=docs)


@app.route("/documentos/nuevo", methods=["POST"])
@requiere_rol("redactor")
def documento_nuevo():
    titulo = request.form.get("titulo", "").strip()
    texto = request.form.get("texto", "").strip()
    if not titulo or len(texto) < 20:
        flash("Pon un título y un texto de al menos 20 caracteres.", "error")
        return redirect(url_for("documentos"))
    permitido, motivo = moderacion.revisar(texto)
    if not permitido:
        registrar_bloqueo("texto_nuevo", motivo)
        flash(motivo, "error")
        return redirect(url_for("documentos"))
    db = get_db()
    cur = db.execute("INSERT INTO documentos (titulo, autor_id) VALUES (?,?)", (titulo[:120], g.usuario["id"]))
    nueva_version(cur.lastrowid, texto, "original")
    return redirect(url_for("documento", doc_id=cur.lastrowid))


@app.route("/documentos/<int:doc_id>")
@requiere_rol()
def documento(doc_id):
    db = get_db()
    doc = db.execute("""SELECT d.*, u.nombre AS autor FROM documentos d
                        JOIN usuarios u ON u.id = d.autor_id WHERE d.id = ?""", (doc_id,)).fetchone()
    if doc is None:
        abort(404)
    versiones = db.execute(
        """SELECT v.*, u.nombre AS autor FROM versiones v JOIN usuarios u ON u.id = v.autor_id
           WHERE documento_id = ? ORDER BY numero DESC""", (doc_id,)).fetchall()
    actual = cifrado.descifrar_texto(versiones[0]["contenido"])
    comparacion = None
    a, b = request.args.get("a", type=int), request.args.get("b", type=int)
    if a and b:
        por_numero = {v["numero"]: v for v in versiones}
        if a in por_numero and b in por_numero:
            comparacion = {
                "a": a, "b": b,
                "html": diferencias(cifrado.descifrar_texto(por_numero[a]["contenido"]),
                                    cifrado.descifrar_texto(por_numero[b]["contenido"])),
            }
    return render_template("documento.html", doc=doc, versiones=versiones, actual=actual,
                           comparacion=comparacion, operaciones=ia.OPERACIONES,
                           coments=comentarios_de("documento", doc_id),
                           restantes=LIMITE_TEXTOS_DIA - usos_hoy("versiones", "autor_id", "creada"))


@app.route("/documentos/<int:doc_id>/editar", methods=["POST"])
@requiere_rol("redactor")
def documento_editar(doc_id):
    if get_db().execute("SELECT 1 FROM documentos WHERE id = ?", (doc_id,)).fetchone() is None:
        abort(404)
    texto = request.form.get("texto", "").strip()
    operacion = request.form.get("operacion", "")
    indicacion = request.form.get("indicacion", "").strip()[:300]
    if len(texto) < 20 or len(texto) > 8000:
        flash("El texto debe tener entre 20 y 8000 caracteres.", "error")
        return redirect(url_for("documento", doc_id=doc_id))
    if usos_hoy("versiones", "autor_id", "creada") >= LIMITE_TEXTOS_DIA:
        flash("Llegaste al límite de ediciones de hoy.", "error")
        return redirect(url_for("documento", doc_id=doc_id))

    if operacion == "manual":
        etiqueta, resultado = "edición manual", texto
        permitido, motivo = moderacion.revisar(texto)
    elif operacion in ia.OPERACIONES:
        permitido, motivo = moderacion.revisar(f"{texto}\n{indicacion}")
        etiqueta, resultado = ia.OPERACIONES[operacion]["nombre"], None
    else:
        abort(400)
    if not permitido:
        registrar_bloqueo("texto_edicion", motivo)
        flash(motivo, "error")
        return redirect(url_for("documento", doc_id=doc_id))

    if resultado is None:
        try:
            resultado = ia.editar_texto(texto, operacion, indicacion)
        except Exception as err:
            app.logger.exception("Falló la edición de texto")
            flash(f"No se pudo editar el texto: {err}", "error")
            return redirect(url_for("documento", doc_id=doc_id))
        # También se revisa lo que devuelve el modelo antes de guardarlo
        permitido, motivo = moderacion.revisar(resultado)
        if not permitido:
            registrar_bloqueo("salida_texto", motivo)
            flash("El resultado fue bloqueado por moderación.", "error")
            return redirect(url_for("documento", doc_id=doc_id))
    numero = nueva_version(doc_id, resultado, etiqueta)
    flash(f"Se guardó la versión {numero}.", "ok")
    return redirect(url_for("documento", doc_id=doc_id))


@app.route("/documentos/<int:doc_id>/revertir/<int:numero>", methods=["POST"])
@requiere_rol("redactor")
def documento_revertir(doc_id, numero):
    fila = get_db().execute("SELECT contenido FROM versiones WHERE documento_id = ? AND numero = ?",
                            (doc_id, numero)).fetchone()
    if fila is None:
        abort(404)
    # Revertir crea una versión nueva, así no se pierde el historial
    nueva = nueva_version(doc_id, cifrado.descifrar_texto(fila["contenido"]), f"revertido a v{numero}")
    flash(f"Se restauró la versión {numero} como versión {nueva}.", "ok")
    return redirect(url_for("documento", doc_id=doc_id))


# ---------- Aprobación y comentarios ----------

@app.route("/estado/<tipo>/<int:item_id>", methods=["POST"])
@requiere_rol("aprobador")
def cambiar_estado(tipo, item_id):
    estado = request.form.get("estado")
    tabla = {"imagen": "imagenes", "documento": "documentos"}.get(tipo)
    if tabla is None or estado not in ("aprobado", "rechazado", "pendiente"):
        abort(400)
    db = get_db()
    db.execute(f"UPDATE {tabla} SET estado = ? WHERE id = ?", (estado, item_id))
    db.commit()
    return redirect(request.referrer or url_for("galeria"))


@app.route("/comentar/<tipo>/<int:item_id>", methods=["POST"])
@requiere_rol()
def comentar(tipo, item_id):
    if tipo not in ("imagen", "documento"):
        abort(400)
    texto = request.form.get("texto", "").strip()[:500]
    if texto:
        permitido, motivo = moderacion.revisar(texto)
        if not permitido:
            registrar_bloqueo("comentario", motivo)
            flash(motivo, "error")
        else:
            db = get_db()
            db.execute("INSERT INTO comentarios (tipo, item_id, autor_id, texto) VALUES (?,?,?,?)",
                       (tipo, item_id, g.usuario["id"], texto))
            db.commit()
    return redirect(request.referrer or url_for("galeria"))


@app.route("/politica")
@requiere_rol()
def politica():
    return render_template("politica.html")


iniciar_db()

if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG") == "1", port=5000)
