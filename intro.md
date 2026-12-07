# Gestión de riesgos con datos e IA

```{image} _static/portada.png
:alt: Matriz de riesgos frecuencia por severidad
:width: 100%
:align: center
```

## Santiago Hurtado Jiménez

Estudiante de Ciencia de Datos, Universidad del Norte · [github.com/SHurtado26](https://github.com/SHurtado26)

:::{admonition} Introducción
:class: tip

- En gestión de riesgos laborales (**ISO 45001**, **GTC 45**) no basta con contar accidentes: hay que **priorizar por lo que pudo pasar**. Un accidente leve con potencial de fatalidad es una alerta que la matriz de riesgos debe capturar.
- Este proyecto analiza **425 accidentes industriales** reales de 12 plantas de minería y metalurgia y responde tres preguntas:
  - ¿Qué riesgos y qué condiciones concentran los accidentes con **potencial de lesión grave**?
  - ¿Se puede **predecir ese potencial** a partir del reporte inicial?
  - ¿Puede la **API de Claude** clasificar los reportes sin categoría y **redactar el informe de seguimiento**?
- Herramientas: `Python`, `pandas`, `scikit-learn`, `XGBoost`, `statsmodels`, `Plotly`, la API de Claude y un servidor MCP.
- Es un **proyecto personal e independiente**, pensado para el trabajo de consultoras en gestión de riesgos como **Organiza OEC** (Barranquilla). No fue encargado por Organiza ni usa datos de la empresa ni de sus clientes.
:::

:::{admonition} Hallazgos
:class: important

- **La mitad de los accidentes con potencial grave quedaron como lesiones leves** (90 de 175): un indicador basado solo en la lesión real no los ve.
- **La minería concentra el riesgo:** 54 % de sus accidentes tiene potencial alto, frente a 26 % en metalurgia y 18 % en otros sectores.
- **Dos plantas son prioritarias:** Local_01 y Local_03 (61 % de potencial alto cada una).
- **El 74 % de los accidentes de minería no tiene riesgo crítico asignado**, justo donde más importa clasificarlos.
- **Cuatro familias de riesgo quedan en rojo** en la matriz frecuencia × severidad: caídas, proyección de partículas, cargas suspendidas y otros específicos.
- **Un modelo simple detecta 4 de cada 5 accidentes con potencial grave** en datos de 2017 que nunca vio (recall 82 %, PR-AUC 0,83 frente a 0,43 al azar).
- **Claude clasifica los reportes con acuerdo sustancial con los expertos** (kappa 0,65) y asigna categoría al 78 % de los reportes sin clasificar, por US$ 0,14 en total. Con esos reportes clasificados, **siete familias de riesgo pasan a rojo**: la matriz original subestimaba el riesgo.
- **El informe mensual de seguimiento se genera solo:** Python calcula los indicadores, Claude redacta y un chequeo automático verificó las 112 cifras del informe de ejemplo. Todo el proceso cuesta menos de US$ 0,10 por cliente al mes.
- **Claude puede consultar el análisis conversando:** un servidor MCP expone la matriz, la búsqueda de reportes, el modelo y el informe mensual como herramientas, y cada informe que redacta Claude se verifica cifra por cifra.
:::

**¿Quieres la versión corta, sin tecnicismos?** [Del reporte de accidente a la decisión](https://shurtado26.github.io/gestion-de-riesgos/proyecto.html) resume todo el proyecto y lo que se podría ofrecer con él.

**¿Prefieres explorar los resultados?** Abre el [resumen interactivo](https://shurtado26.github.io/gestion-de-riesgos/resumen.html) y su segunda parte, [pregúntale a tus reportes con Claude](https://shurtado26.github.io/gestion-de-riesgos/conversar.html).

## Contenido

| Capítulo | Estado |
|---|---|
| [Metodología](metodologia.md) | Completado |
| [1. Análisis exploratorio](notebooks/01_eda.ipynb) | Completado |
| [2. Matriz de riesgos y semáforo](notebooks/02_matriz_riesgos.ipynb) | Completado |
| [3. Modelo de potencial grave](notebooks/03_modelo.ipynb) | Completado |
| [4. Clasificación de riesgos con Claude](notebooks/04_clasificacion_claude.ipynb) | Completado |
| [5. Informe automático y tablero](notebooks/05_informe_automatico.ipynb) | Completado |
| [6. Servidor MCP: Claude usa las herramientas](mcp.md) | Completado |
| [Conclusiones](conclusiones.md) | Completado |

**Datos:** *Industrial Safety and Health Analytics Database* (IHM Stefanini), [Kaggle](https://www.kaggle.com/datasets/ihmstefanini/industrial-safety-and-health-analytics-database). Plantas de Brasil, ene. 2016 – jul. 2017. El proyecto demuestra el método; no describe empresas colombianas.
