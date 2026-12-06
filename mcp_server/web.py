"""Páginas web de la demo pública: portada con instrucciones y subida de archivos.

Un servidor MCP alojado no puede leer archivos del computador de quien lo usa, así que la
demo agrega una página donde se sube el Excel o CSV. La página lo carga con la misma
función del servidor local y devuelve el nombre del conjunto para usarlo con Claude.
"""
import html
import secrets
import tempfile
from pathlib import Path

from starlette.requests import Request
from starlette.responses import HTMLResponse, JSONResponse

from src import cliente, servicio

ROOT = Path(__file__).resolve().parents[1]
EJEMPLO = ROOT / "data" / "ejemplos" / "reportes_cliente_ficticio.xlsx"
LIBRO = "https://shurtado26.github.io/gestion-de-riesgos/mcp.html"
REPO = "https://github.com/SHurtado26/gestion-de-riesgos"
MAX_BYTES = 5 * 1024 * 1024
EXTENSIONES = {".xlsx", ".xls", ".csv"}

ESTILO = """
<style>
  body { font-family: system-ui, sans-serif; max-width: 760px; margin: 40px auto; padding: 0 20px;
         line-height: 1.55; color: #1f2933; }
  h1 { font-size: 1.6rem; margin-bottom: .2rem; } h2 { font-size: 1.15rem; margin-top: 2rem; }
  code, pre { background: #f1f3f5; border-radius: 6px; } code { padding: 2px 6px; }
  pre { padding: 12px 14px; overflow-x: auto; }
  .aviso { background: #fff4e5; border-left: 4px solid #f08c00; padding: 10px 14px; border-radius: 6px; }
  .ok { background: #e6f6ec; border-left: 4px solid #2b8a3e; padding: 10px 14px; border-radius: 6px; }
  .error { background: #fdecec; border-left: 4px solid #c92a2a; padding: 10px 14px; border-radius: 6px; }
  .boton { display: inline-block; background: #1c7ed6; color: white; padding: 8px 16px; border-radius: 6px;
           text-decoration: none; border: 0; font-size: 1rem; cursor: pointer; }
  table { border-collapse: collapse; } td { padding: 3px 12px 3px 0; vertical-align: top; }
  .sub { color: #52606d; }
</style>
"""


def _pagina(titulo: str, cuerpo: str) -> HTMLResponse:
    return HTMLResponse(f"<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>"
                        f"<meta name='viewport' content='width=device-width, initial-scale=1'>"
                        f"<title>{html.escape(titulo)}</title>{ESTILO}</head><body>{cuerpo}</body></html>")


def _base(request: Request) -> str:
    # Render termina HTTPS antes del servicio: se respeta el esquema original
    esquema = request.headers.get("x-forwarded-proto", request.url.scheme)
    return f"{esquema}://{request.url.netloc}"


def precargar_demo() -> None:
    """Deja disponible el conjunto «demo» con el Excel ficticio."""
    try:
        cliente.obtener("demo")
    except ValueError:
        cliente.cargar(str(EJEMPLO), "demo")


