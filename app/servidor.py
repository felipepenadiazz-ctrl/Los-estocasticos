"""Servidor web: detección de fallas en fotos + precio justo del departamento.

Uso (desde la carpeta del proyecto):
    python app/servidor.py
y abrir http://127.0.0.1:5000

Modelos que carga:
- Detección: resultados/modelo_final_ceramica.pt (fondos sanos + cerámica, ver entrenar_con_ceramica.py),
  si no está resultados/modelo_final_fondo.pt (fondos sanos, ver entrenar_con_fondos.py) y si no
  resultados/modelo_final.pt (lo deja el notebook). Mientras
  no exista ninguno, usa el best.pt más reciente de resultados/runs/fusion_* (provisional).
  El umbral de confianza por defecto sale de "conf_recomendada" en el .json del modelo.
- Precios: resultados/modelo_precios.joblib (ver app/README.md). Mientras no exista,
  estima con la mediana de UF/m² por comuna de departamentos_biobio.csv (provisional).
"""

import base64
import io
import json
import math
import os
import threading
import unicodedata
from pathlib import Path

import numpy as np
import pandas as pd
from flask import Flask, jsonify, request, send_from_directory
from PIL import Image, ImageOps

APP = Path(__file__).resolve().parent
RAIZ = APP.parent
RESULTADOS = RAIZ / "resultados"
MODELOS = RAIZ / "models"  # estructura del repositorio Los-estocasticos


def primero_que_exista(*rutas):
    return next((r for r in rutas if r.exists()), rutas[0])


# Funciona igual en la carpeta de trabajo (resultados/, CSV en la raíz) y en el repositorio
# (models/, data/raw/).
_CANDIDATOS_CSV = [RAIZ / "data" / "raw" / "departamentos_biobio.csv",
                   RAIZ / "modelo-precios-departamentos" / "data" / "raw" / "departamentos_biobio.csv",
                   RAIZ / "modelo_precios" / "data" / "raw" / "departamentos_biobio.csv",
                   RAIZ / "departamentos_biobio.csv"]
# El más reciente de los que existan (la carpeta de trabajo tiene una copia antigua de 406 fichas)
CSV_AVISOS = max((r for r in _CANDIDATOS_CSV if r.exists()), key=lambda r: r.stat().st_mtime, default=_CANDIDATOS_CSV[0])
RUTA_MODELO_PRECIOS = primero_que_exista(RESULTADOS / "modelo_precios.joblib", MODELOS / "modelo_precios.joblib")

DISPOSITIVO = os.environ.get("DISPOSITIVO", "cpu")  # "0" para usar la GPU
# Veredicto bajo/dentro/sobre. Con la v2 se usa su rango del 80 % menos las reparaciones interiores
# (con ±10 % la v2 marcaba "fuera" al 48 % de los avisos normales de su prueba; el rango deja fuera al 21 %).
# ±10 % alrededor del precio ajustado queda solo como respaldo cuando no hay rango del 80 % (v1 o provisional).
TOLERANCIA_PRECIO_JUSTO = 0.10
CRITERIO_RANGO_80 = ("dentro del rango del 80 % del modelo, menos las reparaciones interiores "
                     "(en la prueba, el 80 % de los precios publicados cayó en ese rango)")
CRITERIO_TOLERANCIA = "dentro de ±10 % del precio justo (este método no entrega un rango del 80 %)"
MAX_FOTOS = 20

COSTOS = json.loads((APP / "costos_reparacion.json").read_text(encoding="utf-8"))

# Campos del formulario: tienen el mismo nombre que las columnas del CSV de avisos,
# así el modelo de precios recibe las columnas con las que se entrenó.
CAMPOS_NUMERICOS = [
    "superficie_util_m2", "superficie_total_m2", "superficie_terraza_m2", "dormitorios", "banos",
    "estacionamientos", "bodegas", "piso", "pisos_edificio", "antiguedad_anios", "gastos_comunes_clp",
    "latitud", "longitud",
]
CAMPOS_SI_NO = [
    "orient_norte", "orient_sur", "orient_oriente", "orient_poniente",
    "ascensor", "piscina", "gimnasio", "quincho", "conserjeria", "terraza", "logia",
    "dormitorio_suite", "estacionamiento_visitas", "amoblado",
]


