# 06 – Servidor MCP: Claude usa las herramientas del proyecto

**Pregunta de este capítulo:** ¿cómo pasa este análisis de ser un libro que se lee a ser una herramienta que una consultora puede consultar conversando?

Los capítulos anteriores responden preguntas fijas. Con un servidor MCP (*Model Context Protocol*), Claude puede usar directamente la matriz de riesgos, la búsqueda de reportes, el modelo de potencial grave y el informe mensual del proyecto, y responder preguntas nuevas con cifras calculadas, no inventadas.

:::{admonition} MCP en una frase
:class: tip

Con la API, **tu código usa a Claude** (como en los capítulos 4 y 5). Con MCP, **Claude usa tu código**: el servidor publica herramientas, Claude decide cuál llamar según la pregunta y redacta la respuesta con lo que le devuelven.
:::

## Arquitectura

```{image} _static/mcp/arquitectura.png
:alt: Claude se conecta por MCP al servidor gestion-riesgos, que llama a la capa de servicio, que lee los datos y el modelo
:width: 100%
```

- **Cliente:** Claude Code o Claude Desktop. La persona pregunta en español y Claude elige las herramientas.
- **Servidor** (`mcp_server/server.py`, con FastMCP): corre en el computador y se comunica por *stdio*. No llama a ninguna API.
- **Capa de servicio** (`src/servicio.py`): funciones que devuelven datos listos para JSON, sobre los mismos módulos de los capítulos 2 a 5.
- **Datos y modelo:** los 425 accidentes, la clasificación con IA del capítulo 4 y el modelo del capítulo 3, reentrenado con todos los datos y guardado en `modelos/potencial_grave.joblib`.

## Lo que expone el servidor

### Herramientas (todas de solo lectura)

| Herramienta | Qué devuelve |
|---|---|
| `resumen_general` | Cifras clave: accidentes, potencial alto, casi graves, familias en rojo antes y después de la IA |
| `consultar_matriz` | Matriz con semáforo por familia o por planta, por sector, con o sin la clasificación de la IA |
| `detalle_planta` | Perfil de una planta frente al promedio, sus familias de riesgo y casos recientes |
| `buscar_accidentes` | Reportes filtrados por planta, familia, sector, fechas, texto, potencial alto o casi grave |
| `predecir_potencial_grave` | Probabilidad de potencial grave de un reporte nuevo, alerta y advertencias |
| `meses_disponibles` | Meses con datos |
| `indicadores_mes` | Cifras del mes para el informe de seguimiento |
| `verificar_cifras` | Números de un texto que no aparecen en los indicadores del mes |

### Recursos

`riesgos://taxonomia` (las 13 familias), `riesgos://metodologia` (escalas, semáforo y regla del modelo), `riesgos://resumen` y `riesgos://diccionario`.

### Plantillas (prompts)

| Plantilla | Qué hace Claude |
|---|---|
| `revision_mensual(mes)` | Pide los indicadores, redacta el informe con la estructura del capítulo 5 y verifica sus cifras antes de entregarlo |
| `analizar_planta(planta)` | Cruza el detalle de la planta, la matriz por planta y sus casi graves; propone tres acciones según la jerarquía de controles |
| `clasificar_con_taxonomia(descripcion)` | Asigna una de las 13 familias a un reporte nuevo y estima su potencial grave |

## Decisiones de diseño

