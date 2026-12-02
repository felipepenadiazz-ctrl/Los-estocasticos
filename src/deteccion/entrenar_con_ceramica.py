"""Reentrena el detector sumando las fotos de cerámica de internet etiquetadas a mano.

Parte del mismo entrenamiento que modelo_final_fondo.pt (fusión + 200 fondos sanos) y le agrega
las fotos de datos/fotos_ceramica que tienen etiqueta en datos/fotos_ceramica/etiquetas/.

Antes de entrenar se separa un TEST DE CERÁMICA que el modelo nunca ve:
- La separación es por AUTOR de la foto, no por foto. Varias fotos son series del mismo
  fotógrafo (la misma vereda desde otro ángulo); si una quedara en entrenamiento y otra en test,
  el test saldría inflado.
- Se buscan además fotos casi iguales (dHash) entre las nuevas y las del dataset de
  entrenamiento, para confirmar que ninguna foto del test ya estaba en el entrenamiento.

Mismos ajustes que antes (yolo11s preentrenado, 70 épocas, batch 12, imgsz 640, seed 0) en la GPU.

Uso (con el Python de Anaconda):
    python src/deteccion/entrenar_con_ceramica.py --preparar     # solo separa el test y arma las listas
    python src/deteccion/entrenar_con_ceramica.py                # prepara y entrena (~1 hora)
    python src/deteccion/entrenar_con_ceramica.py --evaluar      # compara el modelo nuevo con el actual
"""
import argparse
import csv
import json
import random
import shutil
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageOps

from rutas import FUSION, RAIZ, RUNS  # carpeta de trabajo y dataset YOLO (ver rutas.py)
CERAMICA = RAIZ / "datos" / "fotos_ceramica"
ETIQUETAS = CERAMICA / "etiquetas"
RESULTADOS = RAIZ / "resultados"
NOMBRE_RUN = "final_fusion_ceramica"
MODELO_NUEVO = RESULTADOS / "modelo_final_ceramica.pt"
MODELO_ACTUAL = RESULTADOS / "modelo_final_fondo.pt"
CLASES_CERAMICA = {5: "grieta_ceramica", 6: "despegue_ceramica", 7: "perdida_ceramica"}
META_TEST = {5: 6, 7: 3}  # fotos de test por clase principal; despegue tiene 2 fotos y va entera a entrenamiento
PREFIJO = "cer__"


