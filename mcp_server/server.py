"""Servidor MCP del proyecto «Gestión de riesgos con datos e IA».

Expone la matriz de riesgos, la búsqueda de reportes, el modelo de potencial grave y
los indicadores del informe mensual como herramientas que Claude puede usar.
Desde la fase 5 también carga los reportes de un cliente (CSV o Excel) y aplica las
mismas herramientas a esos datos.
Todo se calcula en local con `src/servicio.py`; el servidor no llama a ninguna API.

Uso:
    python mcp_server/server.py      # transporte stdio (lo arranca el cliente MCP)

Demo pública (Render): con RIESGOS_TRANSPORTE=http escucha por HTTP en /mcp, y con
RIESGOS_MODO=demo publica solo las herramientas que no necesitan los datos de Kaggle,
precarga el Excel ficticio y agrega una página para subir archivos (mcp_server/web.py).
"""
import os
import sys
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import servicio  # noqa: E402

DEMO = os.environ.get("RIESGOS_MODO") == "demo"
HTTP = os.environ.get("RIESGOS_TRANSPORTE") == "http"

INSTRUCCIONES = """\
Servidor de análisis de accidentes industriales con la lógica de la GTC 45 / ISO 45001.
Datos: 425 accidentes de 12 plantas de minería y metalurgia de Brasil (2016–2017, Kaggle).
Es una demostración del método: no describe empresas colombianas.

Conceptos clave:
- Potencial alto: nivel potencial IV, V o VI (lo que pudo pasar, no la lesión real).
- Casi grave: lesión real nivel I con potencial alto.
- Matriz: frecuencia (accidentes por mes) × severidad (% de potencial alto), semáforo verde/amarillo/rojo.

Reglas de uso:
- Usa solo cifras que devuelvan las herramientas; no calcules ni inventes cifras nuevas.
- Para un informe mensual: llama a indicadores_mes, redacta, y antes de entregarlo llama a
  verificar_cifras con el texto. Corrige cualquier cifra que aparezca como no verificada.
- La frecuencia por planta no es comparable sin horas trabajadas; compara plantas por severidad.
- Las descripciones de los reportes están en inglés; puedes traducirlas al responder.

Datos de un cliente:
- cargar_reportes lee un CSV o Excel, reconoce las columnas y devuelve un diagnóstico. Desde ahí,
  pasa conjunto="<nombre>" a consultar_matriz, detalle_planta, buscar_accidentes,
  meses_disponibles, indicadores_mes y verificar_cifras. Sin conjunto se usan los datos del proyecto.
- Los reportes que quedan «Sin clasificar»: pídelos con pendientes_clasificar, clasifícalos tú con
  las familias válidas que devuelve y guárdalos con asignar_familias. Muestra al usuario lo que
  asignaste; es un borrador que el especialista debe revisar.
- El modelo de potencial grave se entrenó con los datos del proyecto: no lo uses con datos de clientes.
"""

INSTRUCCIONES_DEMO = """Demo pública del servidor de análisis de accidentes con la lógica de la GTC 45 / ISO 45001.
Trabaja con reportes de accidentes en Excel o CSV. Por defecto usa el conjunto «demo»: 160 reportes
FICTICIOS de 2025 en 4 sedes, creados para la prueba (no corresponden a ninguna empresa).
Si el usuario subió su propio archivo en la página /subir, usa el nombre de conjunto que le dio la página.

Conceptos clave:
- Potencial alto: nivel potencial IV, V o VI (lo que pudo pasar, no la lesión real).
- Casi grave: lesión real nivel I con potencial alto.
- Matriz: frecuencia (accidentes por mes) × severidad (% de potencial alto), semáforo verde/amarillo/rojo.

Reglas de uso:
- Usa solo cifras que devuelvan las herramientas; no calcules ni inventes cifras nuevas.
- Para un informe mensual: llama a indicadores_mes, redacta, y antes de entregarlo llama a
  verificar_cifras con el texto. Corrige cualquier cifra que aparezca como no verificada.
- Los reportes «Sin clasificar»: pídelos con pendientes_clasificar, clasifícalos con las familias
  válidas y guárdalos con asignar_familias. Es un borrador que un especialista debe revisar.
- La frecuencia por sede no es comparable sin horas trabajadas; compara sedes por severidad.
- Es una demostración: recuerda al usuario que no suba datos reales de trabajadores.
"""

