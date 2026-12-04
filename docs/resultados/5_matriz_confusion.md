# Matriz de confusión del modelo de la app

Modelo: `models/detector_fallas.pt` (fondos + cerámica). Test original: 316 fotos que el modelo no vio, con 708 daños etiquetados. Umbral de confianza **0,15**, el mismo de la app. Una caja cuenta como acierto si se superpone al menos 45 % (IoU ≥ 0,45) con la caja real. Script: `src/deteccion/matriz_confusion.py`.

![Matriz normalizada](matriz_confusion/confusion_matrix_normalized.png)

Las **columnas** son la clase real y las **filas**, lo que predijo el modelo. La matriz tiene una fila y una columna extra, *background* (fondo):
- **Fila fondo:** daños reales que el modelo **no detectó**.
- **Columna fondo:** cajas que el modelo marcó donde no había daño etiquetado (**falsas alarmas**).

En detección de objetos no se calcula *accuracy*, porque no existen los "verdaderos negativos": el fondo no se puede contar como objetos. Por eso se usan precisión, recall y mAP. Como equivalente de la exactitud se informa el **acierto sobre los daños reales**.

## Resumen

| Medida | Valor |
|---|---:|
| Daños reales en el test | 708 |
| Detectados con la clase correcta | 530 (**75 %**) |
| Detectados con otra clase | 25 (4 %) |
| No detectados | 153 (22 %) |
| Falsas alarmas | 384 |
| Precisión de las cajas con umbral 0,15 | 530 / 939 = 56 % |
| mAP50 oficial (umbral 0,001, como en el notebook) | 0,623 |

## Por clase

| Clase | Daños reales | Acierto | No detectados |
|---|---:|---:|---:|
| moho | 6 | 100 % | 0 % |
| armadura_expuesta | 169 | 91 % | 6 % |
| despegue_ceramica | 30 | 90 % | 7 % |
| grieta | 150 | 73 % | 24 % |
| delaminacion | 79 | 71 % | 23 % |
| desconchado | 87 | 69 % | 26 % |
| perdida_ceramica | 78 | 67 % | 29 % |
| mancha_oxido | 64 | 64 % | 36 % |
| grieta_ceramica | 35 | 57 % | 37 % |
| pintura_descascarada | 7 | 57 % | 43 % |
| filtracion_humedad | 3 | 33 % | 67 % |

## Lectura

- **El modelo casi no confunde una clase con otra.** El 4 % de errores entre clases se concentra en pares parecidos: grieta ↔ delaminación, desconchado → armadura expuesta y despegue ↔ pérdida de cerámica.
- **El error principal es no detectar,** sobre todo en mancha de óxido, grieta en cerámica, pintura descascarada y filtración.
- **Las falsas alarmas (384) son muchas** porque el umbral 0,15 es bajo. La app lo eligió así para no dejar pasar daños: una caja de más se revisa a ojo, pero un daño omitido no se cobra.
- **Moho, pintura descascarada y filtración tienen muy pocos casos en el test** (6, 7 y 3). Sus porcentajes no son confiables.