def dhash(ruta):
    im = Image.open(ruta).convert("L")
    variantes = [im, ImageOps.mirror(im), ImageOps.flip(im)]
    hs = []
    for v in variantes:
        p = list(v.resize((9, 8)).getdata())
        hs.append(sum(1 << i for i in range(64) if p[(i // 8) * 9 + i % 8] > p[(i // 8) * 9 + i % 8 + 1]))
    return hs


def fotos_etiquetadas():
    filas = [r for r in csv.DictReader(open(CERAMICA / "fuentes.csv", encoding="utf-8")) if r["auditoria"].startswith("ok")]
    out = []
    for r in filas:
        foto = CERAMICA / r["archivo"]
        txt = ETIQUETAS / (foto.stem + ".txt")
        if not txt.exists():
            print(f"  sin etiqueta, se deja fuera: {foto.name}")
            continue
        clases = [int(l.split()[0]) for l in txt.read_text(encoding="utf-8").splitlines() if l.strip()]
        principal = Counter(clases).most_common(1)[0][0] if clases else None
        out.append({"foto": foto, "txt": txt, "autor": r["autor"].strip() or foto.stem,
                    "clases": clases, "principal": principal, "superficie": r["superficie"]})
    return out


def separar(fotos, semilla=0):
    grupos = defaultdict(list)
    for f in fotos:
        grupos[f["autor"]].append(f)
    autores = sorted(grupos)
    random.Random(semilla).shuffle(autores)
    en_test = Counter()
    test_autores = set()
    for a in autores:
        g = grupos[a]
        cuenta = Counter(f["principal"] for f in g)
        if 6 in cuenta:  # despegue: muy pocas fotos, todas a entrenamiento
            continue
        if all(en_test[c] + n <= META_TEST.get(c, 0) for c, n in cuenta.items()):
            test_autores.add(a)
            en_test.update(cuenta)
        if all(en_test[c] >= m for c, m in META_TEST.items()):
            break
    for f in fotos:
        f["particion"] = "test" if f["autor"] in test_autores else "train"
    return fotos


def revisar_duplicados(fotos):
    """Compara cada foto nueva con las del dataset de entrenamiento y con las de validación externa."""
    referencia = [p for p in (FUSION / "images").iterdir() if not p.name.startswith(PREFIJO)]
    referencia += [p for p in (RAIZ / "datos" / "fotos_prueba").rglob("*") if p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}]
    print(f"Buscando fotos casi iguales contra {len(referencia)} fotos ya usadas...")
    ref = [(p, dhash(p)[0]) for p in referencia]
    avisos = []
    for f in fotos:
        hs = dhash(f["foto"])
        for p, h in ref:
            if min(bin(h ^ x).count("1") for x in hs) <= 6:
                avisos.append((f["foto"].name, p.name))
    return avisos


def preparar():
    fotos = separar(fotos_etiquetadas())
    avisos = revisar_duplicados(fotos)
    if avisos:
        print("ATENCIÓN, fotos casi iguales a otras ya usadas:")
        for a, b in avisos:
            print(f"  {a}  ~  {b}")
    else:
        print("Ninguna foto nueva se parece a las del entrenamiento ni a las de validación externa.")

    rutas = {"train": [], "test": []}
    for f in fotos:
        destino = FUSION / "images" / (PREFIJO + f["foto"].name)
        shutil.copy2(f["foto"], destino)
        shutil.copy2(f["txt"], FUSION / "labels" / (destino.stem + ".txt"))
        rutas[f["particion"]].append(str(destino))

    base = (FUSION / "listas" / "completo_train_fondo.txt").read_text().splitlines()
    (FUSION / "listas" / "completo_train_ceramica.txt").write_text("\n".join(base + rutas["train"]) + "\n")
    (FUSION / "listas" / "test_ceramica.txt").write_text("\n".join(rutas["test"]) + "\n")
    yaml = (FUSION / "data__completo_train_fondo__f0_val.yaml").read_text()
    (FUSION / "data__completo_train_ceramica__f0_val.yaml").write_text(
        yaml.replace("listas/completo_train_fondo.txt", "listas/completo_train_ceramica.txt"))
    (FUSION / "data__completo_train_ceramica__test_ceramica.yaml").write_text(
        yaml.replace("listas/completo_train_fondo.txt", "listas/completo_train_ceramica.txt")
            .replace("listas/f0_val.txt", "listas/test_ceramica.txt"))
    for c in (FUSION / "listas").glob("*ceramica*.cache"):
        c.unlink()

    with open(CERAMICA / "particion.csv", "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["archivo", "particion", "autor", "clase_principal", "cajas", "superficie"])
        for f in sorted(fotos, key=lambda f: (f["particion"], f["foto"].name)):
            w.writerow([f["foto"].name, f["particion"], f["autor"], CLASES_CERAMICA.get(f["principal"], f["principal"]),
                        len(f["clases"]), f["superficie"]])

    for p in ("train", "test"):
        sub = [f for f in fotos if f["particion"] == p]
        cajas = Counter(CLASES_CERAMICA.get(c, c) for f in sub for c in f["clases"])
        print(f"{p}: {len(sub)} fotos, cajas {dict(cajas)}")
    print(f"Lista de entrenamiento: {len(base)} anteriores + {len(rutas['train'])} de cerámica. "
          f"Test de cerámica: {len(rutas['test'])} fotos (detalle en datos/fotos_ceramica/particion.csv)")


def entrenar():
    from ultralytics import YOLO
    modelo = YOLO("yolo11s.pt")
    modelo.train(data=str(FUSION / "data__completo_train_ceramica__f0_val.yaml"), epochs=70, patience=70,
                 batch=12, imgsz=640, device=0, workers=4, seed=0, project=str(RUNS),
                 name=NOMBRE_RUN, exist_ok=True, close_mosaic=10)
    shutil.copy2(RUNS / NOMBRE_RUN / "weights" / "best.pt", MODELO_NUEVO)
    print(f"Modelo guardado en {MODELO_NUEVO}")


def evaluar():
    from ultralytics import YOLO
    filas = []
    for nombre, pt in (("actual (fondos)", MODELO_ACTUAL), ("nuevo (cerámica)", MODELO_NUEVO)):
        modelo = YOLO(str(pt))
        for test, yaml in (("test original", "data__completo_train__test.yaml"),
                           ("test cerámica", "data__completo_train_ceramica__test_ceramica.yaml")):
            r = modelo.val(data=str(FUSION / yaml), split="val", imgsz=640,  # en ambos yaml el test va en "val:"
                           batch=12, device=0, plots=False, verbose=False,
                           project=str(RUNS), name=f"eval_{pt.stem}_{test.replace(' ', '_')}", exist_ok=True)
            fila = {"modelo": nombre, "test": test, "mAP50": round(r.box.map50, 3), "mAP50_95": round(r.box.map, 3)}
            ap50 = dict(zip(r.box.ap_class_index.tolist(), r.box.ap50.tolist()))
            for c, n in CLASES_CERAMICA.items():
                fila[f"AP50_{n}"] = round(ap50[c], 3) if c in ap50 else ""
            filas.append(fila)
            print(fila)
    salida = RESULTADOS / "comparacion_ceramica.csv"
    with open(salida, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(filas[0]))
        w.writeheader()
        w.writerows(filas)
    ficha = {"experimento": "fusion_preentrenado_con_fondos_y_ceramica",
             "base": "modelo_final_fondo.pt (mismos ajustes) + fotos de cerámica de internet etiquetadas a mano",
             "script": "entrenar_con_ceramica.py", "imgsz": 640, "epocas": 70, "conf_recomendada": 0.15,
             "comparacion": "resultados/comparacion_ceramica.csv", "particion": "datos/fotos_ceramica/particion.csv"}
    (RESULTADOS / "modelo_final_ceramica.json").write_text(json.dumps(ficha, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Comparación guardada en {salida}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--preparar", action="store_true", help="solo separar el test y armar las listas")
    p.add_argument("--evaluar", action="store_true", help="comparar el modelo nuevo con el actual")
    a = p.parse_args()
    if a.evaluar:
        evaluar()
    else:
        preparar()
        if not a.preparar:
            entrenar()
