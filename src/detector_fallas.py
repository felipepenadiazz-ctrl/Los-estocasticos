"""Detector de fallas en fotos de departamentos (YOLO11s, 11 clases).

Modelo vigente: experimento `fusion_preentrenado_con_fondos_y_ceramica` (notebook
`deteccion_defectos_yolo11.ipynb` + `src/deteccion/entrenar_con_fondos.py` + `src/deteccion/entrenar_con_ceramica.py`).
mAP50 en el test de los datasets = 0,623; con fotos reales de departamentos detecta alguna falla en el
64 % de las fotos dañadas e inventa fallas en el 8 % de las sanas (umbral 0,15). Pesos en `models/detector_fallas.pt`.

Uso desde la aplicación (por ejemplo Streamlit):

    from src.detector_fallas import analizar, resumir

    foto = st.file_uploader("Foto", type=["jpg", "jpeg", "png"])
    if foto:
        danos, anotada = analizar(foto.getvalue())   # lista de daños (ver `detectar`) + foto con cajas
        st.image(anotada)
        st.table(resumir(danos))

El modelo identifica el TIPO de daño y dónde está en la foto, pero no su extensión real
(m² o metros lineales): eso lo ingresa el usuario para estimar el costo de reparación.
"""
from __future__ import annotations

import io
import json
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageOps

CARPETA_MODELO = Path(__file__).resolve().parent.parent / "models"
PESOS = CARPETA_MODELO / "detector_fallas.pt"
INFO = CARPETA_MODELO / "detector_fallas.json"

CONFIANZA_MINIMA = 0.15  # bajo este valor se descarta la detección (conf_recomendada del modelo)
TAMANO_IMAGEN = 640      # el mismo con que se entrenó

# Nombre interno del modelo -> nombre para mostrar en la aplicación
NOMBRES = {
    "grieta": "Grieta",
    "delaminacion": "Delaminación",
    "armadura_expuesta": "Armadura expuesta",
    "mancha_oxido": "Mancha de óxido",
    "desconchado": "Desconchado",
    "grieta_ceramica": "Grieta en cerámica",
    "despegue_ceramica": "Cerámica despegada",
    "perdida_ceramica": "Pérdida de cerámica",
    "moho": "Moho",
    "pintura_descascarada": "Pintura descascarada",
    "filtracion_humedad": "Filtración / humedad",
}

# Clases con pocas fotos de entrenamiento o AP50 bajo en test: mostrarlas con advertencia
CLASES_POCO_CONFIABLES = {"grieta_ceramica", "filtracion_humedad"}


@lru_cache(maxsize=1)
def cargar_modelo():
    """Carga el modelo una sola vez (las llamadas siguientes reutilizan el mismo)."""
    from ultralytics import YOLO  # import aquí: tarda unos segundos
    if not PESOS.exists():
        raise FileNotFoundError(f"No se encontró el modelo en {PESOS}")
    return YOLO(str(PESOS))


def dispositivo() -> str:
    """GPU si hay una disponible; si no, CPU (más lento, ~0,5-1 s por foto, pero funciona)."""
    import torch
    return "0" if torch.cuda.is_available() else "cpu"


def _a_imagen(imagen) -> Image.Image:
    """Acepta ruta, bytes (st.file_uploader().getvalue()), archivo abierto, PIL.Image o array RGB."""
    if isinstance(imagen, Image.Image):
        im = imagen
    elif isinstance(imagen, np.ndarray):
        im = Image.fromarray(imagen)
    elif isinstance(imagen, (bytes, bytearray)):
        im = Image.open(io.BytesIO(imagen))
    elif isinstance(imagen, (str, Path)):
        im = Image.open(imagen)
    elif hasattr(imagen, "read"):
        im = Image.open(io.BytesIO(imagen.read()))
    else:
        raise TypeError(f"Tipo de imagen no soportado: {type(imagen).__name__}")
    # Las fotos de celular traen la rotación en EXIF: aplicarla para que las cajas calcen
    return ImageOps.exif_transpose(im).convert("RGB")


