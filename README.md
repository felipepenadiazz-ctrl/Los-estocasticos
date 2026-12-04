# Los Estocásticos — Precio justo de departamentos

Proyecto del curso **Machine Learning y Business Intelligence**.

## Problema

Quien busca comprar un departamento usado no tiene una forma simple de saber si el precio publicado es razonable para lo que ofrece, ni cuánto le costaría reparar los problemas que encuentra en la visita.

## Pregunta

¿Se puede estimar el precio de mercado de un departamento a partir de sus características (superficie, dormitorios, baños, piso, orientación, ubicación y equipamiento) y usar esa estimación para decir si un aviso está bajo, dentro o sobre un precio justo?

## Solución propuesta

Una aplicación donde la persona ingresa las características de un departamento y obtiene:

1. **Precio estimado** con un modelo de machine learning entrenado con avisos reales, comparado con el precio pedido.
2. **Descuento por reparaciones:** un modelo de detección de objetos identifica fallas en fotos del departamento (grietas, humedad, moho, pintura dañada, etc.), estima el costo de repararlas y lo descuenta del precio estimado.

## Etapas

| Etapa | Estado |
|---|---|
| 1. Extracción de datos (scraping) — Región del Biobío | Listo: 2.386 fichas (`data/raw/`) |
| 2. Limpieza y análisis exploratorio | Listo: reglas por campo y fila ([auditoría](docs/auditoria_datos.md)) |
| 3. Modelo de predicción de precios | Listo: XGBoost, Gran Concepción. v2 en [`modelo-precios-departamentos-v2/`](modelo-precios-departamentos-v2/README.md) (la que usa la app); v1 en [`modelo-precios-departamentos/`](modelo-precios-departamentos/README.md) |
| 4. Modelo de detección de fallas | Listo: `src/detector_fallas.py` ([guía](docs/detector_fallas.md)); validado con fotos reales, reentrenado dos veces y con validación cruzada ([resultados](docs/resultados/)) |
| 5. Prototipo de la aplicación (MVP) | Listo: `app/` (fallas, costo de reparación MINVU, medidas en metros y precio justo) |
| 6. Ampliar los datos al resto de Chile | Pendiente |

## Datos

