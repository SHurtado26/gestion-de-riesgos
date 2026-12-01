# 02 – Tablero de riesgos con informe automático por IA

📖 **Versión web (Jupyter Book):** https://shurtado26.github.io/gestion-de-riesgos

**Empresa objetivo:** Organiza OEC · **Estado:** semana 2 terminada (matriz de riesgos + modelo) · **Duración estimada:** 4 semanas

## Pregunta problema
¿Qué riesgos críticos y qué condiciones concentran los accidentes con **potencial de lesión grave**, se puede predecir ese potencial a partir del reporte, y puede la API de Claude clasificar los reportes sin categoría y redactar el informe de seguimiento?

**Por qué importa para Organiza:** en gestión de riesgos (ISO 45001, GTC 45) no basta con contar accidentes; hay que priorizar por lo que *pudo* pasar. Un accidente leve con potencial de fatalidad es una alerta que la matriz de riesgos debe capturar.

## Datos
- **Industrial Safety and Health Analytics Database** (IHM Stefanini), Kaggle: https://www.kaggle.com/datasets/ihmstefanini/industrial-safety-and-health-analytics-database
- Descargado manualmente el 30-11-2026 (requiere cuenta de Kaggle). Archivos en `data/raw/`:
  - `IHMStefanini_industrial_safety_and_health_database_with_accidents_description.csv` — **archivo principal**: 425 accidentes, 11 columnas, con descripción en texto.
  - `IHMStefanini_industrial_safety_and_health_database.csv` — 439 registros sin descripción (solo para comparar).
- Cobertura: 12 plantas (`Local_01`–`Local_12`) en 3 países anonimizados, sectores Mining (241), Metals (134) y Others (50), de ene. 2016 a jul. 2017.
- Columnas: fecha, país, planta, sector, nivel de accidente (I–V), nivel potencial (I–VI), género, empleado/contratista, riesgo crítico, descripción (inglés, 16–183 palabras, mediana 60).
- **Limitación:** son plantas de minería y metalurgia de Brasil, no de Colombia; el proyecto demuestra el método. Muestra pequeña (425 casos): los resultados se reportan con intervalos de confianza.

### Hallazgos de la primera revisión (antes del EDA)
| Hecho | Valor |
|---|---|
| Accidentes de nivel I (leves) | 316 de 425 (74 %) |
| Accidentes con potencial alto (nivel potencial ≥ IV) | 175 de 425 (41 %) |
| Accidentes leves (nivel I) con potencial alto | 90 — "casi graves" que un conteo simple no ve |
| El nivel potencial nunca es menor que el real | se cumple en los 425 casos |
| Potencial alto por sector | Mining 54 %, Metals 26 %, Others 18 % |
| Riesgo crítico = "Others" (sin categoría útil) | 232 de 425 (55 %) |

## Metodología

### Fase 1 – Preparación (`src/clean.py`)
- Eliminar la columna índice; renombrar columnas al español; convertir niveles I–VI a ordinales 1–6.
- Normalizar `Critical Risk`: corregir valores con saltos de línea ("\nNot applicable") y agrupar las 33 etiquetas en 14 familias (12 de riesgo, "Otros específicos" y "Sin clasificar" = *Others*). El mapeo está en `FAMILIAS` dentro de `src/clean.py`.
- Variables de fecha: año, mes, día de la semana, fin de semana.
- Variable objetivo: `potencial_alto` = nivel potencial ≥ IV.
- Salida: `data/processed/accidentes.parquet`.

### Fase 2 – Análisis exploratorio (`notebooks/01_eda.ipynb`)
- Accidentes por planta, sector, mes y tipo de trabajador.
- Tabla nivel real × nivel potencial (pirámide de Bird): cuántos eventos leves tenían potencial grave.
- Tasa de potencial alto por sector, planta y riesgo crítico, con intervalos de confianza (Wilson).
- Palabras y expresiones más frecuentes en descripciones de potencial alto frente a bajo.

**Resultados del EDA (semana 1)** — detalle en `notebooks/01_eda.ipynb`, figuras en `reports/figures/`:
- La mitad de los accidentes de potencial alto (90 de 175) quedaron como lesiones leves.
- Mining: 54 % de potencial alto (IC 95 %: 48–61 %) vs. Metals 26 % y Others 18 % (chi², p < 0,001). País y sector están mezclados (Country_03 solo tiene sector Others).
- Plantas prioritarias: Local_01 (61 %) y Local_03 (61 %, la de más accidentes). Tipo de trabajador y género no muestran diferencias significativas.
- El 74 % de los accidentes de minería no tiene riesgo crítico asignado (*Others*): ahí entra la Fase 5.
- Las descripciones de potencial alto son más largas (mediana 70 vs. 55 palabras) y usan vocabulario de operación minera (*ore, hopper, belt, drilling*); las de potencial bajo, de picaduras (*sting, allergic reaction*).
- La tasa de potencial alto es estable entre 2016 (40 %) y 2017 (43 %), lo que permite la validación temporal.

### Fase 3 – Matriz de riesgos y semáforo (`notebooks/02_matriz_riesgos.ipynb`)
- Por familia de riesgo crítico, por sector y por planta: **frecuencia** = accidentes por mes (niveles 1–5, cortes que se duplican); **severidad** = % de potencial alto (niveles 1–5, cortes de 20 puntos). Escalas en `src/riesgo.py`.
- Matriz 5 × 5 frecuencia × severidad con semáforo: verde 1–4, amarillo 5–9, rojo 10–25, en la lógica de la GTC 45 / ISO 45001.
- Salida: tabla de priorización y matrices interactivas en `reports/figures/`.

