# Auditoría de las fotos de cerámica (internet)

Fecha: 2026-12-02. Los 10 buscadores anotaron **74 fotos**. Se revisaron todas a ojo, en hojas de contacto, y se buscaron duplicados de dos formas: por md5 y por un dHash de 64 bits (distancia ≤ 6).

## Resultado

| Clase | Aceptadas | Vereda o exterior | Piso o muro interior |
|---|---:|---:|---:|
| grieta_ceramica | 23 | 12 | 11 |
| perdida_ceramica | 13 | 4 | 9 |
| despegue_ceramica | 2 | 1 | 1 |
| **Total** | **38** | 17 | 21 |

- La meta era unas 200 fotos y se logró el 19 %.
- Las licencias son CC BY, BY-SA, BY-NC, BY-NC-SA, Pexels y Pixabay. Ninguna es ND.
- El detalle está en `fuentes.csv`: columna `auditoria` (`ok` o el motivo del rechazo) y columnas `md5`, `ancho` y `alto`.

## Rechazadas: 36, movidas a `rechazadas/`

| Motivo | N |
|---|---:|
| Duplicada, mismo archivo: varios agentes bajaron la misma foto de Openverse ("cracked tile", "tile crack" y la serie de Phillip Pessar) | 15 |
| Duplicada, casi igual (dHash) | 2 |
| Mosaico trencadís: el quiebre es el diseño, no una falla | 3 |
| Serie de letras de vereda casi repetidas (se dejaron 2 de 6) | 4 |
| No se ve que sea una palmeta (superficie sin juntas, primer plano sin contexto, tapa de piedra, placa de número) | 4 |
| Obra o demolición, no falla | 3 |
| La falla no se ve, o no es cerámica (adoquines de hormigón, hoyo con basura) | 4 |
| Collage | 1 |

Reclasificada: `grieta_ceramica_buscador_1_13` pasó a `despegue_ceramica` (archivo `despegue_ceramica_buscador_1_13r.jpg`). Muestra un piso en espiga con palmetas levantadas.

## Observaciones

- **Despegue casi no existe con licencia libre.** Los buscadores 7 y 8 revisaron Openverse y Commons en 6 idiomas y encontraron 1 foto. Para esta clase hacen falta fotos propias o un dataset etiquetado (ver `../datasets_ceramica/`).
- **Hay muchas veredas.** De las 23 grietas, 10 son baldosas de vereda. Se aceptaron porque el usuario dio veredas como ejemplo, pero al entrenar conviene revisar que el modelo no aprenda "vereda = grieta".
- **Wikimedia Commons respondió 429** a varios agentes que lo usaban al mismo tiempo. No se esquivó: se pasó a Openverse con `source=flickr`.
- Para la próxima vez: repartir las búsquedas por **fuente y término exacto**. Con clases compartidas, los agentes repitieron las mismas consultas y bajaron las mismas fotos (17 duplicadas).
