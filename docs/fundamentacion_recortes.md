# Fundamentación del análisis por recortes

Este documento reúne la bibliografía que respalda el "análisis detallado (recortes)" de la app. Indica qué leer de cada fuente y cómo se relaciona con nuestro caso. Al final hay un párrafo de ejemplo para el informe.

## Qué hacemos

1. YOLO11 analiza la foto entera, reducida a 640 × 640 píxeles.
2. Además, analiza 4 recortes que cubren cada uno el 60 % del ancho y del alto de la foto. Los recortes se traslapan un 20 %, para que ninguna falla quede cortada justo en un borde.
3. Las cajas de los recortes se pasan a coordenadas de la foto completa.
4. Si una misma falla aparece en la foto entera y en un recorte, se queda la caja con mayor confianza. Esto se hace con supresión de no máximos (NMS) por clase, con IoU 0,5.
5. Los recortes usan un umbral mínimo de confianza de 35 %, más alto que el de la foto entera, para limitar las falsas alarmas.

Código: `detectar()` en `app/servidor.py`.

## Por qué funciona

La red achica la imagen varias veces. Primero, la foto completa se reduce a 640 px. Después, las convoluciones con paso 2 y el pooling la comprimen hasta grillas de 80 × 80, 40 × 40 y 20 × 20. En una foto de celular de unos 3000 px de ancho, cada celda de la grilla más fina representa unos 40 × 40 px de la foto original. Una falla más chica que eso, como los puntos de moho repartidos por una pared, se mezcla con la textura del muro y se pierde.

Un recorte del 60 % llega a la red con 1,7 veces más resolución relativa. La misma mancha ocupa más píxeles y la red puede detectarla. Es equivalente a tomar la foto más de cerca, sin reentrenar el modelo.

---

## Bibliografía

### 1. Método principal: SAHI

**Akyon, F. C., Altinuc, S. O., & Temizel, A. (2022).** Slicing aided hyper inference and fine-tuning for small object detection. En *2022 IEEE International Conference on Image Processing (ICIP)* (pp. 966–970). IEEE. https://doi.org/10.1109/ICIP46576.2022.9897990
Versión libre: https://arxiv.org/abs/2202.06934

- **Qué dice:** propone SAHI, que corta la imagen en recortes traslapados, analiza cada uno con un detector ya entrenado y junta las cajas. Opcionalmente suma la predicción de la imagen completa. Sin reentrenar, subió el AP entre 5,1 y 6,8 puntos en tres detectores distintos (FCOS, VFNet y TOOD). Si además se reentrena con recortes, la mejora llega a 12,7–14,5 puntos.
- **Por qué nos sirve:** es exactamente lo que hicimos: foto entera + recortes traslapados + NMS, aplicado sobre un modelo ya entrenado. También explica que el costo crece linealmente con la cantidad de recortes y que la memoria se mantiene igual. Por eso nuestro análisis demora unas 5 veces más (1 foto + 4 recortes).
- **Qué leer:** la introducción, la sección del método (la figura con el esquema de recortes) y la tabla de ablación, donde se compara foto entera, solo recortes y ambas cosas.

### 2. Origen de la idea en detección

**Ünel, F. Ö., Özkalaycı, B. O., & Çığla, C. (2019).** The power of tiling for small object detection. En *Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition Workshops (CVPRW)* (pp. 582–591).
PDF libre: https://openaccess.thecvf.com/content_CVPRW_2019/papers/UAVision/Unel_The_Power_of_Tiling_for_Small_Object_Detection_CVPRW_2019_paper.pdf

- **Qué dice:** muestra que dividir imágenes de alta resolución en recortes ("tiles") de tamaño fijo, en el entrenamiento y en la predicción, evita perder el detalle de los objetos chicos al reducir la imagen al tamaño de entrada de la red.
- **Por qué nos sirve:** es el antecedente más citado del recorte con traslape y describe el mismo problema que tenemos: la foto es más grande que la entrada de la red y, al achicarla, lo chico se pierde.

### 3. Precedente en daño estructural: grietas con ventana deslizante

**Cha, Y.-J., Choi, W., & Büyüköztürk, O. (2017).** Deep learning-based crack damage detection using convolutional neural networks. *Computer-Aided Civil and Infrastructure Engineering, 32*(5), 361–378. https://doi.org/10.1111/mice.12263

