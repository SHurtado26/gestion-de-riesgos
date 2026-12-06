"""Servidor MCP del proyecto «Gestión de riesgos con datos e IA».

Expone la matriz de riesgos, la búsqueda de reportes, el modelo de potencial grave y
los indicadores del informe mensual como herramientas que Claude puede usar.
Todo se calcula en local con `src/servicio.py`; el servidor no llama a ninguna API.

Uso:
    python mcp_server/server.py      # transporte stdio (lo arranca el cliente MCP)
"""
import sys
from pathlib import Path
from typing import Annotated, Literal

from mcp.server.fastmcp import FastMCP
from mcp.types import ToolAnnotations
from pydantic import Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import servicio  # noqa: E402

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
"""

mcp = FastMCP("gestion-riesgos", instructions=INSTRUCCIONES)
SOLO_LECTURA = ToolAnnotations(readOnlyHint=True, destructiveHint=False, idempotentHint=True, openWorldHint=False)

Sector = Annotated[str | None, Field(description="Mining/minería, Metals/metalurgia u Others/otros. Vacío: todos.")]
Planta = Annotated[str | int, Field(description="Planta: 'Local_03', 'local 3' o solo '3' (hay 12, de Local_01 a Local_12).")]
Mes = Annotated[str, Field(description="Mes en formato AAAA-MM, entre 2016-01 y 2017-07, por ejemplo 2017-06.")]


# ---------------------------------------------------------------- herramientas de consulta
@mcp.tool(title="Resumen general", annotations=SOLO_LECTURA)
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
) -> dict:
    """Matriz frecuencia × severidad potencial con semáforo. Cada fila trae accidentes,
    accidentes por mes, % de potencial alto con su intervalo de confianza, niveles de 1 a 5,
    puntaje, color y si tiene pocos casos (menos de 10)."""
    return servicio.matriz(agrupar_por, sector, usar_clasificacion_ia)


@mcp.tool(title="Detalle de una planta", annotations=SOLO_LECTURA)
def detalle_planta(planta: Planta) -> dict:
    """Perfil de una planta: % de potencial alto frente al promedio, casi graves, su lugar
    en la matriz, familias de riesgo, accidentes por mes y los 5 casos recientes de
    potencial alto con su descripción."""
    return servicio.detalle_planta(planta)


@mcp.tool(title="Buscar accidentes", annotations=SOLO_LECTURA)
def buscar_accidentes(
    planta: Annotated[str | int | None, Field(description="Planta, por ejemplo 'Local_01' o '1'.")] = None,
    familia: Annotated[str | None, Field(description="Familia de riesgo en español, por ejemplo 'Caídas' o 'Cargas suspendidas'.")] = None,
    sector: Sector = None,
    potencial_alto: Annotated[bool | None, Field(description="True: solo potencial alto; False: solo potencial bajo.")] = None,
    casi_grave: Annotated[bool | None, Field(description="True: solo casi graves (lesión leve, potencial alto).")] = None,
    desde: Annotated[str | None, Field(description="Fecha inicial AAAA-MM-DD.")] = None,
    hasta: Annotated[str | None, Field(description="Fecha final AAAA-MM-DD.")] = None,
    texto: Annotated[str | None, Field(description="Palabra en inglés que debe aparecer en la descripción, por ejemplo 'hopper'.")] = None,
    limite: Annotated[int, Field(description="Máximo de reportes a devolver (1 a 50).", ge=1, le=50)] = 10,
) -> dict:
    """Reportes de accidentes que cumplen los filtros, del más reciente al más antiguo,
    con su descripción completa y el total de coincidencias."""
    return servicio.buscar_accidentes(planta, familia, sector, potencial_alto, casi_grave, desde, hasta, texto, limite)


# ---------------------------------------------------------------- modelo
@mcp.tool(title="Predecir potencial grave", annotations=SOLO_LECTURA)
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
def meses_disponibles() -> list[str]:
    """Meses con datos, en formato AAAA-MM."""
    return servicio.meses_disponibles()


@mcp.tool(title="Indicadores del mes", annotations=SOLO_LECTURA)
def indicadores_mes(mes: Mes) -> dict:
    """Cifras calculadas del mes para redactar el informe de seguimiento: accidentes y
    comparación con los 6 meses anteriores, % de potencial alto, casi graves, familias en
    rojo de los últimos 12 meses, plantas, casos destacados y reportes sin riesgo asignado."""
    return servicio.indicadores_mes(mes)


@mcp.tool(title="Verificar cifras de un informe", annotations=SOLO_LECTURA)
def verificar_cifras(
    texto: Annotated[str, Field(description="Texto del informe redactado.")],
    mes: Mes,
) -> dict:
    """Revisa que cada número del texto exista en los indicadores del mes. Úsala siempre
    antes de entregar un informe y corrige las cifras que aparezcan como no verificadas."""
    return servicio.verificar_cifras(texto, mes)


# ---------------------------------------------------------------- recursos
@mcp.resource("riesgos://taxonomia", name="taxonomia", title="Familias de riesgo", mime_type="text/markdown")
def recurso_taxonomia() -> str:
    """Las 13 familias de riesgo con su definición."""
    return servicio.taxonomia()


@mcp.resource("riesgos://metodologia", name="metodologia", title="Metodología", mime_type="application/json")
def recurso_metodologia() -> dict:
    """Escalas de frecuencia y severidad, semáforo y regla del modelo."""
    return servicio.metodologia()


@mcp.resource("riesgos://resumen", name="resumen", title="Resumen del proyecto", mime_type="application/json")
def recurso_resumen() -> dict:
    """Las cifras clave del proyecto."""
    return servicio.resumen_general()


@mcp.resource("riesgos://diccionario", name="diccionario", title="Diccionario de datos", mime_type="text/markdown")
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
def revision_mensual(mes: Mes) -> str:
    """Prepara el informe mensual de seguimiento con cifras calculadas y verificadas."""
    return f"""Prepara el informe mensual de seguimiento de accidentalidad de {mes} para el gerente de operaciones \
