# Los Estocásticos: precio justo de departamentos usados

**Integrantes:** Felipe Peña Díaz y Eduardo Astroza Suárez
**Curso:** Machine Learning y Business Intelligence, Ingeniería Industrial, Universidad de Concepción
**Profesores:** Juan Carlos Caro y Sebastián Rodríguez

Entrega final. Este README explica todo el trabajo: problema, datos, arquitectura, decisiones, resultados, riesgos y cómo ejecutar y mantener el proyecto.

## Contenido

1. [Problema y pregunta](#1-problema-y-pregunta)
2. [Solución propuesta](#2-solución-propuesta)
3. [Usuarios y decisión que apoya](#3-usuarios-y-decisión-que-apoya)
4. [Arquitectura BI/BA](#4-arquitectura-biba)
5. [Datos](#5-datos)
6. [Decisiones técnicas y metodológicas](#6-decisiones-técnicas-y-metodológicas)
7. [Resultados](#7-resultados)
8. [Riesgos de datos y limitaciones](#8-riesgos-de-datos-y-limitaciones)
9. [Cómo mantener el pipeline](#9-cómo-mantener-el-pipeline)
10. [Estructura del repositorio y cómo ejecutar](#10-estructura-del-repositorio-y-cómo-ejecutar)
11. [Cambios respecto del primer avance](#11-cambios-respecto-del-primer-avance)
12. [Historial de versiones](#12-historial-de-versiones)
13. [Uso de los datos y forma de trabajo](#13-uso-de-los-datos-y-forma-de-trabajo)
14. [Declaración de uso de IA](#14-declaración-de-uso-de-ia)

## 1. Problema y pregunta

Quien busca comprar un departamento usado no tiene una forma simple de saber si el precio publicado es razonable para lo que ofrece, ni cuánto le costará reparar los defectos que ve en las fotos o en la visita.

**Pregunta:** ¿se puede estimar el precio de mercado de un departamento a partir de sus características (superficie, dormitorios, baños, ubicación, equipamiento) y, descontando el costo de reparar las fallas visibles, decir si un aviso está bajo, dentro o sobre un precio justo?

## 2. Solución propuesta

Una aplicación web (`app/`) en la que la persona ingresa los datos del departamento y sube fotos. La app:

1. **Estima el precio de mercado** en UF con un modelo XGBoost entrenado con avisos reales del Gran Concepción, junto con un **rango del 80 %**.
2. **Detecta fallas en las fotos** (grietas, humedad, moho, pintura descascarada, cerámica despegada y otras, 11 clases) con un modelo YOLO11s.
3. **Estima el costo de repararlas** con los precios unitarios de la tabla MINVU DS27 Biobío 2026.
4. Entrega el **veredicto bajo / dentro / sobre**: compara el precio publicado con el rango del modelo menos las reparaciones interiores.

## 3. Usuarios y decisión que apoya

- **Usuario principal:** la persona que evalúa comprar un departamento usado en el Gran Concepción.
- **Usuarios secundarios:** corredores y tasadores, que pueden usarla como referencia rápida.

**Qué decisión apoya:**

- **Negociar:** si el aviso queda sobre el rango, o hay reparaciones importantes, hay argumentos para ofrecer menos.
- **Descartar:** un aviso muy sobre el precio justo puede no valer la visita.
- **Pedir una inspección:** si aparecen grietas o armadura expuesta, la app avisa que conviene que lo revise un ingeniero.

**Qué no hace:** no es una tasación ni una inspección técnica. El modelo aprende de precios de oferta, no de precios de cierre. El detector solo ve lo que muestran las fotos.

## 4. Arquitectura BI/BA

```mermaid
flowchart LR
    subgraph Fuentes
        PI["Portal Inmobiliario<br/>avisos de departamentos"]
        UF["mindicador.cl<br/>valor de la UF"]
        RF["Roboflow<br/>Wall Defects + Building defect on walls"]
        MV["MINVU DS27 Biobío 2026<br/>precios unitarios"]
    end
    PI --> SC["Extracción<br/>scraper (Playwright)"]
    UF --> SC
    SC --> RAW[("data/raw<br/>CSV crudos")]
    RAW --> AUD["Limpieza y auditoría<br/>reglas por campo y por fila"]
    AUD --> MP["Modelo de precios v2<br/>XGBoost + rango del 80 %"]
    RF --> DET["Detector de fallas<br/>YOLO11s"]
    MV --> COS["Costos de reparación<br/>partida × cantidad × zona × 1,25 × 1,19"]
    DET --> COS
    MP --> APP["App Flask"]
    COS --> APP
    RAW -. "medianas UF/m² y coordenadas por comuna (respaldo)" .-> APP
    APP --> FICHA["Ficha: precio, rango, fallas,<br/>costos y veredicto"]
```

| Componente | Archivo |
|---|---|
| Extracción | `src/scraper_portalinmobiliario.py`, `notebooks/01_scraping_biobio.ipynb` ([guía](docs/scraper.md)) |
| Datos crudos | `data/raw/departamentos_biobio.csv`, `data/raw/departamentos_biobio_urls.csv` ([diccionario](data/README.md)) |
| Auditoría | `src/auditar_dataset.py` ([resultado](docs/auditoria_datos.md)) |
| Limpieza, grupos y modelo de precios | `modelo-precios-departamentos-v2/src/precio_departamentos.py`, `modelo-precios-departamentos-v2/notebooks/02_estimacion_precio_departamentos.ipynb` |
| Modelo de precios que usa la app | `modelo-precios-departamentos-v2/models/modelo_precio_uf_produccion.joblib` (en Windows, `..._produccion_reparado.joblib`) |
| Detector de fallas | `models/detector_fallas.pt`, `src/detector_fallas.py`, `notebooks/02_deteccion_defectos_yolo11.ipynb` ([guía](docs/detector_fallas.md)) |
| Costos de reparación | `app/costos_reparacion.json` |
| App | `app/servidor.py` (API) y `app/static/index.html` (página) ([detalle](app/README.md)) |

Si la comuna está fuera del Gran Concepción (Los Ángeles) o faltan dormitorios o baños, la app no usa el XGBoost. En ese caso estima con la mediana de UF/m² de la comuna, lo marca como "provisional" y usa ±10 % para el veredicto.

## 5. Datos

- **Fuente:** avisos de departamentos usados en venta de [Portal Inmobiliario](https://www.portalinmobiliario.com).
- **Alcance:** 9 comunas del Biobío: Concepción, San Pedro de la Paz, Chiguayante, Los Ángeles, Talcahuano, Hualpén, Tomé, Penco y Coronel.
- **Tamaño:** 2.386 fichas completas, extraídas el 10 y 11 de noviembre de 2026 (406) y el 26 de noviembre de 2026 (1.980). El índice de los listados tiene 2.795 avisos; los 409 sin ficha estaban finalizados al visitarlos.
- **Variables:** 64 columnas por ficha. Incluyen precio (moneda original y UF), superficies, dormitorios, baños, estacionamientos, bodegas, piso, orientación, antigüedad, gastos comunes, servicios, equipamiento, seguridad, ambientes, dirección, comuna y coordenadas. Detalle en [`data/README.md`](data/README.md).
- **Datos del modelo de precios:** las 2.203 fichas del Gran Concepción (8 comunas, sin Los Ángeles). Quedan 2.173 tras la limpieza; las exclusiones y su motivo están en `modelo-precios-departamentos-v2/results/exclusiones.csv`.
- **Datos del detector:** datasets Wall Defects y Building defect on walls de Roboflow (CC BY 4.0), 11 clases. Además, 200 fotos sanas de avisos como fondo y 26 fotos de cerámica de internet etiquetadas a mano.

**Transformación (ETL):**

- Precios en pesos convertidos a UF con el valor del día de extracción (mindicador.cl; boostr.cl de respaldo).
- Características Sí/No convertidas a 1/0, y vacías cuando el aviso no las informa.
- Orientación: el código del sitio (N, S, O = Oriente, P = Poniente y combinaciones) se separa en cuatro variables 0/1.
- Comuna y barrio obtenidos del texto de ubicación; características poco frecuentes en una columna JSON (`otras_caracteristicas`).
- Carga incremental en CSV (`data/raw/`): el scraper se puede detener y retomar.

**Supuestos:**

- Es el precio de **oferta** (lo que pide el vendedor), no el de cierre.
- Un mismo departamento puede estar publicado varias veces (republicaciones de distintos corredores); por eso la partición se hace por grupo de inmueble.
- Se excluyen los proyectos nuevos, porque publican rangos de precio y no un departamento específico.
- Los avisos los escriben corredores y particulares: hay errores de tipeo que la limpieza corrige o excluye (por ejemplo, gastos comunes iguales al precio o superficies imposibles).

## 6. Decisiones técnicas y metodológicas

| Decisión | Motivo |
|---|---|
| Cambiar King County (primer avance) por Portal Inmobiliario | La pregunta es sobre el mercado chileno. King County solo sirvió para preparar el método. |
| Scraping por comuna | El sitio muestra como máximo 42 páginas por búsqueda; buscando por comuna se cubre el índice completo. |
| Respetar `robots.txt` y dejar pausas de 3 a 7 s entre páginas | Extracción responsable, sin sobrecargar el sitio. No se descargan imágenes de los avisos. |
| Partición por grupo de inmueble (radio de 150 m) | Las republicaciones del mismo departamento no pueden quedar a la vez en entrenamiento y en prueba. |
| Separar la prueba antes de mirar los precios; EDA solo en desarrollo | Evita que lo visto en la prueba influya en las reglas de limpieza o en el modelo. |
| Objetivo en `log(precio)`; XGBoost con profundidad ≤ 6 y parada temprana, comparado con mediana, Ridge y Random Forest | Se eligió por el menor MAE en validación cruzada por grupos: XGBoost 539 UF, Random Forest 567, Ridge 693 y mediana 1.838 (`results/comparacion_modelos.csv`). |
| Rango conformal del 80 % en vez de ±MAE | Responde mejor la pregunta del comprador ("¿entre qué valores debería estar?") y está calibrado en la prueba. |
| Usar la v2 del modelo de precios en vez de la v1 | En la v1, 37 avisos de prueba tenían su republicación en desarrollo (fuga), y el MAE de prueba salía optimista. |
| Detector: YOLO11s preentrenado | Parte de pesos ya entrenados, lo que conviene con datasets pequeños, y corre en CPU, como la app por defecto. |
| División del dataset del detector por grupos con *perceptual hashing* | Las fotos casi iguales (distancia de Hamming ≤ 6) quedan en el mismo conjunto: sin fugas entre entrenamiento y test. |
| Reentrenar con 200 fotos sanas de avisos como fondo | En fotos reales, con umbral 0,25, las falsas alarmas en fotos sanas bajaron del 73 % al 4 %. Con el umbral 0,15 que usa la app, el modelo con fondos las tiene en el 7 % (el original, en el 82 %). |
| Reentrenar además con 26 fotos de cerámica | En fotos reales detecta algo en el 64 % de las fotos con daño, contra 51 % sin ellas, aunque baja en el test original (mAP50 0,623 contra 0,661). Se prefirió el desempeño en fotos reales. |
| Umbral de confianza 0,15 | El modelo con fondos detecta menos con el mismo umbral. Con 0,15 recupera detecciones (51 % de las fotos con daño, antes de sumar cerámica) con 7 % de falsas alarmas en fotos sanas. |
| Costos: partidas MINVU DS27 Biobío 2026 × cantidad por severidad × zona × 1,25 × 1,19 | Precios oficiales de la región. 1,25 = gastos generales y utilidades (tope de la resolución); 1,19 = IVA. La severidad sale del tamaño de la falla en la foto. |
| Las fachadas no se descuentan | Son un bien común: la reparación la paga la comunidad, no solo el comprador. Se muestran aparte. |
| Veredicto con el rango del 80 % | Con ±10 %, la v2 marcaba como "fuera" al 48 % de los avisos normales de la prueba; con el rango del 80 %, al 21 %. ±10 % queda solo como respaldo cuando no hay rango. |

## 7. Resultados

### Modelo de precios (v2)

Prueba con 445 avisos y 309 inmuebles que el modelo no vio:

| Métrica | XGBoost v2 | Línea base (mediana) |
|---|---:|---:|
| MAE | **513 UF** (IC 95 %: 449–584) | 1.881 UF |
| RMSE | 791 UF | 3.251 UF |
| R² | 0,935 | −0,09 |
| Error relativo mediano | 9,5 % | 35,8 % |
| MAE en validación cruzada por grupos (5 pliegues) | 539 ± 62 UF | 1.838 ± 174 UF |

- El XGBoost reduce el MAE de la mediana en un **73 %**.
- El **rango del 80 %** (estimación −18 % a +20 %) cubre el **79,3 %** de los precios de la prueba.
- **Comparación con la v1:** el MAE de prueba de la v1 (548 UF) no es comparable con el de la v2, porque al cambiar los grupos cambia el sorteo de la prueba. La comparación justa es la validación cruzada de cada versión: 507 → 539 UF. Sube porque la v1 "recordaba" las republicaciones que tenía en desarrollo. Detalle en `modelo-precios-departamentos-v2/results/comparacion_v1_v2.csv`.

### Detector de fallas

YOLO11s, 11 clases, test de 316 fotos que el modelo no vio:

| Modelo | Precisión | Recall | mAP50 | mAP50-95 |
|---|---:|---:|---:|---:|
| Base (notebook) | 0,656 | 0,632 | 0,652 | 0,380 |
| + 200 fotos sanas de fondo | 0,659 | 0,639 | 0,661 | 0,371 |
| + fondos + 26 fotos de cerámica (**el de la app**) | 0,557 | 0,688 | 0,623 | 0,369 |

- **Matriz de confusión** del modelo de la app con umbral 0,15: de 708 daños reales, el 75 % se detecta con la clase correcta, el 4 % con otra clase y el 22 % no se detecta ([detalle](docs/resultados/5_matriz_confusion.md)).
- **Validación cruzada de 5 pliegues:** agregar fondos y cerámica no cambia de forma significativa el mAP50 en paredes (−0,017, EE 0,011), y la mejora en cerámica no es concluyente ([detalle](docs/resultados/4_validacion_cruzada_ceramica.md)).
- **Fotos reales de avisos** (umbral 0,15): detecta algún daño en el 64 % de las fotos con daño y da falsas alarmas en el 8 % de las fotos sanas.

Todos los resultados intermedios del detector están en [`docs/resultados/`](docs/resultados/).

## 8. Riesgos de datos y limitaciones

| Riesgo | Cómo se maneja |
|---|---|
| **Licencia:** Portal Inmobiliario prohíbe reproducir su contenido | Uso solo académico. El repositorio debe mantenerse privado mientras incluya `data/raw/`. |
| **Privacidad:** los avisos traen direcciones y coordenadas | No se publican fuera del curso. Las fotos de los avisos que se usaron para validar el detector no se suben al repositorio. |
| **Sesgo por comuna:** pocos avisos en Coronel, Penco y Tomé | El modelo advierte cuando la comuna tiene menos de 30 avisos de entrenamiento, y la app lo muestra. En la prueba, el rango del 80 % cubre solo el 53 % en Tomé y el 64 % en Talcahuano (`results/errores_prueba_por_comuna.csv`). |
| **Sesgo por precio:** el modelo subestima los departamentos más caros | En el tramo de más de 5.500 UF de la prueba, el error relativo mediano es 11,7 % y el residuo medio, −390 UF (`results/errores_prueba_por_rango.csv`). El modelo advierte cuando la estimación supera 7.900 UF. |
| **Datos que envejecen:** precios de noviembre de 2026 y UF de la fecha de extracción | Repetir el pipeline cada cierto tiempo (sección 9). |
| **Mal uso del veredicto** | La página dice que todo es referencial y que no reemplaza una inspección profesional ni una tasación. |
| **Cantidades de reparación** | Son supuestos del proyecto (una foto cubre unos 6 m² de muro); están en `app/costos_reparacion.json` para revisarlas. |
| **Errores del detector** | Falla más con moho, humedad y pintura en fotos reales. Filtración/humedad, grieta en cerámica y pintura descascarada se marcan como poco confiables (`models/detector_fallas.json`). Se recomienda sacar fotos cercanas del muro. |
| **Doble cobro** | Si la misma falla aparece en dos fotos, se cobra dos veces. |
| **Supuesto del descuento** | Restar todo el costo de reparación supone que el modelo estima un departamento en buen estado; el estado de conservación no está en los datos. |

## 9. Cómo mantener el pipeline

Conviene repetirlo **cada trimestre**, o antes si el mercado cambia mucho:

1. **Scraping:** volver a correr `notebooks/01_scraping_biobio.ipynb` (o `src/scraper_portalinmobiliario.py`). La UF se toma sola del día de extracción.
2. **Auditoría:** `python src/auditar_dataset.py` y revisar `docs/auditoria_datos.md`.
3. **Modelo:** copiar los CSV nuevos a `modelo-precios-departamentos-v2/data/raw/` y volver a ejecutar `notebooks/02_estimacion_precio_departamentos.ipynb` de la v2.
4. **Verificación:** `python modelo-precios-departamentos-v2/tests/verificar_modelo.py` debe pasar las 7 comprobaciones.
5. **Publicar el modelo:** dejar el nuevo `modelo_precio_uf_produccion.joblib` en `modelo-precios-departamentos-v2/models/`. La app lo carga sola al iniciar. Si se entrenó en Linux o macOS y la app corre en Windows, correr `python modelo-precios-departamentos-v2/reparar_modelo.py` para regenerar los `*_reparado.joblib`.

**Qué actualizar a mano:** las fechas de extracción en este README y en `data/README.md`, y la tabla MINVU de costos cuando salga la resolución del año siguiente (`app/costos_reparacion.json`).

## 10. Estructura del repositorio y cómo ejecutar

```
├── app/                          # aplicación web (Flask)
│   ├── servidor.py               # API: precio, detección, medidas, costos y veredicto
│   ├── static/index.html         # página
│   ├── costos_reparacion.json    # partidas MINVU DS27 Biobío 2026 por falla y severidad
│   └── README.md
├── data/
│   ├── raw/                      # datos extraídos, sin modificar
│   └── README.md                 # diccionario de datos
├── docs/
│   ├── scraper.md                # guía del scraper
│   ├── auditoria_datos.md        # auditoría del dataset
│   ├── detector_fallas.md        # cómo usar el detector
│   ├── fundamentacion_recortes.md  # análisis por recortes (SAHI) y bibliografía
│   └── resultados/               # validación externa, reentrenamientos, validación cruzada y matriz de confusión
├── modelo-precios-departamentos-v2/  # modelo de precios oficial (el que usa la app)
│   ├── notebooks/02_estimacion_precio_departamentos.ipynb
│   ├── src/precio_departamentos.py   # limpieza, grupos, predictores e inferencia
│   ├── models/                   # modelo evaluado, de producción y sus versiones para Windows
│   ├── results/                  # métricas, comparación de modelos, errores por comuna y por tramo
│   ├── tests/verificar_modelo.py
│   └── reparar_modelo.py         # adapta los .joblib para Windows
├── modelo-precios-departamentos/ # v1, se conserva como referencia
├── models/
│   ├── detector_fallas.pt        # pesos del YOLO11s vigente (19 MB)
│   └── detector_fallas.json      # clases, métricas e historial de versiones
├── notebooks/
│   ├── 01_scraping_biobio.ipynb
│   └── 02_deteccion_defectos_yolo11.ipynb  # EDA, entrenamiento, validación cruzada y test del detector
├── src/
│   ├── scraper_portalinmobiliario.py
│   ├── auditar_dataset.py
│   ├── detector_fallas.py        # detectar daños en una foto desde otro código
│   └── deteccion/                # entrenamiento y validación del detector
├── requirements.txt
└── README.md
```

### Ejecutar la app

```powershell
pip install -r requirements.txt
python app/servidor.py
```

Abrir <http://127.0.0.1:5000>. Opciones:

- GPU: `$env:DISPOSITIVO = "0"` antes de correrla.
- Desde un celular en el mismo Wi-Fi: `$env:CELULAR = "1"` antes de correrla. La consola muestra la dirección que hay que abrir en el celular.

Detalle en [`app/README.md`](app/README.md).

### Reproducir el modelo de precios

```powershell
cd modelo-precios-departamentos-v2
pip install -r requirements.txt
jupyter nbconvert --to notebook --execute --inplace notebooks/02_estimacion_precio_departamentos.ipynb
python tests/verificar_modelo.py
```

Toma unos 6 minutos en un equipo de 2 núcleos (semilla 42). No consulta el portal ni modifica `data/raw/`.

### Volver a extraer los datos

```powershell
pip install -r requirements.txt
python -m playwright install chromium
```

Luego abrir `notebooks/01_scraping_biobio.ipynb` y ejecutar las celdas en orden.

Las fotos de avisos, de internet y de cerámica, y el dataset YOLO, no están en el repositorio. Los scripts de `src/deteccion/` los buscan en una carpeta de trabajo local (ver `src/deteccion/rutas.py`).

## 11. Cambios respecto del primer avance

El primer avance se presentó el 8-10-2026. Cambios principales desde entonces:

| Primer avance | Entrega final |
|---|---|
| Datos de King County (EE. UU.) para preparar el método | Datos propios de Portal Inmobiliario, Biobío (2.386 fichas) |
| Detector con 8 clases | Detector con 11 clases y 2 datasets (Wall Defects + Building defect on walls), reentrenado con fotos de fondo y de cerámica |
| Panel de consulta | App web Flask: precio con rango, fallas, costos MINVU y veredicto |

## 12. Historial de versiones

| Fecha | Hito |
|---|---|
| 06-10-2026 | Creación del repositorio |
| 08-10-2026 | Primer avance (presentación) |
| 23-11-2026 | Estructura del proyecto, scraper de Portal Inmobiliario y notebook del Biobío |
| 25-11-2026 | Primeros CSV crudos del Biobío (2.185 avisos y 406 fichas) |
| 26-11-2026 | Fichas completas para todo el índice (2.386 departamentos) y auditoría del dataset |
| 28-11-2026 | Modelo de precios v1 |
| 02-12-2026 | Detector reentrenado (fondos y cerámica), validación cruzada, matriz de confusión y app de precio justo con el modelo v1 |
| 03-12-2026 | Modelo de precios v2 y conexión con la app; arreglos de la app (XGBoost v2 con superficie, veredicto con rango del 80 %, avisos de seguridad) y README final |

## 13. Uso de los datos y forma de trabajo

**Uso de los datos:** Portal Inmobiliario prohíbe reproducir su contenido. Los datos se usan solo con fines académicos en este curso, y el repositorio debe mantenerse **privado** mientras incluya `data/raw/`.

**Forma de trabajo:**

- `main` es la versión estable. Los cambios se hacen en ramas (`feat/...`, `fix/...`, `docs/...`) y se integran a `main` con un Pull Request.
- Mensajes de commit con el formato `tipo(alcance): qué se hizo`, por ejemplo `feat(scraping): ...`, `fix: ...`, `docs: ...`, `data: ...`.
- Las tareas se registran como issues en GitHub y se cierran indicando el commit o la rama que las resolvió.

## 14. Declaración de uso de IA

En este proyecto se usaron herramientas de inteligencia artificial generativa de dos formas:

- **Asistente de código:** para escribir, depurar y documentar código (scraper, scripts de entrenamiento y validación, app y README). El equipo revisó y probó el código antes de incorporarlo.
- **Sistema multiagente para buscar fotos:** para encontrar de forma más sencilla fotos de fallas en internet (cerámica y otras clases), que se usaron para validar y reentrenar el detector. Las fotos encontradas se revisaron antes de usarlas, y las que no servían se descartaron.

Todas las decisiones metodológicas las tomó el equipo: la pregunta y el alcance, las fuentes de datos, las reglas de limpieza, la partición por grupos de inmueble, la elección y evaluación de los modelos, los umbrales, los supuestos de costos y el criterio del veredicto. La IA no tomó decisiones sobre el método ni sobre la interpretación de los resultados.
