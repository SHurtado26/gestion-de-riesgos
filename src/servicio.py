"""Capa de servicio del proyecto: funciones que devuelven datos listos para JSON.

El servidor MCP (fase 2) solo envuelve estas funciones. Aquí no hay llamadas a la API:
todo se calcula en Python con los datos del proyecto y el modelo guardado.
Desde la fase 5, las consultas reciben `conjunto`: "proyecto" (los datos de Kaggle) o el
nombre de un archivo de cliente cargado con `cargar_reportes` (ver src/cliente.py).
Los errores de entrada se avisan con ValueError y un mensaje en español que dice
qué valores se aceptan.
"""
from __future__ import annotations

import os
import re
import unicodedata
from datetime import date
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from statsmodels.stats.proportion import proportion_confint

from src import cliente
from src.clean import FAMILIAS
from src.indicadores import datos_completos, indicadores, verificar
from src.riesgo import (ESCALA_FRECUENCIA, ESCALA_SEVERIDAD, SEMAFORO, matriz_riesgos,
                        meses_observados)

ROOT = Path(__file__).resolve().parents[1]
MODELO = ROOT / "modelos" / "potencial_grave.joblib"
PROMPT_CLASIFICACION = ROOT / "src" / "prompts" / "clasificar_riesgo_v1.md"
LIMITE_MAXIMO = 50

FAMILIAS_VALIDAS = sorted(set(FAMILIAS.values()))
SECTORES = {"mining": "Mining", "mineria": "Mining", "metals": "Metals", "metalurgia": "Metals",
            "others": "Others", "otros": "Others"}
TIPOS_TRABAJADOR = {"employee": "Employee", "empleado": "Employee",
                    "third party": "Third Party", "contratista": "Third Party",
                    "third party (remote)": "Third Party (Remote)", "contratista remoto": "Third Party (Remote)"}
GENEROS = {"male": "Male", "hombre": "Male", "female": "Female", "mujer": "Female"}
NIVELES = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6}


# ---------------------------------------------------------------- carga y utilidades
PROYECTO = "proyecto"
# En la demo pública (Render) no están los datos de Kaggle: sin `conjunto` se usa este
CONJUNTO_POR_DEFECTO = os.environ.get("RIESGOS_CONJUNTO_POR_DEFECTO") or None


@lru_cache(maxsize=1)
def _proyecto() -> pd.DataFrame:
    return datos_completos()


def _conjunto(conjunto: str | None) -> str | None:
    """El conjunto pedido, o el de por defecto si viene vacío."""
    return conjunto if conjunto and str(conjunto).strip() else CONJUNTO_POR_DEFECTO


def _es_proyecto(conjunto: str | None) -> bool:
    c = _conjunto(conjunto)
    return c is None or _clave(c) == PROYECTO


def _datos(conjunto: str | None = None) -> pd.DataFrame:
    """Datos del proyecto o de un conjunto de cliente ya cargado."""
    return _proyecto() if _es_proyecto(conjunto) else cliente.obtener(_conjunto(conjunto))


@lru_cache(maxsize=1)
def _modelo() -> dict:
    if not MODELO.exists():
        raise FileNotFoundError("Falta el modelo: ejecuta `python src/entrenar_final.py`.")
    return joblib.load(MODELO)


def _clave(texto: str) -> str:
    """Minúsculas y sin tildes, para comparar lo que escribe una persona."""
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode()
    return re.sub(r"\s+", " ", t).strip().lower()


def _json(v):
    """Convierte tipos de numpy y pandas a tipos de Python."""
    if isinstance(v, dict):
        return {k: _json(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)):
        return [_json(x) for x in v]
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return None if np.isnan(v) else round(float(v), 4)
    if isinstance(v, (np.bool_,)):
        return bool(v)
    if isinstance(v, pd.Timestamp):
        return f"{v:%Y-%m-%d}"
    return v


def _elegir(valor: str, opciones: dict[str, str] | list[str], que: str) -> str:
    """Devuelve la opción que corresponde a `valor` o explica cuáles se aceptan."""
    mapa = opciones if isinstance(opciones, dict) else {_clave(o): o for o in opciones}
    encontrado = mapa.get(_clave(valor))
    if encontrado is None:
        validas = sorted(set(mapa.values()))
        raise ValueError(f"No reconozco «{valor}» como {que.lower()}. Valores aceptados: {', '.join(validas)}.")
    return encontrado


