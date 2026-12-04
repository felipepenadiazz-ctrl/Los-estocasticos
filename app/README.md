# App web: fallas en fotos + precio justo

La persona ingresa los datos del departamento y sube fotos. La app:

1. Detecta fallas en cada foto con YOLO11 y las marca con cajas.
2. Estima el costo de repararlas (`costos_reparacion.json`).
3. Estima el precio de mercado con su rango del 80 %, le descuenta las reparaciones interiores y, si se ingresó el precio publicado, dice si está **bajo, dentro o sobre** el precio justo.

**Veredicto.** Con el XGBoost v2: "bajo" si el precio publicado es menor que el límite inferior del rango del 80 % menos las reparaciones interiores, "sobre" si es mayor que el límite superior menos las reparaciones, y "dentro" en otro caso. Con ±10 %, la v2 marcaba como "fuera" al 48 % de los avisos normales de su prueba; con el rango, al 21 %. Cuando no hay rango del 80 % (comuna fuera del Gran Concepción, faltan dormitorios o baños, o se usa la v1), el veredicto usa ±10 % alrededor del precio justo. La página dice qué criterio usó.

La detección, los costos y el veredicto son referenciales: no reemplazan una inspección profesional ni una tasación.

## Cómo correrla

Desde la carpeta del proyecto:

```powershell
pip install -r requirements.txt
python app/servidor.py
```

y abrir <http://127.0.0.1:5000>. Para usar la GPU en vez de la CPU: `$env:DISPOSITIVO = "0"` antes de correrla.

Para probarla desde un celular conectado al mismo Wi-Fi: `$env:CELULAR = "1"` antes de correrla. La consola muestra la dirección que hay que abrir en el celular (`http://<IP del PC>:5000`). Sin esa variable la app solo responde en el mismo PC.

## Qué modelos usa

| Parte | En el repositorio | Respaldo |
|---|---|---|
| Detección | `models/detector_fallas.pt` (YOLO11s con fondos y cerámica) | En la carpeta de trabajo local, fuera del repositorio: `resultados/modelo_final_ceramica.pt`, `modelo_final_fondo.pt`, `modelo_final.pt` o el `best.pt` más reciente de `resultados/runs/fusion_*` |
| Precios | XGBoost v2: `modelo-precios-departamentos-v2/models/modelo_precio_uf_produccion.joblib`; en Windows, `modelo_precio_uf_produccion_reparado.joblib` (ver abajo) | El v1 de `modelo-precios-departamentos/`; si ninguno carga o la ficha no alcanza, mediana de UF/m² de la comuna (`data/raw/departamentos_biobio.csv`) × superficie, marcada como provisional |

La página muestra arriba qué modelo está usando.

**Modelo de precios en Windows.** Los `.joblib` de la v2 se guardaron en Linux o macOS y no cargan en Windows, aunque sea con xgboost 3.4.1: XGBoost guarda el estado de su generador aleatorio en el formato de la biblioteca de C++ de ese sistema y la versión de Windows no lo sabe leer ("input stream corrupted"). `modelo-precios-departamentos-v2/reparar_modelo.py` los adapta sin reentrenar (`*_reparado.joblib`) y comprueba que reproducen las predicciones de prueba. La app intenta primero el original y, si no carga, usa el adaptado.

**Detector con fotos de fondo.** `modelo_final_fondo.pt` (carpeta de trabajo local) es el mismo modelo final reentrenado con 200 fotos sanas de avisos como imágenes de fondo (`entrenar_con_fondos.py`). Con fotos reales de departamentos y umbral 0,25, el modelo anterior inventaba fallas en el 73 % de las fotos sanas; este, en el 4 %. Detecta menos fallas con el mismo umbral, por eso su ficha (`modelo_final_fondo.json`) fija `conf_recomendada: 0.15`, y la página arranca con ese umbral. Detalle en [`docs/resultados/2_reentrenamiento_con_fondos.md`](../docs/resultados/2_reentrenamiento_con_fondos.md).

