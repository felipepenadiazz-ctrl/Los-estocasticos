"""Reentrena el detector agregando fotos SANAS de avisos como imágenes de fondo (sin etiquetas).

La validación externa mostró que el modelo inventa fallas en el 70 % de las fotos sanas de
departamentos (confunde rejillas, juntas de piso y adornos con fallas). Las imágenes de fondo le
enseñan a YOLO qué NO es una falla.

Para medir de forma justa, las fotos de avisos se separan POR AVISO (no por foto):
- mitad de los avisos -> de sus fotos "no" se toman hasta N fondos para entrenar
- otra mitad -> reserva: nunca se usa en entrenamiento; ahí se mide la tasa de falsos positivos

Mismos ajustes que resultados/runs/final_fusion_preentrenado (yolo11s preentrenado, 70 épocas,
batch 12, imgsz 640, seed 0), en la GPU (CUDA).

Uso (con el Python de Anaconda, que tiene ultralytics y torch con CUDA):
    python src/deteccion/entrenar_con_fondos.py --preparar      # solo arma el dataset y las listas
    python src/deteccion/entrenar_con_fondos.py                 # arma y entrena
"""
import argparse
import random
import shutil
from pathlib import Path

import pandas as pd

from rutas import FUSION, RAIZ, RUNS  # carpeta de trabajo y dataset YOLO (ver rutas.py)
PROYECTO_RUNS = RUNS
VERIF = RAIZ / "datos" / "fotos_validacion" / "verificacion.csv"
SALIDA = RAIZ / "resultados" / "validacion_externa"
EDITADAS_IA = {"MLC2400608151/10", "MLC2282574461/10", "MLC4623172036/04", "MLC4461412856/01",
               "MLC4461412856/15", "MLC2391218311/05"}


def separar(semilla=0, max_fondos=200):
    v = pd.read_csv(VERIF)
    v["aviso"] = v["archivo"].str.split("/").str[0]
    v["editada_ia"] = v["archivo"].str.extract(r"^([^/]+/\d+)")[0].isin(EDITADAS_IA)
    avisos = sorted(v["aviso"].unique())
    random.Random(semilla).shuffle(avisos)
    fondo_avisos = set(avisos[: len(avisos) // 2])
    v["particion"] = v["aviso"].map(lambda a: "fondo" if a in fondo_avisos else "reserva")

    candidatas = v[(v.particion == "fondo") & (v.tiene_falla_final == "no") & ~v.editada_ia]
    fondos = candidatas.sample(n=min(max_fondos, len(candidatas)), random_state=semilla)
    v["usada_como_fondo"] = v["archivo"].isin(fondos["archivo"])
    SALIDA.mkdir(parents=True, exist_ok=True)
    v[["archivo", "aviso", "particion", "usada_como_fondo", "tiene_falla_final"]].to_csv(
        SALIDA / "particion_fondos.csv", index=False, encoding="utf-8-sig")
    print(f"Avisos: {len(fondo_avisos)} para fondos, {len(avisos) - len(fondo_avisos)} de reserva | "
          f"fondos elegidos: {len(fondos)} de {len(candidatas)} fotos sanas disponibles | "
          f"reserva: {(v.particion == 'reserva').sum()} fotos")
    return fondos["archivo"].tolist()


def preparar(fondos):
    rutas = []
    for a in fondos:
        nombre = "fondo__" + a.replace("/", "__")
        destino = FUSION / "images" / nombre
        if not destino.exists():
            shutil.copy2(RAIZ / "datos" / "fotos_validacion" / a, destino)
        (FUSION / "labels" / (Path(nombre).stem + ".txt")).write_text("")  # sin cajas = fondo
        rutas.append(str(destino))
    base = (FUSION / "listas" / "completo_train.txt").read_text().splitlines()
    (FUSION / "listas" / "completo_train_fondo.txt").write_text("\n".join(base + rutas) + "\n")
    yaml = (FUSION / "data__completo_train__f0_val.yaml").read_text()
    (FUSION / "data__completo_train_fondo__f0_val.yaml").write_text(
        yaml.replace("listas/completo_train.txt", "listas/completo_train_fondo.txt"))
    cache = FUSION / "listas" / "completo_train_fondo.cache"
    if cache.exists():
        cache.unlink()
    print(f"Lista de entrenamiento: {len(base)} originales + {len(rutas)} fondos")


def entrenar():
    from ultralytics import YOLO
    modelo = YOLO("yolo11s.pt")
    modelo.train(data=str(FUSION / "data__completo_train_fondo__f0_val.yaml"), epochs=70, patience=70,
                 batch=12, imgsz=640, device=0, workers=4, seed=0, project=str(PROYECTO_RUNS),
                 name="final_fusion_fondo", exist_ok=True, close_mosaic=10)
    pesos = PROYECTO_RUNS / "final_fusion_fondo" / "weights" / "best.pt"
    destino = RAIZ / "resultados" / "modelo_final_fondo.pt"
    shutil.copy2(pesos, destino)
    print(f"Modelo guardado en {destino}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--preparar", action="store_true", help="Solo armar el dataset, sin entrenar")
    p.add_argument("--max-fondos", type=int, default=200)
    args = p.parse_args()
    preparar(separar(max_fondos=args.max_fondos))
    if not args.preparar:
        entrenar()
