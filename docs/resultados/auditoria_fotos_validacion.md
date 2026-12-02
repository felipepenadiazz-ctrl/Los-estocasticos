# Auditoría final (Opus)

Fecha: 2026-11-30. Hecha según la sección "Auditoría final (Opus)" de `INSTRUCCIONES.md`. La carpeta errónea `C:\c\Users\...` no se tocó ni se contó.

Archivos:

- `datos/fotos_internet/fuentes.csv`: une los 8 `fuentes_buscador_*.csv` (95 filas). Agrega las columnas `ancho`, `alto`, `md5`, `archivo_original`, `obs_licencia` y `auditoria`. `archivo` es la ruta actual: las rechazadas quedan en `rechazadas/<clase>/` y las reclasificadas en su nueva carpeta, con el nombre cambiado.
- `datos/fotos_validacion/verificacion.csv`: une los 10 `verificacion_grupo_*.csv` (834 filas, sin repetidas ni faltantes contra las fotos que hay en disco). Agrega `grupo`, `muestra` (`si_dudoso`, `no_azar` o vacío), `auditoria`, `tiene_falla_final` y `clases_final`. En las filas con comas sin comillas dentro de `nota`, se tomaron los 4 primeros campos y el resto se juntó como nota.
- Las fotos se revisaron una por una con la herramienta Read, en copias reducidas a 640 px (internet) o 800 px (avisos). Todas las lecturas trajeron la imagen, así que no quedó ninguna `sin_revisar` dentro de lo auditado.

## 1. Fotos de internet

### Aceptadas por clase (meta ~18 por clase, ~200 en total)

| Clase | Antes | Aceptadas | Falta para 18 |
|---|---:|---:|---:|
| grieta | 12 | 9 | 9 |
| delaminacion | 15 | 9 | 9 |
| armadura_expuesta | 4 | 5 | 13 |
| mancha_oxido | 4 | 4 | 14 |
| desconchado | 9 | 8 | 10 |
| grieta_ceramica | 2 | 2 | 16 |
| despegue_ceramica | 0 | 0 | 18 |
| perdida_ceramica | 1 | 1 | 17 |
| moho | 16 | 15 | 3 |
| pintura_descascarada | 17 | 12 | 6 |
| filtracion_humedad | 15 | 10 | 8 |
| **Total** | **95 (+4 de Commons)** | **75** | |

"Antes" es lo que anotaron los buscadores. "Aceptadas" ya incluye las 6 fotos reclasificadas:

- `grieta_commons_01` → `armadura_expuesta_commons_01`: lo dominante es hormigón saltado con la barra oxidada a la vista.
- `grieta_flickr_03` → `pintura_descascarada_flickr_03`: es craquelado de la pintura, no una grieta del muro.
- `delaminacion_openverse_b8_04` y `_b8_06` → `desconchado`: el revoque ya cayó y deja a la vista el ladrillo o el adobe.
- `delaminacion_openverse_b8_05` → `grieta`: no hay láminas, solo una grieta fina en la fachada.
- `filtracion_humedad_b5_04` → `moho_b5_04`: el cielo entero está cubierto de moho.

La clase anterior quedó en `clase_secundaria`.

### Rechazadas (23 de los buscadores + 1 de Commons, movidas a `rechazadas/<clase>/`)

| Motivo | N | Fotos |
|---|---:|---|
| Duplicado exacto (misma `url_imagen` y mismo md5) | 2 | `delaminacion_flickr_02` (queda `pintura_descascarada_flickr_10`), `pintura_descascarada_flickr_32` (queda `delaminacion_flickr_09`) |
| Casi duplicado (misma escena) | 2 | `moho_flickr_29` (≈ `_28`), `moho_flickr_32` (≈ `_05`) |
| No es una falla: barras de espera de una obra en curso (Sagrada Familia) | 2 | `armadura_expuesta_flickr_b6_01`, `_b6_02` |
| No es un edificio (probable puente o calzada, OregonDOT) | 1 | `armadura_expuesta_flickr_01` |
| Textura de primer plano sin contexto y con clase dudosa o confusa | 7 | `delaminacion_flickr_08`, `desconchado_flickr_02`, `_07`, `pintura_descascarada_flickr_04`, `_13`, `_14`, `grieta_openverse_b8_01` |
| Textura editada o digital (filtro y viñeta) | 1 | `grieta_openverse_b8_03` |
| La falla no se ve o casi no se ve | 5 | `filtracion_humedad_b5_02` (solo un balde en el piso), `_b5_05`, `_b5_08` (aureolas casi invisibles), `desconchado_flickr_09` (sobreexpuesta), `pintura_descascarada_flickr_41` (fachada lejana) |
| Obra o remodelación, no una falla | 3 | `delaminacion_flickr_06` (paneles retirados), `pintura_descascarada_flickr_39` (papel quitado a propósito), `filtracion_humedad_b5_15` (muro desmantelado) |