def _planta(valor: str, conjunto: str | None = None) -> str:
    plantas = sorted(_datos(conjunto)["planta"].unique())
    digitos = re.sub(r"\D", "", str(valor))
    if digitos and _es_proyecto(conjunto):      # «3» o «Local 3» -> Local_03 (solo en el proyecto)
        candidata = f"Local_{int(digitos):02d}"
        if candidata in plantas:
            return candidata
    return _elegir(valor, plantas, "Planta" if _es_proyecto(conjunto) else "Sede")


def _sector(valor: str, conjunto: str | None) -> str:
    if _es_proyecto(conjunto):
        return _elegir(valor, SECTORES, "Sector")
    return _elegir(valor, sorted(_datos(conjunto)["sector"].astype(str).unique()), "Sector")


def _tasa(serie: pd.Series) -> dict:
    n, k = len(serie), int(serie.sum())
    lo, hi = proportion_confint(k, n, method="wilson") if n else (np.nan, np.nan)
    return {"accidentes": n, "potencial_alto": k, "pct": round(100 * k / n, 1) if n else None,
            "ic95": [round(100 * lo, 1), round(100 * hi, 1)] if n else None}


def _fila_accidente(r) -> dict:
    origen = getattr(r, "id_origen", None)
    return {
        "id_reporte": int(r.id_reporte),
        **({"id_en_el_archivo": str(origen)} if isinstance(origen, str) and origen else {}), "fecha": f"{r.fecha:%Y-%m-%d}", "planta": r.planta,
        "sector": r.sector, "pais": r.pais, "tipo_trabajador": r.tipo_trabajador,
        "familia": r.familia_final,
        "origen_familia": "clasificada por IA" if r.clasificado_por_claude else "etiqueta original",
        "peligro_segun_ia": r.riesgo_especifico if isinstance(r.riesgo_especifico, str) else None,
        "nivel_real": r.nivel_real, "nivel_potencial": r.nivel_potencial,
        "potencial_alto": bool(r.potencial_alto), "casi_grave": bool(r.casi_grave),
        "descripcion": r.descripcion,
    }


# ---------------------------------------------------------------- consultas
def resumen_general() -> dict:
    """Cifras clave del proyecto."""
    df = _datos()
    meses = meses_observados(df)
    original = matriz_riesgos(df[df["familia_riesgo"] != "Sin clasificar"], "familia_riesgo", meses)
    con_ia = matriz_riesgos(df, "familia_final", meses)
    info = _modelo()
    return _json({
        "accidentes": len(df),
        "periodo": f"{df['fecha'].min():%Y-%m-%d} a {df['fecha'].max():%Y-%m-%d}",
        "plantas": int(df["planta"].nunique()),
        "accidentes_por_sector": df["sector"].value_counts().to_dict(),
        "pct_lesion_leve": round(100 * (df["nivel_real_num"] == 1).mean(), 1),
        "potencial_alto": _tasa(df["potencial_alto"]),
        "casi_graves": int(df["casi_grave"].sum()),
        "sin_riesgo_critico_original": int((df["familia_riesgo"] == "Sin clasificar").sum()),
        "familias_en_rojo": {"con_etiquetas_originales": original.index[original["semaforo"] == "Rojo"].tolist(),
                             "con_clasificacion_ia": con_ia.index[con_ia["semaforo"] == "Rojo"].tolist()},
        "modelo_potencial_grave": {"prueba_2017": info["metricas_prueba_2017"], "umbral": round(info["umbral"], 3)},
        "fuente": "Industrial Safety and Health Analytics Database (IHM Stefanini, Kaggle); plantas de Brasil.",
    })


