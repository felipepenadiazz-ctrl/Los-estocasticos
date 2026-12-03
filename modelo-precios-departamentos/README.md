# Los Estocásticos — Modelo de precio de departamentos (Gran Concepción)

Proyecto del curso **Machine Learning y Business Intelligence** (UdeC) · Felipe Peña Díaz y Eduardo Astroza Suárez.

Componente de precio de la ficha propuesta en el primer avance. Estima el **precio publicado** en UF de un departamento en venta en el Gran Concepción (Concepción, San Pedro de la Paz, Chiguayante, Talcahuano, Hualpén, Tomé, Penco y Coronel) a partir de las características que un comprador conoce antes de ver el precio. No estima el precio de cierre de la compraventa: ese dato no existe en la base.

## Cómo reproducirlo

Desde la raíz de esta carpeta (`modelo-precios-departamentos/`):

```bash
pip install -r requirements.txt
jupyter nbconvert --to notebook --execute --inplace notebooks/02_estimacion_precio_departamentos.ipynb
```

La ejecución completa toma unos 7 minutos en un equipo de 2 núcleos (la búsqueda de hiperparámetros es lo más lento). No consulta el portal y no modifica `data/raw/`. Semilla: 42.

## Archivos

| Ruta | Contenido |
|---|---|
| `data/raw/departamentos_biobio.csv`, `departamentos_biobio_urls.csv` | Copia sin cambios de las fichas e índice extraídos por el scraper (rama `feat/scraping-biobio`). SHA-256 del CSV principal: `b8e82b67aa49d76498cd411c24847de5354b138e54b8a1e50b5d3424d6a076f8`. |
| `docs/auditoria_datos.md`, `docs/auditoria_problemas.csv` | Auditoría del 26-11-2026 generada por el scraper; el notebook reutiliza sus marcas. |
| `notebooks/02_estimacion_precio_departamentos.ipynb` | Notebook principal ejecutado, desde la lectura hasta una predicción de ejemplo. |
| `src/precio_departamentos.py` | Única implementación de reglas de limpieza, grupos de inmueble, predictores, tuberías e inferencia (`estimar_precio_departamento`). |
| `data/processed/departamentos_gran_concepcion_procesado.csv` | 2.203 avisos del Gran Concepción con valores corregidos, precio original, marcas, motivo de exclusión, grupo de inmueble, partición y predicciones. |
| `results/reglas_limpieza_campos.csv`, `reglas_limpieza_filas.csv` | Reglas, justificación y número de avisos afectados. |
| `results/marcas_por_campo.csv`, `exclusiones.csv` | Detalle por aviso de cada valor anulado o corregido y de cada fila excluida. |
| `results/comparacion_modelos.csv`, `registro_validacion_cruzada.csv` | MAE por pliegue de todos los candidatos (mismos pliegues). |
| `results/busqueda_*.csv` | Búsquedas de hiperparámetros (Ridge, Random Forest, XGBoost con Optuna). |
| `results/metricas_prueba.json`, `predicciones_prueba.csv` | Evaluación única en prueba y predicción por `id_aviso`. |
| `results/errores_prueba_por_comuna.csv`, `errores_prueba_por_rango.csv` | Residuos por comuna y por quintil de precio. |
| `results/importancia_por_variable.csv`, `importancia_por_grupo.csv` | Permutación en validación (individual y por grupo). |
| `models/modelo_precio_uf.joblib` | Tubería entrenada en desarrollo (la evaluada en prueba) y sus metadatos, comprimida con joblib. |
| `models/modelo_precio_uf_metadatos.json` | Los mismos metadatos en texto: parámetros, métricas, versiones y huella de los datos. |

## Uso desde la ficha

```python
import sys
sys.path.insert(0, "src")
import precio_departamentos as pdp

modelo = pdp.cargar_modelo("models/modelo_precio_uf.joblib")
ficha = {"id_aviso": "NUEVO-001", "comuna": "Concepción", "latitud": -36.8285, "longitud": -73.0480,
         "dormitorios": 2, "banos": 2, "superficie_util_m2": 62}
estimacion = pdp.estimar_precio_departamento(ficha, modelo=modelo)

# Solo después de estimar, comparar con el precio pedido
pdp.comparar_con_precio_publicado(estimacion.loc[0, "precio_estimado_uf"], 3900, modelo["metadatos"])
```

Obligatorios: `comuna`, `latitud`, `longitud`, `dormitorios`, `banos` y al menos una de `superficie_util_m2` / `superficie_total_m2` (m², 12 a 450). Opcionales del modelo final: `estacionamientos`, `bodegas`, `tipo_departamento`. Los campos de precio que lleguen por error se descartan antes de estimar.

## Resultado (ejecución del 28-11-2026)

- Ganador: XGBoost sobre `log(precio)` con el bloque base de predictores, ajustado con Optuna.
- MAE en validación cruzada por grupos: 507 ± 42 UF.
- Prueba reservada (445 avisos, 374 inmuebles): MAE 548 UF, RMSE 1.198 UF, R² 0,856, error relativo mediano 8,8 %.
- La mediana del desarrollo tendría MAE 1.818 UF en la misma prueba: el modelo reduce el error en 70 %.

## Uso de los datos

Portal Inmobiliario prohíbe reproducir su contenido. Los datos se usan solo con fines académicos en este curso; el repositorio debe mantenerse **privado** mientras incluya `data/`.

## Limitaciones

Precio de oferta y no de cierre; dos capturas de noviembre de 2026; muy pocos avisos en Coronel, Penco y Tomé; subestimación de los departamentos más caros; el estado de conservación y las terminaciones no están en los datos. El detalle y las tareas pendientes están en la sección 18 del notebook.

## Historial

- 2026-11-28 · `feat/modelo-precios`: limpieza trazable, grupos de inmueble, comparación de modelos (mediana, Ridge, Random Forest, XGBoost con Optuna) con validación cruzada por grupo, prueba final y función de inferencia.
