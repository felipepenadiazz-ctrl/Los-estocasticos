"""Validación externa del detector de fallas con fotos que el modelo nunca vio.

Conjuntos:
- internet: fotos con licencia libre auditadas (datos/fotos_internet/fuentes.csv, auditoria = ok...).
  Todas tienen falla: sirven para medir si el modelo la encuentra.
- avisos: fotos de departamentos antiguos (datos/fotos_validacion/verificacion.csv), etiquetadas
  por imagen como si / dudoso / no. Las "no" sirven para medir falsos positivos.

Como las fotos no tienen cajas dibujadas, la evaluación es POR IMAGEN: una foto cuenta como
detectada si el modelo pone al menos una caja de esa clase con confianza >= umbral.

Uso:
    python src/deteccion/evaluar_validacion_externa.py            # GPU si hay, umbral 0,25
    python src/deteccion/evaluar_validacion_externa.py --device cpu --conf 0.25

Salida en resultados/validacion_externa/: predicciones.csv (confianza máxima por foto y clase),
metricas_por_clase.csv, barrido_umbral.csv y resumen.md.
"""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from rutas import FUSION, RAIZ, RUNS  # carpeta de trabajo y dataset YOLO (ver rutas.py)
DATOS = RAIZ / "datos"
SALIDA = RAIZ / "resultados" / "validacion_externa"
UMBRALES = [0.10, 0.15, 0.20, 0.25, 0.30, 0.40, 0.50, 0.60, 0.70]

# Fotos de avisos que la auditoría marcó como editadas con IA o render: se reportan aparte
EDITADAS_IA = {"MLC2400608151/10", "MLC2282574461/10", "MLC4623172036/04", "MLC4461412856/01",
               "MLC4461412856/15", "MLC2391218311/05"}


def clases_de(texto):
    return [c.strip() for c in str(texto or "").replace(",", ";").split(";")
            if c.strip() and c.strip().lower() != "nan"]


def cargar_conjuntos():
    f = pd.read_csv(DATOS / "fotos_internet" / "fuentes.csv")
    f = f[f["auditoria"].astype(str).str.strip().str.startswith("ok")]
    internet = pd.DataFrame({
        "conjunto": "internet",
        "archivo": f["archivo"].values,
        "ruta": [str(DATOS / "fotos_internet" / a) for a in f["archivo"]],
        "verdad": "si",
        "clases_verdad": [";".join([c] + clases_de(s)) for c, s in zip(f["clase"], f["clase_secundaria"])],
    })
    v = pd.read_csv(DATOS / "fotos_validacion" / "verificacion.csv")
    avisos = pd.DataFrame({
        "conjunto": "avisos",
        "archivo": v["archivo"].values,
        "ruta": [str(DATOS / "fotos_validacion" / a) for a in v["archivo"]],
        "verdad": v["tiene_falla_final"].str.strip().values,
        "clases_verdad": [";".join(clases_de(c)) for c in v["clases_final"]],
    })
    clave = avisos["archivo"].str.extract(r"^([^/]+/\d+)")[0]
    avisos["editada_ia"] = clave.isin(EDITADAS_IA)
    internet["editada_ia"] = False
    return pd.concat([internet, avisos], ignore_index=True)


def predecir(df, ruta_modelo, device, imgsz, lote=16):
    from ultralytics import YOLO
    modelo = YOLO(str(ruta_modelo))
    nombres = modelo.names
    filas = []
    for i in range(0, len(df), lote):
        rutas = df["ruta"].iloc[i:i + lote].tolist()
        for ruta, r in zip(rutas, modelo.predict(rutas, conf=min(UMBRALES), imgsz=imgsz,
                                                device=device, verbose=False)):
            fila = {"ruta": ruta}
            for c, p in zip(r.boxes.cls.tolist(), r.boxes.conf.tolist()):
                nombre = nombres[int(c)]
                fila[nombre] = max(fila.get(nombre, 0.0), p)
            filas.append(fila)
        print(f"  {min(i + lote, len(df))}/{len(df)} fotos", flush=True)
    pred = pd.DataFrame(filas).fillna(0.0)
    for n in nombres.values():
        if n not in pred:
            pred[n] = 0.0
    return df.merge(pred, on="ruta", how="left").fillna({n: 0.0 for n in nombres.values()}), list(nombres.values())