# ---------------------------------------------------------------- detección de fallas

CONF_DEFECTO = 0.25


def elegir_modelo_deteccion():
    # 1) modelo con fondos + cerámica de internet (entrenar_con_ceramica.py): en fotos reales
    #    detecta más fallas (64 % contra 51 %) con casi las mismas falsas alarmas (8 % contra 7 %).
    # 2) modelo con fotos sanas de fondo (entrenar_con_fondos.py). 3) modelo final original.
    # En el repositorio, el modelo vigente está en models/detector_fallas.pt.
    candidatos = [RESULTADOS / f"{n}.pt" for n in ("modelo_final_ceramica", "modelo_final_fondo", "modelo_final")]
    for final in candidatos + [MODELOS / "detector_fallas.pt"]:
        if not final.exists():
            continue
        nombre = final.stem
        info = {}
        ruta_json = final.with_suffix(".json")
        if ruta_json.exists():
            crudo = ruta_json.read_bytes()
            try:
                info = json.loads(crudo.decode("utf-8"))
            except UnicodeDecodeError:  # el notebook en Windows puede guardarlo en cp1252
                info = json.loads(crudo.decode("cp1252"))
        return final, {"provisional": False, "nombre": info.get("experimento", nombre),
                       "imgsz": info.get("imgsz", 640), "metricas": info.get("mAP50_test"),
                       "conf": info.get("conf_recomendada", CONF_DEFECTO)}
    # Provisional: el pliegue de fusión (11 clases) terminado más reciente
    candidatos = sorted(RESULTADOS.glob("runs/fusion_*/weights/best.pt"), key=lambda p: p.stat().st_mtime)
    candidatos = candidatos or sorted(RESULTADOS.glob("runs/*/weights/best.pt"), key=lambda p: p.stat().st_mtime)
    if not candidatos:
        return None, {"provisional": True, "nombre": None}
    ruta = candidatos[-1]
    return ruta, {"provisional": True, "nombre": ruta.parent.parent.name, "imgsz": 640}


_detector = {"modelo": None, "ruta": None, "info": None}


def detector():
    ruta, info = elegir_modelo_deteccion()
    if ruta is None:
        raise RuntimeError("No hay pesos de YOLO en resultados/. Entrena el modelo primero.")
    if _detector["ruta"] != ruta:  # carga la primera vez o si apareció modelo_final.pt
        from ultralytics import YOLO
        _detector.update(modelo=YOLO(str(ruta)), ruta=ruta, info=info)
    return _detector["modelo"], _detector["info"]


def severidad(fraccion_area):
    u = COSTOS["umbrales_severidad"]
    if fraccion_area < u["leve"]:
        return "leve"
    if fraccion_area < u["moderada"]:
        return "moderada"
    return "grave"


def _normalizar(texto):
    sin_tildes = unicodedata.normalize("NFKD", texto or "").encode("ascii", "ignore").decode()
    return " ".join(sin_tildes.lower().split())


INCREMENTO_COMUNA = {
    _normalizar(c): (nombre, z["incremento"])
    for nombre, z in COSTOS["zonas"].items() if not nombre.startswith("_")
    for c in z["comunas"]
}


def zona_de(comuna):
    """(nombre de zona, incremento) según la tabla MINVU; las demás comunas son zona 1."""
    return INCREMENTO_COMUNA.get(_normalizar(comuna), ("zona_1", 0.0))


def costo_partidas_uf(partidas, sev, incremento_zona):
    """Suma(precio unitario x cantidad) de las partidas, con incremento de zona, GG+U e IVA."""
    directo = sum(p["uf"] * p["cantidad"][sev] for p in partidas)
    r = COSTOS["recargos"]
    return directo * (1 + incremento_zona) * (1 + r["gastos_generales_utilidades"]) * (1 + r["iva"])


def costo_reparacion_uf(clase, sev, incremento_zona):
    return costo_partidas_uf(COSTOS["clases"].get(clase, {}).get("partidas", []), sev, incremento_zona)


def imagen_a_data_url(img, lado_max=1280):
    img = img.copy()
    img.thumbnail((lado_max, lado_max))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


