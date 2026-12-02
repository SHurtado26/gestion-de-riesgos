# Metodología

## Pregunta problema
¿Qué riesgos críticos y qué condiciones concentran los accidentes con **potencial de lesión grave**, se puede predecir ese potencial a partir del reporte, y puede la API de Claude clasificar los reportes sin categoría y redactar el informe de seguimiento?

## Datos
- **Industrial Safety and Health Analytics Database** (IHM Stefanini), [Kaggle](https://www.kaggle.com/datasets/ihmstefanini/industrial-safety-and-health-analytics-database). Descargado el 30-11-2026.
- 425 accidentes con descripción en texto, 12 plantas en 3 países anonimizados, sectores Mining (241), Metals (134) y Others (50), de enero de 2016 a julio de 2017.
- Variables: fecha, país, planta, sector, nivel de accidente (I–V), nivel potencial (I–VI), género, empleado o contratista, riesgo crítico y descripción (inglés, mediana de 60 palabras).

:::{admonition} Limitaciones
:class: warning
- Son plantas de minería y metalurgia de Brasil, no de Colombia: el proyecto demuestra el método.
- Muestra pequeña (425 casos): los resultados se reportan con intervalos de confianza.
:::

## Fases

### Fase 1 – Preparación
`src/clean.py`
- Columnas en español; niveles I–VI convertidos a ordinales 1–6.
- Las 33 etiquetas de riesgo crítico se agrupan en 14 familias (12 de riesgo, "Otros específicos" y "Sin clasificar").
- Variables de fecha: año, mes, día de la semana, fin de semana.
- **Variable objetivo:** `potencial_alto` = nivel potencial ≥ IV. **Casi grave:** accidente de nivel I con potencial alto.

### Fase 2 – Análisis exploratorio
[Capítulo 1](notebooks/01_eda.ipynb)
- Accidentes por planta, sector, mes y tipo de trabajador.
- Nivel real × nivel potencial (pirámide de Bird).
- Tasa de potencial alto por grupo con intervalos de Wilson y pruebas chi-cuadrado.
- Términos que distinguen las descripciones de potencial alto (log-odds ratio).

### Fase 3 – Matriz de riesgos y semáforo
- Por familia de riesgo y sector: **frecuencia** (accidentes por mes) × **severidad** (nivel potencial medio y % de potencial alto).
- Matriz 5 × 5 con semáforo verde, amarillo y rojo, en la lógica de la GTC 45 / ISO 45001.
- [Capítulo 2](notebooks/02_matriz_riesgos.ipynb) · escalas en `src/riesgo.py`.

### Fase 4 – Modelo de potencial grave
- **Validación temporal:** entrenar con 2016 (285 casos) y probar con 2017 (140 casos); nunca se usan datos futuros en el entrenamiento.
- **Modelo base:** regresión logística con las variables del reporte (sector, país, planta, tipo de trabajador, género, familia de riesgo, nivel real, mes, fin de semana).
- **Candidatos:** regresión logística con TF-IDF de la descripción, solo texto, Random Forest y XGBoost. Hiperparámetros por validación cruzada dentro de 2016.
- **Umbral:** el que logra al menos 80 % de recall en la validación de 2016, aplicado sin cambios a 2017.
- **Métrica principal:** recall de la clase potencial alto (lo grave es no detectarlo), junto con precisión, F1, ROC-AUC y PR-AUC con intervalos por bootstrap.
- [Capítulo 3](notebooks/03_modelo.ipynb) · código en `src/modelos.py`.

### Fase 5 – Clasificación de riesgos con la API de Claude
1. Validar con las 193 descripciones que sí tienen riesgo crítico: exactitud, kappa de Cohen y matriz de confusión.
2. Clasificar los 232 reportes sin categoría y revisar a mano una muestra de 30.
3. Salida estructurada en JSON; prueba previa con 20 casos para medir costo y calidad.
- **Modelo:** Claude Haiku 5.5 con esfuerzo bajo; piloto de 20 reportes también con Claude Opus 5.5 para comparar. Claude solo ve la descripción.
- [Capítulo 4](notebooks/04_clasificacion_claude.ipynb) · prompt en `src/prompts/clasificar_riesgo_v1.md`, script en `src/classify_claude.py`.

### Fase 6 – Informe automático y tablero
- Python calcula los indicadores del mes y Claude solo redacta el texto; un chequeo automático verifica que cada número del informe coincida con la tabla calculada.
- Si alguna cifra no coincide, se pide una segunda redacción; si persiste, el informe queda marcado para revisión.
- Tablero interactivo dentro del libro: evolución mensual por planta y árbol sector → planta → familia de riesgo.
- [Capítulo 5](notebooks/05_informe_automatico.ipynb) · prompt en `src/prompts/informe_mensual_v1.md`, script en `src/report.py`.

## Plan
| Semana | Tarea | Estado |
|---|---|---|
| 1 | Fases 1 y 2: limpieza, familias de riesgo, análisis exploratorio | Completado |
| 2 | Fases 3 y 4: matriz de riesgos y modelo | Completado |
| 3 | Fase 5: clasificación con Claude | Completado |
| 4 | Fase 6: informe automático y tablero | Completado |
