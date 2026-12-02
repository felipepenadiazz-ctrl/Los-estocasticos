#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Descarga las fotos de los departamentos ANTIGUOS de la base (departamentos_biobio.csv)
para validar el detector de fallas con fotos reales de avisos.

Para cada aviso abre la galeria del sitio (/vis-modals/gallery/<id>), que trae todas
las fotos en alta resolucion junto con el ambiente de cada una (fachada, living, cocina,
dormitorio, banos...). Funciona tambien con avisos ya finalizados.

Las fotos quedan en datos/fotos_validacion/<id_aviso>/ y dos CSV:
  fotos.csv   una fila por foto (aviso, antiguedad, comuna, ambiente, interior/exterior, archivo)
  avisos.csv  una fila por aviso visitado (estado y cantidad de fotos); sirve para continuar

Ejemplos (terminal):
  python src/deteccion/scraper_fotos.py --max-avisos 3
  python src/deteccion/scraper_fotos.py --min-antiguedad 40 --ambientes interior

Ejemplo (Jupyter):
  import scraper_fotos as sf
  sf.main("--max-avisos 3")

Las fotos son de Portal Inmobiliario: usarlas solo para validar el modelo en el curso,
sin publicarlas ni subirlas al repositorio.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import random
import shlex
import sys
import threading
from datetime import datetime

import scraper_portalinmobiliario as sc

CARPETA_DEFECTO = os.path.join("datos", "fotos_validacion")
COLUMNAS_FOTOS = ["id_aviso", "antiguedad_anios", "comuna", "url_aviso", "n", "foto_id",
                  "ambiente", "ambiente_titulo", "tipo", "archivo", "url_foto", "fecha"]
COLUMNAS_AVISOS = ["id_aviso", "antiguedad_anios", "comuna", "estado", "n_fotos", "fecha"]

# Codigo de ambiente del sitio -> interior / exterior. Lo demas (OTHER, planos...) queda "otro".
INTERIOR = {"LIVING_DINING_ROOM", "LIVING_ROOM", "DINING_ROOM", "KITCHEN", "BEDROOM",
            "BATHROOM", "LAUNDRY", "LAUNDRY_ROOM", "HALL", "CLOSET", "STUDIO", "OFFICE"}
EXTERIOR = {"FACADE", "PARKING", "TERRACE", "BALCONY", "GARDEN", "POOL", "VIEW",
            "COMMON_AREAS", "AMENITIES", "YARD", "ROOF"}


def tipo_ambiente(codigo: str) -> str:
    codigo = (codigo or "").upper()
    if codigo in INTERIOR:
        return "interior"
    if codigo in EXTERIOR:
        return "exterior"
    return "otro"


def antiguedad_real(valor, anio_actual: int):
    """Algunos avisos ponen el ano de construccion en vez de los anos: se corrige."""
    try:
        a = float(valor)
    except (TypeError, ValueError):
        return None
    if 1850 <= a <= anio_actual:
        a = anio_actual - a
    return a if 0 <= a <= 150 else None


RENOVADO = ("renovad", "remodelad", "restaurad", "reciclad")


def es_renovado(titulo: str) -> bool:
    """Por el titulo: 'renovado', 'remodelado'... ('para remodelar' NO cuenta: ese tiene dano)."""
    t = sc.normalizar(titulo or "")
    return any(p in t for p in RENOVADO)


def avisos_antiguos(ruta_csv: str, min_ant: float, max_ant: float, sin_renovados: bool = False) -> list[dict]:
    anio = datetime.now().year
    filas = []
    for f in sc.leer_csv(ruta_csv):
        a = antiguedad_real(f.get("antiguedad_anios"), anio)
        if sin_renovados and es_renovado(f.get("titulo")):
            continue
        if a is not None and min_ant <= a <= max_ant and f.get("id_aviso"):
            filas.append({"id_aviso": f["id_aviso"], "url": f.get("url", ""),
                          "comuna": f.get("comuna", ""), "antiguedad_anios": int(a)})
    return sorted(filas, key=lambda f: -f["antiguedad_anios"])  # los mas viejos primero


def url_galeria(id_aviso: str) -> str:
    return f"{sc.BASE}/vis-modals/gallery/{id_aviso.replace('-', '')}?parent_origin={sc.BASE}"


def parsear_galeria(html: str) -> list[dict]:
    """Fotos de la galeria: [{foto_id, ambiente, ambiente_titulo, url}] en el orden del sitio."""
    marca = '"initialState":'
    i = html.find(marca)
    if i < 0:
        return []
    try:
        estado, _ = json.JSONDecoder().raw_decode(html, i + len(marca))
    except ValueError:
        return []
    fotos = []
    for comp in estado.get("components", []):
        for tab in (comp.get("data") or {}).get("tabs", []):
            if tab.get("id") != "pictures":
                continue  # videos, tour virtual, planos
            for grupo in tab.get("multimedia", []):
                for el in grupo.get("elements", []):
                    url = el.get("src_high") or el.get("src")
                    if el.get("id") and url:
                        fotos.append({
                            "foto_id": el["id"],
                            "ambiente": el.get("space") or grupo.get("space") or "",
                            "ambiente_titulo": el.get("title") or grupo.get("title") or "",
                            "url": url,
                        })
    vistos, unicas = set(), []
    for f in fotos:
        if f["foto_id"] not in vistos:
            vistos.add(f["foto_id"])
            unicas.append(f)
    return unicas


