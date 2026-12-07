"""Prueba de la demo pública: arranca el servidor por HTTP en modo demo, como en Render,
sube un archivo por la página y lo consulta con un cliente MCP por HTTP.

No necesita los datos de Kaggle.  Uso:  python -m pytest -q tests/test_demo_render.py
"""
import asyncio
import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path

import httpx
import pytest
from mcp import ClientSession
from mcp.client.streamable_http import streamablehttp_client

ROOT = Path(__file__).resolve().parents[1]
EJEMPLO = ROOT / "data" / "ejemplos" / "reportes_cliente_ficticio.xlsx"


def _puerto_libre() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def demo(tmp_path_factory):
    puerto = _puerto_libre()
    env = {**os.environ, "RIESGOS_TRANSPORTE": "http", "RIESGOS_MODO": "demo", "PORT": str(puerto),
           "RIESGOS_CONJUNTO_POR_DEFECTO": "demo", "RIESGOS_CLIENTES": str(tmp_path_factory.mktemp("clientes"))}
    proc = subprocess.Popen([sys.executable, str(ROOT / "mcp_server" / "server.py")], cwd=ROOT, env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{puerto}"
    for _ in range(60):
        try:
            if httpx.get(f"{base}/salud").status_code == 200:
                break
        except httpx.HTTPError:
            time.sleep(0.5)
    else:
        proc.kill()
        pytest.fail("El servidor de la demo no arrancó")
    yield base
    proc.kill()
    proc.wait()


def test_portada_y_subida(demo):
    portada = httpx.get(demo).text
    assert f"{demo}/mcp" in portada and "ficticios" in portada
    with EJEMPLO.open("rb") as f:
        r = httpx.post(f"{demo}/subir", files={"archivo": (EJEMPLO.name, f)})
    assert r.status_code == 200 and "Archivo cargado" in r.text and "55,0 %" in r.text
    r = httpx.post(f"{demo}/subir", files={"archivo": ("x.csv", b"a,b\n1,2\n")})
    assert "No encontré columnas" in r.text and "Renombra" in r.text
    r = httpx.post(f"{demo}/subir", files={"archivo": ("x.pdf", b"%PDF")})
    assert "Formato no admitido" in r.text


def test_mcp_por_http_en_modo_demo(demo):
    async def trabajo():
        async with streamablehttp_client(f"{demo}/mcp") as (lectura, escritura, _):
            async with ClientSession(lectura, escritura) as sesion:
                info = await sesion.initialize()
                assert "Demo pública" in info.instructions
                nombres = {t.name for t in (await sesion.list_tools()).tools}
                # sin datos de Kaggle, sin modelo y sin rutas locales
                assert not nombres & {"resumen_general", "predecir_potencial_grave", "cargar_reportes"}
                assert {"consultar_matriz", "pendientes_clasificar", "asignar_familias"} <= nombres
                datos = lambda r: r.structuredContent if r.structuredContent is not None else json.loads(r.content[0].text)
                m = datos(await sesion.call_tool("consultar_matriz", {}))      # sin conjunto: el ficticio
                assert m["conjunto"] == "demo" and sum(f["accidentes"] for f in m["filas"]) == 160
                c = datos(await sesion.call_tool("conjuntos_disponibles", {}))
                assert "clientes" not in c                                    # no lista lo que suben otros
                r = await sesion.call_tool("consultar_matriz", {"conjunto": "no-existe"})
                assert r.isError and "Cargados" not in r.content[0].text
                p = await sesion.get_prompt("diagnostico_cliente", {})
                assert 'conjunto="demo"' in p.messages[0].content.text
    asyncio.run(trabajo())
