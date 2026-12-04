# -*- coding: utf-8 -*-
"""
Módulo de estimación del precio de oferta (UF) de departamentos del Gran Concepción · versión 2.

Cambios respecto de la v1: grupos de inmueble con radio de 150 m, una sola superficie como
predictor, XGBoost con profundidad acotada y parada temprana por grupo, regla F03 ampliada
y rango individual (conformal) en la salida de la ficha.

Reúne en un solo lugar todo lo que comparten el entrenamiento (notebook
`notebooks/02_estimacion_precio_departamentos.ipynb`) y la inferencia (la futura ficha):

1. Lectura y huella del archivo crudo.
2. Reglas de limpieza por campo (las mismas en entrenamiento y en inferencia).
3. Reglas de exclusión de filas y registro de marcas por aviso.
4. Grupo de inmueble probable (posibles republicaciones), sin usar el precio.
5. Lista explícita de predictores y preparación de columnas derivadas.
6. Construcción de las tuberías (scikit-learn / XGBoost).
7. `estimar_precio_departamento(datos)`: valida, prepara y estima el precio en UF.

Los nombres propios están en español; las API de las bibliotecas conservan su nombre.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

SEMILLA = 42

# ---------------------------------------------------------------------------
# Alcance del estudio
# ---------------------------------------------------------------------------
COMUNAS_ESTUDIO = [
    "Concepción", "San Pedro De La Paz", "Chiguayante", "Talcahuano",
    "Hualpén", "Tomé", "Penco", "Coronel",
]
# Plaza de la Independencia de Concepción (referencia para una distancia al centro)
CENTRO_CONCEPCION = (-36.8270, -73.0503)
# Caja amplia del Gran Concepción para validar coordenadas de un aviso nuevo
CAJA_GRAN_CONCEPCION = {"lat": (-37.15, -36.45), "lon": (-73.30, -72.75)}
# Año de captura de los datos: sirve para traducir antigüedades escritas como año
ANIO_CAPTURA = 2026

# ---------------------------------------------------------------------------
# Lectura y trazabilidad
# ---------------------------------------------------------------------------

def huella_archivo(ruta) -> dict:
    """SHA-256, tamaño y fecha de modificación de un archivo (para versionar la entrada)."""
    ruta = Path(ruta)
    h = hashlib.sha256(ruta.read_bytes()).hexdigest()
    return {"archivo": ruta.name, "sha256": h, "bytes": ruta.stat().st_size}


def leer_avisos(ruta) -> pd.DataFrame:
    """Lee el CSV del scraper sin modificarlo."""
    return pd.read_csv(ruta, encoding="utf-8-sig")


def normalizar_texto(texto) -> str:
    t = unicodedata.normalize("NFKD", str(texto)).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", t).strip().lower()


# ---------------------------------------------------------------------------
# Reglas por campo: un valor imposible se declara faltante y la ficha se conserva.
# Cada regla devuelve la máscara de filas afectadas; se aplican igual al entrenar y al predecir.
# ---------------------------------------------------------------------------
RANGO_SUPERFICIE = (12, 450)       # m²: el menor estudio observado tiene 22 m², el mayor penthouse 343 m²
RANGO_TERRAZA = (0, 250)
RANGO_BODEGAS = (0, 4)
RANGO_ESTACIONAMIENTOS = (0, 5)
RANGO_DORMITORIOS = (0, 10)
RANGO_BANOS = (1, 10)
RANGO_PISO = (0, 40)
RANGO_PISOS_EDIFICIO = (1, 40)
RANGO_DEPTOS_POR_PISO = (1, 30)
RANGO_ANTIGUEDAD = (0, 100)
RANGO_GASTOS_COMUNES = (10_000, 1_000_000)   # CLP mensuales; 0 se lee como «no informado»

REGLAS_CAMPO = [
    # (id, campo, justificación)
    ("C01", "superficie_util_m2", f"Fuera de {RANGO_SUPERFICIE[0]}-{RANGO_SUPERFICIE[1]} m²: valores como 1, 5 o 6.450 m² en un departamento de ~4.000 UF son errores de tipeo (coma decimal o dígitos de más)."),
    ("C02", "superficie_total_m2", f"Fuera de {RANGO_SUPERFICIE[0]}-{RANGO_SUPERFICIE[1]} m² (incluye totales negativos o de 1 m²)."),
    ("C03", "superficie_terraza_m2", f"Terraza mayor a {RANGO_TERRAZA[1]} m² (541 m² en un depto de 2 dormitorios)."),
    ("C04", "bodegas", f"Fuera de {RANGO_BODEGAS[0]}-{RANGO_BODEGAS[1]}: valores negativos, 55 o 242.085 (magnitud de precio o código) no son cantidades de bodegas."),
    ("C05", "estacionamientos", f"Fuera de {RANGO_ESTACIONAMIENTOS[0]}-{RANGO_ESTACIONAMIENTOS[1]}: 7, 18 o 44 estacionamientos en un departamento."),
    ("C06", "dormitorios", f"Más de {RANGO_DORMITORIOS[1]} dormitorios (p. ej. 33 cuando el título dice 3d1b)."),
    ("C07", "banos", "0 baños o más de 10: un departamento habitable tiene al menos un baño."),
    ("C08", "piso", f"Piso fuera de {RANGO_PISO[0]}-{RANGO_PISO[1]}: 101, 305 o 2.385 parecen números de departamento, no pisos."),
    ("C09", "pisos_edificio", "Menor que el piso del departamento: el portal llama «cantidad de pisos» también a los niveles de la unidad (dúplex = 2), así que el dato del edificio es irrecuperable."),
    ("C10", "deptos_por_piso", f"Fuera de {RANGO_DEPTOS_POR_PISO[0]}-{RANGO_DEPTOS_POR_PISO[1]}."),
    ("C11", "antiguedad_anios", "Entre 1900 y 2030 es un año calendario: se convierte a años de antigüedad respecto de 2026 (mínimo 0). Corrección, no faltante."),
    ("C12", "antiguedad_anios", f"Fuera de {RANGO_ANTIGUEDAD[0]}-{RANGO_ANTIGUEDAD[1]} años tras la corrección anterior (915, 1.026)."),
    ("C13", "gastos_comunes_clp", "Bajo $10.000 o sobre $1.000.000: 0, 1 o 30 pesos son «no informado» y 70-90 millones repiten el precio. La regla no usa el precio, así que también funciona al predecir."),
]


def _fuera(serie, rango):
    return serie.notna() & ((serie < rango[0]) | (serie > rango[1]))


def aplicar_reglas_campo(df: pd.DataFrame, anio_captura: int = ANIO_CAPTURA):
    """Aplica las reglas por campo. Devuelve (df_corregido, marcas) donde marcas es una tabla
    larga (fila, id_regla, campo, valor_original). Funciona con columnas ausentes."""
    d = df.copy()
    marcas = []

    def registrar(mascara, id_regla, campo):
        for idx in d.index[mascara]:
            marcas.append((idx, id_regla, campo, df.at[idx, campo] if campo in df.columns else np.nan))

    def anular(id_regla, campo, mascara):
        mascara = mascara.fillna(False)
        registrar(mascara, id_regla, campo)
        d.loc[mascara, campo] = np.nan

    def col(c):
        return pd.to_numeric(d[c], errors="coerce") if c in d.columns else pd.Series(np.nan, index=d.index)

    for c in ["superficie_util_m2", "superficie_total_m2", "superficie_terraza_m2", "bodegas",
              "estacionamientos", "dormitorios", "banos", "piso", "pisos_edificio",
              "deptos_por_piso", "antiguedad_anios", "gastos_comunes_clp"]:
        if c in d.columns:
            d[c] = pd.to_numeric(d[c], errors="coerce").astype(float)

    if "superficie_util_m2" in d: anular("C01", "superficie_util_m2", _fuera(col("superficie_util_m2"), RANGO_SUPERFICIE))
    if "superficie_total_m2" in d: anular("C02", "superficie_total_m2", _fuera(col("superficie_total_m2"), RANGO_SUPERFICIE))
    if "superficie_terraza_m2" in d: anular("C03", "superficie_terraza_m2", _fuera(col("superficie_terraza_m2"), RANGO_TERRAZA))
    if "bodegas" in d: anular("C04", "bodegas", _fuera(col("bodegas"), RANGO_BODEGAS))
    if "estacionamientos" in d: anular("C05", "estacionamientos", _fuera(col("estacionamientos"), RANGO_ESTACIONAMIENTOS))
    if "dormitorios" in d: anular("C06", "dormitorios", _fuera(col("dormitorios"), RANGO_DORMITORIOS))
    if "banos" in d: anular("C07", "banos", _fuera(col("banos"), RANGO_BANOS))
    if "piso" in d: anular("C08", "piso", _fuera(col("piso"), RANGO_PISO))
    if "pisos_edificio" in d:
        pe = col("pisos_edificio")
        anular("C09", "pisos_edificio", (pe.notna() & col("piso").notna() & (col("piso") > pe)) | _fuera(pe, RANGO_PISOS_EDIFICIO))
    if "deptos_por_piso" in d: anular("C10", "deptos_por_piso", _fuera(col("deptos_por_piso"), RANGO_DEPTOS_POR_PISO))
    if "antiguedad_anios" in d:
        a = col("antiguedad_anios")
        es_anio = a.between(1900, 2030)
        registrar(es_anio.fillna(False), "C11", "antiguedad_anios")
        d.loc[es_anio, "antiguedad_anios"] = (anio_captura - a[es_anio]).clip(lower=0)
        anular("C12", "antiguedad_anios", _fuera(col("antiguedad_anios"), RANGO_ANTIGUEDAD))
    if "gastos_comunes_clp" in d: anular("C13", "gastos_comunes_clp", _fuera(col("gastos_comunes_clp"), RANGO_GASTOS_COMUNES))

    marcas = pd.DataFrame(marcas, columns=["fila", "id_regla", "campo", "valor_original"])
    return d, marcas


# ---------------------------------------------------------------------------
# Reglas de fila (solo entrenamiento): qué avisos no representan la pregunta
# ---------------------------------------------------------------------------
PATRON_NO_UNIDAD = re.compile(
    r"edificio en venta de|edificio de departamentos|\b\d+\s+studios\b|\b\d+\s+casas\b|"
    r"cl[ií]nica|departamentos y\s+0?\d+\s+locales|"
    r"\b(?:[2-9]|\d{2,})\s+(?:departamentos|deptos|dptos|unidades)\b", re.IGNORECASE)
# El último patrón («Vendo 3 departamentos…») se agregó en la v2: el caso se descubrió al revisar
# los residuos de prueba de la v1. Se declara en el notebook.
PATRON_REMATE = re.compile(r"\bremate\b|\bsubasta\b", re.IGNORECASE)
# Avisos sin señal en el título, revisados a mano (justificación en el notebook)
REVISADOS_NO_UNIDAD = {
    "MLC4687020780": "Título «Freire / Rengo»: 850 m², 0 dormitorios, 0 baños y 50.710 UF; no es un departamento habitable individual.",
}


def tolerancia_conversion(fila_moneda: pd.Series) -> pd.Series:
    """El scraper redondea precio/uf a 1 decimal: la diferencia admisible es 0,05 UF (más margen numérico)."""
    return np.where(fila_moneda == "UF", 1e-6, 0.05 + 1e-6)


def verificar_objetivo(df: pd.DataFrame) -> pd.DataFrame:
    """Recalcula precio_uf fila a fila: UF -> precio; CLP -> precio / uf_usada."""
    recalculado = np.where(df["moneda"] == "UF", df["precio"], df["precio"] / df["uf_usada"])
    dif = (df["precio_uf"] - recalculado).abs()
    return pd.DataFrame({"precio_uf_recalculado": recalculado, "diferencia_uf": dif,
                         "coincide": dif <= tolerancia_conversion(df["moneda"])}, index=df.index)


def reglas_de_fila(df: pd.DataFrame) -> pd.DataFrame:
    """Devuelve una tabla booleana (una columna por regla de exclusión) sobre df ya corregido."""
    titulo = df["titulo"].fillna("")
    ver = verificar_objetivo(df)
    sup_ok = df["superficie_util_m2"].notna() | df["superficie_total_m2"].notna()
    return pd.DataFrame({
        "F01_fuera_de_alcance_comuna": ~df["comuna"].isin(COMUNAS_ESTUDIO),
        "F02_objetivo_incoherente": ~ver["coincide"],
        "F03_no_es_departamento_individual": titulo.str.contains(PATRON_NO_UNIDAD) | df["id_aviso"].isin(REVISADOS_NO_UNIDAD),
        "F04_precio_de_remate": titulo.str.contains(PATRON_REMATE),
        "F05_sin_superficie_valida": ~sup_ok,
    }, index=df.index)


DESCRIPCION_REGLAS_FILA = {
    "F01_fuera_de_alcance_comuna": "La comuna de la ficha no pertenece al Gran Concepción estudiado (Los Ángeles).",
    "F02_objetivo_incoherente": "precio_uf no coincide con precio (UF) ni con precio/uf_usada (CLP) dentro del redondeo del scraper.",
    "F03_no_es_departamento_individual": "El aviso ofrece un edificio, varias unidades, casas o un inmueble comercial: su precio no responde a la pregunta.",
    "F04_precio_de_remate": "El monto publicado es el mínimo de un remate, no un precio de oferta comparable.",
    "F05_sin_superficie_valida": "Sin superficie útil ni total válida tras las reglas por campo; la ficha exige una superficie para estimar.",
}


# ---------------------------------------------------------------------------
# Grupo de inmueble probable (sin usar el precio)
# ---------------------------------------------------------------------------

def clave_auditoria(df_texto: pd.DataFrame) -> pd.Series:
    """Clave exacta de `auditar_dataset.py`: coordenadas, superficie útil, piso, dormitorios y baños
    tal como vienen en el CSV (leído con dtype=str y keep_default_na=False)."""
    cols = ["latitud", "longitud", "superficie_util_m2", "piso", "dormitorios", "banos"]
    return df_texto[cols].astype(str).agg("|".join, axis=1)


def _haversine_m(lat1, lon1, lat2, lon2):
    lat1, lon1, lat2, lon2 = map(np.radians, (lat1, lon1, lat2, lon2))
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6_371_000 * 2 * np.arcsin(np.sqrt(a))


def construir_grupos_inmueble(df: pd.DataFrame, radio_m: float = 150.0, tolerancia_m2: float = 2.0,
                              tolerancia_rel: float = 0.03) -> pd.DataFrame:
    """Une avisos que probablemente son el mismo departamento (o una unidad gemela del mismo edificio).

    v2: dos avisos se enlazan si tienen los mismos dormitorios y baños, están a lo más a `radio_m`
    metros (el pin del mapa varía entre corredores), sus superficies (útil, o total si falta la útil)
    difieren en a lo más max(2 m², 3 %) y el piso coincide o falta en alguno. Los enlaces se cierran
    por transitividad. No se usa el precio.
    """
    d = df.reset_index()
    n = len(d)
    sup = d["superficie_util_m2"].fillna(d["superficie_total_m2"]).to_numpy(float)
    lat, lon = d["latitud"].to_numpy(float), d["longitud"].to_numpy(float)
    piso = d["piso"].to_numpy(float)
    padre = np.arange(n)

    def raiz(i):
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i

    dist_min = np.full(n, np.inf)
    exacto = np.zeros(n, bool)
    validos = d["dormitorios"].notna() & d["banos"].notna() & ~np.isnan(sup)
    for _, idx in d[validos].groupby(["dormitorios", "banos"]).indices.items():
        idx = d[validos].index.to_numpy()[idx]
        if len(idx) < 2:
            continue
        D = _haversine_m(lat[idx][:, None], lon[idx][:, None], lat[idx][None, :], lon[idx][None, :])
        S = np.abs(sup[idx][:, None] - sup[idx][None, :])
        tol = np.maximum(tolerancia_m2, tolerancia_rel * np.minimum(sup[idx][:, None], sup[idx][None, :]))
        P = piso[idx]
        piso_ok = np.isnan(P)[:, None] | np.isnan(P)[None, :] | (P[:, None] == P[None, :])
        enlace = np.triu((D <= radio_m) & (S <= tol) & piso_ok, k=1)
        for a, b in zip(*np.nonzero(enlace)):
            i, j = idx[a], idx[b]
            padre[raiz(i)] = raiz(j)
            dist_min[i] = min(dist_min[i], D[a, b]); dist_min[j] = min(dist_min[j], D[a, b])
            if D[a, b] <= 11 and S[a, b] == 0 and (P[a] == P[b] or (np.isnan(P[a]) and np.isnan(P[b]))):
                exacto[i] = exacto[j] = True
    raices = np.array([raiz(i) for i in range(n)])
    codigos = {r: f"G{k:04d}" for k, r in enumerate(pd.unique(raices))}
    grupo = pd.Series([codigos[r] for r in raices])
    tam = grupo.map(grupo.value_counts()).to_numpy()
    criterio = np.where(tam == 1, "único", np.where(exacto, "exacto",
                        np.where(dist_min <= 11, "aproximado", "radio_150m")))
    salida = pd.DataFrame({"grupo_inmueble": grupo.to_numpy(), "avisos_en_grupo": tam, "criterio_grupo": criterio,
                           "distancia_min_enlace_m": np.where(np.isinf(dist_min), np.nan, dist_min).round(1),
                           "grupo_incierto_sin_piso": (tam > 1) & np.isnan(piso)})
    salida.index = df.index
    return salida


# ---------------------------------------------------------------------------
# Predictores
# ---------------------------------------------------------------------------
BINARIAS_UNIDAD = [
    "orient_norte", "orient_sur", "orient_oriente", "orient_poniente",
    "agua_corriente", "gas_natural", "aire_acondicionado", "calefaccion", "conexion_lavarropas",
    "closets", "terraza", "comedor", "living", "dormitorio_suite", "balcon", "cocina", "logia",
    "bano_visitas", "admite_mascotas",
]
BINARIAS_EDIFICIO = [
    "ascensor", "lavanderia", "piscina", "gimnasio", "parrilla", "jardin", "salon_usos_multiples",
    "estacionamiento_visitas", "juegos_infantiles", "conserjeria",
]
# Etiquetas de `otras_caracteristicas` (solo aparecen cuando el aviso declara «Sí»)
EXTRAS_DECLARADOS = {
    "declara_condominio_cerrado": "En condominio cerrado",
    "declara_walk_in_closet": "Walk-in clóset",
    "declara_dormitorio_servicio": "Dormitorio y baño de servicio",
    "declara_caldera": "Caldera",
    "declara_uso_comercial": "Uso comercial",
}

GRUPOS_PREDICTORES = {
    "base": {
        "numericas": ["superficie_m2", "dormitorios", "banos",
                      "estacionamientos", "bodegas", "latitud", "longitud", "distancia_centro_km"],
        "categoricas": ["comuna", "tipo_departamento"],
    },
    "unidad": {
        "numericas": ["piso", "antiguedad_anios", "gastos_comunes_clp", "superficie_terraza_m2"],
        "categoricas": BINARIAS_UNIDAD,
    },
    "edificio": {
        "numericas": ["pisos_edificio", "deptos_por_piso"] + list(EXTRAS_DECLARADOS),
        "categoricas": BINARIAS_EDIFICIO + ["tipo_seguridad"],
    },
}

# Columnas que nunca pueden entrar al modelo (objetivo, precio y metadatos)
PROHIBIDAS = [
    "precio_uf", "precio", "moneda", "uf_usada", "precio_m2", "uf_m2", "id_aviso", "url", "titulo",
    "fecha_scraping", "region", "comuna_busqueda", "direccion", "barrio", "otras_caracteristicas",
    "orientacion_raw", "orientacion", "grupo_inmueble", "particion",
]


def lista_predictores(grupos=("base", "unidad", "edificio"), ambas_superficies: bool = False):
    """v2: por defecto una sola superficie (`superficie_m2` = útil, o total si falta la útil).
    Con ambas_superficies=True se usan útil y total por separado, como en la v1."""
    num, cat = [], []
    for g in grupos:
        num += GRUPOS_PREDICTORES[g]["numericas"]
        cat += GRUPOS_PREDICTORES[g]["categoricas"]
    if ambas_superficies:
        k = num.index("superficie_m2")
        num = num[:k] + ["superficie_util_m2", "superficie_total_m2"] + num[k + 1:]
    assert not set(num + cat) & set(PROHIBIDAS), "Un predictor prohibido entró a la lista"
    return num, cat


def distancia_km(lat, lon, ref=CENTRO_CONCEPCION):
    lat1, lon1 = np.radians(lat), np.radians(lon)
    lat2, lon2 = np.radians(ref[0]), np.radians(ref[1])
    a = np.sin((lat2 - lat1) / 2) ** 2 + np.cos(lat1) * np.cos(lat2) * np.sin((lon2 - lon1) / 2) ** 2
    return 6371.0 * 2 * np.arcsin(np.sqrt(a))


def preparar_predictores(df: pd.DataFrame, grupos=("base", "unidad", "edificio"), ambas_superficies: bool = False) -> pd.DataFrame:
    """Construye la matriz de entrada del modelo con columnas derivadas fila a fila.

    - binarias: 1 -> 'si', 0 -> 'no', vacío -> 'no_informado' (no informado ≠ no tiene);
    - extras declarados: 1 si `otras_caracteristicas` (o el campo directo) declara «Sí», 0 si no;
    - distancia al centro de Concepción, calculada desde las coordenadas.
    """
    num, cat = lista_predictores(grupos, ambas_superficies)
    d = df.copy()
    for c in ("superficie_util_m2", "superficie_total_m2"):
        if c not in d.columns:
            d[c] = np.nan
    d["superficie_m2"] = pd.to_numeric(d["superficie_util_m2"], errors="coerce").fillna(
        pd.to_numeric(d["superficie_total_m2"], errors="coerce"))
    d["distancia_centro_km"] = distancia_km(pd.to_numeric(d["latitud"]), pd.to_numeric(d["longitud"]))
    if "otras_caracteristicas" in d.columns:
        dic = d["otras_caracteristicas"].map(lambda s: json.loads(s) if isinstance(s, str) and s else {})
        for col, etiqueta in EXTRAS_DECLARADOS.items():
            desde_json = dic.map(lambda x: 1.0 if normalizar_texto(x.get(etiqueta, "")) == "si" else 0.0)
            d[col] = pd.to_numeric(d[col], errors="coerce").fillna(desde_json) if col in d.columns else desde_json
    for col in EXTRAS_DECLARADOS:
        d[col] = pd.to_numeric(d[col], errors="coerce").fillna(0.0) if col in d.columns else 0.0
    for col in num + cat:
        if col not in d.columns:
            d[col] = np.nan
    binarias = [c for c in cat if c in BINARIAS_UNIDAD + BINARIAS_EDIFICIO]
    for col in binarias:
        v = pd.to_numeric(d[col], errors="coerce")
        d[col] = np.select([v == 1, v == 0], ["si", "no"], default="no_informado")
    for col in set(cat) - set(binarias):
        d[col] = d[col].astype(object).where(d[col].notna() & (d[col].astype(str).str.strip() != ""), "no_informado").astype(str)
    for col in num:
        d[col] = pd.to_numeric(d[col], errors="coerce").astype(float)
    return d[num + cat]


# ---------------------------------------------------------------------------
# Tuberías
# ---------------------------------------------------------------------------

def construir_preprocesador(num, cat, escalar: bool):
    from sklearn.compose import ColumnTransformer
    from sklearn.impute import SimpleImputer
    from sklearn.pipeline import Pipeline
    from sklearn.preprocessing import OneHotEncoder, StandardScaler

    pasos_num = [("imputar", SimpleImputer(strategy="median", add_indicator=True))]
    if escalar:
        pasos_num.append(("escalar", StandardScaler()))
    return ColumnTransformer(
        [("num", Pipeline(pasos_num), num),
         ("cat", OneHotEncoder(handle_unknown="ignore", sparse_output=False), cat)],
        verbose_feature_names_out=False,
    )


def construir_tuberia(tipo: str, num, cat, log_objetivo: bool = True, **parametros):
    """tipo ∈ {'mediana', 'ridge', 'bosque', 'xgboost'}. Con log_objetivo, el modelo aprende
    log(precio_uf) y la tubería devuelve exp(predicción), es decir, UF."""
    from sklearn.compose import TransformedTargetRegressor
    from sklearn.dummy import DummyRegressor
    from sklearn.ensemble import RandomForestRegressor
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import Pipeline

    if tipo == "mediana":
        return Pipeline([("prep", construir_preprocesador(num, cat, False)),
                         ("modelo", DummyRegressor(strategy="median"))])
    if tipo == "ridge":
        modelo, escalar = Ridge(**{"alpha": 10.0, **parametros}), True
    elif tipo == "bosque":
        base = {"n_estimators": 400, "max_features": 1.0, "min_samples_leaf": 1, "n_jobs": -1,
                "random_state": SEMILLA}
        modelo, escalar = RandomForestRegressor(**{**base, **parametros}), False
    elif tipo == "xgboost":
        from xgboost import XGBRegressor
        base = {"n_estimators": 500, "learning_rate": 0.05, "max_depth": 6, "tree_method": "hist",
                "n_jobs": 2, "random_state": SEMILLA}
        modelo, escalar = XGBRegressor(**{**base, **parametros}), False
    else:
        raise ValueError(tipo)
    if log_objetivo:
        modelo = TransformedTargetRegressor(regressor=modelo, func=np.log, inverse_func=np.exp)
    return Pipeline([("prep", construir_preprocesador(num, cat, escalar)), ("modelo", modelo)])


def ajustar_xgb_parada_temprana(num, cat, parametros, X, y, grupos, fraccion_interna=0.15,
                                rondas_paciencia=50, max_arboles=2000, semilla=SEMILLA):
    """Ajusta XGBoost sobre log(precio) con parada temprana.

    La porción para detener el entrenamiento se separa **por grupo de inmueble** dentro de los datos
    recibidos (nunca usa los datos con que luego se puntúa). Devuelve (preprocesador, modelo,
    mejor_iteracion). El preprocesador se ajusta solo con la porción interna de entrenamiento.
    """
    from sklearn.model_selection import GroupShuffleSplit
    from xgboost import XGBRegressor

    tr, es = next(GroupShuffleSplit(n_splits=1, test_size=fraccion_interna, random_state=semilla)
                  .split(X, groups=grupos))
    prep = construir_preprocesador(num, cat, escalar=False).fit(X.iloc[tr])
    modelo = XGBRegressor(n_estimators=max_arboles, tree_method="hist", n_jobs=2, random_state=semilla,
                          early_stopping_rounds=rondas_paciencia, eval_metric="mae", **parametros)
    modelo.fit(prep.transform(X.iloc[tr]), np.log(y.iloc[tr]),
               eval_set=[(prep.transform(X.iloc[es]), np.log(y.iloc[es]))], verbose=False)
    return prep, modelo, int(modelo.best_iteration) + 1


def evaluar_en_pliegues(tuberia, X, y, pliegues, pesos=None):
    """Ajusta la tubería en cada pliegue y devuelve MAE, RMSE y R² por pliegue (en UF)
    y las predicciones fuera de pliegue."""
    from sklearn.base import clone
    from sklearn.metrics import mean_absolute_error, r2_score, root_mean_squared_error

    filas, oof = [], pd.Series(np.nan, index=X.index)
    for k, (tr, va) in enumerate(pliegues):
        m = clone(tuberia).fit(X.iloc[tr], y.iloc[tr])
        p = m.predict(X.iloc[va])
        oof.iloc[va] = p
        w = None if pesos is None else pesos.iloc[va]
        filas.append({"pliegue": k + 1,
                      "MAE": mean_absolute_error(y.iloc[va], p),
                      "MAE_por_inmueble": mean_absolute_error(y.iloc[va], p, sample_weight=w) if w is not None else np.nan,
                      "RMSE": root_mean_squared_error(y.iloc[va], p),
                      "R2": r2_score(y.iloc[va], p)})
    return pd.DataFrame(filas), oof


# ---------------------------------------------------------------------------
# Inferencia
# ---------------------------------------------------------------------------
CAMPOS_OBLIGATORIOS = {
    "comuna": "Comuna de la ficha, una de COMUNAS_ESTUDIO.",
    "latitud": "Latitud del mapa del aviso (grados decimales).",
    "longitud": "Longitud del mapa del aviso (grados decimales).",
    "dormitorios": "Número de dormitorios (0 = monoambiente).",
    "banos": "Número de baños (al menos 1).",
    "superficie_util_m2 o superficie_total_m2": "Al menos una superficie en m² (12 a 450).",
}
CAMPOS_PRECIO = {"precio", "precio_uf", "moneda", "uf_usada", "precio_publicado_uf", "precio_m2", "uf_m2"}


def campos_opcionales():
    num, cat = lista_predictores()
    oblig = {"comuna", "latitud", "longitud", "dormitorios", "banos", "superficie_util_m2",
             "superficie_total_m2", "superficie_m2", "distancia_centro_km"}
    return [c for c in num + cat if c not in oblig]


def cargar_modelo(ruta):
    import joblib
    return joblib.load(ruta)


def estimar_precio_departamento(datos, modelo=None, ruta_modelo=None) -> pd.DataFrame:
    """Estima el precio de oferta en UF de uno o más departamentos.

    `datos`: dict, lista de dict o DataFrame con las características del aviso (sin precio).
    Valida obligatorios, rangos y unidades; aplica las mismas reglas por campo y la misma
    preparación del entrenamiento; devuelve un DataFrame con la estimación y advertencias.
    Los campos de precio que vengan en `datos` se descartan antes de preparar la entrada.
    """
    if modelo is None:
        if ruta_modelo is None:
            raise ValueError("Entrega `modelo` (lo devuelto por cargar_modelo) o `ruta_modelo`.")
        modelo = cargar_modelo(ruta_modelo)
    tuberia, meta = modelo["tuberia"], modelo["metadatos"]

    if isinstance(datos, dict):
        df = pd.DataFrame([datos])
    elif isinstance(datos, list):
        df = pd.DataFrame(datos)
    else:
        df = pd.DataFrame(datos).copy()
    df = df.reset_index(drop=True)
    cols_precio = sorted(CAMPOS_PRECIO & set(df.columns))
    ignorados = [[c for c in cols_precio if pd.notna(df.at[i, c])] for i in range(len(df))]
    df = df.drop(columns=cols_precio)

    errores = []
    for c in ["comuna", "latitud", "longitud", "dormitorios", "banos"]:
        if c not in df.columns or df[c].isna().any():
            errores.append(f"Falta el campo obligatorio «{c}».")
    if not ({"superficie_util_m2", "superficie_total_m2"} & set(df.columns)):
        errores.append("Falta una superficie: entrega superficie_util_m2 o superficie_total_m2 (m²).")
    if errores:
        raise ValueError(" ".join(errores))

    comunas_norm = {normalizar_texto(c): c for c in COMUNAS_ESTUDIO}
    df["comuna"] = df["comuna"].map(lambda c: comunas_norm.get(normalizar_texto(c), c))
    fuera = ~df["comuna"].isin(COMUNAS_ESTUDIO)
    if fuera.any():
        raise ValueError(f"Comuna fuera del alcance del modelo: {df.loc[fuera, 'comuna'].tolist()}. "
                         f"Válidas: {COMUNAS_ESTUDIO}.")
    for c in ["latitud", "longitud", "dormitorios", "banos"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    caja = CAJA_GRAN_CONCEPCION
    malas = ~(df["latitud"].between(*caja["lat"]) & df["longitud"].between(*caja["lon"]))
    if malas.any():
        raise ValueError("Coordenadas fuera del Gran Concepción (¿latitud y longitud invertidas o sin signo?).")

    original = df.copy()
    df, marcas = aplicar_reglas_campo(df)
    for c, regla in [("dormitorios", "C06"), ("banos", "C07")]:
        if df[c].isna().any():
            raise ValueError(f"«{c}» fuera de rango: {original.loc[df[c].isna(), c].tolist()}.")
    sup_ok = df.get("superficie_util_m2", pd.Series(np.nan, index=df.index)).notna() | \
        df.get("superficie_total_m2", pd.Series(np.nan, index=df.index)).notna()
    if not sup_ok.all():
        raise ValueError(f"Superficie fuera de {RANGO_SUPERFICIE[0]}-{RANGO_SUPERFICIE[1]} m²: revisa la unidad (m², no cm² ni pies²).")

    X = preparar_predictores(df, meta["grupos_predictores"], meta.get("ambas_superficies", False))
    pred = tuberia.predict(X)

    opcionales = meta["campos_opcionales"]
    campos_modelo = set(meta["predictores_numericos"]) | set(meta["predictores_categoricos"])
    if "superficie_m2" in campos_modelo:
        campos_modelo |= {"superficie_util_m2", "superficie_total_m2"}
    salida = []
    for i in range(len(df)):
        adv = []
        anuladas = marcas.loc[(marcas["fila"] == i) & marcas["campo"].isin(campos_modelo)]
        for _, m in anuladas.iterrows():
            if m["id_regla"] == "C11":
                adv.append(f"antigüedad informada como año ({m['valor_original']:g}); se convirtió a años.")
            else:
                adv.append(f"{m['campo']}={m['valor_original']} fuera de rango; se trató como no informado.")
        n_comuna = meta["avisos_por_comuna"].get(df.at[i, "comuna"], 0)
        if n_comuna < 30:
            adv.append(f"comuna con solo {n_comuna} avisos de entrenamiento: estimación poco respaldada.")
        if pred[i] > meta["umbral_precio_alto_uf"]:
            adv.append("rango de precio alto, con pocos avisos y mayor error relativo histórico.")
        faltan = [c for c in opcionales if c not in original.columns or pd.isna(original.at[i, c])]
        fila_salida = {
            "id_aviso": original.at[i, "id_aviso"] if "id_aviso" in original.columns else None,
            "precio_estimado_uf": round(float(pred[i]), 0),
            "mae_validacion_uf": meta["mae_validacion_cruzada_uf"],
            "opcionales_ausentes": len(faltan),
            "advertencias": adv,
            "campos_precio_ignorados": ignorados[i],
        }
        if "rango_log" in meta:
            lo, hi = meta["rango_log"]
            fila_salida["rango_80_inferior_uf"] = round(float(pred[i] * np.exp(lo)), 0)
            fila_salida["rango_80_superior_uf"] = round(float(pred[i] * np.exp(hi)), 0)
            fila_salida = {k: fila_salida[k] for k in ["id_aviso", "precio_estimado_uf", "rango_80_inferior_uf",
                                                       "rango_80_superior_uf"]} | fila_salida
        salida.append(fila_salida)
    return pd.DataFrame(salida)


def describir_entradas(meta: dict) -> pd.DataFrame:
    """Tabla de entradas del modelo guardado: obligatorias y opcionales, con unidad y rango."""
    unidades = {
        "comuna": "texto, una de las 8 comunas", "latitud": "grados decimales", "longitud": "grados decimales",
        "dormitorios": f"entero {RANGO_DORMITORIOS[0]}-{RANGO_DORMITORIOS[1]} (0 = monoambiente)",
        "banos": f"entero {RANGO_BANOS[0]}-{RANGO_BANOS[1]}",
        "superficie_util_m2": f"m², {RANGO_SUPERFICIE[0]}-{RANGO_SUPERFICIE[1]}",
        "superficie_total_m2": f"m², {RANGO_SUPERFICIE[0]}-{RANGO_SUPERFICIE[1]}",
        "estacionamientos": f"entero {RANGO_ESTACIONAMIENTOS[0]}-{RANGO_ESTACIONAMIENTOS[1]}",
        "bodegas": f"entero {RANGO_BODEGAS[0]}-{RANGO_BODEGAS[1]}",
        "tipo_departamento": "texto (Departamento, Dúplex, Loft, Monoambiente, …)",
        "piso": f"entero {RANGO_PISO[0]}-{RANGO_PISO[1]}", "antiguedad_anios": "años (un año calendario se convierte)",
        "gastos_comunes_clp": "CLP mensuales", "superficie_terraza_m2": "m²",
        "pisos_edificio": f"entero {RANGO_PISOS_EDIFICIO[0]}-{RANGO_PISOS_EDIFICIO[1]}",
        "deptos_por_piso": f"entero {RANGO_DEPTOS_POR_PISO[0]}-{RANGO_DEPTOS_POR_PISO[1]}",
        "tipo_seguridad": "texto (24 horas, Diurno, Virtual, …)",
    }
    unidades |= {c: "1 si el aviso lo declara; 0 o vacío si no" for c in EXTRAS_DECLARADOS}
    filas = []
    columnas = []
    for c in meta["predictores_numericos"] + meta["predictores_categoricos"]:
        columnas += ["superficie_util_m2", "superficie_total_m2"] if c == "superficie_m2" else [c]
    for c in columnas:
        if c == "distancia_centro_km":
            continue
        if c in ("superficie_util_m2", "superficie_total_m2"):
            oblig = "sí (al menos una de las dos)"
        elif c in ("comuna", "latitud", "longitud", "dormitorios", "banos"):
            oblig = "sí"
        else:
            oblig = "no"
        filas.append({"campo": c, "unidad / formato": unidades.get(c, "1, 0 o vacío"), "obligatorio": oblig})
    filas.append({"campo": "distancia_centro_km", "unidad / formato": "se calcula desde las coordenadas", "obligatorio": "no se entrega"})
    if "superficie_m2" in meta["predictores_numericos"]:
        filas.append({"campo": "superficie_m2", "unidad / formato": "se calcula: útil, o total si falta la útil", "obligatorio": "no se entrega"})
    return pd.DataFrame(filas)


def comparar_con_precio_publicado(estimacion_uf: float, precio_publicado_uf: float, meta: dict) -> dict:
    """Se usa DESPUÉS de estimar: compara el precio pedido con la estimación.
    Las bandas son los percentiles del error relativo absoluto observado fuera de pliegue
    en desarrollo; describen el comportamiento típico del modelo, no un intervalo de confianza."""
    dif = precio_publicado_uf - estimacion_uf
    rel = dif / estimacion_uf
    p50, p80 = meta["error_relativo_p50"], meta["error_relativo_p80"]
    if abs(rel) <= p50:
        lectura = "dentro del error habitual del modelo"
    elif abs(rel) <= p80:
        lectura = ("algo sobre" if rel > 0 else "algo bajo") + " la estimación, pero dentro del error frecuente"
    else:
        lectura = ("sobre" if rel > 0 else "bajo") + " la estimación más allá del error frecuente: revisar"
    salida_rango = {}
    if "rango_log" in meta:
        lo, hi = meta["rango_log"]
        inf, sup = estimacion_uf * np.exp(lo), estimacion_uf * np.exp(hi)
        salida_rango = {"rango_80_uf": f"{inf:,.0f} – {sup:,.0f}",
                        "precio_dentro_del_rango_80": bool(inf <= precio_publicado_uf <= sup)}
    return salida_rango | {"precio_publicado_uf": precio_publicado_uf, "precio_estimado_uf": round(estimacion_uf, 0),
            "pedido_menos_estimado_uf": round(dif, 0), "pedido_menos_estimado_pct": round(100 * rel, 1), "lectura": lectura}