def matriz(agrupar_por: str = "familia", sector: str | None = None, usar_clasificacion_ia: bool = True,
           conjunto: str | None = None) -> dict:
    """Matriz frecuencia × severidad potencial con semáforo, por familia de riesgo o por planta."""
    agrupar_por = _elegir(agrupar_por, {"familia": "familia", "familias": "familia",
                                        "planta": "planta", "plantas": "planta"}, "Agrupación")
    df = _datos(conjunto)
    meses = meses_observados(df)
    sector = (sector or "").strip() or None          # un campo vacío equivale a "todos los sectores"
    sub = df if sector is None else df[df["sector"] == _sector(sector, conjunto)]
    nota = None
    if agrupar_por == "planta":
        col = "planta"
        nota = ("Sin horas trabajadas, la frecuencia por planta es un conteo absoluto: una planta grande "
                "tiene más accidentes aunque sea igual de segura. Compare las plantas por severidad.")
    elif usar_clasificacion_ia:
        col = "familia_final"
    else:
        col = "familia_riesgo"
        nota = f"{int((sub[col] == 'Sin clasificar').sum())} reportes sin riesgo crítico quedan fuera de la matriz."
        sub = sub[sub[col] != "Sin clasificar"]
    if col == "familia_final" and not _es_proyecto(conjunto):
        pend = int((sub[col] == "Sin clasificar").sum())
        if pend:
            nota = (f"{pend} reportes siguen «Sin clasificar». Clasifícalos con pendientes_clasificar y "
                    "asignar_familias para que la matriz quede completa.")
    m = matriz_riesgos(sub, col, meses)
    filas = [{
        "nombre": i, "accidentes": r.n, "accidentes_por_mes": round(r.por_mes, 2), "frecuencia": r.frecuencia,
        "pct_potencial_alto": round(r.pct_alto, 1), "ic95": [round(r.ic_lo, 1), round(r.ic_hi, 1)],
        "severidad": r.severidad, "severidad_posible": [r.sev_min, r.sev_max],
        "puntaje": r.puntaje, "semaforo": r.semaforo, "pocos_casos": bool(r.pocos_casos),
    } for i, r in m.iterrows()]
    return _json({
        "conjunto": PROYECTO if _es_proyecto(conjunto) else cliente.nombre_valido(_conjunto(conjunto)),
        "agrupado_por": agrupar_por, "sector": sector,
        "fuente_familias": ("etiqueta original + clasificación con IA" if col == "familia_final"
                            else "etiqueta original" if col == "familia_riesgo" else None),
        "en_rojo": [f["nombre"] for f in filas if f["semaforo"] == "Rojo"],
        "filas": filas, "nota": nota,
    })


def detalle_planta(planta: str, conjunto: str | None = None) -> dict:
    """Perfil de una planta (o sede del cliente): accidentes, potencial alto, familias y casos recientes."""
    nombre = _planta(planta, conjunto)
    df = _datos(conjunto)
    p = df[df["planta"] == nombre]
    fila = matriz_riesgos(df, "planta", meses_observados(df)).loc[nombre]
    familias = (p.groupby("familia_final")["potencial_alto"].agg(accidentes="size", potencial_alto="sum")
                .sort_values(["accidentes", "potencial_alto"], ascending=False))
    recientes = p[p["potencial_alto"]].sort_values("fecha", ascending=False).head(5)
    return _json({
        "planta": nombre, "pais": p["pais"].mode().iloc[0], "sectores": p["sector"].value_counts().to_dict(),
        "potencial_alto": _tasa(p["potencial_alto"]),
        "promedio_general_pct": round(100 * df["potencial_alto"].mean(), 1),
        "casi_graves": int(p["casi_grave"].sum()),
        "matriz": {"frecuencia": fila.frecuencia, "severidad": fila.severidad, "puntaje": fila.puntaje,
                   "semaforo": fila.semaforo},
        "familias": [{"familia": f, "accidentes": r.accidentes, "potencial_alto": r.potencial_alto}
                     for f, r in familias.iterrows()],
        "accidentes_por_mes": p.groupby("anio_mes").size().to_dict(),
        "casos_potencial_alto_recientes": [_fila_accidente(r) for r in recientes.itertuples()],
        "nota": "La frecuencia por planta no se puede comparar sin horas trabajadas; la severidad sí.",
    })


def buscar_accidentes(planta: str | None = None, familia: str | None = None, sector: str | None = None,
                      potencial_alto: bool | None = None, casi_grave: bool | None = None,
                      desde: str | None = None, hasta: str | None = None, texto: str | None = None,
                      limite: int = 10, conjunto: str | None = None) -> dict:
    """Reportes que cumplen los filtros, del más reciente al más antiguo."""
    df = _datos(conjunto)
    if planta:
        df = df[df["planta"] == _planta(planta, conjunto)]
    if familia:
        df = df[df["familia_final"] == _elegir(familia, FAMILIAS_VALIDAS, "Familia")]
    if sector:
        df = df[df["sector"] == _sector(sector, conjunto)]
    if potencial_alto is not None:
        df = df[df["potencial_alto"] == bool(potencial_alto)]
    if casi_grave is not None:
        df = df[df["casi_grave"] == bool(casi_grave)]
    for limite_fecha, op in ((desde, "ge"), (hasta, "le")):
        if limite_fecha:
            try:
                f = pd.Timestamp(limite_fecha)
            except ValueError as e:
                raise ValueError(f"Fecha inválida: «{limite_fecha}». Use AAAA-MM-DD.") from e
            df = df[getattr(df["fecha"], op)(f)]
    if texto:
        df = df[df["descripcion"].str.contains(texto, case=False, regex=False)]
    limite = max(1, min(int(limite), LIMITE_MAXIMO))
    filas = df.sort_values("fecha", ascending=False).head(limite)
    return _json({"coincidencias": len(df), "mostrados": len(filas),
                  "accidentes": [_fila_accidente(r) for r in filas.itertuples()],
                  "nota": ("Las descripciones están en inglés, como en el dataset original." if _es_proyecto(conjunto)
                           else "Descripciones tal como vienen en el archivo del cliente.")})


