# Gestión de riesgos con datos e IA

📖 **Versión web (Jupyter Book):** https://shurtado26.github.io/gestion-de-riesgos

**Tipo:** proyecto personal e independiente, orientado al trabajo de consultoras de gestión de riesgos como Organiza OEC (no fue encargado por la empresa ni usa sus datos) · **Estado:** terminado (4 semanas) · **Duración estimada:** 4 semanas

## Pregunta problema
¿Qué riesgos críticos y qué condiciones concentran los accidentes con **potencial de lesión grave**, se puede predecir ese potencial a partir del reporte, y puede la API de Claude clasificar los reportes sin categoría y redactar el informe de seguimiento?

**Por qué importa para una consultora de riesgos:** en gestión de riesgos (ISO 45001, GTC 45) no basta con contar accidentes; hay que priorizar por lo que *pudo* pasar. Un accidente leve con potencial de fatalidad es una alerta que la matriz de riesgos debe capturar.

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
4. Experimento: pedirle a Claude si el evento tenía potencial grave y compararlo con el modelo de la Fase 4.
- Modelo: Claude Haiku 5.5 con esfuerzo bajo (piloto de 20 reportes también con Claude Opus 5.5). Claude solo ve la descripción.
- Salida estructurada en JSON con lista cerrada de familias; prompt versionado en `src/prompts/clasificar_riesgo_v1.md`.
- Resultados guardados en `data/processed/clasificacion_claude.jsonl` (incluido en el repositorio) para no repetir llamadas.
- Clave en la variable `ANTHROPIC_API_KEY` dentro de un archivo `.env` (ver `.env.example`); nunca en el repositorio.

**Resultados (semana 3):**
- Acuerdo con la etiqueta experta en 193 reportes: **68 %** (IC 62–75 %), **kappa 0,65** (sustancial). Con confianza "alta", 79 %.
- Asigna una familia de riesgo al **78 %** de los 232 reportes sin clasificar; entre los que quedan en "Otros específicos" aparecen 18 desprendimientos de roca.
- Con todos los reportes clasificados, **siete familias pasan a rojo** en la matriz: la matriz original subestimaba el riesgo.
- Haiku coincide con Opus en 17 de 20 reportes; costo total de la clasificación: **US$ 0,14** (US$ 0,0003 por reporte).
- Potencial grave sin entrenamiento: recall 87 % pero precisión 52 % en 2017; el modelo entrenado sigue siendo mejor.
- Pendiente: revisión manual de 30 reportes (`data/processed/revision_manual_claude.csv`).

### Fase 6 – Informe automático y tablero (`notebooks/05_informe_automatico.ipynb`)
- `src/report.py`: calcula los indicadores del mes (accidentes, comparación con los 6 meses anteriores, % potencial alto, casi graves, familias en rojo de los últimos 12 meses, plantas, casos destacados) y le pasa **solo esas cifras** a Claude Opus 5.5 para que redacte el informe con recomendaciones según la jerarquía de controles. Prompt en `src/prompts/informe_mensual_v1.md`.
- Un chequeo automático extrae cada número del texto y verifica que exista en los indicadores; si alguno no coincide, pide una segunda redacción y, si persiste, marca el informe para revisión.
- Salida: `reports/informe_riesgos_<año-mes>.md` y `reports/informe_riesgos_<año-mes>_datos.json`.
- Tablero interactivo dentro del libro web: evolución mensual por planta y árbol sector → planta → familia de riesgo.

**Resultados (semana 4):** informe de junio de 2017 en el primer intento, **112 de 112 cifras verificadas**, US$ 0,07. Mensaje principal: menos accidentes que el promedio (20 vs. 23,2) pero más proporción con potencial grave (55 % vs. 41 % histórico).

## Plan
| Semana | Tarea | Estado |
|---|---|---|
| 1 | Fases 1 y 2: limpieza, familias de riesgo, EDA | Completado |
| 2 | Fases 3 y 4: matriz de riesgos y modelo de potencial alto | Completado |
| 3 | Fase 5: clasificación con la API de Claude y validación | Completado |
| 4 | Fase 6: informe automático, tablero, README final y línea para la HV | Completado |

