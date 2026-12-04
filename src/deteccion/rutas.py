"""Rutas compartidas por los scripts de entrenamiento y validación del detector.

Los datos NO están en el repositorio: las fotos de avisos y de internet son solo para el
curso, y el dataset de entrenamiento pesa varios GB. Los scripts trabajan sobre una
carpeta de trabajo local con esta estructura:

    <PROYECTO_LOCAL>/
    ├── datos/
    │   ├── fotos_validacion/     fotos de avisos verificadas (verificacion.csv)
    │   ├── fotos_internet/       fotos con licencia libre para validar (fuentes.csv)
    │   ├── fotos_prueba/         copia de las fotos de validación que el modelo no vio
    │   └── fotos_ceramica/       fotos de cerámica etiquetadas a mano (fuentes.csv, etiquetas/)
    └── resultados/               modelos .pt/.json, métricas y galerías

y sobre el dataset YOLO armado por el notebook (fusión de Wall Defects + Building defect on walls):

    <YOLO_DATOS>/                 images/, labels/, listas/*.txt, data__*.yaml
    <YOLO_RUNS>/                  carpetas de cada entrenamiento de ultralytics

Por defecto PROYECTO_LOCAL es la carpeta que contiene este repositorio. Para usar otras rutas:

    $env:PROYECTO_LOCAL = "D:\\mi_carpeta"; $env:YOLO_DATOS = "D:\\yolo\\datos\\fusion"
"""
import os
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
RAIZ = Path(os.environ.get("PROYECTO_LOCAL") or REPO.parent)
FUSION = Path(os.environ.get("YOLO_DATOS") or r"C:\yolo_runs\datos\fusion")
RUNS = Path(os.environ.get("YOLO_RUNS") or r"C:\yolo_runs\deteccion")

# Evita el "OMP: Error #15" de Anaconda en Windows (dos copias de la librería OpenMP)
os.environ.setdefault("KMP_DUPLICATE_LIB_OK", "TRUE")