if HTTP:
    # Render asigna el puerto en PORT; sin estado para que funcione aunque el servicio se reinicie
    mcp = FastMCP("gestion-riesgos", instructions=INSTRUCCIONES_DEMO if DEMO else INSTRUCCIONES,
                  host="0.0.0.0", port=int(os.environ.get("PORT", 8000)), stateless_http=True)
else:
    mcp = FastMCP("gestion-riesgos", instructions=INSTRUCCIONES_DEMO if DEMO else INSTRUCCIONES)


def solo_completo(decorador):
    """Registra la función solo fuera de la demo (necesita los datos de Kaggle, el modelo o rutas locales)."""
    return (lambda f: f) if DEMO else decorador
SOLO_LECTURA = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)
# Escriben en data/clientes/ (no tocan los datos del proyecto) y repetirlas da el mismo resultado
ESCRIBE = ToolAnnotations(readOnlyHint=False, destructiveHint=False, idempotentHint=True, openWorldHint=False)

Sector = Annotated[str | None, Field(description="Mining/minería, Metals/metalurgia u Others/otros. Vacío: todos.")]
Planta = Annotated[str | int, Field(description="Planta: 'Local_03', 'local 3' o solo '3' (hay 12, de Local_01 a Local_12).")]
Mes = Annotated[str, Field(description="Mes en formato AAAA-MM. Proyecto: 2016-01 a 2017-07; cliente: ver meses_disponibles.")]
Conjunto = Annotated[str | None, Field(description="Vacío o 'proyecto': datos del libro. Otro nombre: un archivo de cliente cargado con cargar_reportes.")]


# ---------------------------------------------------------------- herramientas de consulta
@solo_completo(mcp.tool(title="Resumen general", annotations=SOLO_LECTURA))
def resumen_general() -> dict:
    """Cifras clave del proyecto: accidentes, potencial alto, casi graves, reportes sin
    riesgo asignado, familias en rojo (antes y después de clasificar con IA) y desempeño
    del modelo. Úsala primero para tener contexto."""
    return servicio.resumen_general()


@mcp.tool(title="Consultar la matriz de riesgos", annotations=SOLO_LECTURA)
def consultar_matriz(
    agrupar_por: Annotated[Literal["familia", "planta"], Field(description="Agrupar por familia de riesgo o por planta.")] = "familia",
    sector: Sector = None,
    usar_clasificacion_ia: Annotated[bool, Field(description="True: incluye los reportes 'Sin clasificar' con la familia que asignó la IA. False: solo etiquetas originales.")] = True,
    conjunto: Conjunto = None,
) -> dict:
    """Matriz frecuencia × severidad potencial con semáforo. Cada fila trae accidentes,
    accidentes por mes, % de potencial alto con su intervalo de confianza, niveles de 1 a 5,
    puntaje, color y si tiene pocos casos (menos de 10)."""
    return servicio.matriz(agrupar_por, sector, usar_clasificacion_ia, conjunto)


@mcp.tool(title="Detalle de una planta", annotations=SOLO_LECTURA)
def detalle_planta(planta: Planta, conjunto: Conjunto = None) -> dict:
    """Perfil de una planta: % de potencial alto frente al promedio, casi graves, su lugar
    en la matriz, familias de riesgo, accidentes por mes y los 5 casos recientes de
    potencial alto con su descripción."""
    return servicio.detalle_planta(planta, conjunto)