## Entregables
- Libro web con 5 capítulos: https://shurtado26.github.io/gestion-de-riesgos
- Notebooks 01–05 con salidas guardadas; código reutilizable en `src/`.
- Matriz de riesgos con semáforo y tablero interactivo.
- `reports/informe_riesgos_2017-06.md`, generado y verificado automáticamente.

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

## Servidor MCP
📄 Versión sin tecnicismos de todo el proyecto, como propuesta: https://shurtado26.github.io/gestion-de-riesgos/proyecto.html

📖 Capítulo 6 del libro: https://shurtado26.github.io/gestion-de-riesgos/mcp.html
Siguiente etapa: exponer el proyecto como servidor MCP para que Claude consulte la matriz, busque reportes, prediga el potencial grave y prepare el informe mensual con las cifras reales.

**Fase 1 (lista): capa de servicio y modelo guardado**
- `src/servicio.py`: funciones que devuelven datos listos para JSON, sin llamadas a la API: `resumen_general`, `matriz`, `detalle_planta`, `buscar_accidentes`, `predecir_potencial_grave`, `indicadores_mes`, `verificar_cifras`, `taxonomia` y `metodologia`. Aceptan nombres en español y avisan con mensajes claros cuando un valor no existe.
- `src/entrenar_final.py`: reentrena el modelo elegido en el capítulo 3 con los 425 accidentes y lo guarda en `modelos/potencial_grave.joblib`, con su umbral (≥ 80 % de recall fuera de muestra). Las métricas de referencia siguen siendo las de la prueba en 2017.
- `src/indicadores.py`: indicadores mensuales y verificación de cifras, compartidos por el informe automático y el servidor.
- `tests/test_servicio.py`: 19 pruebas que reproducen las cifras publicadas (425 accidentes, 4 → 7 riesgos en rojo, junio de 2017, etc.).

```bash
python src/entrenar_final.py     # vuelve a entrenar y guardar el modelo
python -m pytest -q              # corre las pruebas (las del proyecto necesitan los datos de Kaggle en data/raw/)
```

**Fase 2 (lista): servidor MCP local**
- `mcp_server/server.py` (FastMCP, transporte stdio). Todo se calcula en local; el servidor no llama a ninguna API.
- **8 herramientas de solo lectura:** `resumen_general`, `consultar_matriz`, `detalle_planta`, `buscar_accidentes`, `predecir_potencial_grave`, `meses_disponibles`, `indicadores_mes` y `verificar_cifras`.
- **4 recursos:** `riesgos://taxonomia`, `riesgos://metodologia`, `riesgos://resumen` y `riesgos://diccionario`.
- Instrucciones del servidor para Claude: usar solo cifras de las herramientas y verificar las cifras de cualquier informe antes de entregarlo.
- `tests/test_servidor_mcp.py`: un cliente MCP arranca el servidor por stdio, lista lo que expone y llama a cada herramienta.

```bash
python mcp_server/server.py                                        # arranca el servidor (lo hace el cliente MCP)
npx @modelcontextprotocol/inspector python mcp_server/server.py    # explorarlo en MCP Inspector (requiere Node.js)
```
`.mcp.json` registra el servidor para Claude Code en esta carpeta. Está configurado con `py -3.13` (Windows); en otro sistema, cambia el comando por `python`.

En Windows, si PowerShell bloquea `npx` («la ejecución de scripts está deshabilitada»), usa `npx.cmd` en su lugar.

**Fase 3 (lista): plantillas y conexión con Claude**
- **3 plantillas (prompts):**
  - `revision_mensual(mes)`: pide los indicadores, redacta el informe con la estructura del capítulo 5 y verifica sus cifras antes de entregarlo.
  - `analizar_planta(planta)`: cruza el detalle de la planta, la matriz por planta y sus casi graves, y propone tres acciones según la jerarquía de controles.
  - `clasificar_con_taxonomia(descripcion)`: clasifica un reporte nuevo con las 13 familias y, si hay datos, estima su potencial grave.