- **Qué dice:** entrena una CNN con trozos de 256 × 256 px de muros de hormigón. Para analizar fotos más grandes, las recorre con una **ventana deslizante**, que es la versión clásica de los recortes. Además, recorre cada foto dos veces con ventanas desplazadas para no perder grietas que caen en el borde de un trozo.
- **Por qué nos sirve:** es un artículo muy citado de **nuestro mismo dominio** (fallas en construcciones). Muestra que analizar la foto por partes es una práctica establecida en inspección de daños. La doble pasada cumple la misma función que nuestro traslape.
- **Qué leer:** la sección del método de ventana deslizante y la figura del esquema.

### 4. Por qué la resolución importa

**Singh, B., Najibi, M., & Davis, L. S. (2018).** SNIPER: Efficient multi-scale training. En *Advances in Neural Information Processing Systems 31 (NeurIPS 2018)*. https://arxiv.org/abs/1805.09300

- **Qué dice:** propone entrenar con recortes ("chips") de 512 × 512 alrededor de los objetos, a la escala adecuada, en vez de procesar la imagen completa en varios tamaños. Obtiene el mismo rendimiento procesando 3 veces menos píxeles.
- **Por qué nos sirve:** respalda que el detector rinde mejor cuando el objeto llega a la red con un tamaño adecuado, y que los recortes son una forma eficiente de lograrlo. También sirve para el trabajo futuro (reentrenar con recortes).

**Lin, T.-Y., Dollár, P., Girshick, R., He, K., Hariharan, B., & Belongie, S. (2017).** Feature pyramid networks for object detection. En *Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition (CVPR)* (pp. 2117–2125). https://arxiv.org/abs/1612.03144

- **Qué dice:** explica que los mapas de características de alta resolución son necesarios para detectar objetos chicos, y propone la pirámide de características (FPN). YOLO11 usa una variante de esa pirámide para predecir en tres escalas.
- **Por qué nos sirve:** justifica por qué el modelo tiene un límite de tamaño mínimo (la grilla más fina) y por qué lo que queda por debajo de ese límite no se detecta.

### 5. Revisión del problema de objetos chicos

**Cheng, G., Yuan, X., Yao, X., Yan, K., Zeng, Q., Xie, X., & Han, J. (2023).** Towards large-scale small object detection: Survey and benchmarks. *IEEE Transactions on Pattern Analysis and Machine Intelligence, 45*(11), 13467–13488. https://doi.org/10.1109/TPAMI.2023.3290594
Versión libre: https://arxiv.org/abs/2207.14096

- **Qué dice:** revisa por qué los detectores fallan con objetos chicos (poca información en pocos píxeles y pérdida en la reducción de la imagen) y clasifica las soluciones en seis familias.
- **Por qué nos sirve:** sirve como referencia general para el marco teórico. Se puede citar al explicar el problema antes de presentar los recortes.

### 6. Cuándo conviene y cuál es el costo (preprint reciente)

**When does sliced inference pay off? Resolution, tiling and dense fusion for small object detection (2026).** Preprint en arXiv: https://arxiv.org/abs/2611.12657

- **Qué dice:** compara el análisis por recortes con analizar una sola vez a mayor resolución. Concluye que lo que realmente mejora el resultado es **combinar niveles de zoom** (la imagen completa y vistas ampliadas), y que la forma de juntar las cajas importa en los modelos YOLO.
- **Por qué nos sirve:** respalda que combinemos la foto entera con los recortes en vez de usar solo recortes. También apoya la alternativa de reentrenar con `imgsz` 1280.
- **Ojo:** todavía no pasa por revisión de pares. Conviene citarlo como apoyo, no como fuente principal.

### 7. Base teórica (CNN, convolución y pooling) y modelo usado

**Goodfellow, I., Bengio, Y., & Courville, A. (2016).** *Deep learning*, cap. 9: Convolutional networks. MIT Press. https://www.deeplearningbook.org/contents/convnets.html

- **Qué leer:** sección 9.3 (pooling). Explica que el pooling resume una zona de la imagen y la reduce. Esa reducción ayuda a reconocer formas, pero hace que los detalles chicos se pierdan. Complementa la clase 8 del curso (slides "Deep Learning I", págs. 24–27).

