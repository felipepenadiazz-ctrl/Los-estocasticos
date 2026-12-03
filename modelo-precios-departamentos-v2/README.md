# Los Estocásticos — Modelo de precio de departamentos (Gran Concepción) · versión 2

Proyecto del curso **Machine Learning y Business Intelligence** (UdeC) · Felipe Peña Díaz y Eduardo Astroza Suárez.

Estima el **precio publicado** en UF de un departamento en venta en el Gran Concepción (Concepción, San Pedro de la Paz, Chiguayante, Talcahuano, Hualpén, Tomé, Penco y Coronel) a partir de las características que un comprador conoce antes de ver el precio, y entrega un **rango del 80 %** para cada estimación. No estima el precio de cierre de la compraventa: ese dato no existe en la base.

> **Esta es la versión oficial.** La v1 (`modelo-precios-departamentos/`) se conserva sin cambios como referencia. La v2 corrige una fuga entre entrenamiento y prueba detectada al auditar la v1 y varias desviaciones de las reglas del curso (ver «Cambios respecto de la v1»).

## Cómo reproducirlo

Desde la raíz de esta carpeta (`modelo-precios-departamentos-v2/`):

```bash
pip install -r requirements.txt
jupyter nbconvert --to notebook --execute --inplace notebooks/02_estimacion_precio_departamentos.ipynb
python tests/verificar_modelo.py
```

La ejecución completa del notebook toma unos 6 minutos en un equipo de 2 núcleos. No consulta el portal y no modifica `data/raw/`. Semilla: 42.

## Resultado (ejecución del 03-12-2026)

| Métrica | Valor |
|---|---|
| Ganador | XGBoost sobre `log(precio)`, profundidad ≤ 6, parada temprana por grupo, 531 árboles |
| MAE en validación cruzada por grupos | **539 ± 62 UF** |
| MAE en prueba (445 avisos, 309 inmuebles) | **513 UF** (IC 95 %: 449-584) |
| RMSE / R² en prueba | 791 UF / 0,935 |
| Error relativo mediano | 9,5 % |
| Mejora frente a la mediana | 73 % (IC 95 %: 68-76 %) |
| Rango del 80 % | estimación −18 % a +20 %; cobertura en prueba 79,3 % |

## Cambios respecto de la v1

| # | Cambio | Motivo |
|---|---|---|
| 1 | Grupos de inmueble con radio de 150 m | 37 avisos de prueba de la v1 tenían una republicación probable en desarrollo: el MAE de prueba salía optimista. En la v2 quedan 5 casos, con pisos distintos |
| 2 | La prueba se separa antes de cualquier revisión que mire valores o precios | Regla «separar primero» (clase 4, lab) |
| 3 | Una sola superficie (útil, o total si falta) | La segunda superficie no mejora más de dos errores estándar en ningún modelo |
| 4 | XGBoost con profundidad ≤ 6 y parada temprana por grupo | La v1 memorizaba el desarrollo (MAE de entrenamiento 118 frente a 507 en validación) |
| 5 | Gráfico ALE además del PDP | Clase 6: con variables correlacionadas, confiar en ALE |
| 6 | Regla F03 ampliada a «N departamentos» | Caso visto en la prueba de la v1; se declara en el notebook |
| 7 | Rango individual del 80 % (conformal) | Responde mejor que el MAE a la pregunta del comprador |
| 8 | Intervalo de confianza del MAE (bootstrap por grupo) | Cuantifica la incertidumbre de la cifra principal |
| 9 | Modelo de producción con desarrollo + prueba | La ficha usa todos los datos; las métricas oficiales son las del modelo evaluado |

El MAE de prueba de la v1 (548) y el de la v2 (513) **no son comparables**: al cambiar los grupos cambia el sorteo de la prueba. La comparación justa es la validación cruzada de cada versión (507 → 539 UF), que sube porque la v1 «recordaba» republicaciones. La tabla completa está en `results/comparacion_v1_v2.csv`.

## Archivos

| Ruta | Contenido |
|---|---|
| `notebooks/02_estimacion_precio_departamentos.ipynb` | Notebook principal ejecutado, desde la lectura hasta una predicción de ejemplo. |
| `src/precio_departamentos.py` | Única implementación de reglas de limpieza, grupos de inmueble, predictores, tuberías, parada temprana e inferencia (`estimar_precio_departamento`). |
| `tests/verificar_modelo.py` | Verificación independiente del modelo guardado y de la función de inferencia. |
| `data/raw/` | Copia sin cambios de las fichas e índice del scraper (rama `feat/scraping-biobio`). SHA-256 del CSV principal: `b8e82b67aa49d76498cd411c24847de5354b138e54b8a1e50b5d3424d6a076f8`. |
| `data/processed/departamentos_gran_concepcion_procesado.csv` | 2.203 avisos con valores corregidos, precio original, marcas, motivo de exclusión, grupo de inmueble, partición y predicciones. |
| `docs/auditoria_*` | Auditoría del 26-11-2026 generada por el scraper. |
| `docs/resultados_v1_*` | Métricas de la v1, para la comparación. |
| `results/` | Reglas y exclusiones, comparación de modelos, búsquedas de hiperparámetros, métricas y predicciones de prueba con rango, errores por comuna y por tramo, importancia y comparación v1-v2. |
| `models/modelo_precio_uf.joblib` | Modelo evaluado (entrenado en desarrollo) y metadatos. |
| `models/modelo_precio_uf_produccion.joblib` | Misma configuración reentrenada con todos los avisos limpios, para la ficha. |

## Uso desde la ficha

```python
import sys
sys.path.insert(0, "src")
import precio_departamentos as pdp

modelo = pdp.cargar_modelo("models/modelo_precio_uf_produccion.joblib")
ficha = {"id_aviso": "NUEVO-001", "comuna": "Concepción", "latitud": -36.8285, "longitud": -73.0480,
         "dormitorios": 2, "banos": 2, "superficie_util_m2": 62}
estimacion = pdp.estimar_precio_departamento(ficha, modelo=modelo)

# Solo después de estimar, comparar con el precio pedido
pdp.comparar_con_precio_publicado(estimacion.loc[0, "precio_estimado_uf"], 3900, modelo["metadatos"])
```

Obligatorios: `comuna`, `latitud`, `longitud`, `dormitorios`, `banos` y al menos una de `superficie_util_m2` / `superficie_total_m2` (m², 12 a 450). Los demás campos (estacionamientos, bodegas, piso, antigüedad, gastos comunes, equipamiento…) son opcionales; si faltan se tratan como no informados. Los campos de precio que lleguen por error se descartan antes de estimar.

## Uso de los datos

Portal Inmobiliario prohíbe reproducir su contenido. Los datos se usan solo con fines académicos en este curso; el repositorio debe mantenerse **privado** mientras incluya `data/`.

## Limitaciones

Precio de oferta y no de cierre; dos capturas de noviembre de 2026; muy pocos avisos en Coronel, Penco y Tomé; el rango del 80 % cubre menos en Tomé, Talcahuano y en los extremos de precio; subestimación de los departamentos más caros; el estado de conservación y las terminaciones no están en los datos. El detalle y las tareas pendientes están en la sección 18 del notebook.

## Historial

- 2026-12-03 · v2: grupos con radio, separación previa, una superficie, XGBoost con parada temprana, ALE, rango conformal, IC del MAE, modelo de producción y verificación independiente.
- 2026-11-28 · v1 (`modelo-precios-departamentos/`): primera versión del módulo.
