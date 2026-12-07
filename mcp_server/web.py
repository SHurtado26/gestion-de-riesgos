"""Páginas web de la demo pública: portada con instrucciones y subida de archivos.

Un servidor MCP alojado no puede leer archivos del computador de quien lo usa, así que la
demo agrega una página donde se sube el Excel o CSV. La página lo carga con la misma
función del servidor local y devuelve el nombre del conjunto para usarlo con Claude.

El diseño sigue el de las páginas sin tecnicismos del libro (interactivo/resumen.html y
interactivo/conversar.html): franja de seguridad, amarillo de señalización y semáforo.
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
SITIO = "https://shurtado26.github.io/gestion-de-riesgos"
REPO = "https://github.com/SHurtado26/gestion-de-riesgos"
MAX_BYTES = 5 * 1024 * 1024
EXTENSIONES = {".xlsx", ".xls", ".csv"}

CAMPOS = {"fecha": "Fecha", "planta": "Sede", "descripcion": "Qué pasó", "familia_origen": "Tipo de riesgo",
          "nivel_real": "Lo que pasó (gravedad)", "nivel_potencial": "Lo que pudo pasar (gravedad)",
          "tipo_trabajador": "Tipo de trabajador", "area": "Área", "sector": "Sector", "id_origen": "Número del reporte"}

ESTILO = """
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Barlow+Condensed:wght@600;700&family=IBM+Plex+Sans:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500&display=swap">
<style>
:root {
  --bg: #f6f5f1; --surface: #ffffff; --fg: #1d232b; --muted: #5b6470; --line: #dcdad2;
  --accent: #9a6b00; --accent-fill: #f2b705; --accent-soft: #fbefc8; --ink-on-accent: #1d232b;
  --ok: #2f7d4f; --ok-soft: #dcefe3; --crit: #c0392b; --crit-soft: #f6d5d0; --chip: #eceae3;
  --font-display: "Barlow Condensed", "Arial Narrow", sans-serif;
  --font-body: "IBM Plex Sans", "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  --font-mono: "IBM Plex Mono", ui-monospace, Consolas, monospace;
  color-scheme: light;
}
@media (prefers-color-scheme: dark) {
  :root {
    --bg: #14171b; --surface: #1c2026; --fg: #e8e6df; --muted: #a2a9b3; --line: #313740;
    --accent: #f2c230; --accent-fill: #f2b705; --accent-soft: #3a3115; --ink-on-accent: #14171b;
    --ok: #5dbb84; --ok-soft: #1d3326; --crit: #ef6b5b; --crit-soft: #47231f; --chip: #2a2f37;
    color-scheme: dark;
  }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font-family: var(--font-body); font-size: 17px; line-height: 1.6; }
