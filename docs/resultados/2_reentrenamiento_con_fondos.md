# Modelo actual vs. modelo con fotos sanas de fondo

`modelo_final_fondo.pt` se entrenó igual que `modelo_final.pt` (yolo11s preentrenado, 70 épocas, batch 12, imgsz 640, seed 0, GPU RTX 2060), más **200 fotos sanas de avisos como imágenes de fondo** (sin cajas). Script: `entrenar_con_fondos.py`.

Las fotos de avisos se separaron **por aviso**: 23 avisos aportaron los fondos y los otros 24 quedaron de **reserva** (412 fotos sanas que ningún modelo vio). Partición en `particion_fondos.csv`.

## Fotos reales de departamentos (reserva + 75 fotos de internet, por imagen)

| Umbral 0,25 | Actual | Con fondos |
|---|---:|---:|
| Fotos sanas con falla inventada | 73 % | **4 %** |
| Fotos con falla: detecta alguna falla | 69 % | 42 % |
| Fotos con falla: detecta la clase correcta | 27 % | 18 % |

| Umbral | Actual: detecta alguna / inventa | Con fondos: detecta alguna / inventa |
|---:|---:|---:|
| 0,10 | 86 % / 86 % | **64 % / 10 %** |
| 0,15 | 79 % / 82 % | 51 % / 7 % |
| 0,25 | 69 % / 73 % | 42 % / 4 % |
| 0,50 | 47 % / 47 % | 31 % / 1 % |

El modelo actual detecta lo mismo en fotos con falla que en fotos sanas, así que no distingue unas de otras. El modelo con fondos **sí distingue**. Con umbral 0,10 encuentra falla en 64 % de las fotos dañadas e inventa falla solo en 10 % de las sanas.

## Test original (primeros planos de los datasets, mAP50)

| Test | Actual | Con fondos |
|---|---:|---:|
| completo | 0,652 | 0,661 |
| Wall Defects | 0,682 | 0,702 |
| BDW | 0,641 | **0,601** |

Por clase, el modelo con fondos baja en pintura descascarada (de 0,650 a 0,525) y en grieta (de 0,701 a 0,654). Sube en moho (de 0,915 a 0,972), grieta en cerámica (de 0,231 a 0,352) y pérdida de cerámica (de 0,727 a 0,787). Detalle en `comparacion_test_original.csv`.

## Conclusión

- Las fotos de fondo eliminan casi todas las fallas inventadas (de 73 % a 4 %) y mantienen el rendimiento en el test original.
- El costo es que detecta menos fallas reales con el mismo umbral. Por eso conviene **bajar el umbral de la app a 0,10–0,15** si se usa este modelo.
- **Sigue débil en la clase correcta** (18–24 %), sobre todo en moho, humedad y pintura con fotos reales. Lo que falta son más ejemplos reales de esas clases, no más fondos.
- Las clases con menos de 5 fotos con falla no permiten sacar conclusiones.
