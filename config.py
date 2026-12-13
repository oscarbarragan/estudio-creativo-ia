import os
from pathlib import Path

import truststore
from dotenv import load_dotenv

# Usa los certificados del sistema: algunos antivirus y proxys revisan el tráfico HTTPS
truststore.inject_into_ssl()

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")

DATA_DIR = BASE / "data"
IMG_DIR = DATA_DIR / "imagenes"
DB_PATH = DATA_DIR / "app.db"
DATA_DIR.mkdir(exist_ok=True)
IMG_DIR.mkdir(exist_ok=True)

# Valores iniciales; el desarrollador puede cambiarlos desde la pantalla de Configuración
_SIMULADO = os.getenv("MODO_SIMULADO", "1") == "1"
PROVEEDOR_IMAGEN = os.getenv("PROVEEDOR_IMAGEN") or ("simulado" if _SIMULADO else "bedrock")
PROVEEDOR_TEXTO = os.getenv("PROVEEDOR_TEXTO") or ("simulado" if _SIMULADO else "bedrock")
AWS_REGION = os.getenv("AWS_REGION", "us-west-2")
MODELO_IMAGEN = os.getenv("MODELO_IMAGEN", "stability.sd3-5-large-v1:0")
MODELO_TEXTO = os.getenv("MODELO_TEXTO", "us.anthropic.claude-haiku-4-5-20251001-v1:0")
MODELO_GEMINI = os.getenv("MODELO_GEMINI", "gemini-3.5-flash-lite")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
CLOUDFLARE_ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID", "").strip()
CLOUDFLARE_API_TOKEN = os.getenv("CLOUDFLARE_API_TOKEN", "").strip()
MODELO_CLOUDFLARE = os.getenv("MODELO_CLOUDFLARE", "@cf/black-forest-labs/flux-1-schnell")

# Topes diarios por usuario para no gastar de más
LIMITE_IMAGENES_DIA = int(os.getenv("LIMITE_IMAGENES_DIA", "15"))
LIMITE_TEXTOS_DIA = int(os.getenv("LIMITE_TEXTOS_DIA", "40"))

CLAVE_DEMO = os.getenv("CLAVE_DEMO", "Demo2026!")
# En un despliegue público conviene ponerlo en 0 y entregar la clave por aparte
MOSTRAR_ACCESOS = os.getenv("MOSTRAR_ACCESOS", "1") == "1"
