"""Fase 1 – Preparación de los datos de accidentes (IHM Stefanini, Kaggle).

Uso (desde la carpeta del proyecto):
    python src/clean.py

Lee data/raw/IHMStefanini_..._with_accidents_description.csv y escribe
data/processed/accidentes.parquet con columnas en español, niveles ordinales,
familias de riesgo crítico, variables de fecha y la variable objetivo.
"""
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw" / "IHMStefanini_industrial_safety_and_health_database_with_accidents_description.csv"
OUT = ROOT / "data" / "processed" / "accidentes.parquet"

COLUMNAS = {
    "Data": "fecha",
    "Countries": "pais",
    "Local": "planta",
    "Industry Sector": "sector",
    "Accident Level": "nivel_real",
    "Potential Accident Level": "nivel_potencial",
    "Genre": "genero",
    "Employee or Third Party": "tipo_trabajador",
    "Critical Risk": "riesgo_critico",
    "Description": "descripcion",
}

NIVELES = {"I": 1, "II": 2, "III": 3, "IV": 4, "V": 5, "VI": 6}

# Agrupación de las 33 etiquetas originales de riesgo crítico en familias.
# Las etiquetas combinadas ("A / B") se asignan a la familia de la primera parte.
FAMILIAS = {
    "Others": "Sin clasificar",
    "Pressed": "Atrapamiento y presión",
    "Plates": "Atrapamiento y presión",
    "Manual Tools": "Herramientas manuales",
    "Cut": "Cortes",
    "Chemical substances": "Sustancias químicas",
    "Venomous Animals": "Animales e insectos",
    "Bees": "Animales e insectos",
    "Projection": "Proyección de partículas",
    "Projection of fragments": "Proyección de partículas",
    "Projection/Burning": "Proyección de partículas",
    "Projection/Choco": "Proyección de partículas",
    "Projection/Manual Tools": "Proyección de partículas",
    "Fall": "Caídas",
    "Fall prevention": "Caídas",
    "Fall prevention (same level)": "Caídas",
    "Vehicles and Mobile Equipment": "Vehículos y equipos móviles",
    "Traffic": "Vehículos y equipos móviles",
    "Pressurized Systems": "Sistemas presurizados",
    "Pressurized Systems / Chemical Substances": "Sistemas presurizados",
    "Electrical Shock": "Energía eléctrica y bloqueo",
    "Electrical installation": "Energía eléctrica y bloqueo",
    "Blocking and isolation of energies": "Energía eléctrica y bloqueo",
    "Power lock": "Energía eléctrica y bloqueo",
    "Suspended Loads": "Cargas suspendidas",
    "Liquid Metal": "Metal líquido y quemaduras",
    "Burn": "Metal líquido y quemaduras",
    "remains of choco": "Otros específicos",
    "Machine Protection": "Otros específicos",
    "Confined space": "Otros específicos",
    "Poll": "Otros específicos",
    "Individual protection equipment": "Otros específicos",
    "Not applicable": "Otros específicos",
}

DIAS = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]


def load_raw(path: Path = RAW) -> pd.DataFrame:
    df = pd.read_csv(path)
    # La primera columna es el número de reporte del archivo original: se conserva como id
    return df.rename(columns={df.columns[0]: "id_reporte"})


def clean(df: pd.DataFrame) -> pd.DataFrame:
    df = df.rename(columns=COLUMNAS)

    df["fecha"] = pd.to_datetime(df["fecha"])
    df["riesgo_critico"] = df["riesgo_critico"].str.strip()
    df["descripcion"] = df["descripcion"].str.strip()

    df["familia_riesgo"] = df["riesgo_critico"].map(FAMILIAS)
    sin_mapear = df.loc[df["familia_riesgo"].isna(), "riesgo_critico"].unique()
    if len(sin_mapear):
        raise ValueError(f"Etiquetas de riesgo sin familia asignada: {list(sin_mapear)}")

    df["nivel_real_num"] = df["nivel_real"].map(NIVELES)
    df["nivel_potencial_num"] = df["nivel_potencial"].map(NIVELES)
    df["brecha_potencial"] = df["nivel_potencial_num"] - df["nivel_real_num"]

    df["anio"] = df["fecha"].dt.year
    df["mes"] = df["fecha"].dt.month
    df["anio_mes"] = df["fecha"].dt.to_period("M").astype(str)
    df["dia_semana"] = pd.Categorical(df["fecha"].dt.day_of_week.map(dict(enumerate(DIAS))),
                                      categories=DIAS, ordered=True)
    df["fin_de_semana"] = df["fecha"].dt.day_of_week >= 5

    df["n_palabras"] = df["descripcion"].str.split().str.len()

    # Variable objetivo: potencial de lesión grave (nivel potencial IV, V o VI)
    df["potencial_alto"] = df["nivel_potencial_num"] >= 4
    # Accidente leve con potencial grave ("casi grave")
    df["casi_grave"] = (df["nivel_real_num"] == 1) & df["potencial_alto"]

    return df


def load_data() -> pd.DataFrame:
    """Devuelve los datos procesados; los genera si no existen."""
    if not OUT.exists():
        main()
    return pd.read_parquet(OUT)


def main() -> None:
    df = clean(load_raw())
    OUT.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT, index=False)
    print(f"{len(df)} accidentes -> {OUT.relative_to(ROOT)}")
    print(df["familia_riesgo"].value_counts().to_string())


if __name__ == "__main__":
    main()