@mcp.tool(title="Buscar accidentes", annotations=SOLO_LECTURA)
def buscar_accidentes(
    planta: Annotated[str | int | None, Field(description="Planta, por ejemplo 'Local_01' o '1' (o la sede, en datos de cliente).")] = None,
    familia: Annotated[str | None, Field(description="Familia de riesgo en español, por ejemplo 'Caídas' o 'Cargas suspendidas'.")] = None,
    sector: Sector = None,
    potencial_alto: Annotated[bool | None, Field(description="True: solo potencial alto; False: solo potencial bajo.")] = None,
    casi_grave: Annotated[bool | None, Field(description="True: solo casi graves (lesión leve, potencial alto).")] = None,
    desde: Annotated[str | None, Field(description="Fecha inicial AAAA-MM-DD.")] = None,
    hasta: Annotated[str | None, Field(description="Fecha final AAAA-MM-DD.")] = None,
    texto: Annotated[str | None, Field(description="Palabra que debe aparecer en la descripción (en inglés en el proyecto, por ejemplo 'hopper').")] = None,
    limite: Annotated[int, Field(description="Máximo de reportes a devolver (1 a 50).", ge=1, le=50)] = 10,
    conjunto: Conjunto = None,
) -> dict:
    """Reportes de accidentes que cumplen los filtros, del más reciente al más antiguo,
    con su descripción completa y el total de coincidencias."""
    return servicio.buscar_accidentes(planta, familia, sector, potencial_alto, casi_grave, desde, hasta, texto, limite, conjunto)


# ---------------------------------------------------------------- modelo
@solo_completo(mcp.tool(title="Predecir potencial grave", annotations=SOLO_LECTURA))
def predecir_potencial_grave(
    descripcion: Annotated[str, Field(description="Descripción del accidente. El modelo se entrenó en inglés: tradúcela si viene en español.")],
    sector: Annotated[str, Field(description="Mining/minería, Metals/metalurgia u Others/otros.")],
    planta: Planta,
    familia_riesgo: Annotated[str, Field(description="Familia de riesgo en español; 'Sin clasificar' si no se sabe.")],
    nivel_real: Annotated[str | int, Field(description="Nivel de la lesión real: I a V (o 1 a 5).")],
    tipo_trabajador: Annotated[str, Field(description="Employee/empleado, Third Party/contratista o Third Party (Remote)/contratista remoto.")] = "Employee",
    genero: Annotated[str, Field(description="Male/hombre o Female/mujer.")] = "Male",
    fecha: Annotated[str | None, Field(description="Fecha del accidente AAAA-MM-DD. Vacío: hoy.")] = None,
) -> dict:
    """Probabilidad de que un reporte nuevo tenga potencial de lesión grave y si debe
    generar alerta. El umbral detecta al menos el 80 % de los casos graves; en la prueba
    con 2017 el modelo detectó 49 de 60 con 70 % de precisión. Incluye advertencias
    cuando el resultado es menos confiable."""
    return servicio.predecir_potencial_grave(descripcion, sector, planta, familia_riesgo, nivel_real,
                                             tipo_trabajador, genero, fecha)


# ---------------------------------------------------------------- informe mensual
@mcp.tool(title="Meses disponibles", annotations=SOLO_LECTURA)
def meses_disponibles(conjunto: Conjunto = None) -> list[str]:
    """Meses con datos, en formato AAAA-MM."""
    return servicio.meses_disponibles(conjunto)


@mcp.tool(title="Indicadores del mes", annotations=SOLO_LECTURA)
def indicadores_mes(mes: Mes, conjunto: Conjunto = None) -> dict:
    """Cifras calculadas del mes para redactar el informe de seguimiento: accidentes y
    comparación con los 6 meses anteriores, % de potencial alto, casi graves, familias en
    rojo de los últimos 12 meses, plantas, casos destacados y reportes sin riesgo asignado."""
    return servicio.indicadores_mes(mes, conjunto)


@mcp.tool(title="Verificar cifras de un informe", annotations=SOLO_LECTURA)
def verificar_cifras(
    texto: Annotated[str, Field(description="Texto del informe redactado.")],
    mes: Mes,
    conjunto: Conjunto = None,
) -> dict:
    """Revisa que cada número del texto exista en los indicadores del mes. Úsala siempre
    antes de entregar un informe y corrige las cifras que aparezcan como no verificadas."""
    return servicio.verificar_cifras(texto, mes, conjunto)


