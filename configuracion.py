"""Pantalla de Configuración, solo para el desarrollador."""
from flask import Blueprint, abort, flash, redirect, render_template, request, url_for

import ajustes
import ia
from comun import requiere_rol
from config import GEMINI_API_KEY
from db import get_db

bp = Blueprint("configuracion", __name__, url_prefix="/configuracion")

PROVEEDORES_TEXTO = {"bedrock": "Claude en Bedrock", "gemini": "Google Gemini (pruebas)", "simulado": "De ejemplo (sin conexión)"}
PROVEEDORES_IMAGEN = {"bedrock": "Stable Diffusion en Bedrock", "cloudflare": "Cloudflare Workers AI (cuota gratuita)", "simulado": "De ejemplo (sin conexión)"}
RANGOS = {"temp_chat": (0, 1), "temp_corregir": (0, 1), "temp_resumir": (0, 1), "temp_expandir": (0, 1),
          "temp_variaciones": (0, 1), "max_tokens": (100, 4000), "fuerza_cambio": (0.1, 1)}


@bp.route("")
@requiere_rol("desarrollador")
def ver():
    bloqueos = get_db().execute(
        """SELECT m.*, u.nombre FROM moderacion_log m LEFT JOIN usuarios u ON u.id = m.usuario_id
           ORDER BY m.id DESC LIMIT 8""").fetchall()
    return render_template(
        "configuracion.html", valores={k: ajustes.leer(k) for k in ajustes.PREDETERMINADOS},
        proveedores_texto=PROVEEDORES_TEXTO, proveedores_imagen=PROVEEDORES_IMAGEN,
        modelos_imagen=ia.MODELOS_IMAGEN, modelos_claude=ia.MODELOS_CLAUDE,
        modelos_cloudflare=ia.MODELOS_CLOUDFLARE,
        hay_gemini=bool(GEMINI_API_KEY), formato_fijo=ia.FORMATO_ASISTENTE.strip(), bloqueos=bloqueos)


@bp.route("/guardar", methods=["POST"])
@requiere_rol("desarrollador")
def guardar():
    valores = {}
    for clave in ajustes.PREDETERMINADOS:
        valor = request.form.get(clave, "").replace("\r\n", "\n").strip()
        if not valor:
            flash(f"El campo {clave} no puede quedar vacío.", "error")
            return redirect(url_for("configuracion.ver"))
        if clave in RANGOS:
            minimo, maximo = RANGOS[clave]
            try:
                if not minimo <= float(valor) <= maximo:
                    raise ValueError
            except ValueError:
                flash(f"{clave} debe estar entre {minimo} y {maximo}.", "error")
                return redirect(url_for("configuracion.ver"))
        valores[clave] = valor
    if valores["proveedor_texto"] not in PROVEEDORES_TEXTO or valores["proveedor_imagen"] not in PROVEEDORES_IMAGEN:
        abort(400)
    ajustes.guardar(valores)
    flash("Configuración guardada.", "ok")
    return redirect(url_for("configuracion.ver"))


@bp.route("/restaurar", methods=["POST"])
@requiere_rol("desarrollador")
def restaurar():
    ajustes.restaurar()
    flash("Se restauraron los valores iniciales.", "ok")
    return redirect(url_for("configuracion.ver"))


@bp.route("/probar/<servicio>", methods=["POST"])
@requiere_rol("desarrollador")
def probar(servicio):
    prueba = {"texto": ia.probar_texto, "aws": ia.probar_aws}.get(servicio)
    if prueba is None:
        abort(404)
    try:
        flash(prueba(), "ok")
    except Exception as err:
        flash(f"Falló la conexión: {err}", "error")
    return redirect(url_for("configuracion.ver"))
