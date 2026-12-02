"""Dibuja los recuadros que detecta el modelo en cada foto, para mirarlos.

Uso (con el Python de Anaconda, que tiene ultralytics):

    python src/deteccion/ver_detecciones.py                      # fotos de datos/fotos_prueba
    python src/deteccion/ver_detecciones.py --test 60            # 60 fotos del test del dataset: etiqueta real vs modelo
    python src/deteccion/ver_detecciones.py --origen otra/carpeta --conf 0.10
    python src/deteccion/ver_detecciones.py --lista C:/yolo_runs/datos/fusion/listas/test_ceramica.txt ^
        --modelo resultados/modelo_final_fondo.pt --comparar resultados/modelo_final_ceramica.pt
                                                   # test de cerámica: real, modelo actual y modelo nuevo

Salida en resultados/detecciones/<nombre>/: una imagen por foto con los
recuadros y una galeria.html para verlas todas juntas.
En el modo --test, cada imagen muestra a la izquierda las cajas reales
(etiquetadas a mano en el dataset) y a la derecha las del modelo.
"""
import argparse
import html
import json
import random
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
from ultralytics import YOLO

from rutas import FUSION, RAIZ, RUNS  # carpeta de trabajo y dataset YOLO (ver rutas.py)
RESULTADOS = RAIZ / "resultados"
EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
ANCHO_MAX = 900

# Un color fijo por clase (BGR), para reconocerlas de un vistazo.
COLORES = [
    (0, 0, 230), (0, 140, 255), (180, 0, 180), (0, 90, 160), (255, 120, 0),
    (200, 200, 0), (120, 200, 0), (0, 200, 120), (60, 60, 60), (230, 0, 120), (255, 200, 0),
]


def cargar_modelo(ruta=None):
    candidatos = [Path(ruta)] if ruta else [RESULTADOS / f"{n}.pt" for n in ("modelo_final_fondo", "modelo_final")]
    for pt in candidatos:
        if pt.exists():
            conf = 0.25
            ficha = pt.with_suffix(".json")
            if ficha.exists():
                conf = json.loads(ficha.read_bytes().decode("utf-8", errors="replace")).get("conf_recomendada", conf)
            return YOLO(str(pt)), pt.name, conf
    raise SystemExit(f"No encontré el modelo: {[str(c) for c in candidatos]}")


def achicar(img):
    h, w = img.shape[:2]
    if w <= ANCHO_MAX:
        return img, 1.0
    f = ANCHO_MAX / w
    return cv2.resize(img, (ANCHO_MAX, int(h * f))), f