# ---------------------------------------------------------------- datos de un cliente (fase 5)
@solo_completo(mcp.tool(title="Cargar reportes de un cliente", annotations=ESCRIBE))
def cargar_reportes(
    ruta: Annotated[str, Field(description="Ruta completa del archivo .csv, .xlsx o .xls.")],
    nombre: Annotated[str | None, Field(description="Nombre corto para el conjunto, por ejemplo 'cliente_a'. Vacío: el nombre del archivo.")] = None,
    hoja: Annotated[str | None, Field(description="Hoja del Excel. Vacío: la primera.")] = None,
    columnas: Annotated[dict[str, str] | None, Field(description="Solo si no reconoce alguna columna: campo -> columna del archivo, por ejemplo {\"fecha\": \"F. evento\"}. Campos: fecha, planta, descripcion, nivel_real, nivel_potencial, familia_origen, sector, tipo_trabajador, area, id_origen.")] = None,
) -> dict:
    """Carga los reportes de accidentes de un cliente. Reconoce columnas con otros nombres,
    convierte la gravedad (I–VI, 1–6 o Leve/Moderado/Serio/Grave/Muy grave) y lleva el tipo
    de riesgo a las 13 familias. Devuelve un diagnóstico: periodo, sedes, columnas
    reconocidas, % de potencial alto, casi graves, reportes sin clasificar y avisos.
    Guarda una copia normalizada en data/clientes/ (no modifica el archivo original)."""
    return servicio.cargar_reportes(ruta, nombre, hoja, columnas)


@mcp.tool(title="Conjuntos de datos disponibles", annotations=SOLO_LECTURA)
def conjuntos_disponibles() -> dict:
    """Los datos del proyecto y los conjuntos de clientes ya cargados."""
    return servicio.conjuntos_disponibles()


@mcp.tool(title="Diagnóstico de un conjunto", annotations=SOLO_LECTURA)
def diagnostico_conjunto(conjunto: Annotated[str, Field(description="Nombre del conjunto de cliente.")]) -> dict:
    """Diagnóstico de un conjunto de cliente ya cargado (el mismo que devuelve cargar_reportes)."""
    return servicio.diagnostico_conjunto(conjunto)


@mcp.tool(title="Reportes pendientes de clasificar", annotations=SOLO_LECTURA)
def pendientes_clasificar(
    conjunto: Annotated[str, Field(description="Nombre del conjunto de cliente.")],
    limite: Annotated[int, Field(description="Máximo de reportes a devolver (1 a 50).", ge=1, le=50)] = 20,
) -> dict:
    """Reportes del cliente cuyo tipo de riesgo no encajó en ninguna familia, con su
    descripción y las familias válidas. Clasifícalos y guárdalos con asignar_familias."""
    return servicio.pendientes_clasificar(conjunto, limite)


@mcp.tool(title="Asignar familias de riesgo", annotations=ESCRIBE)
def asignar_familias(
    conjunto: Annotated[str, Field(description="Nombre del conjunto de cliente.")],
    asignaciones: Annotated[list[dict], Field(description="Lista de {\"id_reporte\": 12, \"familia\": \"Caídas\", \"peligro\": \"escalera sin apoyo\"}. 'peligro' es opcional (2 a 5 palabras).")],
) -> dict:
    """Guarda la familia que asignaste a cada reporte pendiente. Los marca como clasificados
    por Claude para que la matriz y el informe los incluyan. Devuelve cuántos se guardaron,
    los errores y cuántos quedan pendientes."""
    return servicio.asignar_familias(conjunto, asignaciones)


# ---------------------------------------------------------------- recursos
@mcp.resource("riesgos://taxonomia", name="taxonomia", title="Familias de riesgo", mime_type="text/markdown")
def recurso_taxonomia() -> str:
    """Las 13 familias de riesgo con su definición."""
    return servicio.taxonomia()


@solo_completo(mcp.resource("riesgos://metodologia", name="metodologia", title="Metodología", mime_type="application/json"))
def recurso_metodologia() -> dict:
    """Escalas de frecuencia y severidad, semáforo y regla del modelo."""
    return servicio.metodologia()


@solo_completo(mcp.resource("riesgos://resumen", name="resumen", title="Resumen del proyecto", mime_type="application/json"))
def recurso_resumen() -> dict:
    """Las cifras clave del proyecto."""
    return servicio.resumen_general()


