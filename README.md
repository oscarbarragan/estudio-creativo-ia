# Estudio Creativo IA

Aplicación web para equipos de marketing y publicidad que genera imágenes y mejora textos con IA generativa sobre **Amazon Bedrock**, con trabajo en equipo, revisión humana y controles de seguridad.

Caso práctico de la Unidad 3 · IA Generativa · Instituto Europeo de Posgrado · Oscar Barragán

## El problema

Una agencia necesita que sus diseñadores y redactores produzcan piezas más rápido sin perder el control sobre lo que se publica. Usar un chat genérico no resuelve eso: no hay roles, no queda historial, nadie aprueba y cada persona escribe las instrucciones a su manera.

Esta aplicación pone una capa propia (*wrapper*) alrededor de los modelos: define las reglas, guarda el contexto, modera el contenido y deja que una persona decida qué se aprueba.

## Qué hace

**Imágenes**
- Se crean conversando: la persona describe la idea en español y Claude la convierte en una descripción detallada en inglés para Stable Diffusion.
- Se puede pedir cambios sobre la misma conversación y, si se quiere, partir de la imagen anterior (solo con Stable Diffusion 3.5 en Bedrock).
- Seis estilos y cuatro formatos. La app muestra qué se va a enviar al modelo.
- Galería con filtros, descarga, comentarios y estado de aprobación.

**Textos**
- Corregir, resumir, expandir ideas y generar variaciones.
- Cada cambio queda como una versión nueva, que se puede comparar y restaurar.

**Equipo y control**
- Cuatro roles con permisos distintos.
- Aprobación humana antes de dar algo por bueno.
- Configuración de modelos, parámetros y prompts de sistema sin tocar el código.

## Arquitectura

```mermaid
flowchart LR
    U[Navegador] --> F[Flask<br/>rutas y permisos]
    F --> M[Moderación]
    M --> IA[ia.py<br/>conexión con modelos]
    IA --> C[Claude en Bedrock<br/>chat, edición y moderación]
    IA --> S[Stable Diffusion en Bedrock<br/>imágenes]
    IA -. solo pruebas .-> G[Google Gemini]
    IA -. alternativa gratuita .-> W[Cloudflare Workers AI<br/>imágenes]
    F --> DB[(SQLite<br/>textos cifrados)]
    F --> A[/Imágenes cifradas/]
```

| Capa | Responsabilidad | Archivos |
|---|---|---|
| Presentación | Pantallas, estilos e interacción | `templates/`, `static/` |
| Aplicación | Rutas, sesión, permisos y límites de uso | `app.py`, `crear.py`, `configuracion.py`, `comun.py` |
| Inteligencia | Llamadas a los modelos, prompts y parámetros | `ia.py`, `ajustes.py` |
| Seguridad | Moderación y cifrado | `moderacion.py`, `cifrado.py` |
| Datos | Esquema, usuarios y persistencia | `db.py`, `data/` |

### Cómo se genera una imagen

```mermaid
sequenceDiagram
    actor D as Diseñador
    participant App
    participant Claude
    participant SD as Stable Diffusion
    D->>App: "una cafetería al amanecer" + estilo y formato
    App->>App: Modera el mensaje
    App->>Claude: Prompt de sistema + últimos 10 mensajes
    Claude-->>App: Respuesta y descripción en inglés
    App-->>D: Propuesta (todavía sin costo de imagen)
    D->>App: Generar imagen
    App->>App: Modera la descripción
    App->>SD: Descripción + estilo
    SD-->>App: Imagen
    App->>App: Cifra y guarda como "pendiente"
    App-->>D: Imagen en la conversación y en la galería
```

La conversación y la generación están separadas a propósito: conversar es barato y cada imagen se paga, así que solo se genera cuando la persona lo pide.

## Decisiones de diseño

- **Claude como intermediario.** Stable Diffusion no recuerda conversaciones y responde mejor en inglés. Claude mantiene el hilo, traduce y enriquece la descripción.
- **Temperatura según la tarea.** Baja donde importa la fidelidad y alta donde se busca variedad.

  | Tarea | Temperatura |
  |---|---|
  | Moderar | 0.0 |
  | Corregir | 0.1 |
  | Resumir | 0.2 |
  | Expandir | 0.6 |
  | Chat creativo | 0.7 |
  | Variaciones | 0.9 |

- **Prompts como plantillas.** La instrucción es fija y el contenido del usuario se inserta entre etiquetas, separado de las órdenes.
- **Memoria acotada.** Se reenvían los últimos 10 mensajes para controlar tokens y costo.
- **SQLite y Flask.** Suficientes para un prototipo y sin servicios que administrar.

## Roles y permisos

| Acción | Diseñador | Redactor | Aprobador | Desarrollador |
|---|:-:|:-:|:-:|:-:|
| Crear imágenes | ✔ | | | |
| Crear y editar textos | | ✔ | | |
| Ver galería y textos, comentar | ✔ | ✔ | ✔ | ✔ |
| Aprobar o rechazar | | | ✔ | |
| Configurar modelos y prompts | | | | ✔ |

## Seguridad y uso responsable

