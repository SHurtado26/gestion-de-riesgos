# Conclusiones

:::{admonition} Resumen interactivo para no especialistas
:class: tip

Si quieres ver los resultados sin tecnicismos, con un juego de casos reales, gráficos que se pueden cambiar y las recomendaciones finales, abre el resumen interactivo:

**[Lo que pudo pasar: resumen interactivo del proyecto](https://shurtado26.github.io/gestion-de-riesgos/resumen.html)**

Y para ver todo el proyecto como propuesta, con lo que se podría ofrecer y cómo puede crecer: **[Del reporte de accidente a la decisión](https://shurtado26.github.io/gestion-de-riesgos/proyecto.html)**
:::

## Lo que respondió el proyecto

| Pregunta | Respuesta | Capítulo |
|---|---|---|
| ¿Dónde se concentra el potencial de lesión grave? | En la minería (54 % de sus accidentes) y en las plantas Local_01 y Local_03 (61 %). Con todos los reportes clasificados, siete familias de riesgo quedan en rojo: atrapamiento, caídas, proyección de partículas, vehículos, energía eléctrica, cargas suspendidas y otros específicos (sobre todo desprendimientos de roca). | 1, 2 y 4 |
| ¿Se puede predecir ese potencial desde el reporte? | Sí. Un modelo simple, entrenado con 2016, detecta 49 de los 60 accidentes graves de 2017 (recall 82 %, precisión 70 %, PR-AUC 0,83 frente a 0,43 al azar). El texto de la descripción aporta poco sobre las columnas del reporte. | 3 |
| ¿Puede la IA ordenar los reportes sin categoría? | Sí, con acuerdo sustancial con el investigador (kappa 0,65). Asigna una familia concreta al 78 % de los reportes sin clasificar, por US$ 0,0003 cada uno. | 4 |
| ¿Puede una consultora consultarlo conversando? | Sí: un servidor MCP expone el análisis como herramientas para Claude, carga el Excel de cualquier cliente y tiene una demo pública. En una prueba real, Claude preparó la revisión de junio de 2017 y sus 111 cifras se verificaron, sin costo de API. | 6 |
| ¿Puede la IA redactar el informe de seguimiento? | Sí, si Python calcula las cifras y un chequeo las verifica: 112 de 112 cifras correctas en el informe de junio de 2017, por US$ 0,07. Necesita la revisión de un especialista antes de enviarse. | 5 |

## El hallazgo principal

**Lo que se registra esconde la mitad del riesgo.** Tres de cada cuatro accidentes dejaron una lesión leve. Pero el 41 % pudo terminar en una lesión grave, y la mitad de esos casos (90 de 175) quedaron registrados como leves. Un indicador que solo cuenta lesiones no ve esos casi graves.

**La calidad del registro cambia las prioridades.** Más de la mitad de los reportes no decía qué riesgo causó el accidente. Con los reportes originales, la matriz mostraba cuatro riesgos en rojo; cuando la IA clasificó los reportes pendientes, pasaron a ser siete. Atrapamiento y presión, por ejemplo, pasó de 25 a 76 accidentes y de amarillo a rojo.

## Recomendaciones para una consultora como Organiza OEC

1. **Medir lo que pudo pasar.** Registrar el potencial de cada accidente e incluir los casi graves como indicador, en la lógica de la GTC 45 y la ISO 45001.
2. **Exigir el riesgo crítico en cada reporte.** Un campo obligatorio al cerrar la investigación evita que la matriz subestime los riesgos.
3. **Priorizar los riesgos en rojo**: caídas, atrapamientos, vehículos, proyección de partículas, cargas suspendidas, energía eléctrica y desprendimiento de rocas, empezando por las plantas con mayor severidad.
4. **Automatizar con revisión humana.** La clasificación de reportes y el borrador del informe mensual cuestan menos de US$ 0,10 por cliente al mes. El especialista revisa, ajusta y firma.
5. **Pedir horas trabajadas.** Sin horas-hombre, la frecuencia por planta no es comparable. Con ellas se puede calcular el índice de frecuencia que se usa en Colombia.

## Límites

- **Los datos no son de Colombia.** Son plantas de minería y metalurgia de Brasil (2016–2017), publicadas en Kaggle. El proyecto demuestra un método que se puede aplicar a los datos de cualquier cliente.
- **La muestra es pequeña.** Con 425 accidentes, varios porcentajes tienen intervalos de confianza amplios; por eso cada cifra los reporta.
- **El potencial lo asigna una persona.** El modelo aprende ese criterio, con sus aciertos y sus sesgos.
- **Falta la revisión manual** de 30 reportes clasificados por la IA, que mediría su precisión en los casos que no tenían etiqueta.

## Próximos pasos

- Aplicar el mismo flujo a datos reales de una empresa colombiana, con horas trabajadas y la clasificación de peligros de la GTC 45.
- Completar la revisión manual y, si la precisión es buena, aceptar automáticamente las clasificaciones de confianza alta.
- Generar el informe cada mes de forma programada y entregarlo como borrador al consultor.
- Llevar la demo a una versión con usuarios para varios clientes (la carga de CSV o Excel ya está lista; ver capítulo 6).
