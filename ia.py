"""Conexión con los modelos: Stable Diffusion en Bedrock y, para texto, Claude o Gemini."""
import base64
import hashlib
import io
import json
import re
import urllib.error
import urllib.request

import ajustes
from config import CLOUDFLARE_ACCOUNT_ID, CLOUDFLARE_API_TOKEN, GEMINI_API_KEY

# Clave: (nombre en pantalla, texto que se agrega al prompt en inglés)
ESTILOS = {
    "ninguno": ("Sin estilo", ""),
    "realismo": ("Realismo", "photorealistic photography, natural light, high detail"),
    "anime": ("Anime", "anime illustration, clean line art, vivid colors"),
    "oleo": ("Óleo", "oil painting, visible brushstrokes, canvas texture"),
    "acuarela": ("Acuarela", "soft watercolor, blended colors, textured paper"),
    "minimalista": ("Minimalista", "minimalist design, simple shapes, generous negative space"),
    "3d": ("3D", "stylized 3D render, soft materials, studio lighting"),
}

FORMATOS = {"auto": "Automático", "1:1": "Cuadrado", "16:9": "Horizontal", "9:16": "Vertical", "4:5": "Retrato"}

OPERACIONES = {
    "corregir": {
        "nombre": "Corregir gramática y estilo",
        "tarea": "Corrige errores de ortografía, gramática y estilo sin cambiar el sentido ni agregar ideas.",
    },
    "resumir": {
        "nombre": "Resumir",
        "tarea": "Resume el texto conservando las ideas clave y las cifras exactas. Máximo un tercio de la extensión original.",
    },
    "expandir": {
        "nombre": "Expandir ideas",
        "tarea": "Desarrolla las ideas del texto con más detalle y ejemplos, sin inventar datos ni cifras.",
    },
    "variaciones": {
        "nombre": "Generar variación",
        "tarea": "Reescribe el texto con otro enfoque y otras palabras, manteniendo el mensaje central.",
    },
}

# Modelos disponibles en us-west-2. Los precios son aproximados, por imagen en USD
MODELOS_IMAGEN = {
    "stability.stable-image-core-v1:1": ("Stable Image Core", "rápido · aprox. US$0,04"),
    "stability.sd3-5-large-v1:0": ("Stable Diffusion 3.5 Large", "equilibrado · aprox. US$0,08"),
    "stability.stable-image-ultra-v1:1": ("Stable Image Ultra", "máximo detalle · aprox. US$0,14"),
}
# Cloudflare Workers AI tiene una cuota diaria gratuita, útil mientras no haya Bedrock
MODELOS_CLOUDFLARE = {
    "@cf/black-forest-labs/flux-1-schnell": ("FLUX.1 schnell", "cuota gratuita"),
    "@cf/bytedance/stable-diffusion-xl-lightning": ("Stable Diffusion XL Lightning", "cuota gratuita · beta"),
}
MODELOS_CLAUDE = {
    "us.anthropic.claude-haiku-4-5-20251001-v1:0": "Claude Haiku 4.5",
    "us.anthropic.claude-sonnet-4-5-20250929-v1:0": "Claude Sonnet 4.5",
}


def modelo_texto_activo() -> str:
    proveedor = ajustes.leer("proveedor_texto")
    if proveedor == "bedrock":
        actual = ajustes.leer("modelo_bedrock")
        return MODELOS_CLAUDE.get(actual, actual)
    return ajustes.leer("modelo_gemini") if proveedor == "gemini" else ""


def nombre_modelo_imagen(modelo: str) -> str:
    return {**MODELOS_IMAGEN, **MODELOS_CLOUDFLARE}.get(modelo, (modelo,))[0]


def modelos_de_imagen() -> tuple[dict, str]:
    """Catálogo y modelo elegido según el proveedor de imágenes activo."""
    if ajustes.leer("proveedor_imagen") == "cloudflare":
        return MODELOS_CLOUDFLARE, ajustes.leer("modelo_cloudflare")
    return MODELOS_IMAGEN, ajustes.leer("modelo_imagen")


