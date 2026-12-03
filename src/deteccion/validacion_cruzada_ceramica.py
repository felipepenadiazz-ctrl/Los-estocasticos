"""Validación cruzada de 5 pliegues del modelo con fondos + cerámica (unas 3 horas en la RTX 2060).

Con un solo entrenamiento por versión no se puede saber si una diferencia de ±0,03 en mAP50 es
real o azar. Este script repite, pliegue por pliegue, la validación cruzada del notebook
(experimento fusion_preentrenado) agregando a cada entrenamiento lo mismo que tiene el modelo
de la app:

    entrenamiento del pliegue k = f{k}_train + 200 fotos sanas de fondo + 26 fotos de cerámica

con los mismos ajustes del notebook: yolo11s preentrenado, 80 épocas, patience 20, batch 12,
imgsz 640, seed 0. Ninguna foto de validación está en el entrenamiento: los fondos y la cerámica
nunca están en los f{k}_val, y el test de cerámica (9 fotos) queda fuera de todo.

Cada pliegue se evalúa en f{k}_val (completo, Wall Defects y BDW) y en el test de cerámica.
Los pesos del notebook (fusion_preentrenado_f{k}) también se evalúan en el test de cerámica,
para comparar pliegue contra pliegue.

Se puede cortar y volver a correr: salta los pliegues que ya terminaron.

Uso (con el Python de Anaconda):
    python src/deteccion/validacion_cruzada_ceramica.py            # entrena lo que falte y evalúa
    python src/deteccion/validacion_cruzada_ceramica.py --resumen  # solo vuelve a armar la tabla

Resultado (diciembre 2026): docs/resultados/4_validacion_cruzada_ceramica.md
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from rutas import FUSION, RAIZ, RUNS  # carpeta de trabajo y dataset YOLO (ver rutas.py)

SALIDA = RAIZ / "resultados" / "validacion_cruzada_ceramica"
EXPERIMENTO = "fusion_fondo_ceramica"
BASE = "fusion_preentrenado"  # el del notebook
CERAMICA = {5: "grieta_ceramica", 6: "despegue_ceramica", 7: "perdida_ceramica"}


def lineas(nombre):
    return [l.strip() for l in (FUSION / "listas" / nombre).read_text().splitlines() if l.strip()]


def preparar(k):
    """Lista y yaml del pliegue k con fondos y cerámica."""
    extras = [p for p in lineas("completo_train_ceramica.txt") if Path(p).name.startswith(("fondo__", "cer__"))]
    prueba = set(lineas("test_ceramica.txt"))
    assert not prueba & set(extras), "una foto del test de cerámica quedó en entrenamiento"
    validacion = set(lineas(f"f{k}_val.txt"))
    assert not validacion & set(extras)
    lista = f"f{k}_train_fondo_ceramica.txt"
    (FUSION / "listas" / lista).write_text("\n".join(lineas(f"f{k}_train.txt") + extras) + "\n")
    yaml = (FUSION / f"data__f{k}_train__f{k}_val.yaml").read_text()
    destino = FUSION / f"data__f{k}_train_fondo_ceramica__f{k}_val.yaml"
    destino.write_text(yaml.replace(f"listas/f{k}_train.txt", f"listas/{lista}"))
    return destino, len(extras)


def terminado(nombre):
    """terminado.txt se escribe solo cuando el entrenamiento llega al final."""
    return (RUNS / nombre / "terminado.txt").exists() and (RUNS / nombre / "weights" / "best.pt").exists()


def entrenar(k):
    from ultralytics import YOLO
    nombre = f"cv_{EXPERIMENTO}_f{k}"
    if terminado(nombre):
        print(f"pliegue {k}: ya entrenado, se salta")
        return
    data, n_extra = preparar(k)
    print(f"pliegue {k}: entrenando con {len(lineas(f'f{k}_train.txt'))} + {n_extra} fotos")
    YOLO("yolo11s.pt").train(data=str(data), epochs=80, patience=20, batch=12, imgsz=640, device=0, workers=4,
                             seed=0, deterministic=True, close_mosaic=10, project=str(RUNS), name=nombre,
                             exist_ok=True, plots=False, verbose=False)
    (RUNS / nombre / "terminado.txt").write_text("fin\n")


def evaluar(pesos, data, split_lista=None):
    """mAP50, mAP50-95 y AP50 de las clases de cerámica. split_lista cambia la lista de 'val'."""
    from ultralytics import YOLO
    if split_lista:
        texto = Path(data).read_text()
        val_actual = [l for l in texto.splitlines() if l.startswith("val:")][0]
        tmp = SALIDA / f"_tmp_{Path(split_lista).stem}.yaml"
        tmp.write_text(texto.replace(val_actual, f"val: listas/{split_lista}"))
        data = tmp
    r = YOLO(str(pesos)).val(data=str(data), split="val", imgsz=640, batch=12, device=0, plots=False,
                             verbose=False, project=str(RUNS), name="_eval_cv_tmp", exist_ok=True)
    ap = dict(zip(r.box.ap_class_index.tolist(), r.box.ap50.tolist()))
    fila = {"precision": r.box.mp, "recall": r.box.mr, "mAP50": r.box.map50, "mAP50_95": r.box.map}
    fila.update({f"AP50_{n}": ap.get(c, np.nan) for c, n in CERAMICA.items()})
    return fila


def evaluar_todo():
    SALIDA.mkdir(parents=True, exist_ok=True)
    archivo = SALIDA / "por_pliegue.csv"
    hechas = pd.read_csv(archivo) if archivo.exists() else pd.DataFrame(columns=["experimento", "conjunto", "pliegue"])
    filas = hechas.to_dict("records")
    clave = {(f["experimento"], f["conjunto"], int(f["pliegue"])) for f in filas}
    for k in range(5):
        data = FUSION / f"data__f{k}_train__f{k}_val.yaml"
        for exp, pesos in ((EXPERIMENTO, RUNS / f"cv_{EXPERIMENTO}_f{k}" / "weights" / "best.pt"),
                           (BASE, RUNS / f"{BASE}_f{k}" / "weights" / "best.pt")):
            if not pesos.exists():
                continue
            conjuntos = {"test_ceramica": "test_ceramica.txt"}
            if exp == EXPERIMENTO:  # los del notebook ya están en resultados/validacion_por_pliegue.csv
                conjuntos = {"val_completo": f"f{k}_val.txt", "val_wd": f"f{k}_val_wd.txt",
                             "val_bdw": f"f{k}_val_bdw.txt", **conjuntos}
            for conjunto, lista in conjuntos.items():
                if (exp, conjunto, k) in clave:
                    continue
                fila = {"experimento": exp, "conjunto": conjunto, "pliegue": k, **evaluar(pesos, data, lista)}
                print({c: (round(v, 3) if isinstance(v, float) else v) for c, v in fila.items()})
                filas.append(fila)
                clave.add((exp, conjunto, k))
                pd.DataFrame(filas).to_csv(archivo, index=False)
    return pd.DataFrame(filas)


def resumir(df):
    base = pd.read_csv(RAIZ / "resultados" / "validacion_por_pliegue.csv")
    base = base[base["experimento"] == BASE]
    todo = pd.concat([base, df], ignore_index=True)
    todo.to_csv(SALIDA / "por_pliegue_con_base.csv", index=False)
    lineas_md = ["# Validación cruzada: modelo base vs. base + fondos + cerámica", "",
                 "5 pliegues, mismos ajustes del notebook (80 épocas, patience 20, seed 0). "
                 "Media ± desviación entre pliegues; la diferencia es pareada (mismo pliegue).", "",
                 "| Conjunto | Métrica | Base (notebook) | + fondos + cerámica | Diferencia media | Pliegues que mejoran |",
                 "|---|---|---:|---:|---:|---:|"]
    for conjunto in ["val_completo", "val_wd", "val_bdw", "test_ceramica"]:
        for metrica in ["mAP50", "mAP50_95"] + ([f"AP50_{n}" for n in CERAMICA.values()] if conjunto == "test_ceramica" else []):
            a = todo[(todo.experimento == BASE) & (todo.conjunto == conjunto)].set_index("pliegue")[metrica] if metrica in todo else None
            b = todo[(todo.experimento == EXPERIMENTO) & (todo.conjunto == conjunto)].set_index("pliegue")[metrica] if metrica in todo else None
            if a is None or b is None or a.dropna().empty or b.dropna().empty:
                continue
            comunes = a.dropna().index.intersection(b.dropna().index)
            d = b[comunes] - a[comunes]
            lineas_md.append(f"| {conjunto} | {metrica} | {a.mean():.3f} ± {a.std():.3f} | {b.mean():.3f} ± {b.std():.3f} | "
                             f"{d.mean():+.3f} (EE {d.std(ddof=1) / np.sqrt(len(d)):.3f}) | {int((d > 0).sum())} de {len(d)} |")
    lineas_md += ["", "Una diferencia es clara si su media supera 2 errores estándar (EE) y mejora en casi todos los pliegues.",
                  "El test de cerámica tiene solo 9 fotos: sus cifras varían mucho de un pliegue a otro."]
    (SALIDA / "resumen.md").write_text("\n".join(lineas_md) + "\n", encoding="utf-8")
    print("\n".join(lineas_md))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--resumen", action="store_true", help="no entrena: solo evalúa lo que falte y arma la tabla")
    a = p.parse_args()
    if not a.resumen:
        for k in range(5):
            entrenar(k)
    resumir(evaluar_todo())