@solo_completo(mcp.resource("riesgos://diccionario", name="diccionario", title="Diccionario de datos", mime_type="text/markdown"))
def recurso_diccionario() -> str:
    """Qué significa cada campo de un reporte."""
    return """\
# Diccionario de datos
- **id_reporte**: número del reporte en el archivo original.
- **fecha**: fecha del accidente (2016-01-01 a 2017-07-09).
- **pais**: país anonimizado (Country_01 a Country_03).
- **planta**: planta anonimizada (Local_01 a Local_12).
- **sector**: Mining (minería), Metals (metalurgia) u Others.
- **tipo_trabajador**: Employee (empleado), Third Party (contratista) o Third Party (Remote).
- **nivel_real**: gravedad de lo que ocurrió, de I (leve) a V.
- **nivel_potencial**: gravedad de lo que pudo ocurrir, de I a VI. Nunca es menor que el real.
- **potencial_alto**: nivel potencial IV, V o VI.
- **casi_grave**: nivel real I con potencial alto.
- **familia**: familia de riesgo; si el reporte decía "Others", la asignó la IA (Claude Haiku 5.5).
- **descripcion**: relato del accidente, en inglés.
"""


# ---------------------------------------------------------------- plantillas (prompts)
ESTRUCTURA_INFORME = (ROOT / "src" / "prompts" / "informe_mensual_v1.md").read_text(encoding="utf-8")
ESTRUCTURA_INFORME = ESTRUCTURA_INFORME[ESTRUCTURA_INFORME.index("## Resumen del mes"):]


@mcp.prompt(title="Revisión mensual de accidentalidad")
def revision_mensual(mes: Mes, conjunto: Conjunto = None) -> str:
    """Prepara el informe mensual de seguimiento con cifras calculadas y verificadas."""
    arg = f', conjunto="{conjunto}"' if conjunto and conjunto.strip().lower() != "proyecto" else ""
    return f"""Prepara el informe mensual de seguimiento de accidentalidad de {mes} para el gerente de operaciones \
y el coordinador de SST del cliente. Escribes como consultor en gestión de riesgos (GTC 45, ISO 45001).

Sigue estos pasos en orden:
1. Llama a `indicadores_mes` con mes="{mes}"{arg}. Esas son las únicas cifras que puedes usar.
2. Redacta el informe en español, en Markdown, con esta estructura y estas reglas:

{ESTRUCTURA_INFORME}

3. Llama a `verificar_cifras` con el texto completo del informe, mes="{mes}"{arg}.
4. Si alguna cifra aparece como no verificada, corrígela o elimínala y vuelve a verificar.
5. Entrega el informe final y, al final, una línea con el resultado del chequeo \
(cuántas cifras se revisaron y si todas coinciden). Recuerda que es un borrador para que el especialista lo revise y firme."""


@mcp.prompt(title="Análisis de una planta")
def analizar_planta(planta: Planta, conjunto: Conjunto = None) -> str:
    """Diagnóstico de riesgos de una planta con recomendaciones priorizadas."""
    cliente = bool(conjunto and conjunto.strip().lower() != "proyecto")
    arg = f', conjunto="{conjunto}"' if cliente else ""
    limites = ("los reportes vienen del archivo del cliente y la frecuencia no es comparable sin horas trabajadas"
               if cliente else "la frecuencia no es comparable sin horas trabajadas y los datos son de plantas de Brasil")
    return f"""Haz un diagnóstico de riesgos de la planta {planta} para una consultora de seguridad industrial.

1. Llama a `detalle_planta` con planta="{planta}"{arg}.
2. Llama a `consultar_matriz` con agrupar_por="planta"{arg} para comparar su severidad con las demás plantas.
3. Llama a `buscar_accidentes` con planta="{planta}"{arg} y casi_grave=true (límite 5) para ver los casos leves que pudieron ser graves.

Con esos resultados, responde en español:
- **Diagnóstico** en tres frases: cómo está la planta frente al promedio y qué la distingue.
- **Riesgos prioritarios**: las familias que más pesan y por qué, con cifras de las herramientas.
- **Casos que muestran el patrón**: 2 o 3 casi graves, con la descripción en español en una línea.
- **Recomendaciones**: tres acciones priorizadas según la jerarquía de controles (eliminación, sustitución, \
ingeniería, administrativos, EPP), indicando el nivel que usa cada una.
- **Límites**: {limites}.

Usa solo cifras que devuelvan las herramientas."""