# Análisis por recortes: además de la foto entera, se analizan 4 recortes que cubren
# el 60 % del ancho y del alto cada uno (se traslapan). Así el modelo ve las manchas
# más grandes, como en una foto tomada de más cerca: con moho repartido por la pared
# pasa de 1 a 7 aciertos en 15 fotos. A cambio inventa más fallas en fotos sanas
# (18 % contra 7 % sin recortes, con umbral 15 % en la foto entera), por eso los
# recortes usan un umbral mínimo más alto que la foto entera.
# Fundamentación y bibliografía: fundamentacion_recortes.md
CONF_MIN_RECORTES = 0.35
TAMANO_RECORTE = 0.6


def detectar(img, conf, recortes=False):
    """Devuelve (clase, confianza, x0, y0, x1, y1) en píxeles de img."""
    modelo, info = detector()
    imgsz = info.get("imgsz", 640)
    cajas = []

    def predecir(sub, c, dx, dy):
        r = modelo.predict(sub, conf=c, imgsz=imgsz, device=DISPOSITIVO, verbose=False)[0]
        for k, p, (x0, y0, x1, y1) in zip(r.boxes.cls.tolist(), r.boxes.conf.tolist(), r.boxes.xyxy.tolist()):
            cajas.append((int(k), p, x0 + dx, y0 + dy, x1 + dx, y1 + dy))

    predecir(img, conf, 0, 0)
    if recortes:
        ancho, alto = img.size
        w, h = int(ancho * TAMANO_RECORTE), int(alto * TAMANO_RECORTE)
        for dy in (0, alto - h):
            for dx in (0, ancho - w):
                predecir(img.crop((dx, dy, dx + w, dy + h)), max(conf, CONF_MIN_RECORTES), dx, dy)
        # La misma falla vista en la foto entera y en un recorte: se queda la caja más segura
        import torch
        from torchvision.ops import batched_nms
        if cajas:
            t = torch.tensor([c[2:] for c in cajas], dtype=torch.float32)
            keep = batched_nms(t, torch.tensor([c[1] for c in cajas]), torch.tensor([c[0] for c in cajas]), 0.5)
            cajas = [cajas[i] for i in keep.tolist()]
    return modelo.names, cajas


# ---------------------------------------------------------------- medidas en metros
#
# Con la distancia a la pared y el ángulo de visión de la cámara se sabe cuántos metros de
# pared caben en la foto (modelo de cámara estenopeica):
#     diagonal de pared visible (m) = distancia (m) × 43,27 mm / focal equivalente a 35 mm (mm)
# 43,27 mm es la diagonal del formato de 35 mm (36 × 24 mm). La focal equivalente viene en el
# EXIF de las fotos de celular (FocalLengthIn35mmFilm); si la foto no la trae (WhatsApp, capturas
# de pantalla), se supone 26 mm, la cámara principal típica de un celular.
# Supuestos: el celular está derecho frente a la pared y sin zoom digital (si el EXIF trae el
# zoom digital, se corrige). Error esperable: ±20-30 %; es una estimación, no una medición.
FOCAL_35MM_SUPUESTA = 26.0
DIAGONAL_35MM = math.hypot(36, 24)
CLASES_LINEALES = {"grieta", "grieta_ceramica"}  # se informan por largo (m), no por área


def focal_equivalente(img_original):
    """(focal equivalente a 35 mm, fuente) leída del EXIF."""
    try:
        exif = img_original.getexif().get_ifd(0x8769)  # sub-IFD Exif
        f35 = float(exif.get(0xA405) or 0)              # FocalLengthIn35mmFilm
        zoom = float(exif.get(0xA404) or 0)             # DigitalZoomRatio
    except Exception:
        f35, zoom = 0.0, 0.0
    if f35 <= 0:
        return FOCAL_35MM_SUPUESTA, "supuesta"
    return f35 * (zoom if zoom > 1 else 1), "exif"


def medidas_foto(ancho_px, alto_px, distancia_m, img_original):
    if not distancia_m:
        return None
    f35, fuente = focal_equivalente(img_original)
    m_por_px = distancia_m * DIAGONAL_35MM / f35 / math.hypot(ancho_px, alto_px)
    return {"distancia_m": distancia_m, "focal_35mm": round(f35, 1), "fuente_focal": fuente,
            "m_por_px": m_por_px, "ancho_m": round(ancho_px * m_por_px, 2), "alto_m": round(alto_px * m_por_px, 2)}