def dibujar(img, cajas, nombres, titulo):
    """cajas: lista de (clase, x1, y1, x2, y2, conf o None) en píxeles de img."""
    img = img.copy()
    grosor = max(2, img.shape[1] // 300)
    for c, x1, y1, x2, y2, conf in cajas:
        color = COLORES[c % len(COLORES)]
        cv2.rectangle(img, (int(x1), int(y1)), (int(x2), int(y2)), color, grosor)
        texto = nombres[c] + (f" {conf:.0%}" if conf is not None else "")
        (tw, th), _ = cv2.getTextSize(texto, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 1)
        ty = max(int(y1), th + 6)
        cv2.rectangle(img, (int(x1), ty - th - 6), (int(x1) + tw + 6, ty), color, -1)
        cv2.putText(img, texto, (int(x1) + 3, ty - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
    barra = np.full((34, img.shape[1], 3), 30, np.uint8)
    cv2.putText(barra, titulo, (8, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
    return np.vstack([barra, img])


def cajas_modelo(modelo, img, conf):
    r = modelo.predict(img, conf=conf, verbose=False)[0]
    out = []
    for b in r.boxes:
        x1, y1, x2, y2 = b.xyxy[0].tolist()
        out.append((int(b.cls), x1, y1, x2, y2, float(b.conf)))
    return out


def cajas_reales(foto, img):
    etiqueta = FUSION / "labels" / (foto.stem + ".txt")
    h, w = img.shape[:2]
    out = []
    if etiqueta.exists():
        for linea in etiqueta.read_text().split("\n"):
            p = linea.split()
            if len(p) >= 5:
                c, xc, yc, bw, bh = int(p[0]), *map(float, p[1:5])
                out.append((c, (xc - bw / 2) * w, (yc - bh / 2) * h, (xc + bw / 2) * w, (yc + bh / 2) * h, None))
    return out


def leer(foto):
    img = cv2.imdecode(np.fromfile(str(foto), np.uint8), cv2.IMREAD_COLOR)
    return None if img is None else achicar(img)[0]


def guardar(img, destino):
    destino.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tofile(str(destino))


def galeria(salida, filas, titulo):
    partes = [f"<!doctype html><meta charset='utf-8'><title>{html.escape(titulo)}</title>",
              "<style>body{font-family:sans-serif;background:#f4f4f4;margin:16px}"
              "h1{font-size:20px}.g{display:grid;grid-template-columns:repeat(auto-fill,minmax(420px,1fr));gap:14px}"
              "figure{margin:0;background:#fff;padding:8px;border-radius:6px}img{width:100%}"
              "figcaption{font-size:13px;color:#333;margin-top:4px;word-break:break-all}</style>",
              f"<h1>{html.escape(titulo)}</h1>"]
    grupo_actual = None
    for grupo, rel, texto in filas:
        if grupo != grupo_actual:
            if grupo_actual is not None:
                partes.append("</div>")
            partes.append(f"<h2>{html.escape(grupo)}</h2><div class='g'>")
            grupo_actual = grupo
        partes.append(f"<figure><a href='{html.escape(rel)}' target='_blank'><img loading='lazy' src='{html.escape(rel)}'></a>"
                      f"<figcaption>{html.escape(texto)}</figcaption></figure>")
    partes.append("</div>")
    (salida / "galeria.html").write_text("\n".join(partes), encoding="utf-8")


def modo_carpeta(modelo, nombre_modelo, conf, origen):
    salida = RESULTADOS / "detecciones" / origen.name
    fotos = sorted(f for f in origen.rglob("*") if f.suffix.lower() in EXT)
    filas = []
    for i, foto in enumerate(fotos, 1):
        img = leer(foto)
        if img is None:
            continue
        cajas = cajas_modelo(modelo, img, conf)
        resumen = ", ".join(f"{modelo.names[c]} {p:.0%}" for c, *_, p in cajas) or "sin fallas"
        rel = foto.relative_to(origen)
        guardar(dibujar(img, cajas, modelo.names, f"Modelo: {resumen}"), salida / rel.with_suffix(".jpg"))
        filas.append((str(rel.parent), rel.with_suffix(".jpg").as_posix(), f"{rel.name} → {resumen}"))
        print(f"[{i}/{len(fotos)}] {rel}: {resumen}")
    galeria(salida, filas, f"{nombre_modelo} · umbral {conf:.0%} · {origen.name}")
    return salida


def modo_test(modelos, conf, n, lista_txt, nombre_salida):
    """modelos: lista de (modelo, nombre). Cada foto muestra la etiqueta real y luego un panel por modelo."""
    salida = RESULTADOS / "detecciones" / nombre_salida
    lista = [Path(l.strip()) for l in Path(lista_txt).read_text().splitlines() if l.strip()]
    if n and n < len(lista):
        random.seed(0)
        lista = random.sample(lista, n)
    nombres = modelos[0][0].names
    filas = []
    for i, foto in enumerate(lista, 1):
        img = leer(foto)
        if img is None:
            continue
        reales = cajas_reales(foto, img)
        paneles = [dibujar(img, reales, nombres, "Real (etiqueta a mano)")]
        textos = []
        for modelo, nombre in modelos:
            pred = cajas_modelo(modelo, img, conf)
            paneles.append(dibujar(img, pred, nombres, f"{nombre} (umbral {conf:.0%})"))
            textos.append(f"{nombre}: " + (", ".join(f"{nombres[c]} {p:.0%}" for c, *_, p in pred) or "sin fallas"))
        guardar(np.hstack(paneles), salida / (foto.stem[:80] + ".jpg"))
        r_txt = ", ".join(f"{nombres[c]} x{k}" for c, k in sorted(Counter(c for c, *_ in reales).items())) or "sin fallas"
        if foto.name.startswith("wd__"):
            origen = "Wall Defects"
        elif foto.name.startswith("cer__"):
            origen = "Cerámica de internet (etiquetada a mano)"
        else:
            origen = "Building Defect on Walls"
        filas.append((origen, foto.stem[:80] + ".jpg", f"Real: {r_txt} | " + " | ".join(textos)))
        print(f"[{i}/{len(lista)}] real: {r_txt} | " + " | ".join(textos))
    filas.sort(key=lambda f: f[0])
    paneles_txt = "real, " + ", ".join(n for _, n in modelos)
    galeria(salida, filas, f"Umbral {conf:.0%} · {Path(lista_txt).name} · paneles: {paneles_txt}")
    return salida


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--origen", default=str(RAIZ / "datos" / "fotos_prueba"), help="carpeta con fotos")
    ap.add_argument("--test", type=int, default=0, help="usar N fotos del test del dataset (con cajas reales)")
    ap.add_argument("--conf", type=float, default=None, help="umbral de confianza (por defecto el del modelo)")
    ap.add_argument("--modelo", default=None, help="ruta del .pt (por defecto modelo_final_fondo.pt)")
    ap.add_argument("--comparar", default=None, help="segundo .pt: agrega un panel con sus cajas (solo con --lista o --test)")
    ap.add_argument("--lista", default=None, help="lista .txt de fotos con etiqueta (ej. C:/yolo_runs/datos/fusion/listas/test_ceramica.txt)")
    a = ap.parse_args()
    modelo, nombre, conf = cargar_modelo(a.modelo)
    conf = a.conf if a.conf is not None else conf
    if a.test or a.lista:
        modelos = [(modelo, nombre)]
        if a.comparar:
            m2, n2, _ = cargar_modelo(a.comparar)
            modelos.append((m2, n2))
        lista = a.lista or str(FUSION / "listas" / "test.txt")
        salida = modo_test(modelos, conf, a.test, lista, Path(lista).stem if a.lista else "test_dataset")
    else:
        salida = modo_carpeta(modelo, nombre, conf, Path(a.origen))
    print(f"\nListo. Abre {salida / 'galeria.html'}")


if __name__ == "__main__":
    main()
