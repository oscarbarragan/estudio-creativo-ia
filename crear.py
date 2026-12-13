"""Pantalla Crear: conversación con el asistente y generación de imágenes."""
import uuid

from flask import Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for

import ajustes
import cifrado
import ia
import moderacion
from comun import registrar_bloqueo, requiere_rol, usos_hoy
from config import IMG_DIR, LIMITE_IMAGENES_DIA, LIMITE_TEXTOS_DIA
from db import get_db

bp = Blueprint("crear", __name__, url_prefix="/crear")

MEMORIA = 10  # mensajes anteriores que se reenvían al modelo
MOTORES = {"bedrock": "Amazon Bedrock", "cloudflare": "Cloudflare Workers AI"}


def _volver():
    return redirect(url_for("crear.ver"))


def _conversacion():
    return get_db().execute("SELECT * FROM mensajes WHERE usuario_id = ? AND activa = 1 ORDER BY id",
                            (g.usuario["id"],)).fetchall()


@bp.route("")
@requiere_rol("disenador")
def ver():
    mensajes = []
    for m in _conversacion():
        dato = dict(m)
        dato["contenido"] = cifrado.descifrar_texto(m["contenido"])
        if m["prompt"]:
            dato["prompt"] = cifrado.descifrar_texto(m["prompt"])
            dato["prompt_final"] = ia.prompt_final(dato["prompt"], m["estilo"])
        mensajes.append(dato)
    imagenes = [m["imagen_id"] for m in mensajes if m["imagen_id"]]
    ultimo = mensajes[-1] if mensajes else None
    ultima = None
    if imagenes:
        ultima = get_db().execute("SELECT modelo FROM imagenes WHERE id = ?", (imagenes[-1],)).fetchone()["modelo"]
    return render_template(
        "crear.html", mensajes=mensajes, imagenes=imagenes,
        modelos=ia.modelos_de_imagen()[0], modelo_imagen=ia.modelos_de_imagen()[1],
        motor_imagen=MOTORES.get(ajustes.leer("proveedor_imagen")),
        modelo_texto=ia.modelo_texto_activo(), modelo_ultima=ultima,
        permite_base=ajustes.leer("proveedor_imagen") == "bedrock",
        estilos=ia.ESTILOS, formatos=ia.FORMATOS,
        estilo=(ultimo and ultimo["estilo"]) or "realismo",
        formato=(ultimo and ultimo["formato"]) or "1:1",
        restantes=LIMITE_IMAGENES_DIA - usos_hoy("imagenes", "autor_id", "creada"))


@bp.route("/enviar", methods=["POST"])
@requiere_rol("disenador")
def enviar():
    texto = request.form.get("texto", "").strip()
    estilo = request.form.get("estilo", "realismo")
    formato = request.form.get("formato", "1:1")
    if estilo not in ia.ESTILOS or formato not in ia.FORMATOS:
        abort(400)
    if not 3 <= len(texto) <= 800:
        flash("El mensaje debe tener entre 3 y 800 caracteres.", "error")
        return _volver()
    if usos_hoy("mensajes", "usuario_id", "creado", "AND rol = 'user'") >= LIMITE_TEXTOS_DIA:
        flash("Llegaste al límite de mensajes de hoy.", "error")
        return _volver()
    permitido, motivo = moderacion.revisar(texto)
    if not permitido:
        registrar_bloqueo("chat_imagen", motivo)
        flash(motivo, "error")
        return _volver()

    historial = []
    for m in _conversacion()[-MEMORIA:]:
        contenido = cifrado.descifrar_texto(m["contenido"])
        if m["prompt"]:
            contenido += f"\nDescripción actual: {cifrado.descifrar_texto(m['prompt'])}"
        historial.append({"rol": m["rol"], "texto": contenido})
    # La conversación que se envía siempre debe empezar por la persona
    while historial and historial[0]["rol"] != "user":
        historial.pop(0)
    historial.append({"rol": "user", "texto": texto})

    try:
        respuesta, prompt = ia.asistente(historial, estilo)
    except Exception as err:
        current_app.logger.exception("Falló el asistente")
        flash(f"No se pudo consultar al asistente: {err}", "error")
        return _volver()

    db = get_db()
    sql = "INSERT INTO mensajes (usuario_id, rol, contenido, prompt, estilo, formato) VALUES (?,?,?,?,?,?)"
    db.execute(sql, (g.usuario["id"], "user", cifrado.cifrar_texto(texto), None, estilo, formato))
    db.execute(sql, (g.usuario["id"], "assistant", cifrado.cifrar_texto(respuesta or "Aquí va."),
                     cifrado.cifrar_texto(prompt) if prompt else None, estilo, formato))
    db.commit()
    return _volver()