@solo_completo(mcp.prompt(title="Clasificar un reporte con la taxonomía"))
def clasificar_con_taxonomia(
    descripcion: Annotated[str, Field(description="Descripción del accidente, en español o inglés.")],
) -> str:
    """Asigna la familia de riesgo a un reporte con las 13 familias del proyecto y estima su potencial."""
    return f"""Clasifica este reporte de accidente con la taxonomía del proyecto.

Descripción:
\"\"\"{descripcion}\"\"\"

{servicio.taxonomia()}

Responde en español con:
- **Familia**: exactamente una de la lista.
- **Peligro concreto**: de 2 a 5 palabras.
- **Confianza**: alta, media o baja.
- **Justificación**: una frase que cite el hecho clave de la descripción.

Después, si la descripción trae datos suficientes, llama a `predecir_potencial_grave` (traduce la descripción \
al inglés para el modelo y pregunta los datos que falten, como planta, sector o nivel real, en vez de inventarlos) \
e informa la probabilidad y si hay alerta, con sus advertencias."""


@solo_completo(mcp.prompt(title="Diagnóstico de los datos de un cliente"))
def diagnostico_cliente(
    ruta: Annotated[str, Field(description="Ruta completa del CSV o Excel con los reportes del cliente.")],
    nombre: Annotated[str | None, Field(description="Nombre corto para el conjunto, por ejemplo 'cliente_a'.")] = None,
) -> str:
    """Carga los reportes de un cliente, clasifica los pendientes y entrega un primer diagnóstico."""
    arg = f', nombre="{nombre}"' if nombre else ""
    paso1 = (f'Llama a `cargar_reportes` con ruta="{ruta}"{arg}. Cuéntale al usuario qué columnas se reconocieron, '
             "el periodo, las sedes y los avisos. Si falta una columna obligatoria, pregúntale cuál es antes de seguir.")
    return _texto_diagnostico(paso1)


def _texto_diagnostico(paso1: str) -> str:
    return f"""Haz un primer diagnóstico de riesgos con los reportes de accidentes de un cliente.

1. {paso1}
2. Si hay reportes «Sin clasificar», llama a `pendientes_clasificar` y asigna a cada uno exactamente una de las \
familias válidas según su descripción (con un peligro concreto de 2 a 5 palabras). Guarda todo con \
`asignar_familias` y repite hasta que no queden pendientes. Muestra una tabla corta con lo que asignaste.
3. Llama a `consultar_matriz` con el conjunto (por familia y por planta) y a `buscar_accidentes` con casi_grave=true.

Responde en español con:
- **Calidad de los datos**: qué trae el archivo, qué falta y qué debería empezar a registrar el cliente.
- **Riesgos prioritarios**: familias en rojo con sus cifras.
- **Sedes**: cuál tiene más severidad (no compares frecuencia sin horas trabajadas).
- **Casi graves**: 2 o 3 casos que muestran el patrón.
- **Recomendaciones**: tres acciones según la jerarquía de controles, indicando el nivel de cada una.

Usa solo cifras que devuelvan las herramientas. No uses `predecir_potencial_grave`: el modelo se entrenó con \
otros datos. Aclara que la clasificación es un borrador que el especialista debe revisar."""


if DEMO:
    @mcp.prompt(title="Diagnóstico de los datos de un cliente")
    def diagnostico_cliente(
        conjunto: Annotated[str, Field(description="Nombre del conjunto que dio la página de subida, o 'demo' para el Excel ficticio.")] = "demo",
    ) -> str:
        """Revisa un conjunto ya subido, clasifica los pendientes y entrega un primer diagnóstico."""
        paso1 = (f'Llama a `diagnostico_conjunto` con conjunto="{conjunto}". Cuéntale al usuario qué columnas se '
                 "reconocieron, el periodo, las sedes y los avisos. En los pasos siguientes pasa siempre "
                 f'conjunto="{conjunto}".')
        return _texto_diagnostico(paso1)

    from web import registrar_paginas  # noqa: E402
    registrar_paginas(mcp)


if __name__ == "__main__":
    mcp.run(transport="streamable-http" if HTTP else "stdio")