1. **Python calcula, Claude redacta.** Ninguna herramienta escribe texto ni llama a otro modelo: devuelven cifras. Así el informe mensual no cuesta nada extra y las cifras son las mismas del libro.
2. **Cada informe se verifica.** Las instrucciones del servidor y la plantilla `revision_mensual` obligan a llamar a `verificar_cifras` antes de entregar. Si aparece una cifra que no existe, Claude la corrige.
3. **Solo lectura.** Las herramientas declaran que no modifican nada y que siempre devuelven lo mismo (`readOnlyHint`, `idempotentHint`).
4. **Pensado para cómo escribe una persona.** Las herramientas entienden «minería», «Local 3» o «caidas», y si un valor no existe responden qué valores sirven, para que Claude se corrija solo.
5. **El modelo avisa sus límites.** Si la descripción viene en español advierte que el modelo se entrenó en inglés; si el nivel real ya es grave, advierte que el potencial alto es casi obvio.
6. **Local.** Los datos no salen del computador, salvo lo que Claude lee en la conversación. Es lo correcto para datos de clientes de una consultora.

## Una conversación real

Prueba hecha en Claude Code con la plantilla `/mcp__gestion-riesgos__revision_mensual 2017-06`. Claude llamó al servidor dos veces (`indicadores_mes` y `verificar_cifras`), redactó el informe y lo cerró con el resultado del chequeo.

```{image} _static/mcp/demo-revision-1.png
:alt: Resumen del mes e indicadores de junio de 2017 redactados por Claude
:width: 100%
```

```{image} _static/mcp/demo-revision-2.png
:alt: Riesgos prioritarios y plantas que requieren atención
:width: 100%
```

```{image} _static/mcp/demo-revision-3.png
:alt: Casos destacados del mes
:width: 100%
```

```{image} _static/mcp/demo-revision-4.png
:alt: Recomendaciones según la jerarquía de controles, calidad del registro y chequeo de cifras aprobado
:width: 100%
```

**Qué muestra:**
- **Las cifras coinciden con el capítulo 5:** 20 accidentes, 23,2 de promedio, 55 % de potencial alto frente a 41 % histórico y 7 casi graves.
- **El chequeo pasó:** las 111 cifras del texto existen en los indicadores. Es un informe distinto al del capítulo 5, redactado en la conversación, con la misma garantía.
- **Las recomendaciones siguen la jerarquía de controles** e indican el nivel de cada una (ingeniería, eliminación, administrativos, EPP).
- **El informe se presenta como borrador** para que el especialista lo revise y firme, y aclara que los datos son de plantas de Brasil.
- **Costo de API: cero.** El chequeo y los cálculos corren en local, y la redacción la hace el Claude de la conversación.

## Cómo se probó

- **24 pruebas automáticas** (`tests/`): 19 de la capa de servicio, que reproducen las cifras publicadas en el libro, y 5 de punta a punta, donde un cliente MCP arranca el servidor por *stdio*, lista lo que expone y llama a cada herramienta y plantilla.
- **MCP Inspector:** revisión manual de herramientas, recursos y plantillas. Mostró un caso real que se corrigió: algunos clientes envían la planta como número (`3`) y no como texto.
- **Claude Code:** la conversación de arriba.

## Cómo conectarlo

```bash
python mcp_server/server.py                                        # arranca el servidor (lo hace el cliente MCP)
npx @modelcontextprotocol/inspector python mcp_server/server.py    # explorarlo en MCP Inspector
```

- **Claude Code:** el archivo `.mcp.json` del repositorio registra el servidor. Abre una sesión en la carpeta del proyecto y acéptalo.
- **Claude Desktop:** agrega el servidor a `claude_desktop_config.json` con el comando `python` y la ruta a `mcp_server/server.py`.

Las preguntas para probarlo y los detalles están en el README.

## Límites y siguientes pasos

- **Los datos son los del proyecto:** 425 accidentes públicos de Brasil. El siguiente paso útil para una consultora es una herramienta que cargue el CSV o Excel de un cliente y arme su matriz.
- **Funciona solo en local.** Una versión remota (HTTP) permitiría conectarlo desde cualquier lugar, pero exige autenticación y cuidado con los datos. Para una demostración pública convendría usar solo cifras agregadas.
- **El chequeo de cifras** confirma que ningún número es inventado, no que esté en el lugar correcto. El informe sigue siendo un borrador que el especialista revisa.