**Detector con cerámica (el que usa la app).** `modelo_final_ceramica.pt`, publicado en el repositorio como `models/detector_fallas.pt`, suma 26 fotos de cerámica de internet etiquetadas a mano (`entrenar_con_ceramica.py`). En fotos reales detecta alguna falla en el 64 % de las fotos dañadas, contra 51 % del modelo con fondos, e inventa fallas en el 8 % de las sanas, contra 7 %. Baja en el test original de los datasets (mAP50 0,623 contra 0,661). Detalle en [`docs/resultados/3_reentrenamiento_con_ceramica.md`](../docs/resultados/3_reentrenamiento_con_ceramica.md).

Para correr la app con detección hace falta un Python con `ultralytics` (está en `requirements.txt`). Con GPU:

```powershell
$env:DISPOSITIVO = "0"; python app/servidor.py
```

Las fotos cercanas del muro funcionan mejor que las de la habitación completa. El modelo se entrenó con primeros planos y todavía reconoce poco el moho, la humedad y la pintura descascarada en fotos reales.

## Conectar otro modelo de precios

El XGBoost v2 se usa a través de su propio módulo (`modelo-precios-departamentos-v2/src/precio_departamentos.py`). Para probar otro modelo sin ese módulo, guardar un `Pipeline` de scikit-learn que reciba las columnas **con los mismos nombres del CSV** (y que impute los faltantes, porque el formulario no pide todo):

```python
import joblib
joblib.dump({
    "modelo": pipeline,              # Pipeline ya entrenado (preprocesamiento + modelo)
    "columnas": list(X.columns),     # columnas con que se entrenó
    "log": True,                     # True si se entrenó con log(precio_uf)
    "error_relativo": 0.12,          # opcional: MAPE de validación, para mostrar un rango
    "nombre": "Random Forest (MAPE 12 %)",
}, "models/modelo_precios.joblib")
```

El formulario envía: `comuna`, `superficie_util_m2`, `superficie_total_m2`, `superficie_terraza_m2`, `dormitorios`, `banos`, `estacionamientos`, `bodegas`, `piso`, `pisos_edificio`, `antiguedad_anios`, `gastos_comunes_clp`, `latitud`, `longitud`, `orient_*`, `ascensor`, `conserjeria`, `piscina`, `gimnasio`, `quincho`, `terraza`, `logia`, `dormitorio_suite`, `estacionamiento_visitas` y `amoblado`. Las columnas del modelo que no estén en esa lista llegan vacías (`NaN`). Si el modelo usa otra variable, agregarla al formulario (`static/index.html`) y a `CAMPOS_NUMERICOS` o `CAMPOS_SI_NO` en `servidor.py`.

## Costos de reparación

Los precios unitarios salen de la **Tabla de Precios Referenciales DS27 de la Región del Biobío 2026** (SERVIU Biobío, Res. Exenta N° 1054 del 27-03-2026). El PDF de la resolución y la tabla completa en Excel están en la carpeta de trabajo local (`datos/costos_minvu/`), fuera del repositorio; las partidas que usa la app están copiadas en `costos_reparacion.json`.

En `costos_reparacion.json`, cada falla es una lista de partidas de esa tabla, con su código, su precio en UF y una cantidad (m o m²) para cada severidad. El costo de una falla en una foto se calcula así:

```
suma(precio unitario × cantidad) × (1 + incremento de zona) × 1,25 (gastos generales y utilidades) × 1,19 (IVA) × UF
```

- **Zona:** sale de la comuna del formulario. Es 0 % en el Gran Concepción, +9 % en la provincia de Biobío y +17 % en la de Arauco.
- **Cantidades:** son supuestos del proyecto, pensando en que una foto cubre unos 6 m² de muro. Son lo primero que hay que revisar o validar con cotizaciones.
- **Severidad:** sale del tamaño de la caja respecto de la foto (menos de 3 % leve, menos de 15 % moderada, si no grave). Cada tipo de falla se cobra una vez por foto.
- **Partidas aproximadas:**
  - Las reparaciones de grietas y hormigón solo existen en la tabla como "obra patrimonial".
  - El retiro de cerámica solo aparece para piso.
  - El fungicida para el moho no está en la tabla.

