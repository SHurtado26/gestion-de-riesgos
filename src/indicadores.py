"""Indicadores mensuales y verificación de cifras (sin llamadas a la API).

Lo usan el informe automático (`src/report.py`) y el servidor MCP.
"""
import json
import re
from pathlib import Path

import pandas as pd

from src.clean import load_data
from src.riesgo import matriz_riesgos

ROOT = Path(__file__).resolve().parents[1]
CLASIFICACION = ROOT / "data" / "processed" / "clasificacion_claude.jsonl"
MESES_ES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
            "septiembre", "octubre", "noviembre", "diciembre"]
# Números que pueden aparecer en el texto sin venir de los indicadores
NUMEROS_PERMITIDOS = {45, 45001, 6, 12}       # GTC 45, ISO 45001, "6 meses", "12 meses"


def datos_completos() -> pd.DataFrame:
    """Accidentes con la familia de riesgo completa: la etiqueta original y, para los
    reportes "Sin clasificar", la familia asignada por Claude Haiku 5.5 (capítulo 4)."""
    df = load_data()
    filas = [json.loads(l) for l in CLASIFICACION.read_text(encoding="utf-8").splitlines() if l.strip()]
    cl = pd.DataFrame(filas)
    solicitado = cl["modelo_solicitado"].fillna(cl["modelo"]) if "modelo_solicitado" in cl else cl["modelo"]
    cl = cl[solicitado == "claude-haiku-5-5"].set_index("id_reporte")[["familia", "riesgo_especifico"]]
    df = df.join(cl, on="id_reporte")
    df["clasificado_por_claude"] = df["familia_riesgo"] == "Sin clasificar"
    df["familia_final"] = df["familia_riesgo"].where(~df["clasificado_por_claude"], df["familia"])
    return df


def indicadores(df: pd.DataFrame, mes: str) -> dict:
    """Cifras del mes `mes` (AAAA-MM) que se entregan a quien redacta el informe."""
    periodo = pd.Period(mes, freq="M")
    m = df[df["anio_mes"] == mes]
    if m.empty:
        raise ValueError(f"No hay accidentes en {mes}")
    previos = [str(periodo - k) for k in range(1, 7)]
    seis = df[df["anio_mes"].isin(previos)].groupby("anio_mes").size().reindex(previos, fill_value=0)
    historico = df[df["anio_mes"] < mes]
    ventana = df[(df["anio_mes"] > str(periodo - 12)) & (df["anio_mes"] <= mes)]

    matriz = matriz_riesgos(ventana, "familia_final", meses=12)
    rojas = matriz[matriz["semaforo"] == "Rojo"]
    fam_mes = (m.groupby("familia_final")["potencial_alto"].agg(accidentes="size", potencial_alto="sum")
               .sort_values(["potencial_alto", "accidentes"], ascending=False))
    pl_mes = (m.groupby("planta")["potencial_alto"].agg(accidentes="size", potencial_alto="sum")
              .sort_values(["potencial_alto", "accidentes"], ascending=False))
    graves = m[m["potencial_alto"]].sort_values("fecha")

    n = len(m)
    promedio = float(seis.mean())
    return {
        "periodo": f"{MESES_ES[periodo.month - 1]} de {periodo.year}",
        "accidentes_mes": n,
        "promedio_6_meses_anteriores": round(promedio, 1),
        "variacion_vs_promedio_pct": round(100 * (n - promedio) / promedio, 1) if promedio else None,
        "accidentes_potencial_alto_mes": int(m["potencial_alto"].sum()),
        "pct_potencial_alto_mes": round(100 * m["potencial_alto"].mean(), 1),
        "pct_potencial_alto_historico": round(100 * historico["potencial_alto"].mean(), 1) if len(historico) else None,
        "casi_graves_mes": int(m["casi_grave"].sum()),
        "accidentes_por_sector_mes": {s: int(v) for s, v in m["sector"].value_counts().items()},
        "familias_mes": [{"familia": f, "accidentes": int(r.accidentes), "potencial_alto": int(r.potencial_alto)}
                         for f, r in fam_mes.iterrows()],
        "familias_en_rojo_ultimos_12_meses": [
            {"familia": f, "puntaje": int(r.puntaje), "accidentes_12_meses": int(r.n),
             "pct_potencial_alto": round(float(r.pct_alto), 1)} for f, r in rojas.iterrows()],
        "plantas_mes": [{"planta": p, "accidentes": int(r.accidentes), "potencial_alto": int(r.potencial_alto)}
                        for p, r in pl_mes.iterrows()],
        "casos_potencial_alto": [
            {"fecha": f"{r.fecha:%Y-%m-%d}", "planta": r.planta, "sector": r.sector,
             "nivel_real": r.nivel_real, "nivel_potencial": r.nivel_potencial,
             "casi_grave": bool(r.casi_grave), "familia": r.familia_final,
             "peligro": r.riesgo_especifico} for r in graves.itertuples()],
        "reportes_sin_riesgo_asignado_mes": int(m["clasificado_por_claude"].sum()),
    }


def numeros(texto: str) -> list[float]:
    """Todos los números de un texto, con coma o punto decimal."""
    return [float(x.replace(",", ".")) for x in re.findall(r"\d+(?:[.,]\d+)?", texto)]


def verificar(informe: str, datos: dict) -> list[float]:
    """Números del informe que no aparecen en los indicadores (debería quedar vacío)."""
    permitidos = set(numeros(json.dumps(datos, ensure_ascii=False))) | NUMEROS_PERMITIDOS
    return sorted({x for x in numeros(informe) if x not in permitidos})
