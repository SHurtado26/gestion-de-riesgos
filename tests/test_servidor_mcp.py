"""Prueba de punta a punta del servidor MCP: un cliente lo arranca por stdio, como lo
haría Claude, lista lo que expone y llama a sus herramientas.

Uso (desde la carpeta del proyecto):  python -m pytest -q tests/test_servidor_mcp.py
"""
import asyncio
import json
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
SERVIDOR = ROOT / "mcp_server" / "server.py"
DATOS = ROOT / "data" / "raw" / "IHMStefanini_industrial_safety_and_health_database_with_accidents_description.csv"
pytestmark = pytest.mark.skipif(not DATOS.exists(), reason="faltan los datos de Kaggle en data/raw/")

HERRAMIENTAS = {"resumen_general", "consultar_matriz", "detalle_planta", "buscar_accidentes",
                "predecir_potencial_grave", "meses_disponibles", "indicadores_mes", "verificar_cifras",
                "cargar_reportes", "conjuntos_disponibles", "diagnostico_conjunto", "pendientes_clasificar",
                "asignar_familias"}
ESCRIBEN = {"cargar_reportes", "asignar_familias"}       # solo escriben en data/clientes/
RECURSOS = {"riesgos://taxonomia", "riesgos://metodologia", "riesgos://resumen", "riesgos://diccionario"}


def _datos(resultado):
    """Contenido estructurado de una llamada (o el JSON del primer bloque de texto)."""
    if resultado.structuredContent is not None:
        sc = resultado.structuredContent
        return sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc
    return json.loads(resultado.content[0].text)


async def _sesion(trabajo):
    params = StdioServerParameters(command=sys.executable, args=[str(SERVIDOR)], cwd=str(ROOT))
    async with stdio_client(params) as (lectura, escritura):
        async with ClientSession(lectura, escritura) as sesion:
            info = await sesion.initialize()
            return await trabajo(sesion, info)


def test_servidor_expone_herramientas_y_recursos():
    async def trabajo(sesion, info):
        assert info.serverInfo.name == "gestion-riesgos"
        assert "GTC 45" in (info.instructions or "")
        herramientas = (await sesion.list_tools()).tools
        assert {h.name for h in herramientas} == HERRAMIENTAS
        for h in herramientas:
            assert h.description and h.annotations.readOnlyHint is (h.name not in ESCRIBEN)
            assert h.annotations.destructiveHint is False
        recursos = (await sesion.list_resources()).resources
        assert {str(r.uri) for r in recursos} == RECURSOS
    asyncio.run(_sesion(trabajo))


def test_llamadas_devuelven_las_cifras_del_proyecto():
    async def trabajo(sesion, _):
        resumen = _datos(await sesion.call_tool("resumen_general", {}))
        assert resumen["accidentes"] == 425 and resumen["casi_graves"] == 90
        matriz = _datos(await sesion.call_tool("consultar_matriz", {"usar_clasificacion_ia": False}))
        assert len(matriz["en_rojo"]) == 4
        planta = _datos(await sesion.call_tool("detalle_planta", {"planta": "3"}))
        assert planta["planta"] == "Local_03"
        busqueda = _datos(await sesion.call_tool("buscar_accidentes", {"familia": "caídas", "limite": 2}))
        assert busqueda["mostrados"] == 2
        meses = _datos(await sesion.call_tool("meses_disponibles", {}))
        assert meses[0] == "2016-01" and meses[-1] == "2017-07"
        ind = _datos(await sesion.call_tool("indicadores_mes", {"mes": "2017-06"}))
        assert ind["accidentes_mes"] == 20
        ver = _datos(await sesion.call_tool("verificar_cifras", {"texto": "Hubo 20 accidentes y 99 más.", "mes": "2017-06"}))
        assert ver["no_verificados"] == [99.0]
        pred = _datos(await sesion.call_tool("predecir_potencial_grave", {
            "descripcion": "The bar slid and pressed the fingers of the mechanic against the beam",
            "sector": "minería", "planta": "Local_01", "familia_riesgo": "Atrapamiento y presión", "nivel_real": "I"}))
        assert 0 <= pred["probabilidad_potencial_alto"] <= 1
    asyncio.run(_sesion(trabajo))


def test_errores_llegan_como_mensaje_claro():
    async def trabajo(sesion, _):
        r = await sesion.call_tool("detalle_planta", {"planta": "Local_99"})
        assert r.isError and "No reconozco" in r.content[0].text
        r = await sesion.call_tool("buscar_accidentes", {"limite": 500})
        assert r.isError                      # el esquema limita a 50
    asyncio.run(_sesion(trabajo))


def test_recursos_se_pueden_leer():
    async def trabajo(sesion, _):
        tax = await sesion.read_resource("riesgos://taxonomia")
        assert "Caídas" in tax.contents[0].text
        met = json.loads((await sesion.read_resource("riesgos://metodologia")).contents[0].text)
        assert len(met["semaforo"]) == 3
    asyncio.run(_sesion(trabajo))


def test_plantillas():
    async def trabajo(sesion, _):
        prompts = {p.name: p for p in (await sesion.list_prompts()).prompts}
        assert set(prompts) == {"revision_mensual", "analizar_planta", "clasificar_con_taxonomia", "diagnostico_cliente"}
        rev = await sesion.get_prompt("revision_mensual", {"mes": "2017-06"})
        texto = rev.messages[0].content.text
        assert "indicadores_mes" in texto and "verificar_cifras" in texto and "## Recomendaciones" in texto
        pla = (await sesion.get_prompt("analizar_planta", {"planta": "Local_03"})).messages[0].content.text
        assert "detalle_planta" in pla and "jerarquía de controles" in pla
        cla = (await sesion.get_prompt("clasificar_con_taxonomia", {"descripcion": "Se cayó de la escalera"})).messages[0].content.text
        assert "Se cayó de la escalera" in cla and "Cargas suspendidas" in cla
        rev_c = (await sesion.get_prompt("revision_mensual", {"mes": "2025-06", "conjunto": "demo"})).messages[0].content.text
        assert 'conjunto="demo"' in rev_c
        assert 'conjunto=' not in texto                 # sin conjunto: datos del proyecto
        diag = (await sesion.get_prompt("diagnostico_cliente", {"ruta": "C:/x.xlsx"})).messages[0].content.text
        assert "cargar_reportes" in diag and "asignar_familias" in diag
    asyncio.run(_sesion(trabajo))