**Khanam, R., & Hussain, M. (2024).** YOLOv11: An overview of the key architectural enhancements. arXiv. https://arxiv.org/abs/2410.17725

- **Qué leer:** la descripción de los bloques C3k2, SPPF (el pooling de YOLO11) y C2PSA (la atención). Sirve para describir la arquitectura del modelo en el informe.

**Jocher, G., & Qiu, J. (2024).** *Ultralytics YOLO11* (versión 11.0.0) [Software]. https://github.com/ultralytics/ultralytics
Ultralytics no publicó un artículo sobre YOLO11 y pide citar el software de esta forma: https://docs.ultralytics.com/models/yolo11/

**Redmon, J., Divvala, S., Girshick, R., & Farhadi, A. (2016).** You only look once: Unified, real-time object detection. En *Proceedings of the IEEE Conference on Computer Vision and Pattern Recognition (CVPR)* (pp. 779–788). https://arxiv.org/abs/1506.02640

- Es el artículo original de YOLO. Explica la idea de dividir la imagen en una grilla y predecir cajas por celda.

---

## Nuestra evidencia

Modelo `modelo_final_fondo.pt`, umbral de 15 % en la foto entera y de 35 % en los recortes. Ninguna de estas fotos se usó para entrenar.

| | Foto entera | Foto entera + recortes |
|---|---|---|
| Moho: fotos con la clase correcta (15 fotos de internet) | 1 | 7 |
| Grieta: clase correcta (9 fotos) | 4 | 6 |
| Filtración/humedad: clase correcta (10 fotos) | 1 | 2 |
| Delaminación: clase correcta (9 fotos) | 1 | 1 |
| Desconchado: clase correcta (8 fotos) | 2 | 2 |
| Pintura descascarada: clase correcta (12 fotos) | 0 | 0 |
| Fotos sanas con alguna falla inventada (413 fotos de avisos) | 7 % | 18 % |

Cómo leer la tabla, de acuerdo con la bibliografía:

- **Los recortes ayudan cuando el problema es el tamaño.** El moho y las grietas finas mejoran porque son fallas chicas o repartidas por la pared, el caso que describen Akyon et al. (2022) y Ünel et al. (2019).
- **Los recortes no corrigen errores de clase.** La pintura descascarada no mejora, porque el modelo la confunde con desconchado y grieta. Eso no depende de la resolución, sino de los ejemplos con que se entrenó.
- **Más detecciones traen más falsos positivos.** Ver la imagen más de cerca también hace que el modelo vea "fallas" en texturas normales. El preprint de 2026 y otros trabajos de recortes reportan esta misma pérdida de precisión. Por eso la app deja los recortes como opción y les pone un umbral más alto.

## Párrafo de ejemplo para el informe

> El detector reduce cada foto a 640 × 640 píxeles y luego la comprime mediante convoluciones y pooling (Goodfellow et al., 2016) hasta grillas cuya celda más fina representa unos 40 × 40 píxeles de una foto de celular. Las fallas pequeñas y repartidas, como el moho, se pierden en esa compresión (Cheng et al., 2023; Lin et al., 2017). Para mitigarlo, se implementó un análisis por recortes basado en SAHI (Akyon et al., 2022): además de la foto completa, se analizan cuatro recortes traslapados del 60 % de la imagen y las detecciones se combinan con supresión de no máximos. La técnica tiene precedentes en inspección de daño estructural, donde se analizan imágenes por ventanas deslizantes (Cha et al., 2017). En fotos externas al entrenamiento, el moho detectado correctamente subió de 1 a 7 de 15 fotos y las grietas de 4 a 6 de 9, pero las falsas alarmas en fotos sanas subieron de 7 % a 18 %. Por ello se ofrece como un análisis opcional.

## Trabajo futuro

Reentrenar con recortes ("slicing aided fine-tuning", Akyon et al., 2022; SNIPER, Singh et al., 2018) o con `imgsz` 1280. Así el modelo aprendería a reconocer fallas vistas de cerca y en fotos completas, y se podrían reducir los falsos positivos que hoy agregan los recortes.