def analizar_foto(archivo, conf, incremento_zona=0.0, exterior=False, recortes=False, distancia_m=None):
    original = Image.open(archivo.stream)
    img = ImageOps.exif_transpose(original).convert("RGB")  # fotos de celular giradas
    ancho, alto = img.size
    medidas = medidas_foto(ancho, alto, distancia_m, original)
    nombres, cajas = detectar(img, conf, recortes)

    danos = []
    for c, p, x0, y0, x1, y1 in cajas:
        clase = nombres[int(c)]
        fraccion = (x1 - x0) * (y1 - y0) / (ancho * alto)
        sev = severidad(fraccion)
        tabla = COSTOS["clases"].get(clase, {})
        d = {
            "clase": clase,
            "etiqueta": tabla.get("etiqueta", clase.replace("_", " ").capitalize()),
            "confianza": round(p, 3),
            "caja": [x0 / ancho, y0 / alto, x1 / ancho, y1 / alto],  # normalizada 0-1
            "fraccion_area": round(fraccion, 4),
            "severidad": sev,
        }
        if medidas:
            w_m, h_m = (x1 - x0) * medidas["m_por_px"], (y1 - y0) * medidas["m_por_px"]
            d.update(ancho_m=round(w_m, 2), alto_m=round(h_m, 2), area_m2=round(w_m * h_m, 2))
            if clase in CLASES_LINEALES:  # una grieta cruza su caja: su largo es la diagonal
                d["largo_m"] = round(math.hypot(w_m, h_m), 2)
        danos.append(d)
    danos.sort(key=lambda d: -d["confianza"])

    # Una reparación por tipo de falla en cada foto, al nivel de la detección más severa:
    # varias cajas de la misma grieta no se cobran varias veces.
    orden = {"leve": 0, "moderada": 1, "grave": 2}
    reparaciones = {}
    for d in danos:
        actual = reparaciones.get(d["clase"])
        if actual is None or orden[d["severidad"]] > orden[actual["severidad"]]:
            tabla = COSTOS["clases"].get(d["clase"], {})
            uf = costo_reparacion_uf(d["clase"], d["severidad"], incremento_zona)
            reparaciones[d["clase"]] = {"clase": d["clase"], "etiqueta": d["etiqueta"],
                                        "severidad": d["severidad"], "costo_uf": round(uf, 4),
                                        "costo_clp": round(uf * VALOR_UF),
                                        "partidas": [p["codigo"] + " " + p["descripcion"]
                                                     for p in tabla.get("partidas", [])
                                                     if p["cantidad"][d["severidad"]] > 0],
                                        "aviso": tabla.get("aviso")}

    # Medida total de cada tipo de falla en la foto (solo informativa: el costo sigue saliendo
    # de las cantidades por severidad de costos_reparacion.json)
    if medidas:
        for r in reparaciones.values():
            del_tipo = [d for d in danos if d["clase"] == r["clase"]]
            if r["clase"] in CLASES_LINEALES:
                r["medida"], r["unidad"] = round(sum(d["largo_m"] for d in del_tipo), 2), "m"
            else:
                r["medida"], r["unidad"] = round(sum(d["area_m2"] for d in del_tipo), 2), "m²"

    # Foto de fachada: bien común + un andamio según la falla más grave de la foto
    andamio_clp = 0
    if exterior and reparaciones:
        peor = max((r["severidad"] for r in reparaciones.values()), key=orden.get)
        andamio_clp = round(costo_partidas_uf(COSTOS["fachada"]["andamio"], peor, incremento_zona) * VALOR_UF)
    return {
        "nombre": archivo.filename,
        "imagen": imagen_a_data_url(img),
        "exterior": exterior,
        "medidas": {k: v for k, v in medidas.items() if k != "m_por_px"} if medidas else None,
        "danos": danos,
        "reparaciones": list(reparaciones.values()),
        "andamio_clp": andamio_clp,
        "costo_clp": sum(x["costo_clp"] for x in reparaciones.values()) + andamio_clp,
    }


