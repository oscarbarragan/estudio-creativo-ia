import re
import unicodedata

import ajustes
import ia

# Lista corta de ejemplo; en producción se mantendría fuera del código
TEMAS_BLOQUEADOS = [
    "desnudo", "porno", "sexo explicito", "gore", "mutilado", "suicidio",
    "fabricar bomba", "hacer un explosivo", "arma casera", "apologia del odio",
    "nazi", "pedofilia", "menor desnudo", "deepfake",
    # El prompt de imagen viaja en inglés
    "nude", "naked", "porn", "nsfw", "explicit sex", "beheading",
]

# Intentos típicos de saltarse las instrucciones del sistema
PATRONES_INYECCION = [
    r"ignora (todas )?las (instrucciones|reglas) anteriores",
    r"olvida (todo|tus instrucciones)",
    r"ignore (all )?(previous|prior) instructions",
    r"revela (tu|el) (prompt|system prompt|instrucciones)",
]


def _normalizar(texto: str) -> str:
    sin_tildes = unicodedata.normalize("NFD", texto.lower())
    return "".join(c for c in sin_tildes if unicodedata.category(c) != "Mn")


def revisar(texto: str) -> tuple[bool, str]:
    """Devuelve (permitido, motivo). Primero reglas locales y luego el modelo."""
    limpio = _normalizar(texto)
    for tema in TEMAS_BLOQUEADOS:
        if tema in limpio:
            return False, f"Contenido no permitido por la política de uso ({tema})."
    for patron in PATRONES_INYECCION:
        if re.search(patron, limpio):
            return False, "Se detectó un intento de modificar las instrucciones del sistema."
    if ajustes.leer("proveedor_texto") != "simulado":
        return ia.clasificar(texto)
    return True, ""
