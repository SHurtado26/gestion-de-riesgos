"""Fase 5 – Carga de reportes de accidentes de un cliente (CSV o Excel).

Convierte el archivo de una empresa al formato del proyecto para que las mismas
herramientas (matriz, búsqueda, informe mensual) funcionen con sus datos:

- Reconoce las columnas aunque tengan otros nombres («Fecha del evento», «Sede»…).
- Convierte la gravedad (I–VI, 1–6 o palabras como «Leve» o «Grave») a niveles.
- Lleva el tipo de riesgo de la empresa a las 13 familias del proyecto; lo que no
  encaja queda como «Sin clasificar» para que Claude lo clasifique en la conversación.

Los conjuntos cargados se guardan en data/clientes/ (no se suben al repositorio).
"""
from __future__ import annotations

import os
import re
import unicodedata
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
# Las pruebas usan otra carpeta con la variable de entorno RIESGOS_CLIENTES
CARPETA = Path(os.environ.get("RIESGOS_CLIENTES", ROOT / "data" / "clientes"))
# En la demo pública no se revela qué otros conjuntos hay y se limita el tamaño del archivo
DEMO = os.environ.get("RIESGOS_MODO") == "demo"
MAX_FILAS = 5000 if DEMO else None

ROMANOS = ["I", "II", "III", "IV", "V", "VI"]
PALABRAS_NIVEL = {"leve": 1, "menor": 1, "baja": 1, "moderado": 2, "moderada": 2, "media": 2,
                  "serio": 3, "seria": 3, "considerable": 3, "grave": 4, "alta": 4, "muy grave": 5,
                  "mortal": 5, "fatal": 5, "catastrofico": 6, "catastrofica": 6}

# campo del proyecto -> nombres de columna con que suele llegar (ya normalizados)
SINONIMOS = {
    "fecha": ["fecha", "fecha del evento", "fecha evento", "fecha del accidente", "fecha accidente",
              "fecha del incidente", "fecha de ocurrencia", "date", "data"],
    "planta": ["sede", "planta", "centro de trabajo", "sitio", "lugar", "obra", "proyecto", "frente",
               "local", "site", "plant", "instalacion"],
    "descripcion": ["descripcion", "descripcion del incidente", "descripcion del accidente",
                    "descripcion del evento", "relato", "como ocurrio", "detalle", "description", "hechos"],
    "nivel_real": ["gravedad real", "nivel real", "severidad real", "gravedad", "severidad",
                   "nivel de lesion", "accident level"],
    "nivel_potencial": ["gravedad potencial", "potencial", "nivel potencial", "severidad potencial",
                        "potential accident level", "consecuencia potencial"],
    "familia_origen": ["tipo de riesgo", "riesgo", "riesgo critico", "tipo de peligro", "peligro",
                       "clasificacion del peligro", "agente", "critical risk", "tipo de evento"],
    "sector": ["sector", "actividad economica", "industry sector", "linea de negocio"],
    "tipo_trabajador": ["tipo de vinculacion", "vinculacion", "tipo de trabajador", "tipo de contrato",
                        "employee or third party"],
    "area": ["area", "proceso", "seccion", "departamento"],
    "id_origen": ["n reporte", "no reporte", "numero de reporte", "reporte", "id", "consecutivo", "codigo"],
}
OBLIGATORIOS = ["fecha", "planta", "descripcion"]

# palabras del tipo de riesgo de la empresa -> familia del proyecto (en orden de prioridad)
REGLAS_FAMILIA = [
    (("carga suspendida", "izaje", "izada", "grua", "eslinga"), "Cargas suspendidas"),
    (("electric", "energia", "bloqueo", "loto", "descarga"), "Energía eléctrica y bloqueo"),
    (("vehicul", "transito", "montacarga", "atropell", "volqueta", "movil"), "Vehículos y equipos móviles"),
    (("caida", "caer", "resbal", "tropez", "altura"), "Caídas"),
    (("atrapa", "aplasta", "prensa", "pellizc"), "Atrapamiento y presión"),
    (("proyecc", "particula", "esquirla", "astilla"), "Proyección de partículas"),
    (("presion", "neumatic", "hidraulic", "vapor"), "Sistemas presurizados"),
    (("quimic", "sustancia", "salpicadura"), "Sustancias químicas"),
    (("quemadura", "termic", "metal fundido", "caliente"), "Metal líquido y quemaduras"),
    (("animal", "picadura", "mordedura", "insecto", "abeja", "serpiente"), "Animales e insectos"),
    (("herramienta",), "Herramientas manuales"),
    (("corte", "cortante", "lacera"), "Cortes"),
    (("golpe", "espacio confinado", "ergonom", "sobreesfuerzo", "derrumbe", "desprendimiento"), "Otros específicos"),
]