y el coordinador de SST del cliente. Escribes como consultor en gestión de riesgos (GTC 45, ISO 45001).

Sigue estos pasos en orden:
1. Llama a `indicadores_mes` con mes="{mes}". Esas son las únicas cifras que puedes usar.
2. Redacta el informe en español, en Markdown, con esta estructura y estas reglas:

{ESTRUCTURA_INFORME}

3. Llama a `verificar_cifras` con el texto completo del informe y mes="{mes}".
4. Si alguna cifra aparece como no verificada, corrígela o elimínala y vuelve a verificar.
5. Entrega el informe final y, al final, una línea con el resultado del chequeo \
(cuántas cifras se revisaron y si todas coinciden). Recuerda que es un borrador para que el especialista lo revise y firme."""


@mcp.prompt(title="Análisis de una planta")
def analizar_planta(planta: Planta) -> str:
    """Diagnóstico de riesgos de una planta con recomendaciones priorizadas."""
    return f"""Haz un diagnóstico de riesgos de la planta {planta} para una consultora de seguridad industrial.

1. Llama a `detalle_planta` con planta="{planta}".
2. Llama a `consultar_matriz` con agrupar_por="planta" para comparar su severidad con las demás plantas.
3. Llama a `buscar_accidentes` con planta="{planta}" y casi_grave=true (límite 5) para ver los casos leves que pudieron ser graves.

Con esos resultados, responde en español:
- **Diagnóstico** en tres frases: cómo está la planta frente al promedio y qué la distingue.
- **Riesgos prioritarios**: las familias que más pesan y por qué, con cifras de las herramientas.
- **Casos que muestran el patrón**: 2 o 3 casi graves, con la descripción traducida al español en una línea.
- **Recomendaciones**: tres acciones priorizadas según la jerarquía de controles (eliminación, sustitución, \
ingeniería, administrativos, EPP), indicando el nivel que usa cada una.
- **Límites**: la frecuencia no es comparable sin horas trabajadas y los datos son de plantas de Brasil.

Usa solo cifras que devuelvan las herramientas."""


@mcp.prompt(title="Clasificar un reporte con la taxonomía")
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


if __name__ == "__main__":
    mcp.run()