Decisiones sobre los problemas que ya se habían reportado:

- **(a) URL repetidas entre buscador_1 y buscador_4.** Se dejó una sola copia de cada una. `4949456347` queda en `pintura_descascarada`, porque es pintura que salta en escamas sobre ladrillo. `73185214` queda en `delaminacion`, porque son láminas grandes todavía pegadas en parte.
- **(b) Sagrada Familia.** No cumple la regla. Son barras de espera de pilares en una obra en curso, sin hormigón desprendido. Las 2 fotos se rechazaron.
- **(c) `interior_exterior = no_se` y primeros planos.** No basta para rechazar si la falla se ve clara y la superficie es sin duda un muro o un cielo. Se aceptaron con la anotación "primer plano sin contexto". Se rechazaron cuando además la clase era dudosa o la superficie podía no ser de un edificio. Dos casos límite se aceptaron con nota: un muro perimetral (`mancha_oxido_flickr_03`) y un muro de jardinera junto a una vivienda (`grieta_b5_03`).
- **(d) Licencias y autores.** Todas las licencias son libres: by, by-sa, cc0 y pdm. No se rechazó ninguna por licencia. En `obs_licencia` quedó anotado lo siguiente: 91 filas tienen la licencia sin versión, 35 tienen el autor anotado como ID de Flickr y 2 tienen autor "desconocido" (rawpixel cc0).

Otras observaciones:

- Hay series del mismo autor que no son independientes: el baño de `moho_flickr_09` y `_10`, la serie fechada "October 17th, 2012" (`moho_flickr_07`, `_12`, `_14`, `_28`, `_31`, todas con un papel que tapa parte de la foto) y la vivienda de `filtracion_humedad_b5_06`, `_07` y `moho_flickr_16`.
- La nota de `filtracion_humedad_b5_13` no coincide con la foto: es ladrillo con algas, no un muro de piedra sobre una chimenea.
- No se pudo usar `imagehash` porque no está instalado. Los duplicados se buscaron con md5, con un dHash propio de 64 bits y revisando las fotos a ojo.
- Ninguna foto mide menos de 400 px de lado.

### Clases que quedaron cortas

Todas quedaron bajo 18 salvo moho, que está cerca. Las más críticas:

- **despegue_ceramica**: 0 fotos.
- **perdida_ceramica**: 1 foto.
- **grieta_ceramica**: 2 fotos.
- **armadura_expuesta**: 5 fotos, 3 de ellas de Commons agregadas en esta auditoría.
- **mancha_oxido**: 4 fotos.

En total quedan 75 fotos de internet, muy lejos de la meta de ~200. Las clases de cerámica casi no tienen material con licencia libre en Openverse ni en Flickr. Commons las tiene, pero respondió 429 durante la búsqueda.

### Descargas opcionales de Commons (candidatas del informe de buscador_6)

Se hizo una sola petición por archivo: la API con `iiurlwidth=1280` y luego la miniatura, con 10 s entre peticiones y User-Agent `proyecto-curso-ml/1.0 (uso academico)`. Commons respondió 200 en las 8 peticiones, sin ningún 429. Las 4 imágenes se miraron con Read y quedaron registradas en `fuentes.csv` con `agente = auditoria_opus`.

| Archivo | Licencia | Resultado |
|---|---|---|
| `armadura_expuesta_commons_02.jpg` ("Concrete spall (interior of unit)", Ckwongb) | CC BY-SA 4.0 | Aceptada: cielo interior con malla oxidada a la vista |
| `armadura_expuesta_commons_03.jpg` ("Concrete spalling caused by oxide jacking at the Herbst Pavilion", Cullen328) | CC BY-SA 3.0 | Aceptada: fachada con armadura expuesta |
| `armadura_expuesta_commons_04.jpg` ("Funchal Carbonatation Rebar", TeWeBs) | CC BY-SA 4.0 | Aceptada como caso límite: elemento de hormigón bajo al exterior, sin edificio visible |
| `rechazadas/desconchado/desconchado_commons_10.jpg` ("Concrete Deterioration at Northwest Stair at Dorchester Heights", NPS) | Dominio público | Rechazada: escalera exterior de un parque o monumento, con la falla en las pisadas |


## 2. Verificación de avisos (834 fotos)

### Muestra auditada: 102 fotos

- Las 52 marcadas `si` (9) o `dudoso` (43).
- 50 marcadas `no`, elegidas al azar con semilla 2026: 32 de los grupos 1, 3 y 5 (sesión única larga) y 18 de los grupos 2 y 4 y sus restos.

| Lo que anotó el verificador | N | Confirmado | Corregido |
|---|---:|---|---|
| `si` | 9 | 7 siguen `si` | 2 pasan a `dudoso` |
| `dudoso` | 43 | 20 siguen `dudoso` | 19 pasan a `no` y 4 pasan a `si` |
| `no` (muestra al azar) | 50 | 49 siguen `no` | 1 pasa a `dudoso` |