_REGISTRO: dict[str, pd.DataFrame] = {}
_INFO: dict[str, dict] = {}


def clave(texto) -> str:
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode().lower()
    t = re.sub(r"[^a-z0-9 ]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def nombre_valido(nombre: str) -> str:
    n = re.sub(r"[^a-z0-9_-]+", "-", clave(nombre)).strip("-")
    if not n:
        raise ValueError("El nombre del conjunto debe tener letras o números.")
    return n


def detectar_columnas(columnas: list[str], forzadas: dict[str, str] | None = None) -> dict[str, str]:
    """Asigna a cada campo del proyecto la columna del archivo que mejor coincide."""
    forzadas = forzadas or {}
    por_clave = {clave(c): c for c in columnas}
    asignadas: dict[str, str] = {}
    for campo, col in forzadas.items():
        if campo not in SINONIMOS:
            raise ValueError(f"Campo desconocido en el mapeo: «{campo}». Campos válidos: {', '.join(SINONIMOS)}.")
        if col not in columnas:
            raise ValueError(f"La columna «{col}» no está en el archivo. Columnas: {', '.join(columnas)}.")
        asignadas[campo] = col
    usadas = set(asignadas.values())
    # Primero los nombres exactos de todos los campos y después las coincidencias parciales:
    # así «Gravedad potencial» va a nivel_potencial y no la toma antes nivel_real por contener «gravedad».
    for exacto in (True, False):
        for campo, opciones in SINONIMOS.items():
            if campo in asignadas:
                continue
            if exacto:
                col = next((por_clave[o] for o in opciones if o in por_clave and por_clave[o] not in usadas), None)
            else:
                col = next((c for k, c in por_clave.items() if c not in usadas
                            and any(re.search(rf"\b{re.escape(o)}\b", k) for o in opciones)), None)
            if col:
                asignadas[campo] = col
                usadas.add(col)
    return asignadas


def nivel(valor) -> float:
    """Convierte la gravedad a nivel 1–6 (NaN si no se puede)."""
    if pd.isna(valor) or str(valor).strip() == "":
        return float("nan")
    t = str(valor).strip()
    if t.upper() in ROMANOS:
        return float(ROMANOS.index(t.upper()) + 1)
    if re.fullmatch(r"\d+(\.0)?", t) and 1 <= float(t) <= 6:
        return float(t)
    k = clave(t)
    m = re.fullmatch(r"(?:nivel|grado|tipo)\s*([ivx]+|\d)", k)        # «Nivel II», «grado 3»
    if m:
        return nivel(m.group(1))
    for palabra in sorted(PALABRAS_NIVEL, key=len, reverse=True):   # «muy grave» antes que «grave»
        if re.search(rf"\b{palabra}\b", k):
            return float(PALABRAS_NIVEL[palabra])
    return float("nan")


def familia(valor) -> str:
    """Lleva el tipo de riesgo de la empresa a una familia del proyecto."""
    k = clave(valor) if not pd.isna(valor) else ""
    for palabras, fam in REGLAS_FAMILIA:
        if any(p in k for p in palabras):
            return fam
    return "Sin clasificar"


def _fechas(valores: pd.Series) -> pd.Series:
    """Fechas ISO (como las entrega Excel) y, si no, día/mes/año como se escriben en Colombia."""
    texto = valores.astype(str).str.strip()
    iso = pd.to_datetime(texto, errors="coerce", format="ISO8601")
    dia_mes = pd.to_datetime(texto, errors="coerce", dayfirst=True, format="mixed")
    return iso.fillna(dia_mes)


def _leer(ruta: Path, hoja: str | None) -> pd.DataFrame:
    if not ruta.exists():
        raise ValueError(f"No encuentro el archivo «{ruta}». Usa la ruta completa.")
    ext = ruta.suffix.lower()
    if ext == ".csv":
        for sep in (",", ";", "\t"):
            df = pd.read_csv(ruta, sep=sep, encoding="utf-8-sig", dtype=str)
            if df.shape[1] > 2:
                return df
        return df
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(ruta, sheet_name=hoja or 0, dtype=str)
    raise ValueError(f"Formato no admitido: «{ext}». Usa .csv, .xlsx o .xls.")


def cargar(ruta: str, nombre: str | None = None, hoja: str | None = None,
           columnas: dict[str, str] | None = None) -> dict:
    """Lee el archivo, lo normaliza, lo registra con `nombre` y devuelve un diagnóstico."""
    ruta_p = Path(ruta).expanduser()
    crudo = _leer(ruta_p, hoja)
    crudo = crudo.dropna(how="all")
    if MAX_FILAS and len(crudo) > MAX_FILAS:
        raise ValueError(f"La demo admite hasta {MAX_FILAS} reportes; el archivo tiene {len(crudo)}.")
    mapa = detectar_columnas(list(crudo.columns), columnas)
    faltan = [c for c in OBLIGATORIOS if c not in mapa]
    if faltan:
        raise ValueError(f"No encontré columnas para: {', '.join(faltan)}. Columnas del archivo: "
                         f"{', '.join(map(str, crudo.columns))}. Indica cuál es cuál con el parámetro columnas, "
                         f"por ejemplo {{\"fecha\": \"Fecha\"}}.")
    if "nivel_real" not in mapa and "nivel_potencial" not in mapa:
        raise ValueError("El archivo necesita al menos una columna de gravedad (real o potencial) para la matriz.")

    df = pd.DataFrame({"id_reporte": range(1, len(crudo) + 1)})
    df["id_origen"] = crudo[mapa["id_origen"]].values if "id_origen" in mapa else None
    df["fecha"] = _fechas(pd.Series(crudo[mapa["fecha"]].values))
    df["planta"] = crudo[mapa["planta"]].fillna("Sin dato").astype(str).str.strip().values
    df["descripcion"] = crudo[mapa["descripcion"]].fillna("").astype(str).str.strip().values
    df["sector"] = crudo[mapa["sector"]].fillna("Sin dato").values if "sector" in mapa else "Sin dato"
    df["tipo_trabajador"] = crudo[mapa["tipo_trabajador"]].fillna("Sin dato").values if "tipo_trabajador" in mapa else "Sin dato"
    df["area"] = crudo[mapa["area"]].fillna("Sin dato").values if "area" in mapa else "Sin dato"
    df["pais"] = "Sin dato"
    df["riesgo_origen"] = crudo[mapa["familia_origen"]].values if "familia_origen" in mapa else None
    df["nivel_real_num"] = crudo[mapa["nivel_real"]].map(nivel).values if "nivel_real" in mapa else float("nan")
    df["nivel_potencial_num"] = crudo[mapa["nivel_potencial"]].map(nivel).values if "nivel_potencial" in mapa else float("nan")

    avisos = []
    fechas_malas = int(df["fecha"].isna().sum())
    if fechas_malas:
        avisos.append(f"{fechas_malas} reportes con fecha inválida se descartaron.")
        df = df[df["fecha"].notna()].copy()
    sin_desc = int((df["descripcion"] == "").sum())
    if sin_desc:
        avisos.append(f"{sin_desc} reportes no tienen descripción.")

    if "nivel_potencial" in mapa:
        base = "potencial"
        sin_pot = int(df["nivel_potencial_num"].isna().sum())
        if sin_pot:
            avisos.append(f"{sin_pot} reportes sin gravedad potencial reconocible; se usó la real cuando existía.")
        df["nivel_potencial_num"] = df["nivel_potencial_num"].fillna(df["nivel_real_num"])
        # el potencial nunca es menor que lo que ocurrió
        df["nivel_potencial_num"] = df[["nivel_potencial_num", "nivel_real_num"]].max(axis=1)
    else:
        base = "lesion_real"
        df["nivel_potencial_num"] = df["nivel_real_num"]
        avisos.append("El archivo no trae gravedad potencial: la severidad de la matriz se basa en la lesión real "
                      "y no se pueden identificar casi graves. Pide al cliente registrar el potencial.")
    sin_nivel = int(df["nivel_potencial_num"].isna().sum())
    if sin_nivel:
        avisos.append(f"{sin_nivel} reportes sin gravedad reconocible quedan fuera del % de potencial alto.")

    df["potencial_alto"] = df["nivel_potencial_num"] >= 4
    df["casi_grave"] = (df["nivel_real_num"] == 1) & df["potencial_alto"] if base == "potencial" else False
    a_romano = lambda x: ROMANOS[int(x) - 1] if pd.notna(x) else "Sin dato"
    df["nivel_real"] = df["nivel_real_num"].map(a_romano)
    df["nivel_potencial"] = df["nivel_potencial_num"].map(a_romano)
    df["familia_riesgo"] = df["riesgo_origen"].map(familia) if "familia_origen" in mapa else "Sin clasificar"
    df["familia_final"] = df["familia_riesgo"]
    df["clasificado_por_claude"] = False
    df["riesgo_especifico"] = None
    df["anio"] = df["fecha"].dt.year
    df["anio_mes"] = df["fecha"].dt.to_period("M").astype(str)
    df = df.sort_values("fecha").reset_index(drop=True)

    nombre_c = nombre_valido(nombre or ruta_p.stem)
    _REGISTRO[nombre_c] = df
    _INFO[nombre_c] = {"archivo": str(ruta_p), "columnas": mapa, "base_severidad": base, "avisos": avisos}
    guardar(nombre_c)
    return diagnostico(nombre_c)


def guardar(nombre: str) -> None:
    CARPETA.mkdir(parents=True, exist_ok=True)
    _REGISTRO[nombre].to_parquet(CARPETA / f"{nombre}.parquet", index=False)
    pd.Series(_INFO[nombre]).to_json(CARPETA / f"{nombre}.json", force_ascii=False)


def obtener(nombre: str) -> pd.DataFrame:
    """Devuelve un conjunto cargado (de memoria o de data/clientes/)."""
    n = nombre_valido(nombre)
    if n not in _REGISTRO:
        archivo = CARPETA / f"{n}.parquet"
        if not archivo.exists():
            disponibles = conjuntos()
            raise ValueError(f"No hay un conjunto cargado llamado «{nombre}». "
                             + (f"Cargados: {', '.join(disponibles)}." if disponibles and not DEMO
                                else "Revisa el nombre o carga el archivo primero."))
        _REGISTRO[n] = pd.read_parquet(archivo)
        _INFO[n] = pd.read_json(CARPETA / f"{n}.json", typ="series").to_dict()
    return _REGISTRO[n]


def conjuntos() -> list[str]:
    en_disco = {p.stem for p in CARPETA.glob("*.parquet")} if CARPETA.exists() else set()
    return sorted(en_disco | set(_REGISTRO))


def diagnostico(nombre: str) -> dict:
    df = obtener(nombre)
    info = _INFO[nombre_valido(nombre)]
    con_nivel = df["nivel_potencial_num"].notna()
    return {
        "conjunto": nombre_valido(nombre),
        "reportes": len(df),
        "periodo": f"{df['fecha'].min():%Y-%m-%d} a {df['fecha'].max():%Y-%m-%d}",
        "sedes": df["planta"].value_counts().to_dict(),
        "columnas_reconocidas": info["columnas"],
        "base_severidad": info["base_severidad"],
        "potencial_alto": int(df.loc[con_nivel, "potencial_alto"].sum()),
        "pct_potencial_alto": round(100 * df.loc[con_nivel, "potencial_alto"].mean(), 1) if con_nivel.any() else None,
        "casi_graves": int(df["casi_grave"].sum()) if info["base_severidad"] == "potencial" else None,
        "sin_clasificar": int((df["familia_final"] == "Sin clasificar").sum()),
        "clasificados_por_claude": int(df["clasificado_por_claude"].sum()),
        "familias": df["familia_final"].value_counts().to_dict(),
        "avisos": info["avisos"],
    }


def pendientes(nombre: str, limite: int = 20) -> dict:
    df = obtener(nombre)
    p = df[df["familia_final"] == "Sin clasificar"]
    limite = max(1, min(int(limite), 50))
    return {"conjunto": nombre_valido(nombre), "pendientes": len(p),
            "reportes": [{"id_reporte": int(r.id_reporte), "fecha": f"{r.fecha:%Y-%m-%d}", "sede": r.planta,
                          "tipo_de_riesgo_original": None if pd.isna(r.riesgo_origen) else r.riesgo_origen,
                          "descripcion": r.descripcion} for r in p.head(limite).itertuples()]}


def asignar(nombre: str, asignaciones: list[dict], familias_validas: list[str]) -> dict:
    """Guarda la familia que Claude asignó a cada reporte (id_reporte, familia, peligro opcional)."""
    n = nombre_valido(nombre)
    df = obtener(n)
    por_clave = {clave(f): f for f in familias_validas}
    hechos, errores = 0, []
    for a in asignaciones:
        rid, fam = a.get("id_reporte"), por_clave.get(clave(a.get("familia", "")))
        fila = df.index[df["id_reporte"] == rid]
        if fam is None or fam == "Sin clasificar":
            errores.append(f"#{rid}: familia no válida «{a.get('familia')}»")
        elif len(fila) == 0:
            errores.append(f"#{rid}: no existe ese reporte")
        else:
            df.loc[fila, "familia_final"] = fam
            df.loc[fila, "clasificado_por_claude"] = True
            df.loc[fila, "riesgo_especifico"] = a.get("peligro")
            hechos += 1
    _REGISTRO[n] = df
    guardar(n)
    return {"conjunto": n, "asignados": hechos, "errores": errores,
            "pendientes": int((df["familia_final"] == "Sin clasificar").sum())}