@bp.route("/generar/<int:msg_id>", methods=["POST"])
@requiere_rol("disenador")
def generar(msg_id):
    db = get_db()
    m = db.execute("SELECT * FROM mensajes WHERE id = ? AND usuario_id = ? AND prompt IS NOT NULL",
                   (msg_id, g.usuario["id"])).fetchone()
    if m is None:
        abort(404)
    if usos_hoy("imagenes", "autor_id", "creada") >= LIMITE_IMAGENES_DIA:
        flash("Llegaste al límite de imágenes de hoy.", "error")
        return _volver()
    prompt = cifrado.descifrar_texto(m["prompt"])
    permitido, motivo = moderacion.revisar(prompt)
    if not permitido:
        registrar_bloqueo("prompt_imagen", motivo)
        flash(motivo, "error")
        return _volver()

    base = None
    if request.form.get("usar_base"):
        fila = db.execute("""SELECT i.archivo FROM mensajes m JOIN imagenes i ON i.id = m.imagen_id
                             WHERE m.usuario_id = ? AND m.activa = 1 ORDER BY i.id DESC LIMIT 1""",
                          (g.usuario["id"],)).fetchone()
        if fila:
            base = cifrado.descifrar((IMG_DIR / fila["archivo"]).read_bytes())
    catalogo, predeterminado = ia.modelos_de_imagen()
    modelo = request.form.get("modelo") or predeterminado
    if modelo not in catalogo and modelo != predeterminado:
        abort(400)
    try:
        datos = ia.generar_imagen(prompt, m["estilo"], m["formato"], base, modelo)
    except Exception as err:
        current_app.logger.exception("Falló la generación de imagen")
        flash(f"No se pudo generar la imagen: {err}", "error")
        return _volver()

    # En la galería se guarda lo que pidió la persona, en español
    pedido = db.execute("""SELECT contenido FROM mensajes WHERE usuario_id = ? AND rol = 'user' AND id < ?
                           ORDER BY id DESC LIMIT 1""", (g.usuario["id"], msg_id)).fetchone()
    usado = ia.nombre_modelo_imagen(modelo) if ajustes.leer("proveedor_imagen") != "simulado" else "Ejemplo sin IA"
    nombre = f"{uuid.uuid4().hex}.enc"
    (IMG_DIR / nombre).write_bytes(cifrado.cifrar(datos))
    cur = db.execute("INSERT INTO imagenes (autor_id, prompt, estilo, formato, archivo, modelo) VALUES (?,?,?,?,?,?)",
                     (g.usuario["id"], cifrado.descifrar_texto(pedido["contenido"]), m["estilo"],
                      m["formato"], nombre, usado))
    db.execute("UPDATE mensajes SET imagen_id = ? WHERE id = ?", (cur.lastrowid, msg_id))
    db.commit()
    flash("Imagen generada. Quedó pendiente de aprobación.", "ok")
    return _volver()


@bp.route("/nueva", methods=["POST"])
@requiere_rol("disenador")
def nueva():
    db = get_db()
    db.execute("UPDATE mensajes SET activa = 0 WHERE usuario_id = ?", (g.usuario["id"],))
    db.commit()
    return _volver()
