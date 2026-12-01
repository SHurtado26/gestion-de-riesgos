"""Fase 3 – Matriz de riesgos frecuencia × severidad con semáforo.

Las escalas siguen la lógica de la GTC 45 / ISO 45001 (nivel de riesgo =
probabilidad × consecuencia), adaptadas a lo que traen los datos:

- Frecuencia: accidentes por mes en el periodo observado.
- Severidad: % de accidentes con potencial alto (nivel potencial ≥ IV),
  es decir, qué tan seguido ese tipo de accidente pudo terminar en lesión grave.
"""
import numpy as np
import pandas as pd
from statsmodels.stats.proportion import proportion_confint

# (límite inferior, nivel, descripción)
ESCALA_FRECUENCIA = [
    (0.00, 1, "Menos de 1 cada 4 meses"),
    (0.25, 2, "1 cada 2 a 4 meses"),
    (0.50, 3, "1 cada 1 a 2 meses"),
    (1.00, 4, "1 a 2 por mes"),
    (2.00, 5, "Más de 2 por mes"),
]
ESCALA_SEVERIDAD = [
    (0, 1, "Menos del 20 % pudo ser grave"),
    (20, 2, "20 a 40 % pudo ser grave"),
    (40, 3, "40 a 60 % pudo ser grave"),
    (60, 4, "60 a 80 % pudo ser grave"),
    (80, 5, "80 % o más pudo ser grave"),
]
# Puntaje = frecuencia × severidad (1 a 25)
SEMAFORO = [
    (1, "Verde", "Aceptable: mantener controles y monitorear"),
    (5, "Amarillo", "Mejorable: reforzar controles en el plan de trabajo"),
    (10, "Rojo", "No aceptable: intervenir con prioridad"),
]


def _nivel(valor, escala):
    nivel = escala[0][1]
    for limite, n, _ in escala:
        if valor >= limite:
            nivel = n
    return nivel


def nivel_frecuencia(por_mes: float) -> int:
    return _nivel(por_mes, ESCALA_FRECUENCIA)


def nivel_severidad(pct_potencial_alto: float) -> int:
    return _nivel(pct_potencial_alto, ESCALA_SEVERIDAD)


def semaforo(puntaje: int) -> str:
    color = SEMAFORO[0][1]
    for limite, c, _ in SEMAFORO:
        if puntaje >= limite:
            color = c
    return color


def meses_observados(df: pd.DataFrame) -> float:
    return (df["fecha"].max() - df["fecha"].min()).days / 30.44


def matriz_riesgos(df: pd.DataFrame, col: str, meses: float | None = None) -> pd.DataFrame:
    """Tabla de priorización por `col` (familia de riesgo, planta…)."""
    meses = meses or meses_observados(df)
    g = df.groupby(col, observed=True)["potencial_alto"].agg(n="size", potencial_alto="sum")
    g["por_mes"] = g["n"] / meses
    g["pct_alto"] = 100 * g["potencial_alto"] / g["n"]
    lo, hi = proportion_confint(g["potencial_alto"], g["n"], method="wilson")
    g["ic_lo"], g["ic_hi"] = 100 * lo, 100 * hi
    g["frecuencia"] = g["por_mes"].map(nivel_frecuencia)
    g["severidad"] = g["pct_alto"].map(nivel_severidad)
    # Severidad que daría cada extremo del intervalo: muestra si el nivel es estable
    g["sev_min"] = g["ic_lo"].map(nivel_severidad)
    g["sev_max"] = g["ic_hi"].map(nivel_severidad)
    g["puntaje"] = g["frecuencia"] * g["severidad"]
    g["semaforo"] = g["puntaje"].map(semaforo)
    g["pocos_casos"] = g["n"] < 10
    return g.sort_values(["puntaje", "pct_alto", "n"], ascending=False)


def zona(frecuencia: int, severidad: int) -> str:
    return semaforo(frecuencia * severidad)


def rejilla_puntajes() -> np.ndarray:
    """Puntaje de cada celda de la matriz 5 × 5 (filas = severidad 1..5)."""
    f = np.arange(1, 6)
    return np.outer(f, f)
