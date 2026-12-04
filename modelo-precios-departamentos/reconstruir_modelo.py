"""Reconstruye models/modelo_precio_uf.joblib de la rama feat/modelo-precios.

El .joblib subido a GitHub (commit 934bf99) no se puede cargar: el XGBoost que lleva dentro
falla con "input stream corrupted", incluso con la misma versión de xgboost (3.4.1). Este
script repite los pasos del notebook 02 que llevan al modelo final, sin la búsqueda de
hiperparámetros (se usan los que quedaron en modelo_precio_uf_metadatos.json):

  celdas 1-2   leer el CSV y quedarse con las 8 comunas del Gran Concepción (2.203 avisos)
  celdas 5-9   reglas por campo y por fila (las de src/precio_departamentos.py)
  celda 14     grupos de inmueble (avisos repetidos del mismo departamento)
  celda 16     partición desarrollo/prueba por grupo (GroupShuffleSplit 80/20, semilla 42)
  celda 36     tubería XGBoost sobre log(precio) con el bloque "base", entrenada en desarrollo
  celda 47     guardar {"tuberia", "metadatos"} con joblib

Al final compara las métricas de prueba con las que publicó el notebook (MAE 548 UF, R² 0,856).

Uso (con el Python de Anaconda, que tiene xgboost):
    python reconstruir_modelo.py
"""
import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
import xgboost
from sklearn import set_config
from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error
from sklearn.model_selection import GroupShuffleSplit

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "src"))
import precio_departamentos as pdp  # noqa: E402

set_config(transform_output="pandas")  # igual que el notebook
META_ORIGINAL = json.loads((RAIZ / "models" / "modelo_precio_uf_metadatos.json").read_text(encoding="utf-8"))
SALIDA = RAIZ / "models" / "modelo_precio_uf_reconstruido.joblib"


def main():
    crudo = pdp.leer_avisos(RAIZ / "data" / "raw" / "departamentos_biobio.csv")
    huella = pdp.huella_archivo(RAIZ / "data" / "raw" / "departamentos_biobio.csv")
    assert huella["sha256"] == META_ORIGINAL["datos_entrada"][0]["sha256"], "El CSV no es el mismo del notebook"

    avisos = crudo[crudo["comuna"].isin(pdp.COMUNAS_ESTUDIO)].copy()
    assert len(avisos) == 2203, "La base cambió"
    avisos_corr, _ = pdp.aplicar_reglas_campo(avisos)
    excluir = pdp.reglas_de_fila(avisos_corr).any(axis=1)
    modelo_df = avisos_corr.loc[~excluir].copy()
    modelo_df = modelo_df.join(pdp.construir_grupos_inmueble(modelo_df))
    modelo_df["peso_inmueble"] = 1 / modelo_df["avisos_en_grupo"]

    separador = GroupShuffleSplit(n_splits=1, test_size=0.2, random_state=pdp.SEMILLA)
    idx_des, idx_pru = next(separador.split(modelo_df, groups=modelo_df["grupo_inmueble"]))
    desarrollo, prueba = modelo_df.iloc[idx_des].copy(), modelo_df.iloc[idx_pru].copy()
    print(f"desarrollo {len(desarrollo)} avisos / {desarrollo['grupo_inmueble'].nunique()} grupos · "
          f"prueba {len(prueba)} avisos / {prueba['grupo_inmueble'].nunique()} grupos "
          f"(notebook: {META_ORIGINAL['avisos_desarrollo']}/{META_ORIGINAL['grupos_desarrollo']} y "
          f"{META_ORIGINAL['avisos_prueba']}/{META_ORIGINAL['grupos_prueba']})")

    grupos = tuple(META_ORIGINAL["grupos_predictores"])
    num, cat = pdp.lista_predictores(grupos)
    assert num == META_ORIGINAL["predictores_numericos"] and cat == META_ORIGINAL["predictores_categoricos"]
    tuberia = pdp.construir_tuberia("xgboost", num, cat, log_objetivo=META_ORIGINAL["log_objetivo"],
                                    **META_ORIGINAL["parametros"])
    tuberia.fit(pdp.preparar_predictores(desarrollo, grupos), desarrollo["precio_uf"])

    y, p = prueba["precio_uf"], tuberia.predict(pdp.preparar_predictores(prueba, grupos))
    nuevas = {"MAE_UF": mean_absolute_error(y, p),
              "MAE_por_inmueble_UF": mean_absolute_error(y, p, sample_weight=prueba["peso_inmueble"]),
              "RMSE_UF": root_mean_squared_error(y, p), "R2": r2_score(y, p),
              "error_relativo_mediano_%": 100 * np.median(np.abs(p - y) / y)}
    print(f"\n{'métrica en prueba':<28}{'notebook':>12}{'reconstruido':>14}")
    for k, v in nuevas.items():
        print(f"{k:<28}{META_ORIGINAL['metricas_prueba'][k]:>12,.3f}{v:>14,.3f}")

    meta = dict(META_ORIGINAL)
    meta["reconstruccion"] = {
        "motivo": "el .joblib del commit 934bf99 trae el XGBoost corrupto (input stream corrupted)",
        "script": "reconstruir_modelo.py", "metricas_prueba_reconstruido": {k: round(float(v), 4) for k, v in nuevas.items()},
        "versiones": {"sklearn": sklearn.__version__, "xgboost": xgboost.__version__, "pandas": pd.__version__,
                      "numpy": np.__version__, "python": sys.version.split()[0]},
    }
    joblib.dump({"tuberia": tuberia, "metadatos": meta}, SALIDA, compress=3)
    vuelta = pdp.cargar_modelo(SALIDA)
    assert np.allclose(vuelta["tuberia"].predict(pdp.preparar_predictores(prueba, grupos)), p)
    print(f"\nGuardado y verificado al recargar: {SALIDA}")


if __name__ == "__main__":
    main()