- **Conexión con Claude Code:** abre una sesión nueva en esta carpeta, acepta el servidor `gestion-riesgos` cuando lo pida y verifica con `/mcp` que aparezca conectado.
- **Conexión con Claude Desktop:** agrega esto a `claude_desktop_config.json` (ajusta la ruta) y reinicia la aplicación:

```json
{
  "mcpServers": {
    "gestion-riesgos": {
      "command": "py",
      "args": ["-3.13", "C:\\ruta\\al\\proyecto\\mcp_server\\server.py"]
    }
  }
}
```

**Preguntas para probarlo:**
- «¿Qué plantas están peor y por qué?»
- «Compara la matriz de riesgos con y sin la clasificación de la IA.»
- «Muéstrame tres casi graves de caídas y tradúcelos.»
- «Un operador resbaló en una rampa mojada de la planta 3 y se golpeó la rodilla, lesión leve. ¿Debería generar alerta?»
- «Haz la revisión mensual de junio de 2017.» (o la plantilla `revision_mensual`)

**Fase 4 (lista): demostración y documentación**
- Capítulo 6 del libro con la arquitectura, las decisiones de diseño y una conversación real en Claude Code: la plantilla `revision_mensual 2017-06` llamó a `indicadores_mes` y `verificar_cifras` y entregó el informe con sus 111 cifras verificadas, sin costo de API.

**Fase 5 (lista): datos de un cliente en CSV o Excel**
- `src/cliente.py` convierte el archivo de una empresa al formato del proyecto:
  - Reconoce columnas con otros nombres («Fecha del evento», «Sede», «Descripción del incidente», «Gravedad potencial»…). Si no reconoce una, el error lista las columnas del archivo y explica cómo indicarla con el parámetro `columnas`.
  - Convierte la gravedad escrita como I–VI, 1–6, «Nivel II» o palabras (Leve, Moderado, Serio, Grave, Muy grave).
  - Lleva el tipo de riesgo de la empresa a las 13 familias. Lo que no encaja queda «Sin clasificar».
  - Si el archivo no trae gravedad potencial, usa la lesión real y avisa que no se pueden identificar casi graves.
- **5 herramientas nuevas:** `cargar_reportes`, `conjuntos_disponibles`, `diagnostico_conjunto`, `pendientes_clasificar` y `asignar_familias`. Los reportes «Sin clasificar» los clasifica el Claude de la conversación con la taxonomía, sin llamar a la API.
- `consultar_matriz`, `detalle_planta`, `buscar_accidentes`, `meses_disponibles`, `indicadores_mes` y `verificar_cifras` reciben `conjunto="<nombre>"`; sin él usan los datos del proyecto. El modelo de potencial grave no se aplica a datos de clientes porque se entrenó con otros datos.
- **Plantilla nueva** `diagnostico_cliente(ruta)`: carga el archivo, clasifica los pendientes y entrega calidad de los datos, riesgos prioritarios, sedes, casi graves y recomendaciones. `revision_mensual` y `analizar_planta` también aceptan `conjunto`.
- Los conjuntos cargados se guardan en `data/clientes/`, que no se sube al repositorio.
- **Archivo de prueba:** `data/ejemplos/reportes_cliente_ficticio.xlsx`, con 160 reportes **ficticios** de 2025 en 4 sedes. Lo genera `src/generar_ejemplo_cliente.py` y no corresponde a ninguna empresa real. Al cargarlo: 55 % de potencial alto, 64 casi graves y 56 reportes sin tipo de riesgo para clasificar.
- `tests/test_cliente.py`: 28 pruebas que no necesitan los datos de Kaggle, incluida una de punta a punta por MCP.

Prueba en Claude Code: «Usa la plantilla `diagnostico_cliente` con la ruta completa de `data/ejemplos/reportes_cliente_ficticio.xlsx`», o pídelo en tus palabras: «Carga este Excel y dime qué riesgos están en rojo».

