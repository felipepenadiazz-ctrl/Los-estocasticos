# Validación cruzada: modelo base vs. base + fondos + cerámica

Un solo entrenamiento por versión no permite saber si una diferencia de ±0,03 en mAP50 es real o azar. Por eso se repitió la validación cruzada de 5 pliegues del notebook (experimento `fusion_preentrenado`), agregando a cada pliegue lo mismo que tiene el modelo de la app:

    entrenamiento del pliegue k = f{k}_train + 200 fotos sanas de fondo + 26 fotos de cerámica

Los ajustes son los del notebook: yolo11s preentrenado, 80 épocas, patience 20, batch 12, imgsz 640 y seed 0. Tomó unas 3 horas y media en una RTX 2060.

Ninguna foto de validación ni del test de cerámica entra al entrenamiento; el script lo verifica antes de entrenar. Script: `src/deteccion/validacion_cruzada_ceramica.py`. Datos: `validacion_cruzada_ceramica/por_pliegue_con_base.csv`.

## Resultados

Media ± desviación entre pliegues. La diferencia es pareada, es decir, se compara el mismo pliegue con y sin los datos nuevos.

| Conjunto | Métrica | Base (notebook) | + fondos + cerámica | Diferencia media | Pliegues que mejoran |
|---|---|---:|---:|---:|---:|
| val_completo | mAP50 | 0,650 ± 0,030 | 0,633 ± 0,030 | −0,017 (EE 0,011) | 2 de 5 |
| val_completo | mAP50-95 | 0,383 ± 0,029 | 0,370 ± 0,015 | −0,013 (EE 0,009) | 1 de 5 |
| val_wd | mAP50 | 0,676 ± 0,022 | 0,666 ± 0,033 | −0,010 (EE 0,011) | 3 de 5 |
| val_wd | mAP50-95 | 0,387 ± 0,014 | 0,386 ± 0,021 | −0,001 (EE 0,006) | 2 de 5 |
| val_bdw | mAP50 | 0,587 ± 0,060 | 0,544 ± 0,047 | −0,043 (EE 0,042) | 3 de 5 |
| val_bdw | mAP50-95 | 0,351 ± 0,063 | 0,315 ± 0,046 | −0,036 (EE 0,025) | 1 de 5 |
| test_ceramica | mAP50 | 0,124 ± 0,002 | 0,165 ± 0,077 | +0,041 (EE 0,035) | 5 de 5 |
| test_ceramica | mAP50-95 | 0,040 ± 0,016 | 0,051 ± 0,014 | +0,011 (EE 0,012) | 3 de 5 |
| test_ceramica | AP50 grieta_ceramica | 0,003 ± 0,004 | 0,005 ± 0,005 | +0,001 (EE 0,001) | 4 de 5 |
| test_ceramica | AP50 perdida_ceramica | 0,245 ± 0,000 | 0,325 ± 0,155 | +0,080 (EE 0,069) | 4 de 5 |

Una diferencia se considera clara si su media supera 2 errores estándar (EE) y mejora en casi todos los pliegues.

## Conclusión

- **Ninguna diferencia es significativa.** En paredes, el modelo con fondos y cerámica queda un poco por debajo del base, pero dentro de la variación entre pliegues.
- **La mejora en cerámica no es concluyente.** Casi toda viene del pliegue 4, con mAP50 0,302. En los otros cuatro pliegues los dos modelos quedan cerca de 0,13. Las grietas en cerámica no se detectan en ningún pliegue.
- **26 fotos de cerámica no alcanzan** para que el modelo aprenda estas clases de forma estable. Harían falta del orden de 100 a 150 fotos etiquetadas con un criterio de caja consistente.
- **Limitación:** no se corrió una validación solo con fondos, así que no se puede separar el efecto de los fondos del de la cerámica.
- **El test de cerámica tiene solo 9 fotos:** una sola foto cambia mucho el resultado.
