"""Matriz de confusión del modelo de la app (models/detector_fallas.pt) en el test original.

Usa el mismo umbral de confianza que la app (0,15). En detección de objetos la matriz tiene una
fila y una columna extra, "fondo": columna fondo = falsas alarmas (cajas donde no hay daño
etiquetado); fila fondo = daños reales que el modelo no detectó.

Uso (con el Python de Anaconda):
    python src/deteccion/matriz_confusion.py
Resultado: docs/resultados/matriz_confusion/ y docs/resultados/5_matriz_confusion.md
"""
import json
import shutil

import numpy as np

from rutas import FUSION, REPO, RUNS

PESOS = REPO / "models" / "detector_fallas.pt"
SALIDA = REPO / "docs" / "resultados" / "matriz_confusion"
UMBRAL_APP = 0.15


def main():
    from ultralytics import YOLO
    SALIDA.mkdir(parents=True, exist_ok=True)
    r = YOLO(str(PESOS)).val(data=str(FUSION / "data__completo_train__test.yaml"), split="val", imgsz=640, batch=12,
                             device=0, workers=0, conf=UMBRAL_APP, plots=True, verbose=False,
                             project=str(RUNS), name="mc_app_test", exist_ok=True)
    m = r.confusion_matrix.matrix  # filas = predicho, columnas = real; la última es "fondo"
    nombres = list(r.names.values()) + ["fondo"]
    np.savetxt(SALIDA / "matriz_test_original.csv", m, delimiter=",", fmt="%d", header=",".join(nombres), comments="")
    n = len(r.names)
    real, acierto = m[:, :n].sum(0), np.diag(m)[:n]
    resumen = {"precision": r.box.mp, "recall": r.box.mr, "mAP50": r.box.map50, "mAP50_95": r.box.map,
               "acierto_sobre_objetos_reales": float(acierto.sum() / real.sum()),
               "por_clase_acierto": {nombres[i]: round(float(acierto[i] / real[i]), 3) for i in range(n) if real[i]},
               "no_detectados_por_clase": {nombres[i]: round(float(m[n, i] / real[i]), 3) for i in range(n) if real[i]},
               "objetos_reales": int(real.sum()), "falsas_alarmas_sobre_fondo": int(m[:n, n].sum())}
    (SALIDA / "resumen_test_original.json").write_text(json.dumps(resumen, ensure_ascii=False, indent=1), encoding="utf-8")
    for f in ("confusion_matrix.png", "confusion_matrix_normalized.png"):
        shutil.copy(RUNS / "mc_app_test" / f, SALIDA / f)
    print(json.dumps(resumen, ensure_ascii=False, indent=1))


if __name__ == "__main__":  # en Windows los procesos de ultralytics necesitan esta guarda
    main()