# ---------------------------------------------------------------- modelo
def predecir_potencial_grave(descripcion: str, sector: str, planta: str, familia_riesgo: str,
                             nivel_real: str | int, tipo_trabajador: str = "Employee",
                             genero: str = "Male", fecha: str | None = None) -> dict:
    """Probabilidad de que un reporte nuevo tenga potencial de lesión grave (nivel IV o más)."""
    info = _modelo()
    advertencias = []
    nombre_planta = _planta(planta)
    df = _datos()
    pais = df.loc[df["planta"] == nombre_planta, "pais"].mode().iloc[0]
    nivel = NIVELES.get(str(nivel_real).strip().upper()) if not str(nivel_real).isdigit() else int(nivel_real)
    if nivel not in range(1, 6):
        raise ValueError(f"Nivel real inválido: «{nivel_real}». Use I a V (o 1 a 5).")
    f = pd.Timestamp(fecha) if fecha else pd.Timestamp(date.today())
    fila = pd.DataFrame([{
        "sector": _elegir(sector, SECTORES, "Sector"), "pais": pais, "planta": nombre_planta,
        "tipo_trabajador": _elegir(tipo_trabajador, TIPOS_TRABAJADOR, "Tipo de trabajador"),
        "genero": _elegir(genero, GENEROS, "Género"),
        "familia_riesgo": _elegir(familia_riesgo, FAMILIAS_VALIDAS, "Familia"),
        "nivel_real_num": nivel, "mes": f.month, "fin_de_semana": int(f.dayofweek >= 5),
        "descripcion": str(descripcion),
    }])
    # ¿Cuánto del texto reconoce el modelo? Se entrenó con descripciones en inglés.
    vec = info["modelo"].named_steps["prep"].named_transformers_["txt"]
    tokens = vec.build_analyzer()(str(descripcion))
    conocidos = sum(t in vec.vocabulary_ for t in tokens)
    if not tokens or conocidos / len(tokens) < 0.3:
        advertencias.append("El modelo reconoce pocas palabras de la descripción (se entrenó con reportes en "
                            "inglés). La predicción se apoya casi solo en las demás variables.")
    if nivel >= 4:
        advertencias.append("Con nivel real IV o V el potencial es alto por definición: el modelo es más útil "
                            "para lesiones leves, donde se esconden los casi graves.")
    prob = float(info["modelo"].predict_proba(fila)[0, 1])
    alerta = prob >= info["umbral"]
    return _json({
        "probabilidad_potencial_alto": round(prob, 3), "umbral": round(info["umbral"], 3), "alerta": bool(alerta),
        "lectura": ("Alerta: tratar como evento con potencial grave e investigar con prioridad." if alerta else
                    "Sin alerta: el modelo no ve señales de potencial grave."),
        "advertencias": advertencias,
        "referencia": {"prueba_2017": info["metricas_prueba_2017"],
                       "regla": "El umbral se fijó para detectar al menos 80 % de los casos graves."},
    })


# ---------------------------------------------------------------- informe mensual
def meses_disponibles(conjunto: str | None = None) -> list[str]:
    return sorted(_datos(conjunto)["anio_mes"].unique().tolist())


def _mes(mes: str, conjunto: str | None = None) -> str:
    if not re.fullmatch(r"\d{4}-\d{2}", str(mes).strip()):
        raise ValueError(f"Mes inválido: «{mes}». Use AAAA-MM, por ejemplo 2017-06.")
    mes = str(mes).strip()
    meses = meses_disponibles(conjunto)
    if mes not in meses:
        raise ValueError(f"No hay datos de {mes}. Meses disponibles: {meses[0]} a {meses[-1]}.")
    return mes


