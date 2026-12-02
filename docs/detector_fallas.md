# Detector de fallas: cómo usarlo en la aplicación

Modelo YOLO11s que encuentra daños en fotos de muros y pisos. Recibe una foto y devuelve qué daños hay, con qué confianza y dónde están.

- **Pesos:** `models/detector_fallas.pt` (19 MB). Clases y métricas: `models/detector_fallas.json`.
- **Código:** `src/detector_fallas.py`.
- **Entrenamiento:** notebook `deteccion_defectos_yolo11.ipynb` (experimento `fusion_preentrenado`, datasets Wall Defects + Building defect on walls de Roboflow, CC BY 4.0), reentrenado con 200 fotos sanas de avisos como fondo (`src/deteccion/entrenar_con_fondos.py`) y 26 fotos de cerámica de internet (`src/deteccion/entrenar_con_ceramica.py`). Historia completa en `docs/resultados/`.

## Instalación

```bash
pip install -r requirements.txt
```

Funciona sin GPU: en CPU tarda alrededor de 0,6 s por foto.

## Uso

```python
from src.detector_fallas import analizar, resumir

danos, foto_anotada = analizar("foto.jpg")   # también acepta bytes, PIL.Image o array
for fila in resumir(danos):
    print(fila["nombre"], fila["detecciones"], fila["confianza_max"])
```

En Streamlit (ejecutar `streamlit run` desde la raíz del repositorio):

```python
import streamlit as st
from src.detector_fallas import analizar, resumir

foto = st.file_uploader("Foto del departamento", type=["jpg", "jpeg", "png"])
if foto:
    danos, anotada = analizar(foto.getvalue())
    st.image(anotada)
    st.table(resumir(danos))
```

Prueba rápida desde la terminal: `python -m src.detector_fallas ruta/a/foto.jpg`.

## Qué devuelve

`analizar()` devuelve `(danos, foto_anotada)`; `detectar()` devuelve solo `danos`. Cada daño es un diccionario:

| Campo | Ejemplo | Significado |
|---|---|---|
| `clase` | `"grieta"` | nombre interno (usar este para buscar costos) |
| `nombre` | `"Grieta"` | nombre para mostrar |
| `confianza` | `0.655` | 0 a 1; por defecto se descartan las menores a 0,25 |
| `caja_xyxy` | `[317.7, 0.0, 375.2, 516.7]` | caja en píxeles de la foto |
| `area_foto` | `0.0725` | fracción de la foto que cubre la caja (orientativa, **no son m²**) |
| `poco_confiable` | `False` | `True` para clases con pocos datos de entrenamiento |

`resumir(danos)` agrupa por tipo: `clase`, `nombre`, `detecciones`, `confianza_max`, `poco_confiable`.

## Clases

`grieta`, `delaminacion`, `armadura_expuesta`, `mancha_oxido`, `desconchado`, `grieta_ceramica`, `despegue_ceramica`, `perdida_ceramica`, `moho`, `pintura_descascarada`, `filtracion_humedad`.

## Cómo conectarlo al descuento por reparaciones

El modelo dice **qué** daño hay, no **cuánto**. Flujo sugerido:

1. El usuario sube una o más fotos; se juntan los `resumir()` de todas.
2. Por cada tipo de daño detectado, la app pide la extensión (m² o metros lineales), con la opción de corregir o quitar detecciones equivocadas.
3. Costo = extensión × costo unitario de reparación de esa clase (tabla que define el equipo, usando `clase` como llave).
4. Precio ajustado = precio estimado − suma de costos.

## Limitaciones

- mAP50 en test: 0,623 (modelo original: 0,652). Mejores clases: armadura expuesta (AP50 0,95), cerámica despegada (0,93) y moho (0,84). Más débiles: filtración/humedad (0,14), grieta en cerámica (0,43) y pintura descascarada (0,48). Por eso se marcan como `poco_confiable`.
- Con fotos reales de departamentos (umbral 0,15): detecta alguna falla en el 64 % de las fotos dañadas, acierta la clase en el 26 % e inventa fallas en el 8 % de las sanas.
- Las fotos de entrenamiento son de muros de otros países (mucho hormigón y cerámica de fachada); puede fallar más en interiores de departamentos chilenos.
- No estima la extensión real del daño.