def guardar_jpg(contenido: bytes, ruta: str):
    """Guarda como JPG (el sitio entrega WebP) para abrirlas en cualquier visor y en YOLO."""
    try:
        from PIL import Image
        Image.open(io.BytesIO(contenido)).convert("RGB").save(ruta, "JPEG", quality=92)
    except Exception:
        with open(os.path.splitext(ruta)[0] + ".webp", "wb") as fh:
            fh.write(contenido)


def anexar(ruta: str, columnas: list[str], fila: dict):
    nuevo = not os.path.exists(ruta)
    with open(ruta, "a", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=columnas)
        if nuevo:
            w.writeheader()
        w.writerow(fila)


def parse_args(argv=None):
    p = argparse.ArgumentParser(prog="scraper_fotos",
                                description="Fotos de departamentos antiguos para validar el detector de fallas")
    p.add_argument("--entrada", default="departamentos_biobio.csv", help="CSV con los avisos (id_aviso, url, antiguedad_anios)")
    p.add_argument("--salida", default=CARPETA_DEFECTO, help="Carpeta donde se guardan las fotos")
    p.add_argument("--min-antiguedad", type=float, default=30, help="Anos minimos del edificio (por defecto 30)")
    p.add_argument("--max-antiguedad", type=float, default=150)
    p.add_argument("--ambientes", choices=["todos", "interior", "exterior"], default="todos",
                   help="Que fotos bajar segun el ambiente que marca el sitio")
    p.add_argument("--sin-renovados", action="store_true",
                   help="Saltar avisos cuyo titulo dice renovado/remodelado (suelen tener fotos sin dano)")
    p.add_argument("--max-avisos", type=int, default=0, help="Maximo de avisos en esta corrida (0 = todos)")
    p.add_argument("--max-fotos", type=int, default=0, help="Maximo de fotos por aviso (0 = todas)")
    p.add_argument("--headless", action="store_true", help="No mostrar la ventana del navegador")
    p.add_argument("--pausa-min", type=float, default=3.0, help="Segundos minimos entre avisos")
    p.add_argument("--pausa-max", type=float, default=7.0, help="Segundos maximos entre avisos")
    return p.parse_args(argv)


def _ejecutar(args):
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        raise ImportError(sc.MSG_FALTA_PLAYWRIGHT) from None

    os.makedirs(args.salida, exist_ok=True)
    ruta_fotos = os.path.join(args.salida, "fotos.csv")
    ruta_avisos = os.path.join(args.salida, "avisos.csv")
    hechos = {f["id_aviso"] for f in sc.leer_csv(ruta_avisos) if f.get("estado") in ("ok", "sin_galeria")}

    avisos = avisos_antiguos(args.entrada, args.min_antiguedad, args.max_antiguedad, args.sin_renovados)
    pendientes = [a for a in avisos if a["id_aviso"] not in hechos]
    if args.max_avisos:
        pendientes = pendientes[:args.max_avisos]
    print(f"Avisos con {args.min_antiguedad:.0f} a {args.max_antiguedad:.0f} anos: {len(avisos)} | "
          f"ya descargados: {len(avisos) - len([a for a in avisos if a['id_aviso'] not in hechos])} | "
          f"en esta corrida: {len(pendientes)}")
    if not pendientes:
        return

    with sc._loop_compatible_windows():
        pw = sync_playwright().start()
    try:
        try:
            ctx = pw.chromium.launch_persistent_context(
                user_data_dir=".perfil_navegador", headless=args.headless, locale="es-CL",
                timezone_id="America/Santiago", viewport={"width": 1366, "height": 900})
        except Exception as e:
            if "Executable doesn't exist" in str(e) or "playwright install" in str(e):
                raise RuntimeError(sc.MSG_FALTA_CHROMIUM) from None
            raise
        _descargar(ctx, args, pendientes, ruta_fotos, ruta_avisos)
    finally:
        pw.stop()