def indicadores_mes(mes: str, conjunto: str | None = None) -> dict:
    """Cifras calculadas del mes para redactar el informe de seguimiento."""
    return _json(indicadores(_datos(conjunto), _mes(mes, conjunto)))


def verificar_cifras(texto: str, mes: str, conjunto: str | None = None) -> dict:
    """Revisa que cada número del texto exista en los indicadores del mes."""
    datos = indicadores_mes(mes, conjunto)
    cuerpo = str(texto)
    malos = verificar(cuerpo, datos)
    total = len(re.findall(r"\d+(?:[.,]\d+)?", cuerpo))
    return {"mes": mes, "numeros_en_texto": total, "no_verificados": malos, "aprobado": not malos,
            "nota": ("Todas las cifras existen en los indicadores." if not malos else
                     "Corrige o elimina estas cifras: no salen de los indicadores del mes.")
            + " El chequeo no confirma que cada cifra esté en el lugar correcto."}


# ---------------------------------------------------------------- datos de un cliente (fase 5)
def cargar_reportes(ruta: str, nombre: str | None = None, hoja: str | None = None,
                    columnas: dict[str, str] | None = None) -> dict:
    """Carga un CSV o Excel de reportes de un cliente y devuelve el diagnóstico de la carga."""
    if not Path(ruta).expanduser().exists():
        raise ValueError(f"No encuentro el archivo «{ruta}». Usa la ruta completa.")
    if nombre is not None and _es_proyecto(nombre):
        raise ValueError("«proyecto» está reservado para los datos del libro; elige otro nombre.")
    return _json(cliente.cargar(ruta, nombre, hoja, columnas))


def conjuntos_disponibles() -> dict:
    if CONJUNTO_POR_DEFECTO:          # demo pública: no se listan los archivos que suben otras personas
        return {"por_defecto": CONJUNTO_POR_DEFECTO,
                "nota": "Los conjuntos subidos solo los conoce quien los subió; usa el nombre que te dio la página de subida."}
    return {"proyecto": "425 accidentes de Kaggle (plantas de Brasil)", "clientes": cliente.conjuntos()}


def diagnostico_conjunto(conjunto: str) -> dict:
    return _json(cliente.diagnostico(conjunto))


def pendientes_clasificar(conjunto: str, limite: int = 20) -> dict:
    """Reportes del cliente que no encajaron en ninguna familia, para que Claude los clasifique."""
    r = cliente.pendientes(conjunto, limite)
    r["familias_validas"] = [f for f in FAMILIAS_VALIDAS if f != "Sin clasificar"]
    return _json(r)


def asignar_familias(conjunto: str, asignaciones: list[dict]) -> dict:
    """Guarda las familias que Claude asignó (lista de {id_reporte, familia, peligro})."""
    return _json(cliente.asignar(conjunto, asignaciones, FAMILIAS_VALIDAS))


# ---------------------------------------------------------------- referencia
def taxonomia() -> str:
    """Las 13 familias de riesgo con su definición, tal como las usa la clasificación con IA."""
    texto = PROMPT_CLASIFICACION.read_text(encoding="utf-8")
    ini, fin = texto.index("## Familias de riesgo"), texto.index("## Campos de la respuesta")
    return texto[ini:fin].strip()


def metodologia() -> dict:
    """Escalas de la matriz, semáforo y regla del modelo."""
    info = _modelo()
    return _json({
        "frecuencia": [{"nivel": n, "desde_accidentes_por_mes": l, "descripcion": d} for l, n, d in ESCALA_FRECUENCIA],
        "severidad": [{"nivel": n, "desde_pct_potencial_alto": l, "descripcion": d} for l, n, d in ESCALA_SEVERIDAD],
        "semaforo": [{"color": c, "desde_puntaje": l, "accion": a} for l, c, a in SEMAFORO],
        "puntaje": "frecuencia × severidad (1 a 25), en la lógica de la GTC 45 / ISO 45001",
        "potencial_alto": "nivel potencial IV, V o VI",
        "casi_grave": "lesión real nivel I con potencial alto",
        "modelo": {"tipo": "regresión logística con variables del reporte y TF-IDF de la descripción",
                   "umbral": round(info["umbral"], 3), "prueba_2017": info["metricas_prueba_2017"],
                   "entrenado_con": info["entrenado_con"]},
    })
