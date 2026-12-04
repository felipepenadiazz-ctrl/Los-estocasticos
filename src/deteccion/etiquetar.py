"""Herramienta para dibujar las cajas de las fallas y guardarlas en formato YOLO.

Uso (con el Python de Anaconda, que tiene OpenCV y ultralytics):

    python src/deteccion/etiquetar.py                                  # fotos de datos/fotos_ceramica
    python src/deteccion/etiquetar.py --origen otra/carpeta            # cualquier carpeta con fotos
    python src/deteccion/etiquetar.py --sin-propuestas                 # sin cajas sugeridas por el modelo

Cómo se usa la ventana:

    arrastrar con el mouse   dibuja una caja de la clase actual
    clic sobre una caja      la selecciona (queda con borde blanco)
    clic derecho             borra la caja que está bajo el mouse
    1 2 3 ... 0 -            elige la clase; si hay una caja seleccionada, le cambia la clase
    a                        acepta todas las cajas sugeridas por el modelo (las punteadas)
    z                        deshace la última caja
    Supr o d                 borra la caja seleccionada
    Enter o espacio          guarda y pasa a la siguiente foto
    s                        guarda la foto como "sin falla" (sin cajas, sirve como fondo)
    x                        descarta la foto (no se usará para entrenar)
    b                        vuelve a la foto anterior
    h                        muestra u oculta la ayuda
    q o Esc                  sale (lo guardado queda guardado)

Las cajas sugeridas por el modelo se ven punteadas y con "?": NO se guardan hasta
aceptarlas (tecla a, o seleccionándolas y apretando el número de su clase).

Salida: un .txt por foto en --etiquetas (por defecto datos/fotos_ceramica/etiquetas/),
con una línea "clase x_centro y_centro ancho alto" por caja, normalizada a 0-1.
Las fotos descartadas se anotan en descartadas.txt. Al volver a abrir el programa
sigue desde la primera foto que no tenga etiqueta.
"""
import argparse
import ctypes
import json
from pathlib import Path

import cv2
import numpy as np

from rutas import FUSION, RAIZ, RUNS  # carpeta de trabajo y dataset YOLO (ver rutas.py)
RESULTADOS = RAIZ / "resultados"
EXT = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
VENTANA = "Etiquetar fallas"

# El orden de las clases es el del modelo: su posición es el número que va en el .txt.
_ficha = (RESULTADOS / "modelo_final.json").read_bytes()  # está guardada en cp1252, no en utf-8
CLASES = json.loads(_ficha.decode("utf-8", errors="replace"))["clases"]

# Teclas para elegir la clase: primero las de cerámica, que son las que estamos etiquetando.
ORDEN_TECLAS = ["grieta_ceramica", "perdida_ceramica", "despegue_ceramica", "grieta", "desconchado",
                "moho", "filtracion_humedad", "pintura_descascarada", "delaminacion", "mancha_oxido",
                "armadura_expuesta"]
TECLAS = dict(zip("1234567890-", ORDEN_TECLAS))

# Mismos colores por clase (BGR) que ver_detecciones.py.
COLORES = [
    (0, 0, 230), (0, 140, 255), (180, 0, 180), (0, 90, 160), (255, 120, 0),
    (200, 200, 0), (120, 200, 0), (0, 200, 120), (60, 60, 60), (230, 0, 120), (255, 200, 0),
]


def tamano_pantalla():
    try:
        u = ctypes.windll.user32
        return u.GetSystemMetrics(0), u.GetSystemMetrics(1)
    except Exception:
        return 1600, 900


def leer_imagen(ruta):
    return cv2.imdecode(np.fromfile(str(ruta), np.uint8), cv2.IMREAD_COLOR)


def leer_etiqueta(ruta_txt, w, h):
    cajas = []
    for linea in ruta_txt.read_text(encoding="utf-8").splitlines():
        p = linea.split()
        if len(p) == 5:
            c, xc, yc, bw, bh = int(p[0]), *map(float, p[1:])
            cajas.append({"c": c, "x0": (xc - bw / 2) * w, "y0": (yc - bh / 2) * h,
                          "x1": (xc + bw / 2) * w, "y1": (yc + bh / 2) * h, "propuesta": False})
    return cajas


def guardar_etiqueta(ruta_txt, cajas, w, h):
    lineas = []
    for b in cajas:
        if b["propuesta"]:
            continue
        x0, x1 = sorted((max(0, min(w, b["x0"])), max(0, min(w, b["x1"]))))
        y0, y1 = sorted((max(0, min(h, b["y0"])), max(0, min(h, b["y1"]))))
        if x1 - x0 < 2 or y1 - y0 < 2:
            continue
        lineas.append(f"{b['c']} {(x0 + x1) / 2 / w:.6f} {(y0 + y1) / 2 / h:.6f} {(x1 - x0) / w:.6f} {(y1 - y0) / h:.6f}")
    ruta_txt.parent.mkdir(parents=True, exist_ok=True)
    ruta_txt.write_text("\n".join(lineas) + ("\n" if lineas else ""), encoding="utf-8")
    return len(lineas)


