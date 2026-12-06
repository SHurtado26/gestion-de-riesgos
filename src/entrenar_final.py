"""Entrena y guarda el modelo de potencial grave que usa el servidor MCP.

El capítulo 3 eligió la regresión logística con las variables del reporte y el texto
de la descripción, entrenada con 2016 y evaluada en 2017. Para usarla con reportes
nuevos se reentrena con los 425 accidentes (2016 y 2017), con los mismos
hiperparámetros elegidos por validación cruzada y un umbral que logra al menos 80 % de
recall fuera de muestra. Las métricas de referencia siguen siendo las de la prueba en
2017, porque un modelo entrenado con todo ya no tiene datos de prueba propios.

Uso (desde la carpeta del proyecto):
    python src/entrenar_final.py
"""
import sys
from datetime import date
from pathlib import Path

import joblib
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.clean import load_data  # noqa: E402
from src.modelos import (CATEGORICAS, NUMERICAS, OBJETIVO, TEXTO, ajustar,  # noqa: E402
                         preprocesador, umbral_para_recall)

SALIDA = ROOT / "modelos" / "potencial_grave.joblib"
# Resultado del modelo elegido en la prueba temporal (notebooks/03_modelo.ipynb)
METRICAS_PRUEBA_2017 = {"recall": 0.817, "precision": 0.700, "pr_auc": 0.831, "pr_auc_azar": 0.429,
                        "graves_detectados": "49 de 60"}


def main() -> None:
    df = load_data()
    df["fin_de_semana"] = df["fin_de_semana"].astype(int)
    y = df[OBJETIVO].astype(int).values
    pipe = Pipeline([("prep", preprocesador()),
                     ("clf", LogisticRegression(class_weight="balanced", max_iter=5000))])
    modelo, params, cv = ajustar(pipe, {"clf__C": [0.1, 1, 10, 100]}, df, y)
    umbral = umbral_para_recall(modelo, df, y)
    paquete = {
        "modelo": modelo,
        "umbral": umbral,
        "hiperparametros": params,
        "pr_auc_validacion_cruzada": round(float(cv), 3),
        "metricas_prueba_2017": METRICAS_PRUEBA_2017,
        "variables": {"categoricas": CATEGORICAS, "numericas": NUMERICAS, "texto": TEXTO},
        "categorias_conocidas": {c: sorted(df[c].astype(str).unique().tolist()) for c in CATEGORICAS},
        "entrenado_con": f"{len(df)} accidentes ({df['fecha'].min():%Y-%m} a {df['fecha'].max():%Y-%m})",
        "fecha_entrenamiento": date.today().isoformat(),
        "version_sklearn": sklearn.__version__,
    }
    SALIDA.parent.mkdir(exist_ok=True)
    joblib.dump(paquete, SALIDA)
    print(f"Modelo guardado en {SALIDA.relative_to(ROOT)} · C = {params['clf__C']} · "
          f"umbral = {umbral:.3f} · PR-AUC (validación cruzada) = {cv:.3f}")


if __name__ == "__main__":
    main()