**Resultados (semana 2):**
- En rojo: caídas, proyección de partículas, cargas suspendidas y otros específicos (puntaje 10–12). En amarillo: seis familias; en verde: metal líquido, animales e insectos y cortes.
- "Sin clasificar" sería la familia de mayor puntaje (15, rojo): es una alarma sobre el sistema de reporte.
- Con menos de 10 casos, varias severidades son frágiles (el IC permite niveles de 2 a 5).
- Por planta, la frecuencia sin horas trabajadas no es comparable; por severidad, Local_01 y Local_03 son las prioritarias.

### Fase 4 – Modelo de potencial alto (`notebooks/03_modelo.ipynb`)
Pregunta: con los datos del reporte inicial, ¿se puede alertar que un accidente tiene potencial grave?
- **Validación temporal:** entrenar con 2016 (285 casos), probar con 2017 (140 casos). Nunca usar datos futuros en entrenamiento. Dentro de 2016, validación cruzada estratificada para ajustar hiperparámetros.
- **Modelo base:** clase mayoritaria y regresión logística solo con variables tabulares (sector, país, planta, tipo de trabajador, género, familia de riesgo, nivel real, mes, fin de semana).
- **Modelos candidatos:** regresión logística con TF-IDF de la descripción + tabulares, solo texto, Random Forest y XGBoost. Código en `src/modelos.py`.
- **Umbral:** el que logra ≥ 80 % de recall en validación cruzada de 2016, aplicado sin cambios a 2017.
- **Métricas:** recall y precisión de la clase potencial alto (lo grave es no detectarlo), F1, ROC-AUC y PR-AUC, con intervalos por bootstrap.

**Resultados (semana 2), prueba en 2017 (140 accidentes, 60 con potencial alto):**

| Modelo | Recall | Precisión | PR-AUC |
|---|---|---|---|
| Logística · reporte (base) | 78 % | 70 % | 0,81 |
| **Logística · reporte + texto (elegido)** | **82 %** (IC 71–92 %) | **70 %** | **0,83** |
| Logística · solo texto | 73 % | 58 % | 0,61 |
| Random Forest · reporte + texto | 82 % | 65 % | 0,78 |
| XGBoost · reporte + texto | 78 % | 60 % | 0,79 |
| Al azar | – | – | 0,43 |

- El modelo elegido detecta 49 de 60 accidentes con potencial alto revisando la mitad de los reportes.
- La descripción mejora poco al modelo base y la diferencia no es estadísticamente distinguible.
- Sin el nivel real, la PR-AUC cae a 0,64 pero detecta más casi graves (79 % frente a 62 %).

### Fase 5 – Clasificación de riesgos con la API de Claude (`src/classify_claude.py`)
1. Definir la taxonomía de familias de la Fase 1 en un prompt versionado en `src/prompts/`.
2. **Validación:** clasificar las 193 descripciones que sí tienen riesgo crítico específico y comparar con la etiqueta original: exactitud, kappa de Cohen y matriz de confusión.
3. **Aplicación:** clasificar los 232 reportes "Others" y revisar a mano una muestra de 30 para estimar la precisión.
4. Opcional: pedirle a Claude el nivel potencial (I–VI) y compararlo con el modelo de la Fase 4.
- Salida estructurada en JSON, temperatura 0, resultados guardados en `data/processed/` para no repetir llamadas.
- Probar primero con 20 casos para medir costo y calidad antes de correr los 425.
- Clave en la variable de entorno `ANTHROPIC_API_KEY`; nunca en el repositorio.

### Fase 6 – Informe automático y tablero
- `src/report.py`: calcula los indicadores del mes (accidentes, % potencial alto, top riesgos, plantas en rojo) y le pasa **solo esas cifras** a Claude para que redacte el informe de seguimiento con recomendaciones. Un chequeo automático verifica que cada número del texto coincida con la tabla calculada.
- Salida: `reports/informe_riesgos_<año-mes>.md` (y PDF).
- Tablero en Looker Studio o Power BI: matriz de riesgos con semáforo, tendencia mensual, filtros por planta y sector.

## Plan
| Semana | Tarea |
|---|---|
| 1 | Fases 1 y 2: limpieza, familias de riesgo, EDA |
| 2 | Fases 3 y 4: matriz de riesgos y modelo de potencial alto |
| 3 | Fase 5: clasificación con la API de Claude y validación |
| 4 | Fase 6: informe automático, tablero, README final y línea para la HV |

## Entregables
- Notebooks 01–03 que corren de principio a fin.
- Matriz de riesgos con semáforo y tablero publicado.
- `reports/informe_riesgos_<mes>.md` generado automáticamente.
- Líneas para la HV (completar con los resultados reales):
  - "Modelo de clasificación con validación temporal que detecta el 82 % de los accidentes con potencial de lesión grave (PR-AUC 0,83 frente a 0,43 al azar)."
  - "La clasificación con Claude coincide con la etiqueta experta en el X % de los casos y asigna categoría al Z % de los reportes sin clasificar."

## Cómo ejecutarlo
1. Descargar el dataset desde [Kaggle](https://www.kaggle.com/datasets/ihmstefanini/industrial-safety-and-health-analytics-database) (requiere cuenta) y copiar los dos CSV en `data/raw/`. Los datos no se incluyen en el repositorio.
2. Instalar dependencias, preparar los datos y abrir los notebooks:
```bash
python -m venv .venv
source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python src/clean.py
jupyter notebook notebooks/
```
3. Para construir el libro web localmente: `pip install "jupyter-book<2"` y `jupyter-book build .` (el resultado queda en `_build/html`). En GitHub se publica solo con `.github/workflows/deploy-book.yml`.

## Resultado
_(completar al terminar)_