class Proponedor:
    """Carga el modelo actual solo si se necesita, y sugiere cajas."""

    def __init__(self, conf):
        self.conf, self.modelo = conf, None

    def __call__(self, img):
        if self.modelo is None:
            from ultralytics import YOLO
            for nombre in ("modelo_final_fondo", "modelo_final"):
                pt = RESULTADOS / f"{nombre}.pt"
                if pt.exists():
                    self.modelo = YOLO(str(pt))
                    break
            else:
                return []
        r = self.modelo.predict(img, conf=self.conf, verbose=False)[0]
        return [{"c": int(k), "x0": x0, "y0": y0, "x1": x1, "y1": y1, "propuesta": True}
                for k, (x0, y0, x1, y1) in zip(r.boxes.cls.tolist(), r.boxes.xyxy.tolist())]


def rectangulo_punteado(img, p0, p1, color, grosor):
    (x0, y0), (x1, y1) = p0, p1
    paso = 10
    for a, b, fijo, horizontal in ((x0, x1, y0, True), (x0, x1, y1, True), (y0, y1, x0, False), (y0, y1, x1, False)):
        for t in range(min(a, b), max(a, b), paso * 2):
            u = min(t + paso, max(a, b))
            q0, q1 = ((t, fijo), (u, fijo)) if horizontal else ((fijo, t), (fijo, u))
            cv2.line(img, q0, q1, color, grosor)


