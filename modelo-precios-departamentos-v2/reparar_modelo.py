"""Adapta los .joblib de la v2 (rama feat/modelo-precios-v2, commit 6cd8d6d) para que carguen en Windows.

Los dos .joblib no están dañados, pero no cargan en Windows, aunque sea con xgboost 3.4.1: XGBoost
falla con "input stream corrupted". Se guardaron en Linux o macOS y, junto al modelo, XGBoost guarda
su configuración con el estado del generador aleatorio en el formato de la biblioteca de C++ de ese
sistema (625 números decimales). La versión de Windows lo escribe y lo lee en otro formato
(624 números hexadecimales) y no lo entiende. Al cambiar solo ese campo, el .joblib carga con sus
531 árboles. Este script carga cada .joblib saltándose esa configuración (lee solo la parte "Model"),
sin reentrenar, lo vuelve a guardar como *_reparado.joblib y comprueba que el modelo evaluado
reproduce las predicciones de prueba publicadas en results/predicciones_prueba.csv y el MAE de 513 UF.
En Linux o macOS los originales cargan directamente.

Uso (Python de Anaconda):  python reparar_modelo.py
"""
import sys
import warnings
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from xgboost import core

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))
import precio_departamentos as pdp  # noqa: E402

warnings.filterwarnings("ignore")
_original = core.Booster.__setstate__


def _setstate_solo_modelo(self, state):
    buf = bytes(state["handle"]) if state.get("handle") is not None else None
    _original(self, {**state, "handle": None})
    if buf is not None:
        inicio = buf.find(b"Model{") + len("Model")  # {Config{...}Model{...}}
        tmp = core.Booster()
        tmp.load_model(bytearray(buf[inicio:-1]))
        self.handle, tmp.handle = tmp.handle, None


def reparar(nombre):
    core.Booster.__setstate__ = _setstate_solo_modelo
    try:
        obj = joblib.load(RAIZ / "models" / nombre)
    finally:
        core.Booster.__setstate__ = _original
    salida = RAIZ / "models" / nombre.replace(".joblib", "_reparado.joblib")
    joblib.dump(obj, salida, compress=3)
    return joblib.load(salida), salida  # se recarga con el cargador normal: así se prueba el archivo nuevo


if __name__ == "__main__":
    evaluado, ruta = reparar("modelo_precio_uf.joblib")
    produccion, ruta_p = reparar("modelo_precio_uf_produccion.joblib")
    print("guardados:", ruta.name, "y", ruta_p.name)

    datos = pd.read_csv(RAIZ / "data" / "processed" / "departamentos_gran_concepcion_procesado.csv", low_memory=False)
    pred = pd.read_csv(RAIZ / "results" / "predicciones_prueba.csv")
    col_id = "id_aviso"
    col_pred = next(c for c in pred.columns if "estim" in c or "pred" in c)
    prueba = datos.set_index(col_id).loc[pred[col_id]]
    meta = evaluado["metadatos"]
    X = pdp.preparar_predictores(prueba, grupos=meta["grupos_predictores"], ambas_superficies=meta["ambas_superficies"])
    estimado = evaluado["tuberia"].predict(X)
    dif = np.abs(estimado - pred[col_pred].to_numpy())
    mae = np.abs(estimado - pred["precio_uf"].to_numpy()).mean()
    print(f"avisos de prueba: {len(pred)}  diferencia máx. con lo publicado: {dif.max():.3f} UF  MAE: {mae:.1f} UF")