# Se agrega por código para que editar el prompt de sistema no rompa la respuesta
FORMATO_ASISTENTE = (
    '\n\nResponde solo con un JSON así: {"respuesta": "comentario corto en español", '
    '"prompt": "description in English"}. Si todavía no hay nada que dibujar, deja "prompt" vacío.'
)


def prompt_final(prompt: str, estilo: str) -> str:
    extra = ESTILOS[estilo][1]
    return f"{prompt.rstrip('. ')}. Style: {extra}" if extra else prompt


# ---------- Texto ----------

def _cliente_aws(servicio: str):
    import boto3

    return boto3.client(servicio, region_name=ajustes.leer("region"))


def _claude(sistema, mensajes, temperatura, max_tokens) -> str:
    resp = _cliente_aws("bedrock-runtime").converse(
        modelId=ajustes.leer("modelo_bedrock"),
        system=[{"text": sistema}],
        messages=[{"role": m["rol"], "content": [{"text": m["texto"]}]} for m in mensajes],
        inferenceConfig={"temperature": temperatura, "maxTokens": max_tokens},
    )
    return resp["output"]["message"]["content"][0]["text"].strip()


def _gemini(sistema, mensajes, temperatura, max_tokens) -> str:
    if not GEMINI_API_KEY:
        raise RuntimeError("Falta GEMINI_API_KEY en el archivo .env")
    cuerpo = {
        "systemInstruction": {"parts": [{"text": sistema}]},
        "contents": [{"role": "model" if m["rol"] == "assistant" else "user",
                      "parts": [{"text": m["texto"]}]} for m in mensajes],
        "generationConfig": {"temperature": temperatura, "maxOutputTokens": max_tokens},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{ajustes.leer('modelo_gemini')}:generateContent"
    peticion = urllib.request.Request(
        url, data=json.dumps(cuerpo).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": GEMINI_API_KEY})
    try:
        with urllib.request.urlopen(peticion, timeout=60) as r:
            datos = json.load(r)
    except urllib.error.HTTPError as err:
        detalle = err.read().decode("utf-8", "ignore")[:200]
        raise RuntimeError(f"Gemini respondió {err.code}: {detalle}") from None
    try:
        partes = datos["candidates"][0]["content"]["parts"]
        return "".join(p.get("text", "") for p in partes).strip()
    except (KeyError, IndexError):
        raise RuntimeError("Gemini no devolvió texto (posible filtro de seguridad).") from None


def completar(sistema: str, mensajes: list, temperatura: float) -> str:
    motor = _gemini if ajustes.leer("proveedor_texto") == "gemini" else _claude
    return motor(sistema, mensajes, temperatura, int(ajustes.leer("max_tokens")))


def asistente(historial: list, estilo: str) -> tuple[str, str]:
    """Devuelve (respuesta para el chat, prompt de imagen en inglés)."""
    if ajustes.leer("proveedor_texto") == "simulado":
        ideas = ", ".join(m["texto"].split("\n")[0] for m in historial if m["rol"] == "user")
        return "Listo, te propongo esta descripción. Ajústala conmigo o genera la imagen.", ideas[-600:]
    sistema = ajustes.leer("prompt_asistente") + FORMATO_ASISTENTE
    if ESTILOS[estilo][1]:
        sistema += f"\nEstilo elegido por la persona: {ESTILOS[estilo][0]} (se agrega aparte, no lo repitas)."
    salida = completar(sistema, historial, float(ajustes.leer("temp_chat")))
    bloque = re.search(r"\{.*\}", salida, re.S)
    try:
        datos = json.loads(bloque.group(0))
        return str(datos.get("respuesta", "")).strip(), str(datos.get("prompt", "")).strip()
    except (AttributeError, json.JSONDecodeError):
        return salida, ""


def editar_texto(texto: str, operacion: str, indicacion: str = "") -> str:
    if ajustes.leer("proveedor_texto") == "simulado":
        return _texto_simulado(texto, operacion)
    mensaje = f"{OPERACIONES[operacion]['tarea']}\n"
    if indicacion:
        mensaje += f"Indicación adicional del usuario: {indicacion}\n"
    mensaje += f"\n<texto>\n{texto}\n</texto>"
    return completar(ajustes.leer("prompt_editor"), [{"rol": "user", "texto": mensaje}],
                     float(ajustes.leer(f"temp_{operacion}")))


def _texto_simulado(texto: str, operacion: str) -> str:
    limpio = " ".join(texto.split())
    frases = [f.strip() for f in limpio.replace("?", ".").replace("!", ".").split(".") if f.strip()]
    if operacion == "corregir":
        return ". ".join(f[0].upper() + f[1:] for f in frases) + "."
    if operacion == "resumir":
        return ". ".join(frases[: max(1, len(frases) // 3)]) + "."
    if operacion == "expandir":
        return limpio + " Además, esta idea puede desarrollarse con ejemplos concretos y un público objetivo definido."
    return " ".join(reversed(frases)) + " (variación de ejemplo)."


def clasificar(texto: str) -> tuple[bool, str]:
    try:
        r = completar(ajustes.leer("prompt_moderador"),
                      [{"rol": "user", "texto": f"<texto>\n{texto}\n</texto>"}], 0.0)
    except Exception:
        # Si falla la moderación se bloquea por precaución
        return False, "No se pudo verificar el contenido; revisa la conexión del modelo de texto."
    if r.upper().startswith("BLOQUEAR"):
        return False, r.partition(" ")[2] or "Contenido no permitido."
    return True, ""


def probar_texto() -> str:
    if ajustes.leer("proveedor_texto") == "simulado":
        return "El texto está en modo de ejemplo; no se conecta a ningún modelo."
    r = completar("Responde en una sola línea.", [{"rol": "user", "texto": "Saluda."}], 0.0)
    return f"Conexión correcta. El modelo respondió: {r[:120]}"


def probar_aws() -> str:
    # Consultar la identidad no cuesta nada y confirma que las credenciales sirven
    cuenta = _cliente_aws("sts").get_caller_identity()["Account"]
    return f"Credenciales de AWS válidas (cuenta terminada en {cuenta[-4:]}). El acceso a cada modelo se prueba al usarlo."


# ---------- Imágenes ----------

def generar_imagen(prompt: str, estilo: str, formato: str, base: bytes | None = None,
                   modelo: str | None = None) -> bytes:
    if ajustes.leer("proveedor_imagen") == "simulado":
        return _imagen_simulada(prompt, estilo, formato)
    if ajustes.leer("proveedor_imagen") == "cloudflare":
        if base:
            raise RuntimeError("Partir de una imagen anterior solo está disponible con SD 3.5 en Bedrock.")
        return _imagen_cloudflare(prompt_final(prompt, estilo), formato,
                                  modelo or ajustes.leer("modelo_cloudflare"))
    modelo = modelo or ajustes.leer("modelo_imagen")
    cuerpo = {
        "prompt": prompt_final(prompt, estilo),
        "output_format": "png",
        "negative_prompt": "illegible text, deformed, watermark, low detail",
    }
    if base:
        if not modelo.startswith("stability.sd3"):
            raise RuntimeError("Solo los modelos SD3 permiten partir de una imagen anterior.")
        # Parte de la imagen anterior para conservar la composición
        cuerpo.update(mode="image-to-image", image=base64.b64encode(base).decode(),
                      strength=float(ajustes.leer("fuerza_cambio")))
    else:
        # En automático no se envía y el modelo usa su formato por defecto (cuadrado)
        if formato != "auto":
            cuerpo["aspect_ratio"] = formato
        if modelo.startswith("stability.sd3"):
            cuerpo["mode"] = "text-to-image"
    resp = _cliente_aws("bedrock-runtime").invoke_model(modelId=modelo, body=json.dumps(cuerpo))
    datos = json.loads(resp["body"].read())
    if datos.get("finish_reasons") and datos["finish_reasons"][0]:
        raise RuntimeError(f"El modelo bloqueó la imagen: {datos['finish_reasons'][0]}")
    return base64.b64decode(datos["images"][0])


def _imagen_cloudflare(prompt: str, formato: str, modelo: str) -> bytes:
    if not (CLOUDFLARE_ACCOUNT_ID and CLOUDFLARE_API_TOKEN):
        raise RuntimeError("Faltan CLOUDFLARE_ACCOUNT_ID y CLOUDFLARE_API_TOKEN en el archivo .env")
    ancho, alto = {"16:9": (1344, 768), "9:16": (768, 1344), "4:5": (896, 1120)}.get(formato, (1024, 1024))
    if "flux" in modelo:
        cuerpo = {"prompt": prompt[:2048], "steps": 4}
    else:
        cuerpo = {"prompt": prompt, "negative_prompt": "illegible text, deformed, watermark",
                  "width": ancho, "height": alto}
    peticion = urllib.request.Request(
        f"https://api.cloudflare.com/client/v4/accounts/{CLOUDFLARE_ACCOUNT_ID}/ai/run/{modelo}",
        data=json.dumps(cuerpo).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {CLOUDFLARE_API_TOKEN}"})
    try:
        with urllib.request.urlopen(peticion, timeout=90) as r:
            tipo, datos = r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as err:
        detalle = err.read().decode("utf-8", "ignore")[:200]
        raise RuntimeError(f"Cloudflare respondió {err.code}: {detalle}") from None
    # Unos modelos devuelven la imagen directamente y otros dentro de un JSON
    if "json" in tipo:
        datos = base64.b64decode(json.loads(datos)["result"]["image"])
    return _ajustar_formato(datos, ancho, alto)


def _ajustar_formato(datos: bytes, ancho: int, alto: int) -> bytes:
    # FLUX entrega cuadrado: se recorta al formato pedido y se guarda como PNG
    from PIL import Image, ImageOps

    img = Image.open(io.BytesIO(datos)).convert("RGB")
    escala = min(img.width / ancho, img.height / alto)
    img = ImageOps.fit(img, (round(ancho * escala), round(alto * escala)))
    salida = io.BytesIO()
    img.save(salida, format="PNG")
    return salida.getvalue()


def _imagen_simulada(prompt: str, estilo: str, formato: str) -> bytes:
    from PIL import Image, ImageDraw

    ancho, alto = {"auto": (768, 768), "1:1": (768, 768), "16:9": (960, 540), "9:16": (540, 960), "4:5": (688, 860)}[formato]
    h = hashlib.md5(f"{prompt}{estilo}".encode()).digest()
    c1 = (20 + h[0] % 60, 60 + h[1] % 80, 150 + h[2] % 100)
    c2 = (100 + h[3] % 120, 150 + h[4] % 90, 220 + h[5] % 35)
    img = Image.new("RGB", (ancho, alto))
    pix = ImageDraw.Draw(img)
    for y in range(alto):
        t = y / alto
        pix.line([(0, y), (ancho, y)], fill=tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3)))

    # Paisaje sencillo de relleno; el color cambia según la descripción
    sol = (int(ancho * (0.2 + h[6] % 60 / 100)), int(alto * 0.28))
    radio = min(ancho, alto) // 10
    pix.ellipse([sol[0] - radio, sol[1] - radio, sol[0] + radio, sol[1] + radio], fill=(253, 224, 150))
    for i, (nivel, color) in enumerate([(0.62, (59, 130, 246)), (0.74, (29, 78, 216)), (0.86, (11, 42, 91))]):
        puntos = [(0, alto)]
        for paso in range(7):
            puntos.append((ancho * paso // 6, int(alto * (nivel - (h[(i * 3 + paso) % 16] % 18) / 100))))
        pix.polygon(puntos + [(ancho, alto)], fill=color)
    pix.text((20, alto - 28), "Vista previa", fill="white")
    salida = io.BytesIO()
    img.save(salida, format="PNG")
    return salida.getvalue()