class Etiquetador:
    def __init__(self, fotos, carpeta_etiquetas, proponer):
        self.fotos = fotos
        self.etiquetas = carpeta_etiquetas
        self.descartadas_txt = carpeta_etiquetas / "descartadas.txt"
        self.descartadas = set(self.descartadas_txt.read_text(encoding="utf-8").splitlines()) if self.descartadas_txt.exists() else set()
        self.proponer = proponer
        self.clase = CLASES.index("grieta_ceramica")
        self.ayuda = True
        self.mensaje = ""
        ancho, alto = tamano_pantalla()
        self.max_w, self.max_h = ancho - 80, alto - 330  # deja espacio a las barras y la ayuda
        self.i = next((k for k, f in enumerate(fotos) if not self.hecha(f)), len(fotos))

    # --- estado de cada foto ---
    def txt(self, foto):
        return self.etiquetas / (foto.stem + ".txt")

    def hecha(self, foto):
        return self.txt(foto).exists() or foto.name in self.descartadas

    def cargar(self):
        foto = self.fotos[self.i]
        self.img = leer_imagen(foto)
        if self.img is None:
            self.mensaje = f"No se pudo abrir {foto.name}"
            self.img = np.full((400, 600, 3), 40, np.uint8)
        self.h, self.w = self.img.shape[:2]
        self.escala = min(self.max_w / self.w, self.max_h / self.h, 2.0)  # agranda hasta 2x las fotos chicas
        self.vista = cv2.resize(self.img, (int(self.w * self.escala), int(self.h * self.escala)), interpolation=cv2.INTER_AREA)
        if self.txt(foto).exists():
            self.cajas = leer_etiqueta(self.txt(foto), self.w, self.h)
            estado = "ya etiquetada"
        elif foto.name in self.descartadas:
            self.cajas, estado = [], "descartada"
        else:
            self.cajas = self.proponer(self.img) if self.proponer else []
            estado = f"{len(self.cajas)} sugeridas por el modelo" if self.proponer else "nueva"
        self.sel = None
        self.arrastre = None
        self.mensaje = self.mensaje or estado
        self.n_hechas = sum(self.hecha(f) for f in self.fotos)

    # --- mouse ---
    def caja_en(self, x, y):
        dentro = [(abs((b["x1"] - b["x0"]) * (b["y1"] - b["y0"])), k) for k, b in enumerate(self.cajas)
                  if min(b["x0"], b["x1"]) <= x <= max(b["x0"], b["x1"]) and min(b["y0"], b["y1"]) <= y <= max(b["y0"], b["y1"])]
        return min(dentro)[1] if dentro else None

    def mouse(self, evento, x, y, flags, _):
        y -= 34  # barra de arriba
        ox, oy = x / self.escala, y / self.escala
        if evento == cv2.EVENT_LBUTTONDOWN:
            self.arrastre = [ox, oy, ox, oy]
        elif evento == cv2.EVENT_MOUSEMOVE and self.arrastre:
            self.arrastre[2:] = [ox, oy]
        elif evento == cv2.EVENT_LBUTTONUP and self.arrastre:
            x0, y0 = self.arrastre[:2]
            self.arrastre = None
            if abs(ox - x0) * self.escala < 6 or abs(oy - y0) * self.escala < 6:
                self.sel = self.caja_en(ox, oy)
            else:
                self.cajas.append({"c": self.clase, "x0": x0, "y0": y0, "x1": ox, "y1": oy, "propuesta": False})
                self.sel = len(self.cajas) - 1
        elif evento == cv2.EVENT_RBUTTONDOWN:
            k = self.caja_en(ox, oy)
            if k is not None:
                self.cajas.pop(k)
                self.sel = None

    # --- dibujo ---
    def dibujar(self):
        img = self.vista.copy()
        s = self.escala
        for k, b in enumerate(self.cajas):
            color = COLORES[b["c"] % len(COLORES)]
            p0 = (int(min(b["x0"], b["x1"]) * s), int(min(b["y0"], b["y1"]) * s))
            p1 = (int(max(b["x0"], b["x1"]) * s), int(max(b["y0"], b["y1"]) * s))
            if k == self.sel:
                cv2.rectangle(img, p0, p1, (255, 255, 255), 5)
            if b["propuesta"]:
                rectangulo_punteado(img, p0, p1, color, 2)
            else:
                cv2.rectangle(img, p0, p1, color, 2)
            texto = CLASES[b["c"]] + (" ?" if b["propuesta"] else "")
            (tw, th), _ = cv2.getTextSize(texto, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)
            ty = max(p0[1], th + 6)
            cv2.rectangle(img, (p0[0], ty - th - 6), (p0[0] + tw + 6, ty), color, -1)
            cv2.putText(img, texto, (p0[0] + 3, ty - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1, cv2.LINE_AA)
        if self.arrastre:
            x0, y0, x1, y1 = (int(v * s) for v in self.arrastre)
            cv2.rectangle(img, (x0, y0), (x1, y1), COLORES[self.clase % len(COLORES)], 2)

        ancho = max(img.shape[1], 900)
        if img.shape[1] < ancho:
            img = cv2.copyMakeBorder(img, 0, 0, 0, ancho - img.shape[1], cv2.BORDER_CONSTANT, value=(30, 30, 30))
        foto = self.fotos[self.i]
        arriba = np.full((34, ancho, 3), 30, np.uint8)
        guardadas = sum(not b["propuesta"] for b in self.cajas)
        cv2.putText(arriba, f"{self.i + 1}/{len(self.fotos)}  (hechas {self.n_hechas})   {foto.name[:60]}   cajas: {guardadas}",
                    (8, 23), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
        abajo = np.full((60, ancho, 3), 30, np.uint8)
        color = COLORES[self.clase % len(COLORES)]
        cv2.rectangle(abajo, (8, 8), (28, 28), color, -1)
        tecla = next(t for t, n in TECLAS.items() if n == CLASES[self.clase])
        cv2.putText(abajo, f"Clase actual [{tecla}]: {CLASES[self.clase]}", (36, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 1, cv2.LINE_AA)
        cv2.putText(abajo, self.mensaje[:110], (8, 50), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (120, 220, 255), 1, cv2.LINE_AA)
        partes = [arriba, img, abajo]
        if self.ayuda:  # la ayuda va debajo de la foto, para no taparla
            lineas = ["arrastrar: caja | clic: elegir | clic der: borrar | a: aceptar sugeridas | z: deshacer | d/Supr: borrar elegida",
                      "Enter/espacio: guardar y seguir | s: sin falla | x: descartar | b: atras | h: ocultar ayuda | q/Esc: salir"]
            lineas += ["   ".join(f"[{t}] {n}" for t, n in list(TECLAS.items())[k:k + 4]) for k in range(0, len(TECLAS), 4)]
            ayuda = np.full((22 * len(lineas) + 10, ancho, 3), 15, np.uint8)
            for k, l in enumerate(lineas):
                cv2.putText(ayuda, l, (10, 20 + 22 * k), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (230, 230, 230), 1, cv2.LINE_AA)
            partes.append(ayuda)
        cv2.imshow(VENTANA, np.vstack(partes))

    # --- acciones ---
    def guardar(self, sin_falla=False):
        foto = self.fotos[self.i]
        if sin_falla:
            self.cajas = []
        n = guardar_etiqueta(self.txt(foto), self.cajas, self.w, self.h)
        if foto.name in self.descartadas:
            self.descartadas.discard(foto.name)
            self.escribir_descartadas()
        return n

    def escribir_descartadas(self):
        self.etiquetas.mkdir(parents=True, exist_ok=True)
        self.descartadas_txt.write_text("\n".join(sorted(self.descartadas)) + "\n", encoding="utf-8")

    def ir(self, delta):
        self.i = max(0, min(len(self.fotos) - 1, self.i + delta))
        self.cargar()

    def tecla(self, k):
        """Devuelve False para salir."""
        if k in (ord("q"), 27):
            return False
        ch = chr(k) if 0 <= k < 256 else ""
        if ch in TECLAS:
            c = CLASES.index(TECLAS[ch])
            if self.sel is not None:
                self.cajas[self.sel]["c"] = c
                self.cajas[self.sel]["propuesta"] = False
            self.clase = c
            self.mensaje = f"clase: {TECLAS[ch]}"
        elif ch == "a":
            n = sum(b["propuesta"] for b in self.cajas)
            for b in self.cajas:
                b["propuesta"] = False
            self.mensaje = f"aceptadas {n} cajas sugeridas"
        elif ch == "z":
            if self.cajas:
                self.cajas.pop()
                self.sel = None
        elif ch == "d" or k in (3014656, 46):  # Supr
            if self.sel is not None:
                self.cajas.pop(self.sel)
                self.sel = None
        elif ch in ("\r", " ") or k in (10, 13):
            if not any(not b["propuesta"] for b in self.cajas):
                self.mensaje = "No hay cajas guardables. Dibuja una, acepta las sugeridas (a), o usa s (sin falla) o x (descartar)."
                return True
            n = self.guardar()
            self.mensaje = f"guardada con {n} cajas"
            if self.i == len(self.fotos) - 1:
                self.mensaje += " -- era la ultima foto"
                return True
            self.ir(1)
        elif ch == "s":
            self.guardar(sin_falla=True)
            self.mensaje = "guardada como sin falla"
            self.ir(1)
        elif ch == "x":
            foto = self.fotos[self.i]
            self.descartadas.add(foto.name)
            self.escribir_descartadas()
            if self.txt(foto).exists():
                self.txt(foto).unlink()
            self.mensaje = "descartada"
            self.ir(1)
        elif ch == "b" or k == 2424832:  # flecha izquierda
            self.mensaje = ""
            self.ir(-1)
        elif k == 2555904:  # flecha derecha: avanza sin guardar
            self.mensaje = ""
            self.ir(1)
        elif ch == "h":
            self.ayuda = not self.ayuda
        return True

    def correr(self):
        if not self.fotos:
            raise SystemExit("No hay fotos en la carpeta de origen.")
        if self.i >= len(self.fotos):
            print("Todas las fotos ya tienen etiqueta. Se abre la primera para revisar.")
            self.i = 0
        cv2.namedWindow(VENTANA, cv2.WINDOW_AUTOSIZE)
        cv2.setMouseCallback(VENTANA, self.mouse)
        self.cargar()
        while True:
            self.dibujar()
            k = cv2.waitKeyEx(20)
            if cv2.getWindowProperty(VENTANA, cv2.WND_PROP_VISIBLE) < 1:
                break
            if k != -1:
                self.mensaje = ""
                if not self.tecla(k):
                    break
        cv2.destroyAllWindows()
        hechas = sum(self.hecha(f) for f in self.fotos)
        print(f"Listo: {hechas} de {len(self.fotos)} fotos etiquetadas o descartadas. Etiquetas en {self.etiquetas}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    base = RAIZ / "datos" / "fotos_ceramica"
    ap.add_argument("--origen", nargs="+", default=[str(base / c) for c in ("grieta_ceramica", "perdida_ceramica", "despegue_ceramica")],
                    help="carpetas con fotos (se recorren con subcarpetas)")
    ap.add_argument("--etiquetas", default=str(base / "etiquetas"), help="carpeta donde se guardan los .txt")
    ap.add_argument("--sin-propuestas", action="store_true", help="no sugerir cajas con el modelo actual")
    ap.add_argument("--conf", type=float, default=0.15, help="umbral de las cajas sugeridas")
    a = ap.parse_args()
    fotos = sorted(f for o in a.origen for f in Path(o).rglob("*") if f.suffix.lower() in EXT)
    nombres = [f.stem for f in fotos]
    repetidos = {n for n in nombres if nombres.count(n) > 1}
    if repetidos:
        raise SystemExit(f"Hay fotos con el mismo nombre en distintas carpetas: {sorted(repetidos)[:5]}")
    proponer = None if a.sin_propuestas else Proponedor(a.conf)
    Etiquetador(fotos, Path(a.etiquetas), proponer).correr()


if __name__ == "__main__":
    main()