def _predecir(imagen, confianza: float):
    im = _a_imagen(imagen)
    r = cargar_modelo().predict(im, conf=confianza, imgsz=TAMANO_IMAGEN,
                                device=dispositivo(), verbose=False)[0]
    return im, r


def detectar(imagen, confianza: float = CONFIANZA_MINIMA) -> list[dict]:
    """Daños detectados en una foto, de mayor a menor confianza.

    Cada daño es un dict con:
        clase        nombre interno ("moho")
        nombre       nombre para mostrar ("Moho")
        confianza    0 a 1
        caja_xyxy    [x0, y0, x1, y1] en píxeles de la foto
        area_foto    fracción de la foto que ocupa la caja (0 a 1); orientativa, NO es m²
        poco_confiable  True si es una clase con pocas fotos de entrenamiento
    """
    return _danos(*_predecir(imagen, confianza))


def analizar(imagen, confianza: float = CONFIANZA_MINIMA) -> tuple[list[dict], Image.Image]:
    """Daños + foto anotada con UNA sola pasada del modelo (lo recomendado para la app)."""
    im, r = _predecir(imagen, confianza)
    return _danos(im, r), Image.fromarray(r.plot()[:, :, ::-1])  # plot() devuelve BGR


def _danos(im, r) -> list[dict]:
    ancho, alto = im.size
    danos = []
    for c, p, caja in zip(r.boxes.cls.tolist(), r.boxes.conf.tolist(), r.boxes.xyxy.tolist()):
        clase = r.names[int(c)]
        x0, y0, x1, y1 = caja
        danos.append({
            "clase": clase,
            "nombre": NOMBRES.get(clase, clase),
            "confianza": round(p, 3),
            "caja_xyxy": [round(v, 1) for v in caja],
            "area_foto": round((x1 - x0) * (y1 - y0) / (ancho * alto), 4),
            "poco_confiable": clase in CLASES_POCO_CONFIABLES,
        })
    return sorted(danos, key=lambda d: -d["confianza"])


def resumir(danos: list[dict]) -> list[dict]:
    """Una fila por tipo de daño: cuántas veces aparece y la confianza más alta.

    Sirve de base para el descuento por reparaciones: la app le pide al usuario la
    extensión de cada tipo de daño y le aplica su costo unitario.
    """
    por_clase: dict[str, dict] = {}
    for d in danos:
        fila = por_clase.setdefault(d["clase"], {
            "clase": d["clase"], "nombre": d["nombre"], "detecciones": 0,
            "confianza_max": 0.0, "poco_confiable": d["poco_confiable"],
        })
        fila["detecciones"] += 1
        fila["confianza_max"] = max(fila["confianza_max"], d["confianza"])
    return sorted(por_clase.values(), key=lambda f: -f["confianza_max"])


def imagen_anotada(imagen, confianza: float = CONFIANZA_MINIMA) -> Image.Image:
    """La foto con las cajas y etiquetas dibujadas (para mostrarla en la app)."""
    return analizar(imagen, confianza)[1]


def info_modelo() -> dict:
    """Metadatos del entrenamiento (clases, métricas en test)."""
    return json.loads(INFO.read_text(encoding="utf-8"))


if __name__ == "__main__":
    # Prueba rápida: python -m src.detector_fallas ruta/a/foto.jpg
    import sys
    if len(sys.argv) < 2:
        sys.exit("Uso: python -m src.detector_fallas <foto.jpg>")
    resultado = detectar(sys.argv[1])
    for fila in resumir(resultado):
        aviso = "  (poco confiable)" if fila["poco_confiable"] else ""
        print(f"{fila['nombre']:<22} x{fila['detecciones']}  conf. máx {fila['confianza_max']:.2f}{aviso}")
    if not resultado:
        print("No se detectaron daños")