def _descargar(ctx, args, pendientes, ruta_fotos, ruta_avisos):
    # La pagina de la galeria no necesita mostrar imagenes; las fotos se bajan aparte, una vez
    ctx.route("**/*", lambda route: route.abort()
              if route.request.resource_type in ("image", "media", "font") else route.continue_())
    page = ctx.pages[0] if ctx.pages else ctx.new_page()

    texto_robots = None
    try:
        r = ctx.request.get(sc.BASE + "/robots.txt", timeout=20000)
        texto_robots = r.text() if r.ok else None
    except Exception:
        pass
    robots = sc.Robots(texto_robots)
    if robots.crawl_delay and robots.crawl_delay > args.pausa_min:
        args.pausa_min, args.pausa_max = robots.crawl_delay, max(args.pausa_max, robots.crawl_delay * 1.5)
    nav = sc.Navegador(page, visible=not args.headless, pausa_min=args.pausa_min, pausa_max=args.pausa_max)

    total = 0
    try:
        for i, a in enumerate(pendientes, 1):
            if sc.DETENER.is_set():
                break
            url = url_galeria(a["id_aviso"])
            fecha = datetime.now().strftime("%Y-%m-%d")
            base = {"id_aviso": a["id_aviso"], "antiguedad_anios": a["antiguedad_anios"],
                    "comuna": a["comuna"], "fecha": fecha}
            if not robots.permitido(url):
                print(f"[{i}/{len(pendientes)}] robots.txt no permite {url}. Se omite.")
                continue

            html = nav.abrir(url, es_valida=lambda h: '"initialState"' in h)
            fotos = parsear_galeria(html or "")
            if args.ambientes != "todos":
                fotos = [f for f in fotos if tipo_ambiente(f["ambiente"]) == args.ambientes]
            if args.max_fotos:
                fotos = fotos[:args.max_fotos]
            if not fotos:
                print(f"[{i}/{len(pendientes)}] {a['id_aviso']} ({a['antiguedad_anios']} anos): sin fotos en la galeria")
                anexar(ruta_avisos, COLUMNAS_AVISOS, {**base, "estado": "sin_galeria", "n_fotos": 0})
                nav.pausa()
                continue

            carpeta = os.path.join(args.salida, a["id_aviso"])
            os.makedirs(carpeta, exist_ok=True)
            bajadas = 0
            for n, f in enumerate(fotos, 1):
                if sc.DETENER.is_set():
                    break
                nombre = f"{n:02d}_{f['ambiente'].lower() or 'sin_ambiente'}_{f['foto_id']}.jpg"
                ruta = os.path.join(carpeta, nombre)
                if not os.path.exists(ruta):
                    try:
                        resp = ctx.request.get(f["url"], timeout=30000)
                    except Exception as e:
                        print(f"   ! No se pudo bajar {f['foto_id']} ({e.__class__.__name__})")
                        continue
                    if not resp.ok:
                        print(f"   ! {f['foto_id']}: HTTP {resp.status}")
                        continue
                    guardar_jpg(resp.body(), ruta)
                    sc.DETENER.wait(random.uniform(0.4, 1.2))
                bajadas += 1
                anexar(ruta_fotos, COLUMNAS_FOTOS, {
                    **base, "url_aviso": a["url"], "n": n, "foto_id": f["foto_id"],
                    "ambiente": f["ambiente"], "ambiente_titulo": f["ambiente_titulo"],
                    "tipo": tipo_ambiente(f["ambiente"]),
                    "archivo": os.path.relpath(ruta, args.salida).replace("\\", "/"), "url_foto": f["url"]})
            if sc.DETENER.is_set() and bajadas < len(fotos):
                break  # aviso a medias: se completa en la proxima corrida
            total += bajadas
            anexar(ruta_avisos, COLUMNAS_AVISOS, {**base, "estado": "ok", "n_fotos": bajadas})
            print(f"[{i}/{len(pendientes)}] {a['id_aviso']} ({a['antiguedad_anios']} anos, {a['comuna']}): {bajadas} fotos")
            nav.pausa()
    except sc.Bloqueado as e:
        print(f"\nEl sitio sigue bloqueando ({e}). Espera un rato y vuelve a correr lo mismo.")
    print(f"\nListo: {total} fotos nuevas en {args.salida}")
    if sc.DETENER.is_set():
        print("Detenido. Vuelve a correr lo mismo para continuar.")


def main(argv=None):
    """Punto de entrada. En Jupyter: main("--max-avisos 3")."""
    if argv is None:
        argv = [] if sc._en_kernel() else sys.argv[1:]
    elif isinstance(argv, str):
        argv = shlex.split(argv)
    args = parse_args(list(argv))
    sc.DETENER.clear()

    if not sc._hay_loop_activo():
        try:
            _ejecutar(args)
        except KeyboardInterrupt:
            sc.DETENER.set()
        return

    # Jupyter: Playwright sincronico no corre dentro del event loop del kernel
    errores = []

    def tarea():
        try:
            _ejecutar(args)
        except BaseException as e:
            errores.append(e)

    hilo = threading.Thread(target=tarea, name="scraper_fotos", daemon=True)
    hilo.start()
    while hilo.is_alive():
        try:
            hilo.join(0.5)
        except KeyboardInterrupt:
            if not sc.DETENER.is_set():
                sc.DETENER.set()
                print("\nDeteniendo despues de la foto actual... (el avance queda guardado)")
    if errores:
        raise errores[0]


if __name__ == "__main__":
    main()
