"""Pruebas de la carga de datos de un cliente (fase 5).

Usan el Excel ficticio data/ejemplos/reportes_cliente_ficticio.xlsx y archivos pequeños
creados en la prueba, así que no necesitan los datos de Kaggle. Lo que se carga se guarda
en una carpeta temporal, no en data/clientes/.

Uso (desde la carpeta del proyecto):  python -m pytest -q tests/test_cliente.py
"""
import asyncio
import json
import sys
from pathlib import Path

import pandas as pd
import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src import cliente, servicio as s  # noqa: E402

EJEMPLO = ROOT / "data" / "ejemplos" / "reportes_cliente_ficticio.xlsx"
SERVIDOR = ROOT / "mcp_server" / "server.py"


@pytest.fixture(autouse=True)
def carpeta_temporal(tmp_path, monkeypatch):
    monkeypatch.setattr(cliente, "CARPETA", tmp_path)
    cliente._REGISTRO.clear()
    cliente._INFO.clear()
    yield tmp_path
    cliente._REGISTRO.clear()
    cliente._INFO.clear()


# ---------------------------------------------------------------- piezas sueltas
@pytest.mark.parametrize("valor,esperado", [
    ("Leve", 1), ("MODERADO", 2), ("serio", 3), ("Grave", 4), ("Muy grave", 5),
    ("IV", 4), ("nivel ii", 2), ("3", 3), (5.0, 5)])
def test_nivel_entiende_palabras_romanos_y_numeros(valor, esperado):
    assert cliente.nivel(valor) == esperado


def test_nivel_desconocido_queda_vacio():
    assert pd.isna(cliente.nivel("no sé")) and pd.isna(cliente.nivel(None))


@pytest.mark.parametrize("etiqueta,familia", [
    ("Caída a distinto nivel", "Caídas"), ("Izaje de cargas", "Cargas suspendidas"),
    ("Contacto eléctrico", "Energía eléctrica y bloqueo"), ("Tránsito / vehículos", "Vehículos y equipos móviles"),
    ("Otro", "Sin clasificar"), ("", "Sin clasificar"), (None, "Sin clasificar")])
def test_familia_lleva_la_etiqueta_del_cliente_a_la_taxonomia(etiqueta, familia):
    assert cliente.familia(etiqueta) == familia


def test_detecta_columnas_con_otros_nombres():
    mapa = cliente.detectar_columnas(["Fecha del evento", "Sede", "Descripción del incidente", "Gravedad potencial"])
    assert mapa == {"fecha": "Fecha del evento", "planta": "Sede", "descripcion": "Descripción del incidente",
                    "nivel_potencial": "Gravedad potencial"}


# ---------------------------------------------------------------- carga del Excel ficticio
def test_carga_el_excel_ficticio():
    d = s.cargar_reportes(str(EJEMPLO), "demo")
    assert d["reportes"] == 160 and d["periodo"] == "2025-01-05 a 2025-12-31"
    assert set(d["sedes"]) == {"Planta Norte", "Planta Sur", "Centro Logístico", "Obra Puerto"}
    assert d["base_severidad"] == "potencial" and d["avisos"] == []
    assert d["sin_clasificar"] == 56 and d["casi_graves"] == 64
    json.dumps(d)                                   # todo es serializable
    assert (cliente.CARPETA / "demo.parquet").exists()


def test_las_herramientas_funcionan_con_el_conjunto():
    s.cargar_reportes(str(EJEMPLO), "demo")
    m = s.matriz(conjunto="demo")
    assert m["conjunto"] == "demo" and "Sin clasificar" in m["nota"]
    assert sum(f["accidentes"] for f in m["filas"]) == 160
    assert len(s.matriz("planta", conjunto="demo")["filas"]) == 4
    assert s.detalle_planta("obra puerto", conjunto="demo")["planta"] == "Obra Puerto"
    b = s.buscar_accidentes(conjunto="demo", casi_grave=True, limite=3)
    assert b["coincidencias"] == 64 and b["accidentes"][0]["id_en_el_archivo"].startswith("R-2025-")
    assert s.meses_disponibles("demo") == [f"2025-{m:02d}" for m in range(1, 13)]
    ind = s.indicadores_mes("2025-06", "demo")
    texto = f"En junio hubo {ind['accidentes_mes']} accidentes, {ind['casi_graves_mes']} casi graves y 999 más."
    assert s.verificar_cifras(texto, "2025-06", "demo")["no_verificados"] == [999.0]