**Fase 6 (lista): demo pública en Render** · https://gestion-riesgos-mcp.onrender.com · explicación sin tecnicismos: https://shurtado26.github.io/gestion-de-riesgos/conversar.html
- El mismo servidor corre por HTTP (`RIESGOS_TRANSPORTE=http`, ruta `/mcp`) en un modo demo (`RIESGOS_MODO=demo`):
  - Publica solo las herramientas que no necesitan los datos de Kaggle, el modelo ni rutas del computador.
  - Precarga el Excel ficticio como conjunto `demo`, que se usa por defecto.
  - Agrega una portada con instrucciones y la página `/subir` (`mcp_server/web.py`): un servidor alojado no puede leer archivos del computador de quien lo usa, así que el Excel se sube ahí y la página devuelve el nombre del conjunto para usarlo con Claude.
- **Límites de la demo:** sin autenticación, máximo 5 MB y 5.000 reportes, no lista los conjuntos que suben otras personas y los archivos se borran cuando el servicio se reinicia. Es solo para datos ficticios o anonimizados.
- `render.yaml` y `requirements-demo.txt` definen el servicio (plan gratis). `tests/test_demo_render.py` lo arranca por HTTP, sube un archivo y lo consulta con un cliente MCP.

Cómo publicarla:
1. Entra a [render.com](https://render.com) con tu cuenta de GitHub.
2. **New → Blueprint**, elige el repositorio `gestion-de-riesgos` y acepta. Render lee `render.yaml` y crea el servicio `gestion-riesgos-mcp`.
3. Cuando termine, abre la URL del servicio (`https://<nombre>.onrender.com`). La portada muestra la dirección MCP (`…/mcp`) y cómo conectarla.
4. Conéctala en claude.ai (Configuración → Conectores → Agregar conector personalizado) o en Claude Code:

```bash
claude mcp add --transport http gestion-riesgos-demo https://<nombre>.onrender.com/mcp
```

En el plan gratis el servicio se duerme tras unos 15 minutos sin uso; la primera consulta después tarda alrededor de un minuto mientras despierta.

Para probar la demo en local:

```bash
RIESGOS_TRANSPORTE=http RIESGOS_MODO=demo RIESGOS_CONJUNTO_POR_DEFECTO=demo python mcp_server/server.py   # http://localhost:8000
```

## Resultado
| Pregunta | Respuesta | Evidencia |
|---|---|---|
| ¿Dónde se concentra el potencial grave? | Minería (54 %), plantas Local_01 y Local_03 (61 %); en rojo: caídas, proyección de partículas, atrapamiento, vehículos, energía eléctrica, cargas suspendidas y otros específicos | Capítulos 1, 2 y 4 |
| ¿Se puede predecir desde el reporte? | Sí: recall 82 % con 70 % de precisión en 2017 (PR-AUC 0,83 vs. 0,43 al azar); el texto aporta poco sobre las variables del reporte | Capítulo 3 |
| ¿Puede la IA ordenar los reportes? | Sí: kappa 0,65 frente a la etiqueta experta; asigna categoría al 78 % de los reportes sin clasificar a US$ 0,0003 por reporte | Capítulo 4 |
| ¿Puede redactar el informe? | Sí, con chequeo de cifras: 112 de 112 verificadas, menos de US$ 0,10 por cliente al mes; requiere revisión humana antes de enviar | Capítulo 5 |

**Hallazgo principal para una consultora de riesgos:** la mitad de los accidentes con potencial grave quedan registrados como lesiones leves, y más de la mitad de los reportes no tienen riesgo crítico asignado. Al clasificarlos, la matriz de riesgos pasa de cuatro a siete familias en rojo: **la calidad del registro cambia las prioridades**.

**Líneas para la hoja de vida:**
- *Proyecto de gestión de riesgos laborales con datos e IA (Python, scikit-learn, API de Claude): matriz de riesgos GTC 45, modelo que detecta el 82 % de los accidentes con potencial grave y clasificación automática de reportes con acuerdo sustancial con expertos (kappa 0,65). Publicado como libro web interactivo.*
- *Informe mensual de seguridad generado con la API de Claude y verificado automáticamente (112 de 112 cifras correctas) por menos de US$ 0,10 al mes.*

**Costo total de la API en el proyecto:** US$ 0,45 (clasificación US$ 0,38 incluido el piloto con Opus; informe US$ 0,07).

**Pendiente:** revisión manual de 30 reportes clasificados por Claude (`data/processed/revision_manual_claude.csv`).
