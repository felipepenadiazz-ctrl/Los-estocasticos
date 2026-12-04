# Validación externa del detector de fallas

Modelo: `modelo_final.pt` · umbral de confianza 0.25 · evaluación por imagen.

| Métrica | Valor |
|---|---:|
| Fotos con falla (internet + avisos 'si') | 86 |
| Detecta alguna falla | 69% |
| Detecta la clase correcta | 27% |
| … en fotos de internet | 28% |
| … en avisos con falla | 18% |
| Fotos sanas de avisos | 796 |
| Fotos sanas con alguna falla inventada | 70% |
| Fotos dudosas con alguna detección | 74% |

## Por clase

| Clase | Fotos con falla | Detecta la clase | Detecta alguna falla | Falsos positivos en sanas |
|---|---:|---:|---:|---:|
| grieta | 15 | 67% | 87% | 42% |
| delaminacion | 14 | 7% | 71% | 7% |
| armadura_expuesta | 5 | 60% | 80% | 26% |
| mancha_oxido | 6 | 33% | 83% | 4% |
| desconchado | 13 | 46% | 77% | 27% |
| grieta_ceramica | 2 | 0% | 50% | 1% |
| despegue_ceramica | 1 | 0% | 100% | 0% |
| perdida_ceramica | 3 | 0% | 100% | 1% |
| moho | 19 | 11% | 42% | 0% |
| pintura_descascarada | 16 | 0% | 69% | 0% |
| filtracion_humedad | 18 | 0% | 50% | 0% |

## Barrido de umbral

| Umbral | Detecta la clase | Detecta alguna falla | Falsos positivos en sanas |
|---:|---:|---:|---:|
| 0.10 | 40% | 86% | 85% |
| 0.15 | 36% | 79% | 80% |
| 0.20 | 30% | 74% | 74% |
| 0.25 | 27% | 69% | 70% |
| 0.30 | 26% | 66% | 65% |
| 0.40 | 22% | 57% | 54% |
| 0.50 | 21% | 47% | 43% |
| 0.60 | 17% | 38% | 31% |
| 0.70 | 9% | 20% | 18% |

## Clases que inventa en fotos sanas

- grieta: 333 fotos
- desconchado: 211 fotos
- armadura_expuesta: 207 fotos
- delaminacion: 54 fotos
- mancha_oxido: 32 fotos
- perdida_ceramica: 8 fotos
- grieta_ceramica: 7 fotos
- despegue_ceramica: 1 fotos

Notas: las fotos sanas excluyen las marcadas como editadas con IA. Las clases con menos de 5 fotos con falla no permiten sacar conclusiones.
## Interpretación

- **El modelo no distingue fotos con falla de fotos sanas.** Con cualquier umbral, el porcentaje de fotos con falla donde detecta algo es casi igual al de fotos sanas donde inventa algo (69 % contra 70 % con umbral 0,25). A nivel de foto completa, su señal es casi aleatoria.
- **Las falsas alarmas vienen de las clases de Wall Defects** (grieta, desconchado y armadura expuesta). En `ejemplos_falsos_positivos/` se ve qué las provoca: la rejilla de una campana de cocina se toma por armadura expuesta, las juntas del piso de cerámica por grietas y un adorno de pared por desconchado. El dataset de entrenamiento tiene solo primeros planos de muros y nunca mostró muebles, pisos ni habitaciones completas.
- **Las clases de BDW (moho, pintura descascarada y filtración) casi no se disparan.** No dan falsas alarmas, pero tampoco aciertan: entre 0 % y 11 % en la clase correcta. Esas clases se entrenaron con pocas cajas, entre 51 y 111.
- **Cuando hay falla, el modelo "ve algo", pero suele ponerle otra clase.** Detecta alguna falla en el 69 % de esas fotos y la clase correcta solo en el 27 %.

## Qué haría para mejorarlo

1. **Agregar fotos sanas de habitaciones al entrenamiento como imágenes de fondo**, sin etiquetas. YOLO las usa para aprender qué NO es falla. Se puede usar la mitad de las fotos "no" de avisos y dejar la otra mitad para volver a medir.
2. **En la app, pedir fotos cercanas del muro**, como las del entrenamiento, y no de la habitación completa.
3. **Juntar más ejemplos reales** de moho, humedad y pintura descascarada en departamentos.