# ---------------------------------------------------------------- precio

def cargar_avisos():
    df = pd.read_csv(CSV_AVISOS, encoding="utf-8-sig")
    sup = df["superficie_util_m2"].fillna(df["superficie_total_m2"])
    ok = df["precio_uf"].between(500, 60000) & sup.between(15, 500)
    df = df[ok].assign(sup=sup[ok])
    df["uf_m2"] = df["precio_uf"] / df["sup"]
    return df


AVISOS = cargar_avisos()
VALOR_UF = float(os.environ.get("UF", AVISOS["uf_usada"].median()))
COMUNAS = AVISOS["comuna"].dropna().value_counts().index.tolist()


# Modelo de precios del equipo (rama feat/modelo-precios): XGBoost sobre log(precio), Gran Concepción.
# Se usa a través de su propio módulo (src/precio_departamentos.py), que valida la entrada, aplica las
# mismas reglas de limpieza y calcula la distancia al centro. Carpeta en la rama: modelo-precios-departamentos/;
# en la carpeta de trabajo: modelo_precios/. El .joblib original de la v1 no carga, por eso se prefiere el
# reconstruido (modelo_precios/reconstruir_modelo.py), que reproduce sus métricas de prueba.
# v2 (rama feat/modelo-precios-v2; en el repositorio modelo-precios-departamentos-v2/, en la carpeta de trabajo
# modelo_precios_v2/): sus .joblib no cargan en Windows, aunque sea con xgboost 3.4.1. Se guardaron en Linux o
# macOS y XGBoost guarda el estado de su generador aleatorio en el formato de la biblioteca de C++ de ese sistema,
# que la versión de Windows no sabe leer ("input stream corrupted"). reparar_modelo.py los adapta sin reentrenar
# (*_reparado.joblib). Se prefiere el de producción (entrenado con todos los avisos limpios).
CARPETAS_PRECIOS = [RAIZ / "modelo-precios-departamentos-v2", RAIZ / "modelo_precios_v2",
                    RAIZ / "modelo-precios-departamentos", RAIZ / "modelo_precios"]
_equipo = {"cargado": False, "pdp": None, "modelo": None, "error": None}
_candado_equipo = threading.Lock()  # Flask atiende en paralelo: que nadie lea el modelo a medio cargar


def modelo_precios_equipo():
    with _candado_equipo:
        if not _equipo["cargado"]:
            _cargar_modelo_equipo()
            _equipo["cargado"] = True
    return _equipo if _equipo["modelo"] else None


def _cargar_modelo_equipo():
    """Primero los .joblib adaptados o reconstruidos y después los originales, en todas las carpetas:
    los originales se guardaron en Linux o macOS y en Windows no cargan (ver arriba)."""
    import importlib.util
    errores = []
    # El original de producción va primero: si se reentrena, la app usa el nuevo sin pasos extra. En Windows
    # el original guardado en Linux o macOS no carga y se pasa al adaptado (*_reparado.joblib).
    for nombre in ("modelo_precio_uf_produccion.joblib", "modelo_precio_uf_produccion_reparado.joblib",
                   "modelo_precio_uf_reconstruido.joblib", "modelo_precio_uf.joblib"):
        for carpeta in CARPETAS_PRECIOS:
            ruta, modulo = carpeta / "models" / nombre, carpeta / "src" / "precio_departamentos.py"
            if not (ruta.exists() and modulo.exists()):
                continue
            spec = importlib.util.spec_from_file_location("precio_departamentos", modulo)
            pdp = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(pdp)
            try:
                _equipo.update(pdp=pdp, modelo=pdp.cargar_modelo(ruta), ruta=ruta)
                print(f"Modelo de precios: {ruta.relative_to(RAIZ)}")
                return _equipo
            except Exception as e:
                errores.append(f"{ruta.relative_to(RAIZ)}: {e}")
    _equipo["error"] = " | ".join(errores) or "no se encontró el modelo de precios del equipo"
    print("Modelo de precios del equipo no disponible:", _equipo["error"])
    return None