- Imágenes, textos y conversaciones cifrados en reposo (Fernet).
- Contraseñas guardadas con hash, sesiones `HttpOnly` y protección CSRF.
- Moderación en dos capas, reglas locales y Claude, sobre entradas y salidas de texto. Stable Diffusion aplica además sus propios filtros a las imágenes.
- Defensa frente a inyección de prompts.
- Registro de bloqueos visible para el desarrollador.
- Tope diario de uso por persona.
- Pautas de uso ético dentro de la propia aplicación: supervisión humana, sesgos, derechos de autor y transparencia.

## Cumplimiento del enunciado

| ID | Requisito | Dónde se resuelve |
|---|---|---|
| REQ-01 | Interfaz para generar imágenes con Stable Diffusion | `crear.py`, `ia.generar_imagen` |
| REQ-02 | Selección de estilos | `ia.ESTILOS`, pantalla Crear |
| REQ-03 | Galería con descarga | `app.galeria`, `app.archivo_imagen` |
| REQ-04 | Edición de texto con Claude | `app.documento_editar`, `ia.editar_texto` |
| REQ-05 | Resumir, expandir, corregir y variar | `ia.OPERACIONES` |
| REQ-06 | Historial, comparación y reversión | `app.documento`, `app.documento_revertir` |
| REQ-07 | Varios usuarios a la vez | Sesiones de Flask y SQLite en modo WAL |
| REQ-08 | Roles y permisos | `comun.requiere_rol` |
| REQ-09 | Comentarios y notas | `app.comentar` |
| REQ-10 | Cifrado de imágenes y contenido | `cifrado.py` |
| REQ-11 | Políticas de uso ético | Pantalla Uso ético |
| REQ-12 | Moderación y filtrado | `moderacion.py` |

## Instalación

Requiere Python 3.10 o superior.

```bash
pip install -r requirements.txt
copy .env.example .env      # en Linux o Mac: cp .env.example .env
python app.py
```

Abre http://localhost:5000. En la pantalla de ingreso aparecen los perfiles de prueba:

| Usuario | Rol | Contraseña |
|---|---|---|
| ana | Diseñador | `Demo2026!` |
| luis | Redactor | `Demo2026!` |
| marta | Aprobador | `Demo2026!` |
| diego | Desarrollador | `Demo2026!` |

Recién instalada, la app trabaja en **modo de ejemplo**: se puede recorrer completa sin cuenta de AWS, con imágenes y textos de relleno.

### Conectar Amazon Bedrock

1. Configura las credenciales con `aws configure` usando la región `us-west-2`.
2. En la consola de Bedrock verifica el acceso a Claude y a Stable Diffusion.
3. En `.env` pon `MODO_SIMULADO=0`.
4. Reinicia la app, entra como `diego` y usa los botones de prueba en **Configuración**.

Si un identificador de modelo ya no está disponible, se cambia en esa misma pantalla.

### Con Docker

```bash
docker build -t estudio-creativo .
docker run -p 5000:5000 --env-file .env estudio-creativo
```

Dentro del contenedor las credenciales de AWS se pasan en el `.env`.

### Variables principales

| Variable | Para qué sirve |
|---|---|
| `MODO_SIMULADO` | `1` sin conexión, `0` con Bedrock |
| `PROVEEDOR_TEXTO` | `bedrock`, `gemini` o `simulado` |
| `PROVEEDOR_IMAGEN` | `bedrock`, `cloudflare` o `simulado` |
| `CLOUDFLARE_ACCOUNT_ID`, `CLOUDFLARE_API_TOKEN` | Imágenes con la cuota gratuita de Cloudflare |
| `GEMINI_API_KEY` | Solo para pruebas sin costo |
| `MOSTRAR_ACCESOS` | `0` oculta los perfiles de prueba |
| `CLAVE_DEMO` | Contraseña de los usuarios de prueba |

> Si publicas la app en internet, cambia `CLAVE_DEMO`, pon `MOSTRAR_ACCESOS=0` y crea una alerta de presupuesto en AWS. Con los accesos visibles, cualquiera podría gastar tu crédito.

## Estructura

```
Proyecto/
├── app.py              # rutas principales: ingreso, galería, textos y aprobación
├── crear.py            # conversación y generación de imágenes
├── configuracion.py    # pantalla del desarrollador
├── comun.py            # permisos y límites de uso
├── ia.py               # Claude, Stable Diffusion y Gemini
├── ajustes.py          # parámetros y prompts editables
├── moderacion.py       # filtro de contenido
├── cifrado.py          # cifrado en reposo
├── db.py               # esquema y usuarios de prueba
├── config.py           # variables de entorno
├── templates/          # vistas HTML
├── static/             # estilos, scripts e imágenes
├── requirements.txt
├── Dockerfile
└── .env.example
```

La carpeta `data/` se crea al ejecutar y no se sube al repositorio: contiene la base de datos, las imágenes y la clave de cifrado.

## Limitaciones y siguientes pasos

- La clave de cifrado vive junto a los datos. En producción debe ir en un gestor de secretos como AWS KMS.
- SQLite y el disco local sirven para pocos usuarios. Para crecer: PostgreSQL y Amazon S3.
- La moderación de imágenes depende de los filtros del modelo. Se podría sumar Amazon Rekognition.
- Falta un conjunto fijo de casos para medir la calidad de las respuestas al cambiar de modelo o de prompt.

## Declaración de uso de IA

Se usó un asistente de IA (Claude Code) como apoyo para escribir el código y la documentación.