Las partidas de cada clase se eligieron mirando fotos de ejemplo de los datasets. Cada clase del JSON trae un campo `_reparacion` que lo explica:

| Clase | Qué muestran las fotos | Reparación |
|---|---|---|
| grieta | Fisuras y grietas en muros | Leve: sello elastomérico y pintura. Moderada: reparación de fisura. Grave: reparación de grieta de albañilería |
| delaminación | Estuco o pintura que se despega en muro interior | Retiro de estuco, estuco interior, empaste y pintura |
| armadura expuesta | Losa o cielo con hormigón caído y fierro a la vista | Reposición de hormigón con compromiso de armadura |
| mancha de óxido | Chorreaduras bajo elementos metálicos en fachada | Limpieza, antióxido sobre el metal y pintura |
| desconchado | Estuco de fachada desprendido | Retiro de estuco, estuco exterior impermeable y pintura |
| cerámica (grieta, despegue, pérdida) | Revestimiento cerámico de fachada | Retiro y reposición de cerámica |
| moho | Manchas negras en muros interiores | Empaste y pintura (más fungicida, fuera de tabla) |
| pintura descascarada | Pintura levantada | Empaste y pintura |
| filtración / humedad | Manchas de humedad con eflorescencias | Retiro de estuco, estuco impermeable, impermeabilización y pintura |

**Fachadas:** en un departamento, la fachada es un bien común. Su reparación la paga la comunidad con gastos comunes, el fondo de reserva o una cuota extraordinaria. El detector no sabe si una foto es interior o exterior, así que cada miniatura tiene una casilla **Exterior** para marcarla. En las fotos marcadas:

- Se suma un **andamio de fachada**: montaje, desmontaje y 1 mes de arriendo (partidas A 80 090033/34/35 de la tabla). Se cobra uno por foto, según la falla más grave: 10 m² si es leve, 20 m² si es moderada y 40 m² si es grave. Estas cantidades son supuestos (sección `fachada` del JSON).
- El costo aparece en una tabla aparte, "Fachada (bien común)", y **no se descuenta del precio justo**. Solo se descuentan las reparaciones de las fotos interiores.

## Medidas del daño en metros (opcional)

Si la persona ingresa a qué distancia de la pared tomó las fotos (en pasos de ~70 cm o en metros), la app calcula cuánta pared cabe en cada foto y el tamaño de cada falla:

```
diagonal de pared visible (m) = distancia (m) × 43,27 mm / focal equivalente a 35 mm (mm)
metros por píxel = diagonal visible / diagonal de la foto en píxeles
```

- La **focal equivalente** se lee del EXIF de la foto (`FocalLengthIn35mmFilm`, corregida por `DigitalZoomRatio`). Si la foto no la trae, por ejemplo porque pasó por WhatsApp, se supone 26 mm, la cámara principal típica de un celular. La página indica qué valor usó.
- Las grietas se informan por **largo** (diagonal de la caja) y las demás fallas por **área** (ancho × alto de la caja).
- **Supuestos:** el celular está derecho frente a la pared y sin zoom. El error esperable es de ±20–30 %.
- La medida es informativa: el costo sigue usando las cantidades por severidad. El siguiente paso sería usar estas medidas como cantidades de las partidas en m² o m.
- La recomendación para el usuario es tomar las fotos a 2 o 3 pasos de la pared. Así cabe 1,5–2,5 m de muro y la falla se ve con detalle suficiente para el modelo.

## Limitaciones

- Si la misma falla aparece en dos fotos, se cobra dos veces.
- Sin la distancia a la pared, el tamaño de la caja depende de qué tan cerca se tomó la foto, así que la severidad es aproximada.
- Las medidas en metros suponen que la cámara está frente a la pared. Una foto en ángulo agranda la parte cercana y achica la lejana.
- El precio provisional (mediana UF/m² de la comuna) no considera dormitorios, baños, ubicación ni equipamiento: solo se usa cuando el XGBoost no puede estimar.
- Restar todo el costo de reparación supone que el modelo estima un departamento en buen estado; el estado de conservación no está en los datos.