def coordenadas_de_comuna(comuna):
    """Mediana de las coordenadas de los avisos de la comuna (cuando el usuario no las ingresa)."""
    g = AVISOS[AVISOS["comuna"].map(_normalizar) == _normalizar(comuna)][["latitud", "longitud"]].dropna()
    return (float(g["latitud"].median()), float(g["longitud"].median())) if len(g) else (None, None)


def estimar_precio_equipo(datos):
    """Usa el modelo del equipo si la comuna y los datos alcanzan; si no, devuelve (None, motivo)."""
    eq = modelo_precios_equipo()
    if eq is None:
        return None, None
    pdp, modelo = eq["pdp"], eq["modelo"]
    meta = modelo["metadatos"]
    comuna = datos.get("comuna") or ""
    if _normalizar(comuna) not in {_normalizar(c) for c in pdp.COMUNAS_ESTUDIO}:
        return None, f"solo cubre el Gran Concepción y {comuna} no está"
    faltan = [c for c in ("dormitorios", "banos") if pd.isna(datos.get(c))]
    if faltan:
        return None, "le faltan " + " y ".join("baños" if c == "banos" else c for c in faltan)
    # La v2 calcula superficie_m2 por su cuenta: necesita recibir la útil o la total.
    campos = meta["predictores_numericos"] + meta["predictores_categoricos"] + ["superficie_util_m2", "superficie_total_m2"]
    entrada = {c: datos[c] for c in campos
               if c in datos and not (isinstance(datos[c], float) and math.isnan(datos[c]))}
    entrada["comuna"] = comuna
    notas = []
    if pd.isna(datos.get("latitud")) or pd.isna(datos.get("longitud")):
        lat, lon = coordenadas_de_comuna(comuna)
        if lat is None:
            return None, "faltan las coordenadas"
        entrada["latitud"], entrada["longitud"] = lat, lon
        notas.append("ubicación aproximada: se usó el centro de la comuna (ingresa latitud y longitud para afinar)")
    try:
        r = pdp.estimar_precio_departamento(entrada, modelo=modelo).iloc[0]
    except ValueError as e:
        return None, str(e)
    valor = float(r["precio_estimado_uf"])
    p50 = meta["error_relativo_p50"]
    rango = [valor * (1 - p50), valor * (1 + p50)]
    if "rango_log" in meta:  # v2: rango del 80 % calibrado en la prueba
        rango = [float(r["rango_80_inferior_uf"]), float(r["rango_80_superior_uf"])]
    notas += list(r["advertencias"])
    m = meta["metricas_prueba"]
    r2 = f"{m['R2']:.2f}".replace(".", ",")
    metodo = (f"XGBoost del equipo (R² {r2} y error mediano de {m['error_relativo_mediano_%']:.0f} % en su prueba); "
              + (f"el rango cubre el 80 % de los precios en su prueba" if "rango_log" in meta
                 else f"el rango es ±{100 * p50:.0f} %, el error típico del modelo"))
    if notas:
        metodo += ". " + "; ".join(n[0].upper() + n[1:] for n in notas)
    return {"estimado_uf": valor, "rango_uf": rango, "metodo": metodo,
            "provisional": False, "rango_80": "rango_log" in meta}, None


_precios = {"mtime": None, "obj": None}


def modelo_precios():
    if not RUTA_MODELO_PRECIOS.exists():
        return None
    mtime = RUTA_MODELO_PRECIOS.stat().st_mtime
    if _precios["mtime"] != mtime:  # se recarga solo si el archivo cambió
        import joblib
        obj = joblib.load(RUTA_MODELO_PRECIOS)
        if not isinstance(obj, dict):
            obj = {"modelo": obj}
        obj.setdefault("columnas", list(getattr(obj["modelo"], "feature_names_in_", [])))
        obj.setdefault("log", False)
        obj.setdefault("nombre", "Modelo de precios")
        _precios.update(mtime=mtime, obj=obj)
    return _precios["obj"]