def evaluar(df, clases, conf):
    det = df[clases].values >= conf
    df = df.assign(alguna=det.any(axis=1),
                   predichas=[";".join(c for c, d in zip(clases, fila) if d) for fila in det])
    df["acierta_clase"] = [any(c in p.split(";") for c in v.split(";") if c)
                           for v, p in zip(df["clases_verdad"], df["predichas"])]

    pos = df[df["verdad"] == "si"]
    neg = df[(df["verdad"] == "no") & ~df["editada_ia"]]
    filas = []
    for c in clases:
        tiene = pos[pos["clases_verdad"].str.split(";").apply(lambda l: c in l)]
        filas.append({
            "clase": c,
            "fotos_con_falla": len(tiene),
            "recall_clase": (tiene[c] >= conf).mean() if len(tiene) else np.nan,
            "recall_alguna_falla": tiene["alguna"].mean() if len(tiene) else np.nan,
            "falsos_positivos_en_sanas": (neg[c] >= conf).mean(),
        })
    por_clase = pd.DataFrame(filas)

    resumen = {
        "umbral": conf,
        "fotos_con_falla": len(pos),
        "recall_alguna_falla": pos["alguna"].mean(),
        "recall_clase_correcta": pos["acierta_clase"].mean(),
        "recall_internet": pos.loc[pos.conjunto == "internet", "acierta_clase"].mean(),
        "recall_avisos_si": pos.loc[pos.conjunto == "avisos", "acierta_clase"].mean(),
        "fotos_sanas": len(neg),
        "tasa_falsos_positivos": neg["alguna"].mean(),
        "dudosas_con_deteccion": df.loc[df.verdad == "dudoso", "alguna"].mean(),
    }
    return df, por_clase, resumen


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--modelo", default=str(RAIZ / "resultados" / "modelo_final.pt"))
    p.add_argument("--device", default=None, help="'0' para GPU, 'cpu' para CPU (por defecto: GPU si hay)")
    p.add_argument("--conf", type=float, default=0.25, help="Umbral principal (el mismo de la app)")
    p.add_argument("--imgsz", type=int, default=640)
    p.add_argument("--solo-reserva", action="store_true",
                   help="Usar solo avisos de reserva (particion_fondos.csv): los que el modelo con fondos nunca vio")
    p.add_argument("--salida", default=None, help="Subcarpeta dentro de resultados/validacion_externa")
    args = p.parse_args()
    global SALIDA
    if args.salida:
        SALIDA = SALIDA / args.salida
    if args.device is None:
        import torch
        args.device = "0" if torch.cuda.is_available() else "cpu"

    SALIDA.mkdir(parents=True, exist_ok=True)
    df = cargar_conjuntos()
    if args.solo_reserva:
        part = pd.read_csv(RAIZ / "resultados" / "validacion_externa" / "particion_fondos.csv")
        fuera = set(part.loc[part.particion != "reserva", "archivo"])
        df = df[~((df.conjunto == "avisos") & df.archivo.isin(fuera))].reset_index(drop=True)
    print(f"Fotos: {len(df)} ({(df.conjunto == 'internet').sum()} internet, {(df.conjunto == 'avisos').sum()} avisos) | device {args.device}")
    df, clases = predecir(df, args.modelo, args.device, args.imgsz)
    df.drop(columns="ruta").to_csv(SALIDA / "predicciones.csv", index=False, encoding="utf-8-sig")

    detalle, por_clase, resumen = evaluar(df, clases, args.conf)
    por_clase.to_csv(SALIDA / "metricas_por_clase.csv", index=False, encoding="utf-8-sig")
    detalle.drop(columns="ruta").to_csv(SALIDA / "detalle_umbral.csv", index=False, encoding="utf-8-sig")
    barrido = pd.DataFrame([evaluar(df, clases, u)[2] for u in UMBRALES])
    barrido.to_csv(SALIDA / "barrido_umbral.csv", index=False, encoding="utf-8-sig")

    # Qué clases inventa el modelo en fotos sanas
    sanas = detalle[(detalle.verdad == "no") & ~detalle.editada_ia & detalle.alguna]
    inventadas = sanas["predichas"].str.split(";").explode().value_counts()

    pct = lambda x: "—" if pd.isna(x) else f"{x:.0%}"
    lineas = [
        "# Validación externa del detector de fallas", "",
        f"Modelo: `{Path(args.modelo).name}` · umbral de confianza {args.conf} · evaluación por imagen.", "",
        "| Métrica | Valor |", "|---|---:|",
        f"| Fotos con falla (internet + avisos 'si') | {resumen['fotos_con_falla']} |",
        f"| Detecta alguna falla | {pct(resumen['recall_alguna_falla'])} |",
        f"| Detecta la clase correcta | {pct(resumen['recall_clase_correcta'])} |",
        f"| … en fotos de internet | {pct(resumen['recall_internet'])} |",
        f"| … en avisos con falla | {pct(resumen['recall_avisos_si'])} |",
        f"| Fotos sanas de avisos | {resumen['fotos_sanas']} |",
        f"| Fotos sanas con alguna falla inventada | {pct(resumen['tasa_falsos_positivos'])} |",
        f"| Fotos dudosas con alguna detección | {pct(resumen['dudosas_con_deteccion'])} |", "",
        "## Por clase", "",
        "| Clase | Fotos con falla | Detecta la clase | Detecta alguna falla | Falsos positivos en sanas |",
        "|---|---:|---:|---:|---:|",
        *[f"| {r.clase} | {r.fotos_con_falla} | {pct(r.recall_clase)} | {pct(r.recall_alguna_falla)} | {pct(r.falsos_positivos_en_sanas)} |"
          for r in por_clase.itertuples()], "",
        "## Barrido de umbral", "",
        "| Umbral | Detecta la clase | Detecta alguna falla | Falsos positivos en sanas |", "|---:|---:|---:|---:|",
        *[f"| {r.umbral:.2f} | {pct(r.recall_clase_correcta)} | {pct(r.recall_alguna_falla)} | {pct(r.tasa_falsos_positivos)} |"
          for r in barrido.itertuples()], "",
        "## Clases que inventa en fotos sanas", "",
        *[f"- {c}: {n} fotos" for c, n in inventadas.items()], "",
        "Notas: las fotos sanas excluyen las marcadas como editadas con IA. Las clases con menos de "
        "5 fotos con falla no permiten sacar conclusiones.",
    ]
    (SALIDA / "resumen.md").write_text("\n".join(lineas), encoding="utf-8")
    print("\n".join(lineas))


if __name__ == "__main__":
    main()
