"""Pruebas de la capa de servicio: reproducen las cifras publicadas en el libro.

Necesitan los datos de Kaggle en data/raw/ (no están en el repositorio); sin ellos se omiten.
Uso (desde la carpeta del proyecto):  python -m pytest -q
"""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

DATOS = ROOT / "data" / "raw" / "IHMStefanini_industrial_safety_and_health_database_with_accidents_description.csv"
pytestmark = pytest.mark.skipif(not DATOS.exists(), reason="faltan los datos de Kaggle en data/raw/")

from src import servicio as s  # noqa: E402


# ---------------------------------------------------------------- cifras del proyecto
def test_resumen_reproduce_cifras_publicadas():
    r = s.resumen_general()
    assert r["accidentes"] == 425
    assert r["potencial_alto"]["potencial_alto"] == 175
    assert r["casi_graves"] == 90
    assert r["sin_riesgo_critico_original"] == 232
    assert r["pct_lesion_leve"] == 74.4
    assert len(r["familias_en_rojo"]["con_etiquetas_originales"]) == 4
    assert len(r["familias_en_rojo"]["con_clasificacion_ia"]) == 7


def test_matriz_familias_original_y_con_ia():
    original = s.matriz(usar_clasificacion_ia=False)
    assert set(original["en_rojo"]) == {"Caídas", "Proyección de partículas", "Cargas suspendidas", "Otros específicos"}
    assert "reportes sin riesgo crítico" in original["nota"]
    con_ia = s.matriz()
    assert "Atrapamiento y presión" in con_ia["en_rojo"] and len(con_ia["en_rojo"]) == 7
    assert sum(f["accidentes"] for f in con_ia["filas"]) == 425


def test_matriz_por_planta_y_por_sector():
    plantas = {f["nombre"]: f for f in s.matriz("planta")["filas"]}
    assert plantas["Local_01"]["severidad"] == 4 and plantas["Local_03"]["severidad"] == 4
    mineria = s.matriz("familia", sector="minería")
    assert sum(f["accidentes"] for f in mineria["filas"]) == 241


def test_detalle_planta_acepta_varias_formas_de_nombrarla():
    for nombre in ("Local_03", "local 03", "3", "03"):
        assert s.detalle_planta(nombre)["planta"] == "Local_03"
    d = s.detalle_planta("Local_03")
    assert d["potencial_alto"]["accidentes"] == 90 and d["potencial_alto"]["pct"] == 61.1
    assert len(d["casos_potencial_alto_recientes"]) <= 5


# ---------------------------------------------------------------- búsqueda
def test_buscar_respeta_filtros_y_limite():
    r = s.buscar_accidentes(familia="caidas", casi_grave=True, limite=3)
    assert r["mostrados"] <= 3 and r["coincidencias"] >= r["mostrados"]
    for a in r["accidentes"]:
        assert a["familia"] == "Caídas" and a["casi_grave"] and a["nivel_real"] == "I"
    fechas = [a["fecha"] for a in r["accidentes"]]
    assert fechas == sorted(fechas, reverse=True)


def test_buscar_limite_maximo_y_fechas():
    assert s.buscar_accidentes(limite=1000)["mostrados"] == s.LIMITE_MAXIMO
    r = s.buscar_accidentes(desde="2017-06-01", hasta="2017-06-30", limite=50)
    assert r["coincidencias"] == 20


# ---------------------------------------------------------------- modelo
def test_prediccion_estructura_y_alerta_en_caso_conocido():
    p = s.predecir_potencial_grave(
        "While removing the drill rod the bar slid and pressed the fingers of the mechanic",
        "mineria", "Local_01", "Atrapamiento y presión", "I")
    assert 0 <= p["probabilidad_potencial_alto"] <= 1
    assert p["alerta"] == (p["probabilidad_potencial_alto"] >= p["umbral"])
    assert p["alerta"] is True


def test_prediccion_avisa_texto_que_no_reconoce():
    p = s.predecir_potencial_grave("El trabajador se golpeó la mano", "metalurgia", "10", "Cortes", 1)
    assert any("pocas palabras" in a for a in p["advertencias"])


def test_modelo_guardado_cumple_su_regla_de_recall():
    """El umbral se eligió para detectar ≥ 80 % de los graves fuera de muestra;
    con los datos de entrenamiento el recall debe ser al menos ese."""
    info = s._modelo()
    df = s._datos().copy()
    df["fin_de_semana"] = df["fin_de_semana"].astype(int)
    prob = info["modelo"].predict_proba(df)[:, 1]
    graves = df["potencial_alto"].values
    recall = ((prob >= info["umbral"]) & graves).sum() / graves.sum()
    assert recall >= 0.80


# ---------------------------------------------------------------- informe mensual
def test_indicadores_junio_2017_coinciden_con_el_informe_guardado():
    guardado = json.loads((ROOT / "reports" / "informe_riesgos_2017-06_datos.json").read_text(encoding="utf-8"))
    assert s.indicadores_mes("2017-06") == guardado["indicadores"]


def test_verificar_cifras():
    informe = (ROOT / "reports" / "informe_riesgos_2017-06.md").read_text(encoding="utf-8")
    cuerpo = informe.rsplit("\n---\n", 1)[0]
    assert s.verificar_cifras(cuerpo, "2017-06")["aprobado"] is True
    malo = s.verificar_cifras("Hubo 20 accidentes y 99 casos inventados.", "2017-06")
    assert malo["aprobado"] is False and malo["no_verificados"] == [99.0]


# ---------------------------------------------------------------- errores claros
@pytest.mark.parametrize("llamada, mensaje", [
    (lambda: s.detalle_planta("Local_99"), "como planta"),
    (lambda: s.matriz("pais"), "como agrupación"),
    (lambda: s.buscar_accidentes(familia="Incendios"), "como familia"),
    (lambda: s.indicadores_mes("junio"), "Mes inválido"),
    (lambda: s.indicadores_mes("2015-01"), "No hay datos"),
    (lambda: s.predecir_potencial_grave("x", "mineria", "1", "Caídas", "VII"), "Nivel real inválido"),
])
def test_entradas_invalidas_dan_mensaje_util(llamada, mensaje):
    with pytest.raises(ValueError, match=mensaje):
        llamada()


# ---------------------------------------------------------------- referencia
def test_taxonomia_y_metodologia():
    t = s.taxonomia()
    for familia in ("Caídas", "Cargas suspendidas", "Otros específicos"):
        assert familia in t
    m = s.metodologia()
    assert len(m["frecuencia"]) == 5 and len(m["severidad"]) == 5 and len(m["semaforo"]) == 3


def test_todo_es_serializable_a_json():
    for resultado in (s.resumen_general(), s.matriz("planta"), s.detalle_planta("1"),
                      s.buscar_accidentes(limite=2), s.indicadores_mes("2017-06"), s.metodologia()):
        json.dumps(resultado, ensure_ascii=False)