def registrar_paginas(mcp) -> None:
    precargar_demo()

    @mcp.custom_route("/", methods=["GET"])
    async def portada(request: Request):
        url_mcp = f"{_base(request)}/mcp"
        return _pagina("Gestión de riesgos con datos e IA · demo MCP", f"""
<h1>Gestión de riesgos con datos e IA</h1>
<p class="sub">Demo pública del servidor MCP · proyecto personal de Santiago Hurtado Jiménez</p>

<p>Este servidor le da a Claude herramientas para analizar reportes de accidentes laborales con la lógica de la
GTC 45 / ISO 45001: matriz de riesgos con semáforo, búsqueda de casi graves, clasificación de reportes con una
taxonomía de 13 familias e informe mensual con verificación de cifras. Claude redacta; las cifras las calcula
el servidor.</p>

<div class="aviso"><b>Es una demostración.</b> Ya trae cargado el conjunto <code>demo</code>: 160 reportes
<b>ficticios</b> de 2025 en 4 sedes. No subas datos reales de trabajadores: este servidor no tiene autenticación
y los archivos se borran cuando el servicio se reinicia.</div>

<h2>1. Conecta Claude</h2>
<p>Dirección del servidor MCP:</p>
<pre>{html.escape(url_mcp)}</pre>
<table>
<tr><td><b>claude.ai o Claude Desktop</b></td><td>Configuración → Conectores → Agregar conector personalizado →
pega la dirección.</td></tr>
<tr><td><b>Claude Code</b></td><td><code>claude mcp add --transport http gestion-riesgos {html.escape(url_mcp)}</code></td></tr>
</table>

<h2>2. Pregúntale</h2>
<ul>
<li>«Haz un diagnóstico de riesgos del conjunto demo.» (o la plantilla <i>Diagnóstico de los datos de un cliente</i>)</li>
<li>«¿Qué familias de riesgo están en rojo y qué sede tiene más severidad?»</li>
<li>«Muéstrame tres casi graves de Obra Puerto.»</li>
<li>«Haz la revisión mensual de junio de 2025.»</li>
</ul>

<h2>3. (Opcional) Prueba con tu propio archivo</h2>
<p>Sube un Excel o CSV de reportes y usa con Claude el nombre de conjunto que te devuelve la página.</p>
<p><a class="boton" href="/subir">Subir un archivo</a></p>

<h2>Más información</h2>
<p><a href="{LIBRO}">Capítulo del libro sobre el servidor MCP</a> · <a href="{REPO}">Código en GitHub</a></p>
""")

    @mcp.custom_route("/subir", methods=["GET"])
    async def formulario(request: Request):
        return _pagina("Subir reportes · demo MCP", _formulario())

    @mcp.custom_route("/subir", methods=["POST"])
    async def subir(request: Request):
        try:
            form = await request.form(max_files=1)
            archivo = form.get("archivo")
            if archivo is None or not getattr(archivo, "filename", ""):
                raise ValueError("Elige un archivo antes de subirlo.")
            ext = Path(archivo.filename).suffix.lower()
            if ext not in EXTENSIONES:
                raise ValueError(f"Formato no admitido: «{ext or 'sin extensión'}». Usa .xlsx, .xls o .csv.")
            contenido = await archivo.read(MAX_BYTES + 1)
            if len(contenido) > MAX_BYTES:
                raise ValueError("El archivo supera 5 MB, el límite de la demo.")
            nombre = f"cliente_{secrets.token_hex(3)}"
            with tempfile.TemporaryDirectory() as carpeta:
                ruta = Path(carpeta) / f"{nombre}{ext}"
                ruta.write_bytes(contenido)
                diag = servicio.cargar_reportes(str(ruta), nombre)
        except ValueError as e:
            # El parámetro «columnas» es de la herramienta local; en la página se pide renombrar la columna
            mensaje = str(e).split(" Indica cuál es cuál")[0]
            if mensaje != str(e):
                mensaje += " Renombra esas columnas en el archivo (por ejemplo «Fecha», «Sede», «Descripción») y vuelve a subirlo."
            return _pagina("Subir reportes · demo MCP",
                           f"<div class='error'>{html.escape(mensaje)}</div>{_formulario()}")
        except Exception:
            return _pagina("Subir reportes · demo MCP",
                           "<div class='error'>No pude leer el archivo. Revisa que sea un Excel o CSV con una fila "
                           f"de encabezados.</div>{_formulario()}")
        return _pagina("Archivo cargado · demo MCP", _resultado(diag))

    @mcp.custom_route("/salud", methods=["GET"])
    async def salud(request: Request):
        return JSONResponse({"estado": "ok"})


def _formulario() -> str:
    return """
<h1>Subir reportes de accidentes</h1>
<div class="aviso">Solo datos de prueba o anonimizados: la demo no tiene autenticación.</div>
<p>El archivo necesita, como mínimo, columnas de <b>fecha</b>, <b>sede o planta</b>, <b>descripción</b> y
<b>gravedad</b> (real o potencial). Los nombres pueden variar: «Fecha del evento», «Sede», «Descripción del
incidente», «Gravedad potencial»… La gravedad puede venir como I–VI, 1–6 o en palabras (Leve, Grave, Muy grave).
Máximo 5 MB y 5.000 reportes.</p>
<form method="post" enctype="multipart/form-data">
  <p><input type="file" name="archivo" accept=".xlsx,.xls,.csv" required></p>
  <p><button class="boton" type="submit">Cargar</button></p>
</form>
<p><a href="/">← Volver</a></p>
"""


def _resultado(d: dict) -> str:
    sedes = ", ".join(f"{html.escape(str(k))} ({v})" for k, v in d["sedes"].items())
    columnas = ", ".join(f"{html.escape(k)} ← «{html.escape(str(v))}»" for k, v in d["columnas_reconocidas"].items())
    avisos = "".join(f"<li>{html.escape(a)}</li>" for a in d["avisos"]) or "<li>Ninguno.</li>"
    conjunto = html.escape(d["conjunto"])
    return f"""
<h1>Archivo cargado</h1>
<div class="ok">Nombre del conjunto: <code>{conjunto}</code>. Guárdalo: es la única forma de usarlo.</div>
<table>
<tr><td>Reportes</td><td>{d['reportes']}</td></tr>
<tr><td>Periodo</td><td>{html.escape(d['periodo'])}</td></tr>
<tr><td>Sedes</td><td>{sedes}</td></tr>
<tr><td>Potencial alto</td><td>{d['pct_potencial_alto'] if d['pct_potencial_alto'] is not None else '—'} %</td></tr>
<tr><td>Casi graves</td><td>{d['casi_graves'] if d['casi_graves'] is not None else 'no se pueden identificar'}</td></tr>
<tr><td>Sin clasificar</td><td>{d['sin_clasificar']}</td></tr>
<tr><td>Columnas reconocidas</td><td>{columnas}</td></tr>
</table>
<p><b>Avisos:</b></p><ul>{avisos}</ul>
<h2>Ahora pídeselo a Claude</h2>
<pre>Haz un diagnóstico de riesgos del conjunto {conjunto}.</pre>
<p><a href="/subir">Subir otro archivo</a> · <a href="/">Volver</a></p>
"""