Las 2 marcadas `si` que bajaron a `dudoso`:

- `MLC2150350973/16_bathroom`: solo se ve una marca donde estuvo un accesorio.
- `MLC4480178624/02_facade`: el chorro de agua sale del desagüe del balcón en un día de lluvia.

### Tasa de error de los verificadores en la muestra

- **Precisión de `si`**: 7 de 9 (78 %). Además, en 2 de las 7 confirmadas las clases estaban incompletas o mal puestas: en `MLC4439742578/10_bathroom` y `MLC4443898750/13_bathroom` faltaba `perdida_ceramica`, y en la segunda `desconchado` no correspondía.
- **`dudoso`**: el 44 % (19 de 43) eran claramente `no`. Los errores típicos fueron cables tomados por grietas, cambios de piso, azulejos decorados, parches de pintura de prueba, suciedad y óxido en baranda o radiador (no en muro). Otro 9 % (4 de 43) sí tenía falla.
- **Falsos negativos en `no`**: 0 de 50 eran falla segura y 1 de 50 (2 %) pasa a dudosa (`MLC4583213466/12_laundry_room`, mancha tenue en el cielo). Por grupo, 31 de 32 aciertos en los grupos 1, 3 y 5 y 18 de 18 en los grupos 2 y 4.
- **Total sobre las 102**: el veredicto de la auditoría (`si`, `no` o `dudoso`) difiere en 26 filas (25 %). Casi todo el error está en las `dudoso`. En las `no`, el error es del 2 %.
- **Notas que no describen la foto**, señal de que no se miró. Hay 2 en la muestra:
  - `MLC4483110262/20_other` (grupo 2): la nota dice "escalera con parche junto a ventana" y la foto es un pasillo.
  - `MLC1975371139/20_other` (grupo 3): la nota dice "jardín y acceso" y la foto es un dormitorio vacío.
  En ambas el veredicto final igual es `no`. El caso del grupo 2 cuadra con lo que admitieron sus verificadores. El del grupo 3 muestra que la sesión larga también tuvo descuidos.

### Resultado final con las correcciones (`tiene_falla_final`)

- **`si`: 11 fotos de 7 avisos.** Fallas por clase (una foto puede tener más de una):

| Clase | Fotos |
|---|---:|
| filtracion_humedad | 6 |
| pintura_descascarada | 4 |
| grieta | 3 |
| desconchado | 2 |
| moho | 2 |
| perdida_ceramica | 2 |
| delaminacion, armadura_expuesta, mancha_oxido, grieta_ceramica, despegue_ceramica | 0 |

- **`dudoso`: 23 fotos.** Por clase: filtracion_humedad 15, moho 3, desconchado 2, perdida_ceramica 2 y pintura_descascarada 2. Casi todas son manchas de fachada o cielo que pueden ser suciedad.
- **`no`: 800 fotos.** De ellas, 732 no se revisaron en la auditoría (fuera de la muestra; quedan con `auditoria = sin_revisar (fuera de la muestra)` y el veredicto del verificador).

Las 11 con falla: `MLC1777613055/06_kitchen` y `07_kitchen`, `MLC2231907097/11_terrace`, `MLC2377647275/03_kitchen`, `MLC2400608151/10_bedroom` y `20_other`, `MLC4439742578/01_facade` y `10_bathroom`, `MLC4443898750/13_bathroom`, `MLC4586193212/01_living_dining_room` y `11_bathroom`.

Conclusión: las fotos de avisos sirven poco para validar por clase. Hay muy pocas fallas visibles y ninguna de delaminacion, armadura_expuesta, mancha_oxido ni cerámica trizada o despegada. Sirven sobre todo para medir **falsos positivos** del modelo, porque 800 fotos no muestran fallas.

### Fotos que parecen render o IA

- **MLC4461412856** (01 y 15): coincido con el verificador. Ambas parecen imágenes generadas o retocadas con IA.
- **MLC2391218311/05_bedroom**: parece amoblado virtual o IA (formato cuadrado, acabado perfecto). En cambio, `09_other` del mismo aviso parece una foto real.
- **MLC4073522356** y **MLC4599773074**: las fotos que entraron en la muestra (076 a 079, 095 y 096 de la lista) parecen reales. No se revisaron las otras fotos de esos avisos, que pueden ser las que marcaron los verificadores.
- Hallazgos nuevos:
  - `MLC2400608151/10_bedroom` tiene el ícono de destello de Gemini en la esquina, así que fue editada con IA. Igual muestra una mancha de humedad en el cielo.
  - `MLC2282574461/10_bedroom` tiene una zona borrada o difuminada digitalmente.
  - `MLC4623172036/04_facade` tiene aspecto de realce por IA.

Recomendación: excluir de la validación las fotos con aspecto de render o IA, o marcarlas aparte.
