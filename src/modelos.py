"""Fase 4 – Modelo de potencial alto: variables, modelos, umbral y métricas."""
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (average_precision_score, f1_score, precision_score,
                             recall_score, roc_auc_score)
from sklearn.model_selection import GridSearchCV, StratifiedKFold, cross_val_predict
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SEMILLA = 42
OBJETIVO = "potencial_alto"
CATEGORICAS = ["sector", "pais", "planta", "tipo_trabajador", "genero", "familia_riesgo"]
NUMERICAS = ["nivel_real_num", "mes", "fin_de_semana"]
TEXTO = "descripcion"


def separar(df: pd.DataFrame):
    """Entrenamiento = 2016, prueba = 2017 (nunca se mezclan datos futuros)."""
    train, test = df[df["anio"] == 2016].copy(), df[df["anio"] == 2017].copy()
    for d in (train, test):
        d["fin_de_semana"] = d["fin_de_semana"].astype(int)
    return train, test


def preprocesador(tabular=True, texto=True, nivel_real=True):
    partes = []
    if tabular:
        num = [c for c in NUMERICAS if nivel_real or c != "nivel_real_num"]
        partes += [("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAS),
                   ("num", StandardScaler(), num)]
    if texto:
        partes.append(("txt", TfidfVectorizer(stop_words="english", ngram_range=(1, 2), min_df=2,
                                               sublinear_tf=True), TEXTO))
    return ColumnTransformer(partes)


def _cv():
    return StratifiedKFold(n_splits=5, shuffle=True, random_state=SEMILLA)


def candidatos(pos_weight: float):
    """Modelos a comparar: (nombre, pipeline, rejilla de hiperparámetros)."""
    from xgboost import XGBClassifier  # solo se necesita al comparar modelos (capítulo 3)
    lr = lambda: LogisticRegression(class_weight="balanced", max_iter=5000)
    return [
        ("Siempre 'no grave'", Pipeline([("prep", preprocesador(texto=False)),
                                         ("clf", DummyClassifier(strategy="most_frequent"))]), {}),
        ("Logística · reporte (base)", Pipeline([("prep", preprocesador(texto=False)), ("clf", lr())]),
         {"clf__C": [0.01, 0.1, 1, 10]}),
        ("Logística · solo texto", Pipeline([("prep", preprocesador(tabular=False)), ("clf", lr())]),
         {"clf__C": [0.1, 1, 10, 100]}),
        ("Logística · reporte + texto", Pipeline([("prep", preprocesador()), ("clf", lr())]),
         {"clf__C": [0.1, 1, 10, 100]}),
        ("Random Forest · reporte + texto", Pipeline([("prep", preprocesador()), ("clf", RandomForestClassifier(
            n_estimators=500, class_weight="balanced_subsample", random_state=SEMILLA, n_jobs=-1))]),
         {"clf__max_depth": [None, 8], "clf__min_samples_leaf": [1, 3]}),
        ("XGBoost · reporte + texto", Pipeline([("prep", preprocesador()), ("clf", XGBClassifier(
            n_estimators=300, learning_rate=0.05, subsample=0.8, colsample_bytree=0.5,
            scale_pos_weight=pos_weight, eval_metric="logloss", random_state=SEMILLA, n_jobs=-1))]),
         {"clf__max_depth": [2, 4], "clf__min_child_weight": [1, 3]}),
    ]


def ajustar(pipe, rejilla, X, y):
    """Busca hiperparámetros con validación cruzada (métrica: PR-AUC) solo en 2016.
    Devuelve el modelo reentrenado, sus hiperparámetros y su PR-AUC de validación cruzada."""
    if not rejilla:
        return pipe.fit(X, y), {}, float("nan")
    gs = GridSearchCV(pipe, rejilla, scoring="average_precision", cv=_cv(), n_jobs=-1)
    gs.fit(X, y)
    return gs.best_estimator_, gs.best_params_, gs.best_score_


def umbral_para_recall(modelo, X, y, recall_objetivo=0.80):
    """Umbral más alto que logra el recall objetivo en predicciones fuera de muestra de 2016."""
    p = cross_val_predict(modelo, X, y, cv=_cv(), method="predict_proba")[:, 1]
    for u in np.unique(p)[::-1]:
        if recall_score(y, p >= u) >= recall_objetivo:
            return float(u)
    return 0.5


def metricas(y, p, umbral):
    pred = p >= umbral
    return {
        "Recall": recall_score(y, pred, zero_division=0),
        "Precisión": precision_score(y, pred, zero_division=0),
        "F1": f1_score(y, pred, zero_division=0),
        "PR-AUC": average_precision_score(y, p),
        "ROC-AUC": roc_auc_score(y, p) if len(np.unique(p)) > 1 else 0.5,
        "Alertas": int(pred.sum()),
    }


def bootstrap_ic(y, p, umbral, n=1000, semilla=SEMILLA):
    """Intervalos al 95 % por remuestreo del conjunto de prueba."""
    rng = np.random.default_rng(semilla)
    y, p = np.asarray(y), np.asarray(p)
    filas = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].min() == y[i].max():
            continue
        m = metricas(y[i], p[i], umbral)
        m.pop("Alertas")
        filas.append(m)
    b = pd.DataFrame(filas)
    return b.quantile(0.025), b.quantile(0.975)
