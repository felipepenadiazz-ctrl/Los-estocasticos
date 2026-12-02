# Modelo con fondos vs. modelo con fondos + cerámica

`modelo_final_ceramica.pt` se entrenó igual que `modelo_final_fondo.pt` (yolo11s preentrenado, 70 épocas, batch 12, imgsz 640, seed 0, RTX 2060, 47 min), más **26 fotos de cerámica de internet etiquetadas a mano**: 110 cajas de grieta, 12 de pérdida y 4 de despegue. Script: `entrenar_con_ceramica.py`.

El **test de cerámica** son otras 9 fotos que el modelo no vio:
- 6 de grieta y 3 de pérdida, en interiores y exteriores.
- Se separaron **por autor**, para que ninguna serie del mismo fotógrafo quede repartida entre entrenamiento y test.
- Se compararon con dHash contra las 2.015 fotos ya usadas: ninguna está en el entrenamiento.

El detalle está en `datos/fotos_ceramica/particion.csv`.

## 1. Test original (primeros planos de los datasets, mAP50)

| | Actual | Con cerámica |
|---|---:|---:|
| mAP50 completo | 0,661 | **0,623** |
| AP50 grieta_ceramica | 0,352 | 0,428 |
| AP50 despegue_ceramica | 0,926 | 0,933 |
| AP50 perdida_ceramica | 0,787 | 0,596 |

## 2. Test de cerámica (9 fotos etiquetadas a mano, mAP50)

| | Actual | Con cerámica |
|---|---:|---:|
| mAP50 | 0,164 | 0,123 |
| AP50 grieta_ceramica | 0,000 | 0,001 |
| AP50 perdida_ceramica | 0,328 | 0,245 |

Con 9 fotos, una sola foto cambia mucho el resultado.

En la galería (`resultados/detecciones/test_ceramica/galeria.html`) se ve qué cambió:
- El modelo nuevo **sí usa la clase de cerámica** donde el actual decía "grieta" de muro.
- Pero pone cajas chicas sobre cada trizadura, mientras que en el test hay a veces una sola caja grande sobre toda la zona dañada. Esas cajas no calzan (IoU < 0,5) y cuentan como error.

## 3. Fotos reales de departamentos (reserva + fotos de internet, por imagen)

| Umbral 0,15 | Actual | Con cerámica |
|---|---:|---:|
| Fotos con falla: detecta alguna falla | 51 % | **64 %** |
| Fotos con falla: detecta la clase correcta | 23 % | 26 % |
| Fotos sanas con falla inventada | 7 % | 8 % |

| Umbral 0,25 | Actual | Con cerámica |
|---|---:|---:|
| Fotos con falla: detecta alguna falla | 42 % | 54 % |
| Fotos con falla: detecta la clase correcta | 18 % | 21 % |
| Fotos sanas con falla inventada | 4 % | 5 % |

## Conclusión

- **El resultado es mixto.** El modelo nuevo encuentra más fallas en fotos reales con casi las mismas falsas alarmas. Pero baja en el test original (de 0,661 a 0,623, sobre todo en pérdida de cerámica) y no mejora en el test de cerámica.
- **Con un solo entrenamiento por modelo, diferencias de ±0,03 pueden ser azar** (otra semilla da otro resultado). Para afirmar que uno es mejor habría que repetir con validación cruzada (5 entrenamientos, unas 3 horas por modelo).
- **Las etiquetas de cerámica no siguen una misma regla.** A veces hay una caja por trizadura y a veces una caja grande por zona. Eso confunde al modelo y castiga la métrica. Antes de agregar más fotos conviene fijar una regla y volver a etiquetar.
- 26 fotos nuevas frente a 1.568 es poco para mover el modelo.
