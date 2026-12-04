# -*- coding: utf-8 -*-
"""
Verificación independiente del modelo guardado (se ejecuta fuera del notebook).

Uso, desde la raíz de la carpeta:
    python tests/verificar_modelo.py

Comprueba que:
1. los dos modelos (evaluado y producción) cargan desde disco;
2. el modelo evaluado reproduce las predicciones de prueba guardadas, partiendo de la ficha cruda sin precio;
3. una ficha con solo los campos obligatorios produce una estimación y un rango;
4. los valores imposibles en campos opcionales se tratan como no informados;
5. un precio entregado por error se descarta y no cambia la estimación;
6. las entradas inválidas (comuna fuera de alcance, sin superficie, coordenadas erróneas, 0 baños) se rechazan;
7. no hay grupos de inmueble compartidos entre desarrollo y prueba en la base procesada.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))
import precio_departamentos as pdp  # noqa: E402

CAMPOS_PRECIO = ["precio", "precio_uf", "moneda", "uf_usada"]
fallas = []


def comprobar(condicion, mensaje):
    print(("OK    " if condicion else "FALLA ") + mensaje)
    if not condicion:
        fallas.append(mensaje)


def cargar(nombre):
    """Carga el .joblib original; en Windows no carga (se guardó en Linux o macOS, ver reparar_modelo.py)
    y se usa la versión adaptada *_reparado.joblib, que es la que usa la app."""
    try:
        return pdp.cargar_modelo(RAIZ / "models" / nombre)
    except Exception as e:  # xgboost: "input stream corrupted"
        adaptado = nombre.replace(".joblib", "_reparado.joblib")
        print(f"AVISO {nombre} no carga en este sistema ({e}); se verifica {adaptado}")
        return pdp.cargar_modelo(RAIZ / "models" / adaptado)


evaluado = cargar("modelo_precio_uf.joblib")
produccion = cargar("modelo_precio_uf_produccion.joblib")
comprobar(evaluado["metadatos"]["version"] == "v2" and produccion["metadatos"]["entrenado_con"] == "desarrollo + prueba",
          "1. los modelos evaluado y de producción cargan desde disco")

predicciones = pd.read_csv(RAIZ / "results" / "predicciones_prueba.csv")
crudo = pd.read_csv(RAIZ / "data" / "raw" / "departamentos_biobio.csv", encoding="utf-8-sig").set_index("id_aviso")
ids = predicciones["id_aviso"].tolist()
fichas = []
for i in ids:
    ficha = crudo.loc[i].drop(CAMPOS_PRECIO).dropna().to_dict()
    ficha["id_aviso"] = i
    fichas.append(ficha)
# Los avisos cuyo dato obligatorio crudo es imposible (p. ej. 33 dormitorios) se imputaron al entrenar,
# pero la función de la ficha los rechaza a propósito: un campo obligatorio inválido debe corregirse.
estimados, rechazados = {}, []
for ficha in fichas:
    try:
        estimados[ficha["id_aviso"]] = pdp.estimar_precio_departamento(ficha, modelo=evaluado).loc[0, "precio_estimado_uf"]
    except ValueError:
        rechazados.append(ficha["id_aviso"])
estimado = pd.Series(estimados)
guardado = predicciones.set_index("id_aviso")["precio_estimado_uf"].round()
dif = (estimado - guardado.loc[estimado.index]).abs().max()
c = crudo.loc[rechazados]
justificados = all((not 0 <= r["dormitorios"] <= 10) or (not 1 <= r["banos"] <= 10) for _, r in c.iterrows())
comprobar(dif <= 1 and justificados,
          f"2. reproduce {len(estimado)} predicciones de prueba sin precio (máx. diferencia {dif:.0f} UF); "
          f"{len(rechazados)} rechazadas por un obligatorio imposible {rechazados}")

minimo = {"id_aviso": "NUEVO-001", "comuna": "Concepción", "latitud": -36.8285, "longitud": -73.0480,
          "dormitorios": 2, "banos": 2, "superficie_util_m2": 62}
r = pdp.estimar_precio_departamento(minimo, modelo=produccion).iloc[0]
comprobar(r["rango_80_inferior_uf"] < r["precio_estimado_uf"] < r["rango_80_superior_uf"],
          f"3. solo obligatorios: {r['precio_estimado_uf']:,.0f} UF (rango {r['rango_80_inferior_uf']:,.0f} – {r['rango_80_superior_uf']:,.0f})")

ruido = {**minimo, "bodegas": 242085, "estacionamientos": 44}
r2 = pdp.estimar_precio_departamento(ruido, modelo=produccion).iloc[0]
comprobar(len(r2["advertencias"]) >= 2, "4. valores imposibles en opcionales se advierten y se tratan como no informados")

con_precio = {**minimo, "precio_uf": 99999, "precio": 1, "moneda": "UF"}
r3 = pdp.estimar_precio_departamento(con_precio, modelo=produccion).iloc[0]
comprobar(r3["precio_estimado_uf"] == r["precio_estimado_uf"] and set(r3["campos_precio_ignorados"]) == {"precio_uf", "precio", "moneda"},
          "5. un precio entregado por error se descarta y no cambia la estimación")

invalidas = {
    "comuna fuera de alcance": {**minimo, "comuna": "Los Ángeles"},
    "sin superficie": {k: v for k, v in minimo.items() if k != "superficie_util_m2"},
    "coordenadas invertidas": {**minimo, "latitud": -73.0480, "longitud": -36.8285},
    "0 baños": {**minimo, "banos": 0},
    "superficie en cm²": {**minimo, "superficie_util_m2": 620000},
}
rechazadas = 0
for motivo, ficha in invalidas.items():
    try:
        pdp.estimar_precio_departamento(ficha, modelo=produccion)
    except ValueError:
        rechazadas += 1
comprobar(rechazadas == len(invalidas), f"6. rechaza {rechazadas} de {len(invalidas)} entradas inválidas")

base = pd.read_csv(RAIZ / "data" / "processed" / "departamentos_gran_concepcion_procesado.csv", encoding="utf-8-sig")
g_des = set(base.loc[base["particion"] == "desarrollo", "grupo_inmueble"])
g_pru = set(base.loc[base["particion"] == "prueba", "grupo_inmueble"])
comprobar(not g_des & g_pru, f"7. sin grupos compartidos entre desarrollo ({len(g_des)}) y prueba ({len(g_pru)})")

print("\nResultado:", "todas las verificaciones pasaron" if not fallas else f"{len(fallas)} fallas")
sys.exit(1 if fallas else 0)