def test_clasificar_pendientes_y_recargar_de_disco():
    s.cargar_reportes(str(EJEMPLO), "demo")
    p = s.pendientes_clasificar("demo", limite=2)
    assert p["pendientes"] == 56 and len(p["reportes"]) == 2 and "Sin clasificar" not in p["familias_validas"]
    ids = [r["id_reporte"] for r in p["reportes"]]
    r = s.asignar_familias("demo", [{"id_reporte": ids[0], "familia": "caidas", "peligro": "piso mojado"},
                                    {"id_reporte": ids[1], "familia": "inventada"},
                                    {"id_reporte": 9999, "familia": "Cortes"}])
    assert r["asignados"] == 1 and len(r["errores"]) == 2 and r["pendientes"] == 55
    cliente._REGISTRO.clear()                       # se vuelve a leer de la carpeta
    d = s.diagnostico_conjunto("demo")
    assert d["sin_clasificar"] == 55 and d["clasificados_por_claude"] == 1
    fila = s.buscar_accidentes(conjunto="demo", texto="", limite=50)   # sin filtro de texto
    assert fila["coincidencias"] == 160


def test_csv_con_punto_y_coma_sin_potencial(tmp_path):
    ruta = tmp_path / "otro.csv"
    ruta.write_text("Fecha;Sitio;Relato;Severidad\n15/03/2025;Bodega 1;Se cortó con un bisturí;Leve\n"
                    "2025-04-02;Bodega 1;Cayó de la escalera;Grave\nnope;Bodega 2;x;Leve\n", encoding="utf-8")
    d = s.cargar_reportes(str(ruta))
    assert d["conjunto"] == "otro" and d["reportes"] == 2
    assert d["base_severidad"] == "lesion_real" and d["casi_graves"] is None
    assert any("fecha inválida" in a for a in d["avisos"]) and any("potencial" in a for a in d["avisos"])


@pytest.mark.parametrize("llamada,mensaje", [
    (lambda: s.cargar_reportes("no_existe.xlsx"), "No encuentro"),
    (lambda: s.cargar_reportes(str(EJEMPLO), "proyecto"), "reservado"),
    (lambda: s.matriz(conjunto="fantasma"), "No hay un conjunto"),
])
def test_errores_claros(llamada, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        llamada()


def test_columna_obligatoria_faltante_explica_como_corregir(tmp_path):
    ruta = tmp_path / "raro.csv"
    ruta.write_text("Cuando,Donde,Que,Gravedad\n2025-01-01,A,algo,Leve\n", encoding="utf-8")
    with pytest.raises(ValueError, match="columnas"):
        s.cargar_reportes(str(ruta))
    d = s.cargar_reportes(str(ruta), columnas={"fecha": "Cuando", "planta": "Donde", "descripcion": "Que"})
    assert d["reportes"] == 1


def test_sede_desconocida_lista_las_validas():
    s.cargar_reportes(str(EJEMPLO), "demo")
    with pytest.raises(ValueError, match="como sede.*Obra Puerto"):
        s.detalle_planta("Local_03", conjunto="demo")


# ---------------------------------------------------------------- de punta a punta por MCP
def test_servidor_carga_y_consulta_el_excel(carpeta_temporal):
    async def trabajo():
        params = StdioServerParameters(command=sys.executable, args=[str(SERVIDOR)], cwd=str(ROOT),
                                       env={"RIESGOS_CLIENTES": str(carpeta_temporal)})
        async with stdio_client(params) as (lectura, escritura):
            async with ClientSession(lectura, escritura) as sesion:
                await sesion.initialize()
                datos = lambda r: r.structuredContent if r.structuredContent is not None else json.loads(r.content[0].text)
                d = datos(await sesion.call_tool("cargar_reportes", {"ruta": str(EJEMPLO), "nombre": "demo"}))
                assert d["reportes"] == 160
                p = datos(await sesion.call_tool("pendientes_clasificar", {"conjunto": "demo", "limite": 1}))
                rid = p["reportes"][0]["id_reporte"]
                a = datos(await sesion.call_tool("asignar_familias", {"conjunto": "demo", "asignaciones": [
                    {"id_reporte": rid, "familia": "Herramientas manuales"}]}))
                assert a["asignados"] == 1
                m = datos(await sesion.call_tool("consultar_matriz", {"conjunto": "demo", "agrupar_por": "planta"}))
                assert len(m["filas"]) == 4
                c = datos(await sesion.call_tool("conjuntos_disponibles", {}))
                assert c["clientes"] == ["demo"]
    asyncio.run(trabajo())