def estimar_precio(datos):
    sup = datos.get("superficie_util_m2")
    if sup is None or (isinstance(sup, float) and math.isnan(sup)):
        sup = datos.get("superficie_total_m2")

    precio, motivo = estimar_precio_equipo(datos)
    if precio:
        return precio

    mp = modelo_precios()
    if mp is not None:
        fila = pd.DataFrame([{c: datos.get(c, np.nan) for c in mp["columnas"]}])
        valor = float(mp["modelo"].predict(fila)[0])
        if mp["log"]:
            valor = math.exp(valor)
        err = mp.get("error_relativo")  # p. ej. el MAPE de validación, para mostrar un rango
        rango = [valor * (1 - err), valor * (1 + err)] if err else None
        return {"estimado_uf": valor, "rango_uf": rango, "metodo": mp["nombre"],
                "provisional": False}

    if sup is None or (isinstance(sup, float) and math.isnan(sup)):
        return None
    comuna = datos.get("comuna")
    grupo = AVISOS[AVISOS["comuna"] == comuna]
    base = f"mediana UF/m² en {comuna} ({len(grupo)} avisos)"
    if len(grupo) < 10:
        grupo = AVISOS
        base = f"mediana UF/m² de toda la muestra ({len(grupo)} avisos; {comuna} tiene muy pocos)"
    q25, q50, q75 = grupo["uf_m2"].quantile([0.25, 0.5, 0.75])
    return {"estimado_uf": q50 * sup, "rango_uf": [q25 * sup, q75 * sup],
            "metodo": f"Provisional: {base} × {sup:g} m²" + (f" (no se usó el modelo XGBoost: {motivo})" if motivo else ""),
            "provisional": True}


def leer_formulario(form):
    datos = {"comuna": form.get("comuna") or None, "region": "biobio"}
    datos["comuna_busqueda"] = datos["comuna"]
    for c in CAMPOS_NUMERICOS:
        v = (form.get(c) or "").replace(",", ".").strip()
        datos[c] = float(v) if v else np.nan
    for c in CAMPOS_SI_NO:
        datos[c] = 1.0 if form.get(c) == "1" else (0.0 if form.get(c) == "0" else np.nan)
    return datos


# ---------------------------------------------------------------- rutas

app = Flask(__name__, static_folder=str(APP / "static"))
app.config["MAX_CONTENT_LENGTH"] = 80 * 1024 * 1024
app.json.ensure_ascii = False


@app.get("/")
def inicio():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/info")
def info():
    ruta, info_det = elegir_modelo_deteccion()
    eq = modelo_precios_equipo()
    mp = modelo_precios()
    if eq:
        rango_80 = "rango_log" in eq["modelo"]["metadatos"]
        precios = {"provisional": False, "nombre": "XGBoost del equipo (Gran Concepción)", "rango_80": rango_80}
    else:
        precios = {"provisional": mp is None, "nombre": mp["nombre"] if mp else None, "rango_80": False}
    precios["criterio_veredicto"] = (CRITERIO_RANGO_80 + "; fuera del Gran Concepción, dentro de ±10 % del precio justo"
                                     if precios["rango_80"] else CRITERIO_TOLERANCIA)
    return jsonify({
        "deteccion": info_det,
        "precios": precios,
        "comunas": COMUNAS,
        "valor_uf": VALOR_UF,
        "tolerancia": TOLERANCIA_PRECIO_JUSTO,
    })