a { color: var(--accent); text-underline-offset: 3px; }
a:focus-visible, button:focus-visible, label:focus-within { outline: 3px solid var(--accent-fill); outline-offset: 2px; }
.hazard { height: 10px; background: repeating-linear-gradient(-45deg, var(--accent-fill) 0 14px, var(--fg) 14px 28px); }
.wrap { max-width: 860px; margin: 0 auto; padding: 0 max(18px, env(safe-area-inset-left, 0px)); }
header.hero { padding-block: 2.6rem 2.2rem; border-bottom: 1px solid var(--line); }
.eyebrow { font-family: var(--font-mono); font-size: 0.78rem; letter-spacing: 0.08em; text-transform: uppercase; color: var(--muted); }
h1, h2, h3 { font-family: var(--font-display); line-height: 1.08; margin: 0; text-wrap: balance; }
h1 { font-size: clamp(2.3rem, 6vw, 3.6rem); margin-top: 0.4rem; }
h2 { font-size: clamp(1.7rem, 4vw, 2.2rem); }
h3 { font-size: 1.3rem; }
.lede { font-size: 1.15rem; color: var(--muted); max-width: 62ch; margin: 0.9rem 0 0; }
.lede strong { color: var(--fg); }
section { padding-block: 2.4rem; border-bottom: 1px solid var(--line); display: grid; gap: 1rem; }
section > p { margin: 0; max-width: 64ch; }
.tag { font-family: var(--font-mono); font-size: 0.8rem; color: var(--ink-on-accent); background: var(--accent-fill); padding: 0.1rem 0.5rem; border-radius: 2px; justify-self: start; }
.banner { display: grid; grid-template-columns: 1.6rem minmax(0, 1fr); gap: 0.7rem; align-items: start; padding: 0.9rem 1rem; border-left: 4px solid var(--accent-fill); background: var(--accent-soft); margin-top: 1.4rem; max-width: 70ch; }
.banner.ok { border-left-color: var(--ok); background: var(--ok-soft); }
.banner.error { border-left-color: var(--crit); background: var(--crit-soft); }
.banner p { margin: 0; } .banner p + p { margin-top: 0.3rem; }
.banner svg { color: var(--accent); margin-top: 0.15rem; }
.banner.ok svg { color: var(--ok); } .banner.error svg { color: var(--crit); }
.steps { display: grid; gap: 0.8rem; counter-reset: s; }
.stp { display: grid; grid-template-columns: 2.6rem minmax(0, 1fr); gap: 1rem; align-items: start; background: var(--surface); border: 1px solid var(--line); padding: 1rem 1.1rem; counter-increment: s; }
.stp::before { content: counter(s); font-family: var(--font-display); font-size: 2rem; font-weight: 700; line-height: 1; color: var(--accent); }
.stp p { margin: 0.25rem 0 0; color: var(--muted); }
.stp p strong { color: var(--fg); }
.copy { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin-top: 0.6rem; }
.copy code { font-family: var(--font-mono); font-size: 0.88rem; background: var(--chip); padding: 0.35rem 0.6rem; border-radius: 2px; word-break: break-all; }
.copy .lbl { font-size: 0.85rem; color: var(--muted); min-width: 9.5rem; }
button.cp { font: inherit; font-size: 0.85rem; font-weight: 600; cursor: pointer; padding: 0.3rem 0.75rem; border: 1.5px solid var(--fg); background: var(--surface); color: var(--fg); border-radius: 2px; }
button.cp.done { background: var(--ok); border-color: var(--ok); color: #fff; }
.btn { display: inline-flex; align-items: center; gap: 0.5rem; font: inherit; font-weight: 600; font-size: 1rem; cursor: pointer; padding: 0.6rem 1.1rem; border-radius: 2px; text-decoration: none;
       background: var(--accent-fill); color: var(--ink-on-accent); border: 1.5px solid var(--accent-fill); }
.btn.sec { background: var(--surface); color: var(--fg); border-color: var(--fg); }
.btn-row { display: flex; flex-wrap: wrap; gap: 0.6rem; }
.kpis { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 1rem; }
.kpi { border-top: 4px solid var(--accent-fill); padding-top: 0.5rem; display: grid; gap: 0.15rem; }
.kpi.red { border-top-color: var(--crit); }
.kpi .big { font-family: var(--font-display); font-size: clamp(2.1rem, 6vw, 2.9rem); font-weight: 700; line-height: 1; }
.kpi span:last-child { color: var(--muted); font-size: 0.92rem; line-height: 1.35; }
.drop { display: grid; justify-items: center; gap: 0.4rem; text-align: center; padding: 2rem 1rem; border: 2px dashed var(--line); background: var(--surface); cursor: pointer; transition: border-color .2s, background .2s; }
.drop:hover, .drop.over { border-color: var(--accent-fill); background: var(--accent-soft); }
.drop svg { color: var(--accent); }
.drop b { font-size: 1.05rem; }
.drop span { color: var(--muted); font-size: 0.92rem; }
.drop input { position: absolute; width: 1px; height: 1px; opacity: 0; }
.drop .file { font-family: var(--font-mono); font-size: 0.88rem; color: var(--fg); }
.reqs { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 0.5rem 1.2rem; padding: 0; margin: 0; list-style: none; }
.reqs li { display: grid; grid-template-columns: 1.2rem minmax(0, 1fr); gap: 0.5rem; font-size: 0.95rem; }
.reqs svg { color: var(--ok); margin-top: 0.3rem; }
.map { display: grid; gap: 0.4rem; }
.map-row { display: grid; grid-template-columns: minmax(0, 1fr) 1.8rem minmax(0, 1fr); align-items: center; gap: 0.4rem; }
.map-row span { padding: 0.45rem 0.7rem; border: 1px solid var(--line); background: var(--surface); font-size: 0.93rem; }
.map-row .src { font-family: var(--font-mono); font-size: 0.85rem; }
.map-row .dst { font-weight: 600; }
.map-row .ar { border: 0; background: none; text-align: center; color: var(--accent); font-weight: 700; padding: 0; }
.chips { display: flex; flex-wrap: wrap; gap: 0.45rem; }
.chips span { font-size: 0.9rem; padding: 0.2rem 0.7rem; border-radius: 999px; background: var(--chip); }
.chips span b { font-family: var(--font-mono); font-weight: 500; margin-left: 0.3rem; color: var(--muted); }
ul.avisos { margin: 0; padding-left: 1.2rem; }
footer { padding-block: 2.2rem 3rem; color: var(--muted); font-size: 0.92rem; }
footer .links { display: flex; flex-wrap: wrap; gap: 0.6rem 1.4rem; margin-bottom: 0.9rem; font-size: 1rem; }
@media (max-width: 680px) {
  body { font-size: 16px; }
  .kpis { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .reqs { grid-template-columns: minmax(0, 1fr); }
  .copy .lbl { min-width: 0; width: 100%; }
}
</style>
"""

COPIAR = """
<script>
document.querySelectorAll("button.cp").forEach(b => b.addEventListener("click", async () => {
  const t = document.getElementById(b.dataset.copy).textContent;
  try { await navigator.clipboard.writeText(t); } catch (e) {
    const r = document.createRange(); r.selectNodeContents(document.getElementById(b.dataset.copy));
    const s = getSelection(); s.removeAllRanges(); s.addRange(r); document.execCommand("copy");
  }
  b.textContent = "Copiado"; b.classList.add("done");
  setTimeout(() => { b.textContent = "Copiar"; b.classList.remove("done"); }, 1600);
}));
</script>
"""


def _svg(cuerpo: str, tam: int = 22) -> str:
    return (f'<svg viewBox="0 0 24 24" width="{tam}" height="{tam}" fill="none" stroke="currentColor" '
            f'stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{cuerpo}</svg>')


ICO_AVISO = _svg('<path d="M12 3l9.5 17h-19z"/><path d="M12 10v4.5M12 17.5v.01"/>')
ICO_OK = _svg('<circle cx="12" cy="12" r="9"/><path d="M8 12.5l3 3 5-6"/>')
ICO_ERROR = _svg('<circle cx="12" cy="12" r="9"/><path d="M9 9l6 6M15 9l-6 6"/>')
ICO_SUBIR = _svg('<path d="M12 15V4M7.5 8.5L12 4l4.5 4.5"/><path d="M4 14v5a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-5"/>', 20)
ICO_ARCHIVO = _svg('<path d="M6 3h9l4 4v14H6z"/><path d="M14 3v5h5"/><path d="M9 12l6 6M15 12l-6 6"/>', 40)
ICO_CHECK = _svg('<path d="M4 12.5l5 5L20 6.5"/>', 16)


def _pagina(titulo: str, cuerpo: str) -> HTMLResponse:
    return HTMLResponse(
        "<!DOCTYPE html><html lang='es'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1, viewport-fit=cover'>"
        f"<title>{html.escape(titulo)}</title>{ESTILO}</head><body>"
        f"<div class='hazard' aria-hidden='true'></div>{cuerpo}{_pie()}{COPIAR}</body></html>")


def _pie() -> str:
    return f"""
<footer><div class="wrap">
  <div class="links">
    <a href="{SITIO}/conversar.html">Cómo funciona, sin tecnicismos</a>
    <a href="{SITIO}/resumen.html">Lo que encontramos en los datos</a>
    <a href="{SITIO}/mcp.html">Capítulo técnico del servidor</a>
    <a href="{REPO}">Código en GitHub</a>
  </div>
  <p>Proyecto personal de Santiago Hurtado Jiménez, orientado al trabajo de una consultora en gestión de riesgos.
  Los archivos de ejemplo son ficticios y no corresponden a ninguna empresa real.</p>
</div></footer>"""


def _copiable(id_: str, texto: str, etiqueta: str = "") -> str:
    lbl = f'<span class="lbl">{etiqueta}</span>' if etiqueta else ""
    return (f'<div class="copy">{lbl}<code id="{id_}">{html.escape(texto)}</code>'
            f'<button type="button" class="cp" data-copy="{id_}">Copiar</button></div>')


def _num(x, decimales: int = 1) -> str:
    """Número con coma decimal, como se escribe en español."""
    return f"{x:.{decimales}f}".replace(".", ",") if isinstance(x, float) else str(x)


def _kpis(d: dict) -> str:
    pct = f"{_num(d['pct_potencial_alto'])} %" if d.get("pct_potencial_alto") is not None else "—"
    casi = d["casi_graves"] if d.get("casi_graves") is not None else "—"
    return f"""
<div class="kpis">
  <div class="kpi"><span class="big">{d['reportes']}</span><span>reportes, {len(d['sedes'])} sedes</span></div>
  <div class="kpi red"><span class="big">{pct}</span><span>pudieron terminar en lesión grave</span></div>
  <div class="kpi red"><span class="big">{casi}</span><span>casi graves: leves por suerte</span></div>
  <div class="kpi"><span class="big">{d['sin_clasificar']}</span><span>sin tipo de riesgo, para que Claude los clasifique</span></div>
</div>"""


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
        try:
            demo = _kpis(servicio.diagnostico_conjunto("demo"))
        except Exception:
            demo = ""
        return _pagina("Gestión de riesgos con datos e IA · demo", f"""
<header class="hero"><div class="wrap">
  <div class="eyebrow">Demo pública · servidor MCP para Claude</div>
  <h1>Pregúntale a tus reportes de accidentes</h1>
  <p class="lede">Conecta este servidor a Claude y conversa con un archivo de reportes: <strong>matriz de riesgos con
  semáforo, casi graves, clasificación de reportes e informe del mes</strong>. Las cifras las calcula el servidor con la
  lógica de la GTC 45 / ISO 45001; Claude solo redacta.</p>
  <div class="banner">{ICO_AVISO}<div><p><strong>Es una demostración con datos ficticios.</strong> No pide usuario ni
  contraseña y los archivos se borran al reiniciarse, así que no subas reportes reales de trabajadores.</p></div></div>
</div></header>

<main class="wrap">
  <section>
    <span class="tag">Cómo probarlo</span>
    <h2>Tres pasos, sin instalar nada</h2>
    <div class="steps">
      <div class="stp"><div>
        <h3>Conecta Claude</h3>
        <p>En <strong>claude.ai</strong>: Configuración → Conectores → <strong>Agregar conector personalizado</strong>, y
        pega la dirección. Luego actívalo en un chat nuevo desde el botón <strong>+</strong> o el de herramientas.</p>
        {_copiable("url", url_mcp, "Dirección del servidor")}
        {_copiable("cc", f"claude mcp add --transport http gestion-riesgos {url_mcp}", "En Claude Code")}
      </div></div>
      <div class="stp"><div>
        <h3>Pregunta</h3>
        <p>Ya hay un archivo cargado con el nombre <strong>demo</strong>. Copia una pregunta para empezar:</p>
        {_copiable("q1", "Haz un diagnóstico de riesgos del conjunto demo.")}
        {_copiable("q2", "¿Qué sede tiene más severidad y por qué?")}
        {_copiable("q3", "Clasifica los reportes que están sin clasificar y muéstrame qué asignaste.")}
        {_copiable("q4", "Haz la revisión mensual de junio de 2025.")}
      </div></div>
      <div class="stp"><div>
        <h3>Prueba con otro archivo (opcional)</h3>
        <p>Sube un Excel o CSV de reportes. La página te da un nombre de conjunto para usar con Claude.</p>
        <div class="btn-row" style="margin-top:.7rem"><a class="btn" href="/subir">{ICO_SUBIR} Subir un archivo</a></div>
      </div></div>
    </div>
  </section>

  <section>
    <span class="tag">El archivo de ejemplo</span>
    <h2>Lo que ya está cargado</h2>
    <p>160 reportes ficticios de 2025 en cuatro sedes: Planta Norte, Planta Sur, Centro Logístico y Obra Puerto.
    Las cifras cambian si alguien clasifica los pendientes.</p>
    {demo}
  </section>
</main>
""")

    @mcp.custom_route("/subir", methods=["GET"])
    async def formulario(request: Request):
        return _pagina("Subir reportes · demo", _formulario())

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
            return _pagina("Subir reportes · demo", _formulario(mensaje))
        except Exception:
            return _pagina("Subir reportes · demo", _formulario(
                "No pude leer el archivo. Revisa que sea un Excel o CSV con una fila de encabezados."))
        return _pagina("Archivo cargado · demo", _resultado(diag))

    @mcp.custom_route("/salud", methods=["GET"])
    async def salud(request: Request):
        return JSONResponse({"estado": "ok"})


def _formulario(error: str | None = None) -> str:
    aviso = (f'<div class="banner error">{ICO_ERROR}<div><p>{html.escape(error)}</p></div></div>' if error else
             f'<div class="banner">{ICO_AVISO}<div><p>Solo datos de prueba o anonimizados: la demo es pública.</p></div></div>')
    reqs = "".join(f"<li>{ICO_CHECK}<span>{t}</span></li>" for t in [
        "<b>Fecha</b> del accidente", "<b>Sede</b>, planta u obra", "<b>Descripción</b> de lo que pasó",
        "<b>Gravedad</b> real o potencial: I–VI, 1–6 o palabras (Leve, Grave…)",
        "Los nombres de las columnas pueden variar", "Excel o CSV · máximo 5 MB y 5.000 reportes"])
    return f"""
<header class="hero"><div class="wrap">
  <div class="eyebrow"><a href="/">← Demo</a> · Subir reportes</div>
  <h1>Sube un archivo de reportes</h1>
  <p class="lede">El servidor reconoce las columnas, convierte la gravedad a una sola escala y te devuelve un
  <strong>nombre de conjunto</strong> para pedirle el análisis a Claude.</p>
  {aviso}
</div></header>
<main class="wrap">
  <section>
    <form method="post" enctype="multipart/form-data" style="display:grid;gap:1rem">
      <label class="drop" id="drop">
        {ICO_ARCHIVO}
        <b>Haz clic para elegir el archivo o arrástralo aquí</b>
        <span>.xlsx, .xls o .csv</span>
        <span class="file" id="nombre-archivo"></span>
        <input type="file" name="archivo" id="archivo" accept=".xlsx,.xls,.csv" required>
      </label>
      <div class="btn-row"><button class="btn" type="submit">{ICO_SUBIR} Cargar</button>
      <a class="btn sec" href="/">Cancelar</a></div>
    </form>
  </section>
  <section>
    <span class="tag">Qué necesita el archivo</span>
    <ul class="reqs">{reqs}</ul>
  </section>
</main>
<script>
(() => {{
  const drop = document.getElementById("drop"), input = document.getElementById("archivo"),
        nombre = document.getElementById("nombre-archivo");
  const mostrar = () => {{ nombre.textContent = input.files.length ? input.files[0].name : ""; }};
  input.addEventListener("change", mostrar);
  ["dragenter", "dragover"].forEach(e => drop.addEventListener(e, ev => {{ ev.preventDefault(); drop.classList.add("over"); }}));
  ["dragleave", "drop"].forEach(e => drop.addEventListener(e, ev => {{ ev.preventDefault(); drop.classList.remove("over"); }}));
  drop.addEventListener("drop", ev => {{ if (ev.dataTransfer.files.length) {{ input.files = ev.dataTransfer.files; mostrar(); }} }});
}})();
</script>
"""


def _resultado(d: dict) -> str:
    conjunto = d["conjunto"]
    sedes = "".join(f"<span>{html.escape(str(k))}<b>{v}</b></span>" for k, v in d["sedes"].items())
    filas = "".join(
        f'<div class="map-row"><span class="src">{html.escape(str(col))}</span><span class="ar">→</span>'
        f'<span class="dst">{CAMPOS.get(campo, campo)}</span></div>'
        for campo, col in sorted(d["columnas_reconocidas"].items(),
                                 key=lambda kv: list(CAMPOS).index(kv[0]) if kv[0] in CAMPOS else 99))
    avisos = ("<ul class='avisos'>" + "".join(f"<li>{html.escape(a)}</li>" for a in d["avisos"]) + "</ul>"
              if d["avisos"] else "<p>Ninguno: el archivo trae todo lo necesario.</p>")
    return f"""
<header class="hero"><div class="wrap">
  <div class="eyebrow"><a href="/">← Demo</a> · Archivo cargado</div>
  <h1>Listo: tu archivo se llama <span style="color:var(--accent)">{html.escape(conjunto)}</span></h1>
  <div class="banner ok">{ICO_OK}<div><p><strong>Guarda este nombre:</strong> es la única forma de usar el archivo
  con Claude. Se borra cuando la demo se reinicia.</p>{_copiable("conj", conjunto)}</div></div>
</div></header>
<main class="wrap">
  <section>
    <span class="tag">Primer vistazo</span>
    <h2>Lo que encontró el servidor</h2>
    <p>Periodo: <strong>{html.escape(d['periodo'])}</strong>.</p>
    {_kpis(d)}
    <div class="chips">{sedes}</div>
  </section>
  <section>
    <span class="tag">Siguiente paso</span>
    <h2>Pídeselo a Claude</h2>
    <p>Con el conector activo en un chat nuevo, copia una de estas preguntas:</p>
    {_copiable("pedir", f"Haz un diagnóstico de riesgos del conjunto {conjunto}.")}
    {_copiable("pedir2", f"Clasifica los reportes sin clasificar del conjunto {conjunto} y muéstrame qué asignaste.")}
  </section>
  <section>
    <span class="tag">Cómo leyó el archivo</span>
    <h2>Columnas reconocidas</h2>
    <div class="map">{filas}</div>
    <h3 style="margin-top:.6rem">Avisos</h3>
    {avisos}
    <div class="btn-row"><a class="btn sec" href="/subir">Subir otro archivo</a><a class="btn sec" href="/">Volver a la demo</a></div>
  </section>
</main>
"""