- **Fuente:** avisos de departamentos usados en venta publicados en [Portal Inmobiliario](https://www.portalinmobiliario.com).
- **Alcance actual:** Región del Biobío, 9 comunas (Concepción, San Pedro de la Paz, Chiguayante, Los Ángeles, Talcahuano, Hualpén, Tomé, Penco y Coronel).
- **Tamaño:** 2.386 fichas de departamentos extraídas en noviembre de 2026; el modelo de precios usa las 2.203 del Gran Concepción.
- **Variables:** precio (en UF), superficies, dormitorios, baños, piso, orientación, antigüedad, gastos comunes, servicios, equipamiento, seguridad, ambientes, dirección, comuna y coordenadas. El detalle está en [`data/README.md`](data/README.md).

## Extracción y transformación (ETL)

**Extracción** (`src/scraper_portalinmobiliario.py`, detalle en [`docs/scraper.md`](docs/scraper.md)):

1. Recorre los resultados de búsqueda de cada comuna y guarda el link de cada aviso. Se busca por comuna porque el sitio muestra como máximo 42 páginas (~2.016 avisos) por búsqueda.
2. Entra a la ficha de cada aviso y lee todas sus tablas de características, el recuadro de destacados y las coordenadas del mapa.
3. Respeta `robots.txt`, deja de 3 a 7 segundos entre páginas y no descarga imágenes.

**Transformación:**

- Precios en pesos convertidos a UF con el valor del día de extracción (fuente: mindicador.cl).
- Características Sí/No convertidas a 1/0, y vacías cuando el aviso no las informa.
- Orientación: el código del sitio (N, S, O = Oriente, P = Poniente y combinaciones como `NOSP`) se traduce y se separa en cuatro variables 0/1 (norte, sur, oriente, poniente).
- Comuna y barrio obtenidos desde el texto de ubicación del aviso.
- Características poco frecuentes guardadas en una columna JSON (`otras_caracteristicas`).

**Carga:** CSV en `data/raw/`, escrito de forma incremental (se puede detener y retomar).

**Supuestos y limitaciones:**

- Son precios **publicados** (lo que pide el vendedor), no precios de venta efectivos.
- Los avisos los escriben corredores y particulares: hay errores de tipeo que se deben limpiar (por ejemplo, gastos comunes iguales al precio o superficies imposibles).
- Un mismo departamento puede estar publicado por varios corredores.
- Se excluyen los proyectos nuevos, porque publican rangos de precio y no un departamento específico.
- Los datos corresponden a la fecha de extracción (`fecha_scraping`).
- Los avisos destacados pueden ser de otra comuna; `comuna` dice la del aviso y `comuna_busqueda` la buscada.

## Resultados principales

**Modelo de precios** (XGBoost sobre log(precio), prueba con 445 avisos que el modelo no vio, separados por inmueble):

| Métrica | XGBoost | Línea base (mediana) |
|---|---:|---:|
| R² | 0,856 | −0,08 |
| MAE | 548 UF | 1.818 UF |
| Error relativo mediano | 8,8 % | 32,1 % |
| MAE en validación cruzada (5 pliegues) | 507 ± 42 UF | 1.855 ± 152 UF |

**Detector de fallas** (YOLO11s, 11 clases, test de 316 fotos que el modelo no vio):

| Modelo | Precisión | Recall | mAP50 | mAP50-95 |
|---|---:|---:|---:|---:|
| Base (notebook) | 0,656 | 0,632 | 0,652 | 0,380 |
| + 200 fotos sanas de fondo | 0,659 | 0,639 | 0,661 | 0,371 |
| + fondos + 26 fotos de cerámica (**el de la app**) | 0,557 | 0,688 | 0,623 | 0,369 |

- Matriz de confusión del modelo de la app con su umbral (0,15): de 708 daños reales, el 75 % se detecta con la clase correcta, el 4 % con otra clase y el 22 % no se detecta ([detalle](docs/resultados/5_matriz_confusion.md)).
- Validación cruzada de 5 pliegues: agregar fondos y cerámica **no cambia de forma significativa** el mAP50 en paredes (−0,017, EE 0,011) y la mejora en cerámica no es concluyente ([detalle](docs/resultados/4_validacion_cruzada_ceramica.md)).
- Con fotos reales de avisos, a un umbral de 0,15, detecta algún daño en el 64 % de las fotos con daño, con 8 % de falsas alarmas en fotos sanas.

## Estructura del repositorio

```
├── app/                          # aplicación web (Flask)
│   ├── servidor.py               # API: detección, medidas, costos y precio justo
│   ├── static/index.html         # página
│   ├── costos_reparacion.json    # partidas MINVU DS27 Biobío 2026 por falla y severidad
│   └── README.md
├── data/
│   ├── raw/                      # datos extraídos, sin modificar
│   └── README.md                 # diccionario de datos
├── docs/
│   ├── scraper.md                # guía del scraper
│   ├── detector_fallas.md        # cómo usar el detector de fallas
│   ├── fundamentacion_recortes.md  # análisis por recortes (SAHI) y bibliografía
│   └── resultados/               # validación externa, reentrenamientos, validación cruzada y matriz de confusión
├── modelo-precios-departamentos/   # modelo de precios (XGBoost): notebook, src, resultados
│   ├── models/modelo_precio_uf_reconstruido.joblib  # respaldo de la app si falta la v2
│   └── reconstruir_modelo.py     # rehace el .joblib (el original no carga)
├── modelo-precios-departamentos-v2/  # modelo de precios v2: con rango del 80 % y modelo de producción
│   ├── models/modelo_precio_uf_produccion_reparado.joblib  # el que usa la app
│   └── reparar_modelo.py         # adapta los .joblib para Windows (los originales solo cargan en Linux o macOS)
├── models/
│   ├── detector_fallas.pt        # pesos del modelo YOLO11s vigente (19 MB)
│   └── detector_fallas.json      # clases, métricas e historial de versiones
├── notebooks/
│   ├── 01_scraping_biobio.ipynb
│   └── 02_deteccion_defectos_yolo11.ipynb  # EDA, entrenamiento, validación cruzada y test del detector
├── src/
│   ├── scraper_portalinmobiliario.py
│   ├── detector_fallas.py        # detectar daños en una foto (para usar desde otro código)
│   └── deteccion/                # entrenamiento y validación del detector
│       ├── rutas.py              # dónde están los datos locales y el dataset YOLO
│       ├── scraper_fotos.py      # fotos de avisos para validar (no se versionan)
│       ├── evaluar_validacion_externa.py  # mide el modelo con fotos reales, por imagen
│       ├── entrenar_con_fondos.py         # reentrena con fotos sanas como fondo
│       ├── etiquetar.py          # herramienta para dibujar cajas (formato YOLO)
│       ├── entrenar_con_ceramica.py       # reentrena con cerámica etiquetada y la compara
│       ├── validacion_cruzada_ceramica.py # 5 pliegues: base vs. fondos + cerámica
│       ├── matriz_confusion.py   # matriz de confusión del modelo de la app en el test
│       └── ver_detecciones.py    # galerías con las cajas reales y las del modelo
├── requirements.txt
└── README.md
```

## Cómo correr la aplicación

```powershell
pip install -r requirements.txt
python app/servidor.py
```

y abrir <http://127.0.0.1:5000>. Para usar la GPU: `$env:DISPOSITIVO = "0"` antes; para abrirla desde un celular en el mismo Wi-Fi: `$env:CELULAR = "1"`. Detalle en [`app/README.md`](app/README.md).

Las fotos (avisos, internet y cerámica) y el dataset YOLO no están en el repositorio: los scripts de `src/deteccion/` los buscan en una carpeta de trabajo local (ver `src/deteccion/rutas.py`).

## Cómo ejecutar

```bash
pip install -r requirements.txt
python -m playwright install chromium
```

Luego abre `notebooks/01_scraping_biobio.ipynb` en VS Code o Jupyter y ejecuta las celdas en orden.

## Uso de los datos

Portal Inmobiliario prohíbe reproducir su contenido. Los datos se usan solo con fines académicos en este curso y el repositorio debe mantenerse **privado** si incluye `data/raw/`.

## Forma de trabajo

- `main` es la versión estable. Los cambios se hacen en ramas (`feat/...`, `fix/...`, `docs/...`) y se integran a `main` con un Pull Request.
- Mensajes de commit con el formato `tipo(alcance): qué se hizo`, por ejemplo `feat(scraping): ...`, `fix: ...`, `docs: ...`, `data: ...`.
- Las tareas se registran como issues en GitHub y se cierran indicando el commit o la rama que las resolvió.