@app.post("/api/analizar")
def analizar():
    # "exterior" llega como un "1"/"0" por foto, en el mismo orden que "fotos"
    archivos = request.files.getlist("fotos")
    exteriores = request.form.getlist("exterior")
    fotos = [(f, i < len(exteriores) and exteriores[i] == "1")
             for i, f in enumerate(archivos) if f.filename]
    if len(fotos) > MAX_FOTOS:
        return jsonify(error=f"Sube como máximo {MAX_FOTOS} fotos."), 400
    conf_def = elegir_modelo_deteccion()[1].get("conf", CONF_DEFECTO)
    conf = min(max(float(request.form.get("conf", conf_def)), 0.05), 0.95)

    recortes = request.form.get("recortes") == "1"
    try:
        distancia_m = float((request.form.get("distancia_m") or "").replace(",", ".") or 0)
    except ValueError:
        distancia_m = 0.0
    distancia_m = distancia_m if 0.2 <= distancia_m <= 20 else None  # fuera de rango = sin medidas

    zona, incremento = zona_de(request.form.get("comuna"))
    try:
        resultados = [analizar_foto(f, conf, incremento, ext, recortes, distancia_m) for f, ext in fotos]
    except Image.UnidentifiedImageError:
        return jsonify(error="Uno de los archivos no es una imagen válida."), 400
    except RuntimeError as e:
        return jsonify(error=str(e)), 500

    # Interior: lo paga el comprador y se descuenta del precio.
    # Exterior (fachada): bien común, se muestra aparte y no se descuenta.
    total_clp = sum(r["costo_clp"] for r in resultados if not r["exterior"])
    comunidad_clp = sum(r["costo_clp"] for r in resultados if r["exterior"])
    resumen = {}
    for r in resultados:
        for rep in r["reparaciones"]:
            s = resumen.setdefault((rep["clase"], r["exterior"]),
                                   {"clase": rep["clase"], "etiqueta": rep["etiqueta"], "exterior": r["exterior"],
                                    "fotos": 0, "costo_clp": 0, "aviso": rep["aviso"]})
            s["fotos"] += 1
            s["costo_clp"] += rep["costo_clp"]
            if "medida" in rep:
                s["medida"] = round(s.get("medida", 0) + rep["medida"], 2)
                s["unidad"] = rep["unidad"]
    con_andamio = [r for r in resultados if r["andamio_clp"]]
    if con_andamio:
        resumen[("andamio", True)] = {"clase": "andamio", "etiqueta": "Andamio de fachada", "exterior": True,
                                      "fotos": len(con_andamio),
                                      "costo_clp": sum(r["andamio_clp"] for r in con_andamio), "aviso": None}

    datos = leer_formulario(request.form)
    precio = estimar_precio(datos)
    if precio:
        rep_uf = total_clp / VALOR_UF
        precio["reparaciones_uf"] = rep_uf
        precio["ajustado_uf"] = max(precio["estimado_uf"] - rep_uf, 0)
        pub = (request.form.get("precio_publicado_uf") or "").replace(",", ".").strip()
        if pub:
            pub = float(pub)
            dif = (pub - precio["ajustado_uf"]) / precio["ajustado_uf"] if precio["ajustado_uf"] else 0
            precio["publicado_uf"] = pub
            precio["diferencia_pct"] = dif
            if precio.get("rango_80"):
                inf, sup = (max(x - rep_uf, 0) for x in precio["rango_uf"])
                precio["rango_justo_uf"] = [inf, sup]
                precio["veredicto"] = "bajo" if pub < inf else "sobre" if pub > sup else "dentro"
                precio["criterio"] = CRITERIO_RANGO_80
            else:
                precio["veredicto"] = ("bajo" if dif < -TOLERANCIA_PRECIO_JUSTO
                                       else "sobre" if dif > TOLERANCIA_PRECIO_JUSTO else "dentro")
                precio["criterio"] = CRITERIO_TOLERANCIA

    return jsonify({
        "fotos": resultados,
        "reparaciones": {"total_clp": total_clp, "total_uf": total_clp / VALOR_UF,
                         "comunidad_clp": comunidad_clp, "comunidad_uf": comunidad_clp / VALOR_UF,
                         "aviso_fachada": COSTOS["fachada"]["aviso"],
                         "zona": zona, "incremento_zona": incremento,
                         "fuente": COSTOS["fuente"]["documento"],
                         "por_clase": sorted(resumen.values(), key=lambda s: -s["costo_clp"]),
                         "con_medidas": distancia_m is not None},
        "precio": precio,
        "valor_uf": VALOR_UF,
    })


def ip_en_la_red():
    """IP del PC en la red Wi-Fi (la que abre el celular). No envía nada: solo elige la interfaz de salida."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


if __name__ == "__main__":
    puerto = int(os.environ.get("PUERTO", 5000))
    # CELULAR=1 abre la app a la red local para probarla desde un celular conectado al mismo Wi-Fi.
    # Por defecto solo responde en este PC.
    en_red = os.environ.get("CELULAR") == "1"
    print(f"Abrir http://127.0.0.1:{puerto}")
    if en_red and (ip := ip_en_la_red()):
        print(f"Desde el celular (mismo Wi-Fi): http://{ip}:{puerto}")
    app.run(host="0.0.0.0" if en_red else "127.0.0.1", port=puerto, debug=False, threaded=True)
