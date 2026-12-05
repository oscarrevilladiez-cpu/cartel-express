# -*- coding: utf-8 -*-
"""
plantiYA!  ·  cartelería, animaciones y cierres de vídeo (antes Cartel Express)
------------------------------------------------
  · PROYECTOS: cada proyecto agrupa sus piezas (plantillas).
  · PIEZAS: 16:9, 9:16, Stories, Feed 4:5, Feed 1:1, A4 o tamaño personalizado.
    Editor táctil con cajas de texto e imagen y fondo de color o foto.
  · USAR una pieza: rellenas los campos (una o varias fechas) y
      - exportas PNG o JPG, o
      - la añades a un vídeo: encima de los últimos segundos (audio intacto)
        o añadida al final del vídeo.

Necesita: Python 3.10+, Flask, Pillow y FFmpeg.
Se abre en el navegador:  http://IP-DEL-SERVIDOR:5080
"""

import copy
import datetime
import functools
import json
import math
import os
import queue
import random
import hashlib
import re
import shutil
import subprocess
import sys
import threading
import time
import unicodedata
import uuid
from pathlib import Path

from flask import (Flask, abort, jsonify, redirect, render_template_string,
                   request, send_file, send_from_directory, url_for)
from PIL import Image, ImageChops, ImageColor, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageMath, ImageOps

# ============================================================
#  AJUSTES
# ============================================================
VERSION = "3.20.0"
REPO_GITHUB = "oscarrevilladiez-cpu/cartel-express"   # de aquí se descargan las actualizaciones
PUERTO = 5080          # puerto de la web
DIAS_GUARDAR = 14      # los vídeos e imágenes generados se borran solos pasados estos días
CALIDAD_CRF = 20       # vídeo: 18 = más calidad / 23 = archivos más pequeños
CALIDAD_JPG = 92

# ============================================================
#  CARPETAS
# ============================================================
BASE = Path(__file__).resolve().parent
DATOS = BASE / "cartel_datos"
if not DATOS.exists() and (BASE / "cierre_datos").exists():     # datos de cuando se llamaba Cierre Express
    (BASE / "cierre_datos").rename(DATOS)
PROYECTOS = DATOS / "proyectos"
RECURSOS = DATOS / "recursos"      # imágenes subidas (logos, fondos)
FUENTES_DIR = DATOS / "fuentes"    # fuentes propias
ENTRADAS = DATOS / "entradas"      # vídeos subidos
SALIDAS = DATOS / "salidas"        # imágenes y vídeos terminados
TEMP = DATOS / "temp"
for _d in (DATOS, PROYECTOS, RECURSOS, FUENTES_DIR, ENTRADAS, SALIDAS, TEMP):
    _d.mkdir(parents=True, exist_ok=True)

SIN_VENTANA = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}


def buscar_programa(nombre):
    for local in (BASE / f"{nombre}.exe", BASE / nombre):
        if local.exists():
            return str(local)
    return shutil.which(nombre) or nombre


FFMPEG = buscar_programa("ffmpeg")
FFPROBE = buscar_programa("ffprobe")


def nuevo_id():
    return uuid.uuid4().hex[:10]


def numero(v, defecto):
    try:
        x = float(v)
        return defecto if x != x else round(x, 3)
    except (TypeError, ValueError):
        return defecto


# ============================================================
#  FORMATOS
# ============================================================
FORMATOS = {
    "h169":    {"nombre": "16:9 horizontal",        "ancho": 1920, "alto": 1080},
    "v916":    {"nombre": "9:16 vertical",          "ancho": 1080, "alto": 1920},
    "stories": {"nombre": "Stories de Instagram",   "ancho": 1080, "alto": 1920},
    "feed45":  {"nombre": "Feed de Instagram 4:5",  "ancho": 1080, "alto": 1350},
    "feed11":  {"nombre": "Feed cuadrado 1:1",      "ancho": 1080, "alto": 1080},
    "a4":      {"nombre": "A4 vertical (imprimir)", "ancho": 2480, "alto": 3508},
    "a4h":     {"nombre": "A4 horizontal",          "ancho": 3508, "alto": 2480},
    "custom":  {"nombre": "Personalizado",          "ancho": 1080, "alto": 1080},
}

# ============================================================
#  FUENTES
# ============================================================
W = "C:/Windows/Fonts/"
LIB = "/usr/share/fonts/truetype/liberation/"
SISTEMA = {
    "arial":     ("Arial",           {"r": [W + "arial.ttf", LIB + "LiberationSans-Regular.ttf"],
                                      "b": [W + "arialbd.ttf", LIB + "LiberationSans-Bold.ttf"],
                                      "i": [W + "ariali.ttf", LIB + "LiberationSans-Italic.ttf"],
                                      "bi": [W + "arialbi.ttf", LIB + "LiberationSans-BoldItalic.ttf"]}),
    "arialblack": ("Arial Black",    {"r": [W + "ariblk.ttf"]}),
    "impact":    ("Impact",          {"r": [W + "impact.ttf"]}),
    "bahn":      ("Bahnschrift",     {"r": [W + "bahnschrift.ttf"]}),
    "segoe":     ("Segoe UI",        {"r": [W + "segoeui.ttf"], "b": [W + "segoeuib.ttf"],
                                      "i": [W + "segoeuii.ttf"], "bi": [W + "segoeuiz.ttf"]}),
    "verdana":   ("Verdana",         {"r": [W + "verdana.ttf"], "b": [W + "verdanab.ttf"],
                                      "i": [W + "verdanai.ttf"], "bi": [W + "verdanaz.ttf"]}),
    "trebuchet": ("Trebuchet MS",    {"r": [W + "trebuc.ttf"], "b": [W + "trebucbd.ttf"],
                                      "i": [W + "trebucit.ttf"], "bi": [W + "trebucbi.ttf"]}),
    "georgia":   ("Georgia",         {"r": [W + "georgia.ttf"], "b": [W + "georgiab.ttf"],
                                      "i": [W + "georgiai.ttf"], "bi": [W + "georgiaz.ttf"]}),
    "times":     ("Times New Roman", {"r": [W + "times.ttf", LIB + "LiberationSerif-Regular.ttf"],
                                      "b": [W + "timesbd.ttf", LIB + "LiberationSerif-Bold.ttf"],
                                      "i": [W + "timesi.ttf", LIB + "LiberationSerif-Italic.ttf"],
                                      "bi": [W + "timesbi.ttf", LIB + "LiberationSerif-BoldItalic.ttf"]}),
    "courier":   ("Courier New",     {"r": [W + "cour.ttf", LIB + "LiberationMono-Regular.ttf"],
                                      "b": [W + "courbd.ttf", LIB + "LiberationMono-Bold.ttf"],
                                      "i": [W + "couri.ttf", LIB + "LiberationMono-Italic.ttf"],
                                      "bi": [W + "courbi.ttf", LIB + "LiberationMono-BoldItalic.ttf"]}),
    "comic":     ("Comic Sans MS",   {"r": [W + "comic.ttf"], "b": [W + "comicbd.ttf"],
                                      "i": [W + "comici.ttf"], "bi": [W + "comicz.ttf"]}),
}
FUENTE_EMERGENCIA = ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
FUENTES_JSON = DATOS / "fuentes.json"


def fuentes_propias():
    try:
        lista = json.loads(FUENTES_JSON.read_text("utf-8"))
    except Exception:
        lista = []
    return [f for f in lista if (FUENTES_DIR / f["archivo"]).exists()]


def catalogo_fuentes():
    """Fuentes disponibles: {id: {"nombre", "rutas": {variante: ruta}}}."""
    cat = {}
    for fid, (nombre, variantes) in SISTEMA.items():
        rutas = {}
        for v, candidatos in variantes.items():
            ruta = next((c for c in candidatos if Path(c).exists()), None)
            if ruta:
                rutas[v] = ruta
        if "r" in rutas:
            cat[fid] = {"nombre": nombre, "rutas": rutas}
    for f in fuentes_propias():
        cat["u_" + f["id"]] = {"nombre": f["nombre"] + " ★", "rutas": {"r": str(FUENTES_DIR / f["archivo"])}}
    if not cat:
        for c in FUENTE_EMERGENCIA:
            if Path(c).exists():
                cat["arial"] = {"nombre": "Sans", "rutas": {"r": c}}
    return cat


def lista_fuentes_js():
    return [{"id": k, "nombre": v["nombre"], "variantes": list(v["rutas"].keys())}
            for k, v in catalogo_fuentes().items()]


def resolver_fuente(fid, negrita, cursiva):
    """Devuelve (ruta, negrita_simulada, cursiva_simulada)."""
    cat = catalogo_fuentes()
    f = cat.get(fid) or cat.get("arial") or next(iter(cat.values()), None)
    if not f:
        return None, negrita, cursiva
    r = f["rutas"]
    quiero = ("b" if negrita else "") + ("i" if cursiva else "") or "r"
    if quiero in r:
        return r[quiero], False, False
    if quiero == "bi":
        if "b" in r:
            return r["b"], False, True
        if "i" in r:
            return r["i"], True, False
    return r["r"], negrita, cursiva


@functools.lru_cache(maxsize=512)
def _fuente(ruta, tam):
    try:
        return ImageFont.truetype(ruta, max(1, int(tam)))
    except Exception:
        try:
            return ImageFont.load_default(max(1, int(tam)))
        except TypeError:
            return ImageFont.load_default()


# ============================================================
#  MODELO: proyectos, piezas y cajas
# ============================================================
EFECTOS = ["ninguna", "fundido", "deslizar_izq", "deslizar_der", "deslizar_arriba", "deslizar_abajo", "zoom", "pop", "barrido"]
DURANTE = ["nada", "latido", "flotar", "zoom_lento"]
ANIM_DEF = {"entra": 0.0, "sale": 999.0, "ent": "fundido", "ent_dur": 0.6, "sal": "ninguna", "sal_dur": 0.5, "durante": "nada",
            "texto": "no", "texto_dur": 1.5}
TEXTOS_ANIM = ["no", "maquina", "palabras"]
KENBURNS = ["no", "acercar", "alejar", "izq", "der", "subir", "bajar", "auto"]
KB_AUTO = ["acercar", "izq", "alejar", "der", "subir", "bajar"]   # orden del movimiento «automático variado»
INTENSIDAD_KB = {"suave": 1.08, "medio": 1.15, "marcado": 1.25}  # cuánto se acerca o se desplaza la foto
MAX_FOTOS = 8          # fotos como máximo en el fondo de una animación
FUNDIDO_FOTOS = 0.8    # segundos del fundido entre una foto de fondo y la siguiente


def limpiar_anim(a):
    a = a if isinstance(a, dict) else {}
    r = dict(ANIM_DEF)
    for k in ("entra", "sale", "ent_dur", "sal_dur", "texto_dur"):
        r[k] = max(0.0, min(999.0, numero(a.get(k), ANIM_DEF[k])))
    r["texto"] = a.get("texto") if a.get("texto") in TEXTOS_ANIM else "no"
    r["ent"] = a.get("ent") if a.get("ent") in EFECTOS else ANIM_DEF["ent"]
    r["sal"] = a.get("sal") if a.get("sal") in EFECTOS else ANIM_DEF["sal"]
    r["durante"] = a.get("durante") if a.get("durante") in DURANTE else "nada"
    return r


def caja_defecto(tipo="texto"):
    return {
        "id": nuevo_id()[:6], "tipo": tipo, "nombre": "Texto" if tipo == "texto" else "Imagen",
        # contenido
        "campo": "fijo", "texto": "", "fmt_fecha": "largo", "imagen": "", "ajuste": "contener",
        # caja sobre el lienzo (en % del lienzo)
        "x": 10, "y": 40, "w": 80, "h": 12,
        # tipografía
        "fuente": "arial", "tam": 8, "auto": True, "interlineado": 1.15, "espaciado": 0, "palabras": 0,
        "negrita": True, "cursiva": False, "mayus": False,
        "alin_h": "centro", "alin_v": "medio", "color": "#FFFFFF",
        # estilo
        "borde": 0, "borde_color": "#000000",
        "sombra": False, "sombra_color": "#000000", "sombra_op": 70,
        "sombra_x": 0.4, "sombra_y": 0.4, "sombra_blur": 0.8,
        "relleno_color": "#000000", "relleno_op": 0, "radio": 0, "margen": 0,
        "marco": 0, "marco_color": "#FFFFFF",
        "opacidad": 100, "forma": "rect", "giro": 0,
        "editable": True,   # las cajas de imagen: ¿se puede cambiar la foto al usar?
        "anim": dict(ANIM_DEF),
    }


ENUMS = {"tipo": ["texto", "imagen"], "campo": ["fijo", "texto", "fecha", "hora"],
         "alin_h": ["izquierda", "centro", "derecha"], "alin_v": ["arriba", "medio", "abajo"],
         "ajuste": ["contener", "cubrir"], "fmt_fecha": ["largo", "corto", "numerico"],
         "forma": ["rect", "elipse", "linea", "triangulo", "estrella", "flecha", "bocadillo", "rombo", "hexagono", "corazon"]}


def caja(tipo="texto", **datos):
    c = caja_defecto(tipo)
    c.update(datos)
    return c


def cajas_iniciales():
    return [
        caja("texto", nombre="Título", campo="texto", texto="TÍTULO DEL ESPECTÁCULO", x=7, y=10, w=86, h=20,
             tam=12, mayus=True, sombra=True),
        caja("texto", nombre="Subtítulo", campo="texto", texto="Subtítulo o artistas", x=10, y=32, w=80, h=8,
             tam=5, negrita=False),
        caja("texto", nombre="Fecha", campo="fecha", x=10, y=56, w=80, h=7, tam=6.5, color="#FF4FA3", mayus=True),
        caja("texto", nombre="Hora", campo="hora", x=20, y=63.5, w=60, h=5, tam=5, color="#FF4FA3"),
        caja("texto", nombre="Lugar", campo="texto", texto="Nombre de la sala · Ciudad", x=10, y=70, w=80, h=6,
             tam=4, negrita=False),
        caja("imagen", nombre="Logo", x=35, y=82, w=30, h=11),
    ]


TIPOS_PIEZA = {"cartel": "🖼️ Cartel", "portada": "📸 Portada", "animacion": "🎬 Animación", "cierre": "🔚 Cierre animado"}
TIPOS_ANIMADOS = ("animacion", "cierre")


def es_animada(p):
    return p.get("tipo") in TIPOS_ANIMADOS


def cajas_cierre():
    cs = [
        caja("texto", nombre="Título", campo="texto", texto="TÍTULO DEL ESPECTÁCULO", x=7, y=24, w=86, h=16,
             tam=11, mayus=True, sombra=True),
        caja("texto", nombre="Fecha", campo="fecha", x=8, y=45, w=84, h=7, tam=6.5, color="#FF4FA3", mayus=True),
        caja("texto", nombre="Hora", campo="hora", x=20, y=52.5, w=60, h=5, tam=5, color="#FF4FA3"),
        caja("texto", nombre="Lugar", campo="texto", texto="Nombre de la sala · Ciudad", x=8, y=59, w=84, h=6,
             tam=4, negrita=False),
        caja("imagen", nombre="Logo", x=35, y=72, w=30, h=10),
    ]
    pasos = [("pop", 0.2), ("deslizar_izq", 0.8), ("deslizar_der", 1.1), ("fundido", 1.5), ("zoom", 1.9)]
    for c, (efecto, t) in zip(cs, pasos):
        c["anim"] = dict(ANIM_DEF, ent=efecto, entra=t, ent_dur=0.6)
    cs[0]["anim"]["durante"] = "latido"
    return cs


def cajas_animacion():
    cs = cajas_iniciales()
    pasos = [("zoom", 0.2), ("deslizar_abajo", 0.8), ("deslizar_izq", 1.4), ("deslizar_der", 1.8), ("fundido", 2.2), ("pop", 2.8)]
    for c, (efecto, t) in zip(cs, pasos):
        c["anim"] = dict(ANIM_DEF, ent=efecto, entra=t, ent_dur=0.7 if efecto != "pop" else 0.6)
    cs[0]["anim"]["durante"] = "zoom_lento"
    return cs


def cajas_portada():
    return [
        caja("texto", nombre="Marco", x=4, y=14, w=92, h=72, relleno_op=0, marco=0.8, marco_color="#FFFFFF", radio=2),
        caja("texto", nombre="Banda", x=0, y=58, w=100, h=20, relleno_op=65, relleno_color="#000000"),
        caja("texto", nombre="Título", campo="texto", texto="TÍTULO DEL VÍDEO", x=8, y=59, w=84, h=12,
             tam=11, mayus=True, sombra=True),
        caja("texto", nombre="Subtítulo", campo="texto", texto="Subtítulo", x=10, y=71, w=80, h=6,
             tam=5, negrita=False, color="#FF4FA3"),
    ]


def fondo_defecto(tipo_pieza="cartel"):
    return {"tipo": "color", "color": "#000000" if tipo_pieza == "portada" else "#141414",
            "color2": "#E8552D", "color3": "", "angulo": 180,
            "opacidad": 0 if tipo_pieza == "portada" else 100,
            "imagen": "", "oscurecer": 35, "desenfoque": 0, "kenburns": "acercar", "mov": False,
            "fotos": [], "intensidad": "suave", "efectos": [], "animar": True}


# ============================================================
#  PLANTILLAS DE SALIDA (galería al crear una pieza)
# ============================================================
# Las medidas van en % del lienzo, pensadas en vertical; se adaptan solas a cualquier formato.
# Las formas "cuadradas" (círculos, estrellas…) se indican con _cuad(cx, cy, tamaño en % del lado corto).
ROSA, CIAN, AMARILLO, NEGRO, BLANCO, ROJO = "#FF2E88", "#00E5FF", "#FFD400", "#111111", "#FFFFFF", "#E63946"
CREMA, GRANATE, DORADO, NARANJA, MORADO = "#F4EBD9", "#5A0F1C", "#D4AF37", "#FF7A1A", "#2A0845"


def _t(nombre, texto, x, y, w, h, campo="fijo", **kw):
    kw.setdefault("negrita", True)
    kw.setdefault("tam", 30)
    return caja("texto", nombre=nombre, campo=campo, texto=texto, x=x, y=y, w=w, h=h, **kw)


def _titulo(x, y, w, h, texto="TÍTULO DEL ESPECTÁCULO", **kw):
    kw.setdefault("mayus", True)
    kw.setdefault("tam", 40)
    return _t("Título", texto, x, y, w, h, campo="texto", **kw)


def _sub(x, y, w, h, texto="Con artistas invitados", **kw):
    kw.setdefault("negrita", False)
    kw.setdefault("tam", 12)
    return _t("Subtítulo", texto, x, y, w, h, campo="texto", **kw)


def _fecha(x, y, w, h, **kw):
    kw.setdefault("mayus", True)
    kw.setdefault("tam", 14)
    return _t("Fecha", "", x, y, w, h, campo="fecha", **kw)


def _hora(x, y, w, h, **kw):
    kw.setdefault("tam", 10)
    return _t("Hora", "", x, y, w, h, campo="hora", **kw)


def _lugar(x, y, w, h, texto="Nombre de la sala · Ciudad", **kw):
    kw.setdefault("negrita", False)
    kw.setdefault("tam", 9)
    return _t("Lugar", texto, x, y, w, h, campo="texto", **kw)


def _entradas(x, y, w, h, texto="Entradas en taquilla y online", **kw):
    kw.setdefault("negrita", False)
    return _t("Entradas", texto, x, y, w, h, campo="texto", **kw)


def _forma(nombre, forma, x, y, w, h, color, op=100, **kw):
    return caja("texto", nombre=nombre, campo="fijo", texto="", forma=forma, x=x, y=y, w=w, h=h,
                relleno_color=color, relleno_op=op, **kw)


def _img(nombre, x, y, w, h, **kw):
    return caja("imagen", nombre=nombre, x=x, y=y, w=w, h=h, **kw)


def _cuad(c, cx, cy, s, sub=(0, 0, 1, 1)):
    """Caja cuadrada de lado s (% del lado corto) centrada en (cx, cy); sub = parte del cuadrado (x, y, ancho, alto en 0-1)."""
    c["_cuad"] = (cx, cy, s, sub)
    return c


def _a(c, ent="fundido", entra=0.0, dur=0.6, **kw):
    c["anim"] = dict(ANIM_DEF, ent=ent, entra=entra, ent_dur=dur, **kw)
    return c


def _fondo(tipo="color", color=NEGRO, color2="#333333", angulo=180, **kw):
    return dict(tipo=tipo, color=color, color2=color2, angulo=angulo, **kw)


# ---------------- CARTELES ----------------
def pl_neon():
    return _fondo("degradado", "#07010F", MORADO, 180), [
        _forma("Línea arriba", "linea", 10, 9, 80, 0.5, CIAN),
        _t("Presenta", "STAND UP COMEDY", 10, 11, 80, 5, color=CIAN, fuente="bahn", espaciado=0.25),
        _titulo(6, 18, 88, 26, fuente="impact", color=ROSA, sombra=True, sombra_color=ROSA, sombra_op=90, sombra_x=0, sombra_y=0, sombra_blur=2.5),
        _sub(10, 45, 80, 6, color=BLANCO, fuente="bahn"),
        _forma("Línea abajo", "linea", 10, 54, 80, 0.5, CIAN),
        _fecha(8, 58, 84, 8, color=AMARILLO, fuente="impact"),
        _hora(25, 66, 50, 6, color=AMARILLO, fuente="bahn"),
        _lugar(8, 73, 84, 5, color=BLANCO),
        _img("Logo", 35, 84, 30, 10),
    ]


def pl_comic():
    return _fondo("color", AMARILLO), [
        _cuad(_forma("Explosión", "estrella", 0, 0, 0, 0, ROJO, marco=0.8, marco_color=NEGRO, giro=-8), 50, 30, 92),
        _titulo(14, 20, 72, 20, fuente="impact", color=BLANCO, borde=10, borde_color=NEGRO, giro=-8),
        _forma("Bocadillo", "bocadillo", 8, 55, 84, 22, BLANCO, marco=0.6, marco_color=NEGRO, margen=3),
        _fecha(14, 57, 72, 7, color=NEGRO, fuente="comic"),
        _hora(14, 64, 72, 5, color=NEGRO, fuente="comic"),
        _lugar(5, 82, 90, 5, color=NEGRO, fuente="comic", negrita=True),
        _img("Logo", 36, 89, 28, 8),
    ]


def pl_cine():
    return _fondo("color", "#0B0B0B"), [
        _forma("Marco", "rect", 5, 4, 90, 92, NEGRO, 0, marco=0.4, marco_color=DORADO),
        _t("Presenta", "LA PRODUCTORA PRESENTA", 10, 10, 80, 4, color=DORADO, fuente="georgia", negrita=False, espaciado=0.3),
        _titulo(10, 22, 80, 24, fuente="georgia", color="#F3E5AB", espaciado=0.05),
        _forma("Separador", "linea", 35, 49, 30, 0.4, DORADO),
        _sub(12, 52, 76, 6, color="#F3E5AB", fuente="georgia", cursiva=True),
        _fecha(10, 66, 80, 6, color=DORADO, fuente="georgia"),
        _hora(25, 72, 50, 4.5, color=DORADO, fuente="georgia", negrita=False),
        _lugar(10, 78, 80, 4.5, color="#F3E5AB", fuente="georgia"),
        _img("Logo", 38, 86, 24, 7),
    ]


def pl_minimal():
    return _fondo("color", CREMA), [
        _forma("Barra", "rect", 8, 8, 12, 1.2, ROJO),
        _titulo(8, 12, 84, 34, fuente="arialblack", color=NEGRO, alin_h="izquierda", alin_v="arriba", interlineado=1.0),
        _sub(8, 47, 84, 6, color=NEGRO, alin_h="izquierda"),
        _fecha(8, 70, 60, 7, color=ROJO, fuente="arialblack", alin_h="izquierda", fmt_fecha="corto"),
        _hora(8, 77, 40, 5, color=NEGRO, alin_h="izquierda"),
        _lugar(8, 83, 60, 5, color=NEGRO, alin_h="izquierda"),
        _img("Logo", 70, 82, 22, 10, alin_h="derecha"),
    ]


def pl_pop():
    return _fondo("color", CIAN), [
        _cuad(_forma("Círculo rosa", "elipse", 0, 0, 0, 0, ROSA), 78, 18, 55),
        _cuad(_forma("Círculo amarillo", "elipse", 0, 0, 0, 0, AMARILLO), 18, 72, 60),
        _titulo(6, 28, 88, 24, fuente="impact", color=BLANCO, borde=12, borde_color=NEGRO, sombra=True, sombra_color=NEGRO, sombra_op=100, sombra_x=0.8, sombra_y=0.8, sombra_blur=0),
        _sub(10, 53, 80, 6, color=NEGRO, fuente="arialblack", negrita=True),
        _forma("Etiqueta", "rect", 20, 63, 60, 13, NEGRO, radio=2),
        _fecha(22, 64, 56, 6.5, color=AMARILLO, fuente="impact"),
        _hora(30, 70.5, 40, 4.5, color=BLANCO),
        _lugar(8, 80, 84, 5, color=NEGRO, negrita=True),
        _img("Logo", 38, 88, 24, 8),
    ]


def pl_retro():
    return _fondo("degradado", "#FF9F1C", "#E4405F", 180), [
        _cuad(_forma("Sol", "elipse", 0, 0, 0, 0, AMARILLO), 50, 34, 62),
        _forma("Franja 1", "rect", 0, 40, 100, 2.4, "#E4405F"),
        _forma("Franja 2", "rect", 0, 45, 100, 2.4, "#B5179E"),
        _forma("Franja 3", "rect", 0, 50, 100, 2.4, "#7209B7"),
        _titulo(6, 55, 88, 16, fuente="georgia", color=BLANCO, cursiva=True, sombra=True, sombra_color="#7209B7", sombra_op=100, sombra_x=0.5, sombra_y=0.5, sombra_blur=0),
        _sub(10, 71, 80, 5, color=BLANCO),
        _fecha(10, 77, 80, 6, color=AMARILLO, fuente="arialblack"),
        _lugar(10, 83.5, 80, 4.5, color=BLANCO),
        _img("Logo", 38, 89, 24, 8),
    ]


def pl_foto():
    return _fondo("color", NEGRO), [
        _img("Foto", 0, 0, 100, 62, ajuste="cubrir"),
        _forma("Banda", "rect", 0, 58, 100, 42, NEGRO),
        _titulo(6, 60, 88, 14, fuente="impact", color=BLANCO),
        _sub(8, 74, 84, 5, color="#CCCCCC"),
        _forma("Etiqueta fecha", "rect", 8, 80.5, 84, 8, ROSA, radio=1),
        _fecha(10, 81, 80, 7, color=BLANCO, fuente="impact"),
        _lugar(8, 90, 60, 5, color=BLANCO, alin_h="izquierda"),
        _img("Logo", 72, 89, 20, 7, alin_h="derecha"),
    ]


def pl_teatro():
    return _fondo("degradado", "#7A1023", "#2B0510", 180), [
        _forma("Telón izq.", "rect", 0, 0, 9, 100, "#4A0A15"),
        _forma("Telón der.", "rect", 91, 0, 9, 100, "#4A0A15"),
        _forma("Marco", "rect", 13, 6, 74, 88, NEGRO, 0, marco=0.3, marco_color=DORADO, radio=1),
        _t("Presenta", "— TEATRO —", 15, 10, 70, 4, color=DORADO, fuente="georgia", negrita=False, espaciado=0.3),
        _titulo(15, 18, 70, 26, fuente="georgia", color=BLANCO),
        _sub(15, 46, 70, 6, color="#F3D9A4", fuente="georgia", cursiva=True),
        _fecha(15, 62, 70, 6, color=DORADO, fuente="georgia"),
        _hora(25, 68, 50, 4.5, color=BLANCO, fuente="georgia"),
        _lugar(15, 74, 70, 4.5, color=BLANCO, fuente="georgia"),
        _img("Logo", 38, 82, 24, 8),
    ]


def pl_micro():
    return _fondo("color", "#050505"), [
        _cuad(_forma("Foco", "elipse", 0, 0, 0, 0, "#FFF3C4", 22), 50, 34, 85),
        _img("Foto", 25, 12, 50, 40),
        _t("Etiqueta", "STAND UP", 10, 55, 80, 4.5, color=AMARILLO, fuente="bahn", espaciado=0.4),
        _titulo(6, 60, 88, 14, fuente="bahn", color=BLANCO),
        _sub(10, 74, 80, 5, color="#BBBBBB"),
        _fecha(10, 80, 80, 5.5, color=AMARILLO, fuente="bahn"),
        _lugar(10, 86, 80, 4.5, color=BLANCO),
        _img("Logo", 40, 91.5, 20, 6),
    ]


def pl_fanzine():
    return _fondo("color", "#EFE9DC", efectos=[]), [
        _forma("Recorte 1", "rect", 6, 10, 72, 14, NEGRO, giro=-3),
        _titulo(8, 11, 68, 12, texto="TÍTULO", fuente="courier", color=BLANCO, giro=-3),
        _forma("Recorte 2", "rect", 22, 25, 72, 14, ROJO, giro=2),
        _t("Título 2", "DEL SHOW", 24, 26, 68, 12, campo="texto", fuente="courier", color=BLANCO, giro=2, mayus=True),
        _img("Foto", 10, 42, 80, 30, ajuste="cubrir", giro=-1.5, marco=1, marco_color=BLANCO),
        _forma("Cinta", "rect", 40, 40, 20, 4, AMARILLO, 85, giro=8),
        _fecha(6, 75, 88, 6, color=NEGRO, fuente="courier"),
        _lugar(6, 82, 88, 5, color=NEGRO, fuente="courier"),
        _img("Logo", 38, 89, 24, 8),
    ]


# ---------------- PORTADAS (van encima del vídeo) ----------------
def _ptit(x, y, w, h, texto="TÍTULO DEL VÍDEO", **kw):
    kw.setdefault("mayus", True)
    kw.setdefault("tam", 30)
    return _t("Título", texto, x, y, w, h, campo="texto", **kw)


def _psub(x, y, w, h, texto="Subtítulo", **kw):
    kw.setdefault("negrita", False)
    kw.setdefault("tam", 12)
    return _t("Subtítulo", texto, x, y, w, h, campo="texto", **kw)


def _fp():
    return _fondo("color", NEGRO, opacidad=0)


def pp_banda():
    return _fp(), [_forma("Banda", "rect", 0, 60, 100, 18, NEGRO, 75),
                   _ptit(6, 61, 88, 11, fuente="impact", color=BLANCO), _psub(8, 72, 84, 5, color=AMARILLO)]


def pp_gigante():
    return _fp(), [_ptit(4, 14, 92, 24, fuente="impact", color=BLANCO, borde=12, borde_color=NEGRO),
                   _psub(8, 38, 84, 6, color=AMARILLO, borde=8, borde_color=NEGRO, negrita=True)]


def pp_pegatina():
    return _fp(), [_forma("Pegatina", "rect", 8, 62, 84, 15, AMARILLO, giro=-5, radio=1.5, sombra=True, sombra_op=60),
                   _ptit(11, 63, 78, 10, fuente="arialblack", color=NEGRO, giro=-5),
                   _psub(14, 72, 72, 4, color=NEGRO, giro=-5)]


def pp_bocadillo():
    return _fp(), [_forma("Bocadillo", "bocadillo", 10, 12, 80, 26, BLANCO, marco=0.6, marco_color=NEGRO, margen=3),
                   _ptit(15, 14, 70, 13, fuente="comic", color=NEGRO), _psub(10, 70, 80, 5, color=BLANCO, borde=8, borde_color=NEGRO, negrita=True)]


def pp_neon():
    return _fp(), [_forma("Marco neón", "rect", 5, 12, 90, 76, NEGRO, 0, marco=1.2, marco_color=ROSA, radio=3,
                          sombra=True, sombra_color=ROSA, sombra_op=90, sombra_x=0, sombra_y=0, sombra_blur=2),
                   _ptit(10, 66, 80, 12, fuente="impact", color=BLANCO, sombra=True, sombra_color=ROSA, sombra_op=100, sombra_x=0, sombra_y=0, sombra_blur=2),
                   _psub(12, 78, 76, 5, color=CIAN)]


def pp_cine():
    return _fp(), [_forma("Franja arriba", "rect", 0, 0, 100, 13, NEGRO), _forma("Franja abajo", "rect", 0, 82, 100, 18, NEGRO),
                   _ptit(8, 83, 84, 10, fuente="georgia", color="#F3E5AB"), _psub(10, 93, 80, 4, color=DORADO, fuente="georgia", cursiva=True)]


def pp_minimal():
    return _fp(), [_forma("Barra", "rect", 7, 74, 3, 13, AMARILLO),
                   _ptit(12, 74, 80, 9, fuente="arialblack", color=BLANCO, alin_h="izquierda", sombra=True),
                   _psub(12, 83, 80, 4.5, color=BLANCO, alin_h="izquierda", sombra=True)]


def pp_episodio():
    return _fp(), [_cuad(_forma("Círculo", "elipse", 0, 0, 0, 0, ROJO, marco=0.6, marco_color=BLANCO), 22, 20, 30),
                   _cuad(_t("Número", "#1", 0, 0, 0, 0, campo="texto", fuente="impact", color=BLANCO), 22, 20, 20),
                   _forma("Banda", "rect", 0, 70, 100, 14, NEGRO, 70),
                   _ptit(6, 71, 88, 8, fuente="impact", color=BLANCO), _psub(8, 79, 84, 4, color=AMARILLO)]


def pp_noticia():
    return _fp(), [_forma("Rótulo", "rect", 5, 66, 38, 6, ROJO), _t("Antetítulo", "ÚLTIMA HORA", 6, 66.5, 36, 5, campo="texto", fuente="arialblack", color=BLANCO),
                   _forma("Faldón", "rect", 5, 72, 90, 12, BLANCO, 95),
                   _ptit(7, 73, 86, 10, texto="Titular de la noticia", mayus=False, fuente="arialblack", color=NEGRO, alin_h="izquierda")]


def pp_pop():
    return _fp(), [_cuad(_forma("Círculo", "elipse", 0, 0, 0, 0, AMARILLO), 80, 16, 34),
                   _forma("Caja", "rect", 6, 62, 88, 18, ROSA, giro=2),
                   _ptit(9, 63, 82, 11, fuente="impact", color=BLANCO, borde=8, borde_color=NEGRO, giro=2),
                   _psub(10, 74, 80, 4.5, color=NEGRO, negrita=True, giro=2)]


# ---------------- ANIMACIONES ----------------
def pa_neon():
    fo, cs = pl_neon()
    fo.update(mov=True)
    tiempos = [0.2, 0.4, 0.8, 1.6, 2.0, 2.4, 2.8, 3.1, 3.5]
    efectos = ["barrido", "fundido", "zoom", "fundido", "barrido", "deslizar_izq", "deslizar_der", "fundido", "pop"]
    for c, t, e in zip(cs, tiempos, efectos):
        _a(c, e, t, 0.6)
    cs[2]["anim"]["durante"] = "latido"
    return fo, cs, {"duracion": 8}


def pa_comic():
    fo, cs = pl_comic()
    for i, c in enumerate(cs):
        _a(c, "pop", 0.2 + i * 0.35, 0.55)
    cs[0]["anim"]["durante"] = "latido"
    return fo, cs, {"duracion": 7}


def pa_cine():
    fo, cs = pl_cine()
    for i, c in enumerate(cs):
        _a(c, "fundido", 0.3 + i * 0.6, 1.0)
    cs[2]["anim"].update(ent="zoom", durante="zoom_lento", ent_dur=1.4)
    return fo, cs, {"duracion": 10}


def pa_minimal():
    fo, cs = pl_minimal()
    for i, c in enumerate(cs):
        _a(c, "deslizar_izq" if i % 2 == 0 else "fundido", 0.2 + i * 0.3, 0.5)
    cs[0]["anim"]["ent"] = "barrido"
    cs[1]["anim"].update(ent="ninguna", texto="maquina", texto_dur=1.2)
    return fo, cs, {"duracion": 7}


def pa_pop():
    fo, cs = pl_pop()
    efectos = ["zoom", "zoom", "pop", "deslizar_abajo", "deslizar_izq", "pop", "fundido", "deslizar_arriba", "fundido"]
    for i, (c, e) in enumerate(zip(cs, efectos)):
        _a(c, e, 0.1 + i * 0.3, 0.55)
    cs[0]["anim"]["durante"] = "flotar"
    cs[1]["anim"]["durante"] = "flotar"
    cs[2]["anim"]["durante"] = "latido"
    return fo, cs, {"duracion": 7}


def pa_retro():
    fo, cs = pl_retro()
    _a(cs[0], "deslizar_abajo", 0.2, 1.4, durante="zoom_lento")
    for i, c in enumerate(cs[1:4]):
        _a(c, "barrido", 0.8 + i * 0.25, 0.6)
    for i, c in enumerate(cs[4:]):
        _a(c, "fundido", 1.8 + i * 0.4, 0.8)
    return fo, cs, {"duracion": 8}


def pa_foto():
    fo, cs = pl_foto()
    _a(cs[0], "fundido", 0, 0.8, durante="zoom_lento")
    _a(cs[1], "deslizar_abajo", 0.6, 0.6)
    for i, c in enumerate(cs[2:]):
        _a(c, "deslizar_izq" if i % 2 == 0 else "deslizar_der", 1.0 + i * 0.3, 0.5)
    return fo, cs, {"duracion": 8}


def pa_teatro():
    fo, cs = pl_teatro()
    # telón que se abre: dos paños que tapan y salen hacia los lados
    telon_i = _forma("Telón (abre izq.)", "rect", 0, 0, 50, 100, "#4A0A15")
    telon_d = _forma("Telón (abre der.)", "rect", 50, 0, 50, 100, "#4A0A15")
    _a(telon_i, "ninguna", 0, 0, sale=1.4, sal="deslizar_izq", sal_dur=1.0)
    _a(telon_d, "ninguna", 0, 0, sale=1.4, sal="deslizar_der", sal_dur=1.0)
    for i, c in enumerate(cs):
        _a(c, "fundido", 1.6 + i * 0.35, 0.7)
    _a(cs[0], "ninguna", 0, 0)
    _a(cs[1], "ninguna", 0, 0)
    cs[4]["anim"]["durante"] = "zoom_lento"
    return fo, cs + [telon_i, telon_d], {"duracion": 9}


def pa_micro():
    fo, cs = pl_micro()
    _a(cs[0], "zoom", 0.1, 1.2, durante="latido")
    _a(cs[1], "fundido", 0.6, 0.8)
    _a(cs[2], "ninguna", 1.2, 0, texto="maquina", texto_dur=0.6)
    _a(cs[3], "pop", 1.8, 0.6)
    for i, c in enumerate(cs[4:]):
        _a(c, "deslizar_arriba", 2.4 + i * 0.3, 0.5)
    return fo, cs, {"duracion": 8}


def pa_fanzine():
    fo, cs = pl_fanzine()
    for i, c in enumerate(cs):
        _a(c, "pop" if i in (0, 2, 5) else "fundido", 0.2 + i * 0.35, 0.45)
    cs[1]["anim"].update(ent="ninguna", texto="maquina", texto_dur=0.7)
    cs[3]["anim"].update(ent="ninguna", texto="maquina", texto_dur=0.7)
    cs[4]["anim"]["durante"] = "flotar"
    return fo, cs, {"duracion": 8}



# ---------------- CARTELES DE STAND-UP (segunda tanda, inspirados en carteles de comedia) ----------------
MORADO2, VINO, KRAFT, NARANJA2, TURQUESA, MARINO, LILA = "#5B2A86", "#3B0A2A", "#E9DFD0", "#F28C28", "#1FB5B0", "#1E2A78", "#C9A7EB"


def _circulo_precio(cx, cy, s, color, etiqueta, precio, texto_col=BLANCO, nombre="Precio"):
    """Círculo con su etiqueta (GENERAL, VIP…) y el precio dentro."""
    return [
        _cuad(_forma("Círculo " + etiqueta.lower(), "elipse", 0, 0, 0, 0, color, sombra=True, sombra_op=35, sombra_x=0.3, sombra_y=0.5, sombra_blur=0.8), cx, cy, s),
        _cuad(_t("Etiqueta " + etiqueta.lower(), etiqueta, 0, 0, 0, 0, color=texto_col, negrita=False, espaciado=0.15, tam=5), cx, cy, s, (0.15, 0.2, 0.7, 0.2)),
        _cuad(_t(nombre, precio, 0, 0, 0, 0, campo="texto", color=texto_col, fuente="arialblack", tam=14), cx, cy, s, (0.12, 0.4, 0.76, 0.34)),
    ]


def pl_cinta():
    return _fondo("color", "#F5C400"), [
        _t("Presenta", "NOMBRE DE TU CLUB", 6, 4, 50, 9, campo="texto", color=VINO, fuente="bahn", alin_h="izquierda", alin_v="arriba", tam=7),
        _img("Logo", 74, 4, 20, 10, marco=0.3, marco_color=VINO, editable=False),
        _img("Foto", 14, 12, 50, 42),
        *_circulo_precio(78, 26, 26, ROJO, "GENERAL", "15€"),
        *_circulo_precio(66, 38, 22, "#E8344E", "VIP", "25€", nombre="Precio VIP"),
        _forma("Pliegue", "rect", 7, 66, 10, 9, "#3E1A63", giro=-6),
        _forma("Cinta 1", "rect", 4, 54, 82, 11, MORADO2, giro=-6),
        _titulo(7, 54.5, 76, 10, texto="STAND-UP", color="#F5C400", fuente="arialblack"),
        _forma("Cinta 2", "rect", 13, 64.5, 82, 11, MORADO2, giro=-6),
        _t("Título 2", "COMEDIA", 16, 65, 76, 10, campo="texto", color="#F5C400", fuente="arialblack", mayus=True, giro=-6),
        _fecha(36, 77, 58, 5, color=VINO, fuente="arialblack", alin_h="derecha", tam=9),
        _hora(36, 82, 58, 4.5, color=VINO, fuente="arialblack", alin_h="derecha", tam=8),
        _forma("Línea 1", "linea", 6, 88, 88, 0.4, VINO),
        _t("Llamada", "¡ASEGURA HOY TU SITIO!", 6, 89, 36, 8, color=ROJO, fuente="arialblack", alin_h="izquierda", tam=6),
        _entradas(44, 89, 50, 8, texto="Entradas en taquilla y en la web", color=VINO, alin_h="izquierda", tam=6),
        _forma("Línea 2", "linea", 6, 98, 88, 0.4, VINO),
    ]


def pl_rasgado():
    return _fondo("color", "#F7C600"), [
        _forma("Papel", "rect", 58, -10, 70, 125, KRAFT, giro=4),
        _t("Fondo de letras", "COMEDY NIGHT", -4, 8, 70, 60, color="#F7C600", borde=3, borde_color=BLANCO, opacidad=35, fuente="arialblack", tam=40, interlineado=0.8),
        _t("Presenta", "TU CLUB\nPRESENTA", 6, 5, 36, 10, campo="texto", color=NEGRO, fuente="bahn", alin_h="izquierda", alin_v="arriba", tam=6),
        _t("Precio", "10€", 66, 4, 30, 9, campo="texto", color=NEGRO, fuente="impact", alin_h="derecha", tam=12),
        _t("Etiqueta precio", "ENTRADA", 66, 13, 30, 4, color=NEGRO, negrita=False, alin_h="derecha", tam=4),
        _forma("Etiqueta negra", "rect", 70, 17.5, 26, 4.5, NEGRO),
        _t("Extra", "BEBIDA INCLUIDA", 70, 17.8, 26, 4, campo="texto", color=BLANCO, negrita=False, tam=3.5),
        _img("Foto", 22, 16, 62, 52, efectos=[{"e": "bn", "i": 100, "c1": "#000000", "c2": "#FFFFFF"}]),
        _titulo(5, 60, 66, 17, texto="NOCHE DE COMEDIA", color=NEGRO, fuente="arialblack", alin_h="izquierda", interlineado=0.85, borde=3, borde_color=BLANCO),
        _t("Con", "con", 14, 78, 12, 6, color=BLANCO, fuente="georgia", cursiva=True, negrita=False, tam=7, alin_h="derecha"),
        _t("Artista", "NOMBRE ARTISTA", 27, 78, 40, 6, campo="texto", color=NEGRO, fuente="arialblack", alin_h="izquierda", tam=5, interlineado=0.9),
        _fecha(70, 78, 26, 12, color=NEGRO, fuente="bahn", alin_h="derecha", fmt_fecha="corto", tam=6),
        _lugar(5, 89, 36, 6, color=NEGRO, alin_h="izquierda", negrita=True, tam=4),
        _forma("Separador", "rect", 43, 89, 0.4, 6, NEGRO),
        _t("Redes", "@turedsocial", 46, 90, 30, 4, campo="texto", color=NEGRO, negrita=False, alin_h="izquierda", tam=4, espaciado=0.1),
    ]


def pl_marco_naranja():
    return _fondo("degradado", "#FDB813", "#E8590C", 160), [
        _t("Presenta", "TU CLUB PRESENTA", 15, 5, 70, 4, campo="texto", color=BLANCO, fuente="bahn", espaciado=0.1, tam=4),
        _forma("Marco", "rect", 13, 10, 74, 27, NEGRO, 0, marco=0.8, marco_color=BLANCO, radio=2),
        _titulo(17, 12, 66, 22, texto="STAND UP COMEDY", color=BLANCO, fuente="arialblack", interlineado=0.9),
        _forma("Pegatina", "rect", 70, 7, 18, 6, ROJO, radio=1, giro=-6),
        _t("Pegatina texto", "¡RISAS!", 70, 7.3, 18, 5.4, campo="texto", color=BLANCO, fuente="arialblack", giro=-6, tam=4),
        _img("Foto", 8, 38, 84, 50, ajuste="cubrir", alin_v="arriba"),
        _forma("Tira 1", "rect", 4, 55, 34, 5.5, BLANCO, giro=-6),
        _fecha(5, 55.3, 32, 5, color=NARANJA2, fuente="arialblack", giro=-6, tam=4, fmt_fecha="corto"),
        _forma("Tira 2", "rect", 2, 62, 38, 5.5, BLANCO, giro=-3),
        _lugar(3, 62.3, 36, 5, color=NARANJA2, fuente="arialblack", giro=-3, tam=3.5, negrita=True),
        _forma("Tira 3", "rect", 62, 55, 34, 5.5, BLANCO, giro=6),
        _t("Artista", "ARTISTA 1", 63, 55.3, 32, 5, campo="texto", color=NARANJA2, fuente="arialblack", giro=6, tam=4),
        _forma("Tira 4", "rect", 60, 62, 38, 5.5, BLANCO, giro=3),
        _t("Artista 2", "ARTISTA 2", 61, 62.3, 36, 5, campo="texto", color=NARANJA2, fuente="arialblack", giro=3, tam=4),
        _t("Teloneros", "TELONEROS", 15, 87, 70, 3, color=BLANCO, negrita=False, espaciado=0.2, tam=3),
        _t("Nombres teloneros", "Nombre · Nombre · Nombre", 10, 90, 80, 3.5, campo="texto", color=BLANCO, tam=4),
        _entradas(6, 94.5, 88, 3.5, texto="Entrada 8€ · Puertas a las 20:30 · Venta anticipada en la web", color=BLANCO, negrita=True, tam=3),
    ]


def pl_duo():
    return _fondo("color", "#2E9BE8"), [
        _forma("Mitad lila", "rect", 50, 0, 50, 100, "#B36BE0"),
        _t("Presenta", "TU CLUB PRESENTA", 10, 3, 80, 3.5, campo="texto", color=BLANCO, negrita=False, espaciado=0.4, tam=3),
        _forma("Fondo título", "rect", 14, 13, 74, 13, AMARILLO, giro=-2),
        _forma("Pegatina", "rect", 16, 8.5, 36, 6, "#C86BD8", giro=-4),
        _t("Antetítulo", "STAND-UP", 17, 8.8, 34, 5.4, campo="texto", color=BLANCO, fuente="arialblack", giro=-4, tam=5),
        _titulo(12, 12, 78, 15, texto="COMEDY", color=NEGRO, fuente="impact"),
        _t("Día", "31", 3, 30, 14, 8, campo="texto", color=BLANCO, fuente="impact", tam=10),
        _t("Mes", "MAYO", 3, 38, 14, 4, campo="texto", color=BLANCO, fuente="bahn", tam=4),
        _img("Foto", 12, 27, 80, 52, efectos=[{"e": "duotono", "i": 100, "c1": "#1B1464", "c2": "#FFFFFF"}]),
        _forma("Faja", "rect", 8, 76, 84, 7, BLANCO, giro=-1),
        _t("Artistas", "ARTISTA 1 · ARTISTA 2 · ARTISTA 3", 10, 76.6, 80, 5.8, campo="texto", color="#1565C0", fuente="arialblack", giro=-1, tam=4.5),
        _entradas(6, 86, 88, 4, texto="PUERTAS 20:00 · ENTRADA 10€", color=BLANCO, negrita=True, espaciado=0.05, tam=4),
        _img("Logo", 8, 91, 22, 7, editable=False),
        _img("Logo 2", 39, 91, 22, 7, editable=False),
        _img("Logo 3", 70, 91, 22, 7, editable=False),
    ]


def pl_rojo_micro():
    return _fondo("color", "#E63946"), [
        _fecha(8, 3, 84, 3.5, color=BLANCO, tam=3.5, fmt_fecha="largo"),
        _titulo(6, 7, 88, 18, texto="STAND-UP COMEDIA", color=AMARILLO, fuente="impact", interlineado=0.9, sombra=True, sombra_color="#8B0F1A", sombra_op=100, sombra_x=0.5, sombra_y=0.5, sombra_blur=0),
        _forma("Etiqueta", "rect", 18, 26, 64, 5.5, NEGRO),
        _t("Artista", "TU NOMBRE DE CÓMICO", 19, 26.3, 62, 5, campo="texto", color=BLANCO, fuente="arialblack", tam=4),
        _t("Precio", "PRECIO ENTRADA: 10€ (INCLUYE DOS CERVEZAS)", 10, 33, 80, 3.5, campo="texto", color=AMARILLO, tam=3),
        _cuad(_img("Foto", 0, 0, 0, 0, forma="elipse", ajuste="cubrir", marco=1.2, marco_color=BLANCO), 52, 56, 46),
        _cuad(_forma("Rayo 1", "estrella", 0, 0, 0, 0, AMARILLO, giro=12), 16, 46, 12),
        _cuad(_forma("Rayo 2", "estrella", 0, 0, 0, 0, AMARILLO, giro=-10), 86, 66, 10),
        _img("Micro", 4, 56, 30, 22, editable=False),
        _t("Redes", "@turedsocial      @turedsocial      @turedsocial", 6, 82, 88, 3.5, campo="texto", color=BLANCO, negrita=False, tam=3),
        _lugar(6, 87, 60, 7, texto="Dirección de la sala\nCiudad", color=BLANCO, alin_h="izquierda", tam=3.5),
        _forma("Caja logo", "rect", 76, 86, 18, 10, NEGRO, 0, marco=0.3, marco_color=BLANCO),
        _img("Logo", 77, 87, 16, 8),
    ]


def pl_turquesa():
    return _fondo("color", TURQUESA), [
        _forma("Etiqueta fecha", "rect", 22, 3, 56, 4.5, ROJO, radio=1),
        _fecha(23, 3.3, 54, 4, color=BLANCO, tam=3.5, fmt_fecha="corto"),
        _titulo(6, 9, 88, 18, texto="STAND-UP COMEDIA", color=AMARILLO, fuente="impact", interlineado=0.9, sombra=True, sombra_color=ROJO, sombra_op=100, sombra_x=0.6, sombra_y=0.6, sombra_blur=0),
        _img("Foto", 4, 29, 48, 55, ajuste="contener", alin_v="abajo"),
        _t("Artista", "TU NOMBRE DE CÓMICO", 52, 36, 44, 22, campo="texto", color=AMARILLO, fuente="impact", interlineado=0.9, sombra=True, sombra_color="#0B5F5C", sombra_op=100, sombra_x=0.4, sombra_y=0.4, sombra_blur=0),
        _forma("Etiqueta precio", "rect", 54, 61, 40, 9, ROJO, radio=1),
        _t("Precio", "PRECIO ENTRADA: 10€\nincluye dos cervezas", 55, 61.5, 38, 8, campo="texto", color=BLANCO, tam=3.5),
        _forma("Pie", "rect", 0, 86, 100, 14, "#168F8B"),
        _lugar(6, 88, 50, 8, texto="Dirección de la sala\nCiudad", color=BLANCO, alin_h="izquierda", tam=3.5),
        _t("Redes", "@turedsocial", 50, 89, 26, 4, campo="texto", color=BLANCO, negrita=False, tam=3),
        _img("Logo", 78, 87.5, 16, 10, editable=False),
    ]


def pl_naranja_sonrisa():
    return _fondo("color", "#F7931E"), [
        _fecha(8, 3, 84, 3.5, color=BLANCO, tam=3.5),
        _titulo(6, 7, 88, 18, texto="STAND-UP COMEDIA", color=BLANCO, fuente="arialblack", interlineado=0.9),
        _cuad(_forma("Círculo", "elipse", 0, 0, 0, 0, "#FFB547"), 50, 46, 50),
        _cuad(_img("Foto", 0, 0, 0, 0, forma="elipse", ajuste="cubrir"), 50, 46, 46),
        _t("Artista", "Tu nombre de cómica", 10, 64, 80, 8, campo="texto", color=BLANCO, fuente="georgia", cursiva=True, negrita=True, tam=9),
        _forma("Etiqueta precio", "rect", 22, 74, 56, 8, "#2B1B10", radio=1),
        _t("Precio", "PRECIO ENTRADA: 10€\nincluye dos cervezas", 23, 74.5, 54, 7, campo="texto", color=AMARILLO, tam=3.5),
        _lugar(10, 85, 80, 6, texto="Dirección de la sala · Ciudad", color=BLANCO, negrita=True, tam=3.5),
        _img("Logo", 6, 90, 16, 8, editable=False),
        _t("Web", "www.tuweb.com", 60, 93, 34, 3, campo="texto", color=BLANCO, negrita=False, alin_h="derecha", tam=3),
    ]


def pl_azul_ola():
    return _fondo("color", MARINO), [
        _cuad(_forma("Ola", "elipse", 0, 0, 0, 0, "#2FB3C4"), 95, 70, 110),
        _t("Presenta", "NOMBRE DE TU CLUB", 6, 4, 60, 4, campo="texto", color=BLANCO, alin_h="izquierda", tam=3.5),
        _titulo(5, 9, 68, 18, texto="STAND-UP COMEDIA", color=BLANCO, fuente="arialblack", cursiva=True, alin_h="izquierda", interlineado=0.9),
        _img("Icono", 74, 8, 20, 16, editable=False),
        _t("Etiqueta general", "GENERAL", 6, 31, 18, 3, color="#9FB4FF", negrita=False, alin_h="izquierda", tam=3),
        _t("Precio", "15€", 6, 34, 18, 7, campo="texto", color=AMARILLO, fuente="arialblack", alin_h="izquierda", tam=9),
        _t("Etiqueta VIP", "VIP", 26, 31, 18, 3, color="#9FB4FF", negrita=False, alin_h="izquierda", tam=3),
        _t("Precio VIP", "25€", 26, 34, 18, 7, campo="texto", color=AMARILLO, fuente="arialblack", alin_h="izquierda", tam=9),
        _fecha(6, 46, 46, 5, color=AMARILLO, fuente="arialblack", alin_h="izquierda", tam=5, fmt_fecha="corto"),
        _hora(6, 51, 46, 4, color=AMARILLO, alin_h="izquierda", tam=4),
        _sub(6, 57, 46, 12, texto="Únete a una noche de risas con los mejores cómicos de la ciudad.", color=BLANCO, alin_h="izquierda", alin_v="arriba", tam=3.5),
        _img("Foto", 46, 34, 54, 66, ajuste="contener", alin_v="abajo"),
        _forma("Caja reserva", "rect", 6, 72, 44, 12, MARINO, 0, marco=0.3, marco_color=AMARILLO, radio=1.5),
        _t("Llamada", "¡ASEGURA TU SITIO!", 8, 73, 40, 4, color=AMARILLO, alin_h="izquierda", tam=4),
        _entradas(8, 77.5, 40, 6, texto="Reservas: 600 000 000", color=BLANCO, alin_h="izquierda", tam=3.5),
        _img("Logo", 6, 88, 18, 9, editable=False),
    ]


def pl_psicodelico():
    capas = []
    colores = ["#FF4FA3", "#FFD400", "#7B2FF7", "#FF7A1A", "#00C2FF", "#FF4FA3", "#FFD400"]
    for i, col in enumerate(colores):
        capas.append(_cuad(_forma(f"Anillo {i + 1}", "elipse", 0, 0, 0, 0, col), 50, 36, 150 - i * 20))
    return _fondo("color", "#FF4FA3"), capas + [
        _cuad(_img("Foto", 0, 0, 0, 0, forma="elipse", ajuste="cubrir", marco=1, marco_color=BLANCO), 50, 36, 34),
        *_circulo_precio(84, 52, 18, AMARILLO, "VIP", "25€", texto_col=NEGRO, nombre="Precio VIP"),
        *_circulo_precio(16, 52, 18, "#00C2FF", "GENERAL", "15€", texto_col=NEGRO),
        _forma("Banda", "rect", 0, 62, 100, 36, "#3A0CA3"),
        _t("Presenta", "NOMBRE DE TU CLUB", 10, 64, 80, 4, campo="texto", color=BLANCO, tam=3.5),
        _titulo(6, 68, 88, 15, texto="STAND-UP COMEDIA", color=AMARILLO, fuente="impact", interlineado=0.9),
        _fecha(6, 85, 44, 5, color=BLANCO, fuente="arialblack", alin_h="izquierda", tam=4, fmt_fecha="corto"),
        _lugar(50, 85, 44, 10, texto="Dirección de la sala\nCiudad", color=BLANCO, alin_h="derecha", tam=3),
        _img("Logo", 6, 90.5, 16, 7, editable=False),
    ]


def pl_curso():
    filas = []
    for i, (dia, hora) in enumerate([("MARTES", "de 19 a 21 h"), ("MIÉRCOLES", "de 19 a 21 h"), ("SÁBADOS", "de 11 a 13 h")]):
        y = 50 + i * 7
        filas += [_forma(f"Día {i + 1}", "rect", 6, y, 24, 5.5, "#5B2A86", radio=1),
                  _t(f"Día {i + 1} texto", dia, 6, y + 0.2, 24, 5, campo="texto", color=BLANCO, tam=3.5),
                  _t(f"Horario {i + 1}", hora, 32, y + 0.2, 28, 5, campo="texto", color="#3B1E5E", negrita=False, alin_h="izquierda", tam=3.5)]
    return _fondo("color", LILA), [
        _forma("Fondo cabecera", "rect", 6, 8, 46, 7, "#5B2A86"),
        _t("Antetítulo", "CURSO DE", 7, 8.5, 44, 6, campo="texto", color=BLANCO, fuente="arialblack", tam=6),
        _titulo(6, 15, 70, 14, texto="STAND UP", color="#3B1E5E", fuente="arialblack", alin_h="izquierda"),
        _sub(6, 30, 56, 10, texto="Aprende a escribir y actuar tus propios monólogos con cómicos profesionales.", color="#3B1E5E", alin_h="izquierda", alin_v="arriba", tam=3.5),
        _t("Plazas", "PLAZAS LIMITADAS", 6, 43, 56, 5, campo="texto", color="#5B2A86", fuente="arialblack", alin_h="izquierda", tam=5),
        *filas,
        _img("Foto", 46, 50, 54, 50, ajuste="contener", alin_v="abajo", alin_h="derecha"),
        _t("Redes", "@turedsocial\n@turedsocial", 6, 74, 40, 7, campo="texto", color="#3B1E5E", negrita=False, alin_h="izquierda", tam=3.5),
        _lugar(6, 82, 44, 7, texto="Dirección de la escuela\nCiudad", color="#3B1E5E", alin_h="izquierda", tam=3.5),
        _img("Logo", 6, 90, 18, 8, editable=False),
    ]


def animar_auto(fabrica, duracion=8):
    """Versión animada automática de un cartel: entra todo escalonado, cada cosa con un efecto que le pega."""
    def f():
        fo, cs = fabrica()[:2]
        visibles = 0
        for c in cs:
            grande = c["w"] > 80 and c["h"] > 80
            if grande:  # fondos y anillos grandes: aparecen ya al principio
                _a(c, "fundido", 0, 0.5)
                continue
            t = round(0.2 + visibles * 0.22, 2)
            visibles += 1
            if c["tipo"] == "imagen":
                _a(c, "fundido", t, 0.8, durante="zoom_lento" if c["nombre"].startswith("Foto") else "nada")
            elif c.get("texto") == "" and c.get("campo") == "fijo":   # formas
                _a(c, "pop" if c.get("forma") in ("elipse", "estrella", "corazon") else "barrido", t, 0.5)
            elif c["nombre"].startswith("Título"):
                _a(c, "zoom", t, 0.6, durante="latido")
            else:
                _a(c, "deslizar_arriba", t, 0.5)
        return fo, cs, {"duracion": duracion}
    return f


NUEVOS_CARTELES = [("cinta", "Cinta y precios", pl_cinta), ("rasgado", "Papel rasgado", pl_rasgado),
                   ("marco_naranja", "Marco naranja", pl_marco_naranja), ("duo", "Dúo de color", pl_duo),
                   ("rojo_micro", "Rojo con micro", pl_rojo_micro), ("turquesa", "Turquesa cómico", pl_turquesa),
                   ("naranja_sonrisa", "Naranja y sonrisa", pl_naranja_sonrisa), ("azul_ola", "Azul con ola", pl_azul_ola),
                   ("psicodelico", "Psicodélico", pl_psicodelico), ("curso", "Curso o taller", pl_curso)]


PLANTILLAS_SALIDA = {
    "cartel": [("neon", "Neón de club", pl_neon), ("comic", "Cómic ¡Pum!", pl_comic), ("cine", "Cine clásico", pl_cine),
               ("minimal", "Minimal", pl_minimal), ("pop", "Pop art", pl_pop), ("retro", "Retro 70", pl_retro),
               ("foto", "Foto protagonista", pl_foto), ("teatro", "Teatro", pl_teatro), ("micro", "Stand-up y foco", pl_micro),
               ("fanzine", "Fanzine", pl_fanzine)] + NUEVOS_CARTELES,
    "animacion": [("neon", "Neón que parpadea", pa_neon), ("comic", "Cómic a golpes", pa_comic), ("cine", "Títulos de cine", pa_cine),
                  ("minimal", "Minimal con máquina", pa_minimal), ("pop", "Pop con rebote", pa_pop), ("retro", "Atardecer retro", pa_retro),
                  ("foto", "Foto que se acerca", pa_foto), ("teatro", "Se abre el telón", pa_teatro), ("micro", "Foco y micro", pa_micro),
                  ("fanzine", "Fanzine recortado", pa_fanzine)] +
                 [(k, n + " (animado)", animar_auto(f)) for k, n, f in NUEVOS_CARTELES],
    "portada": [("banda", "Banda inferior", pp_banda), ("gigante", "Título gigante", pp_gigante), ("pegatina", "Pegatina", pp_pegatina),
                ("bocadillo", "Bocadillo de cómic", pp_bocadillo), ("neon", "Marco neón", pp_neon), ("cine", "Cine (franjas)", pp_cine),
                ("minimal", "Minimal", pp_minimal), ("episodio", "Número de episodio", pp_episodio), ("noticia", "Última hora", pp_noticia),
                ("pop", "Pop", pp_pop)],
}


def aplicar_plantilla(p, clave):
    """Rellena la pieza nueva con el diseño de una plantilla, adaptado a su formato."""
    lista = dict((k, (n, f)) for k, n, f in PLANTILLAS_SALIDA.get(p["tipo"], []))
    if clave not in lista:
        return p
    nombre, fabrica = lista[clave]
    r = fabrica()
    fo, cajas_ = r[0], r[1]
    extra = r[2] if len(r) > 2 else {}
    W, H = p["ancho"], p["alto"]
    m = min(W, H)
    horizontal = W > H * 1.15
    for c in cajas_:
        if "_cuad" in c:
            cx, cy, s, (fx, fy, fw, fh) = c.pop("_cuad")
            sw, sh = s * m / W, s * m / H
            c["x"], c["y"] = round(cx - sw / 2 + fx * sw, 1), round(cy - sh / 2 + fy * sh, 1)
            c["w"], c["h"] = round(sw * fw, 1), round(sh * fh, 1)
        elif horizontal and c["tipo"] == "texto" and c.get("campo") != "fijo":
            # en horizontal los textos se estrechan un poco hacia el centro para no quedar como cintas
            c["x"], c["w"] = round(50 - (50 - c["x"]) * 0.75, 1), round(c["w"] * 0.75, 1)
        if c["tipo"] == "texto" and c.get("forma") == "linea":
            c["h"] = max(0.3, round(0.5 * m / H, 2))
    p["fondo"] = dict(fondo_defecto(p["tipo"]), **fo)
    p["cajas"] = cajas_
    p.update(extra)
    p["nombre"] = nombre + " · " + FORMATOS.get(p.get("formato"), {}).get("nombre", f"{W}×{H}")
    p["plantilla"] = clave
    return p


@functools.lru_cache(maxsize=4)
def _fondo_muestra(w, h):
    """Imagen de ejemplo para enseñar las portadas (que van encima de un vídeo)."""
    im = ImageOps.colorize(Image.linear_gradient("L").resize((w, h)), "#2B3A55", "#C98B6B").convert("RGBA")
    d = ImageDraw.Draw(im)
    r = min(w, h) * 0.22
    d.ellipse((w / 2 - r, h * 0.42 - r, w / 2 + r, h * 0.42 + r), fill=(40, 30, 35, 255))
    d.rounded_rectangle((w / 2 - r * 1.6, h * 0.42 + r * 0.8, w / 2 + r * 1.6, h * 1.1), radius=int(r), fill=(40, 30, 35, 255))
    return im.filter(ImageFilter.GaussianBlur(max(1, min(w, h) / 120)))


@functools.lru_cache(maxsize=256)
def miniatura_plantilla(tipo, clave, formato, ancho, alto):
    p = pieza_nueva(formato, ancho, alto, tipo=tipo, plantilla=clave)
    esc = 300 / max(p["ancho"], p["alto"])
    im = renderizar(p, {}, esc, ejemplo=True)
    if tipo == "portada":
        fondo = _fondo_muestra(*im.size).copy()
        fondo.alpha_composite(im)
        im = fondo
    return im


def pieza_nueva(formato="v916", ancho=None, alto=None, nombre=None, tipo="cartel", plantilla=None):
    f = FORMATOS.get(formato, FORMATOS["v916"])
    tipo = tipo if tipo in TIPOS_PIEZA else "cartel"
    prefijo = {"portada": "Portada · ", "animacion": "Animación · ", "cierre": "Cierre · "}.get(tipo, "")
    p = {"id": nuevo_id(), "tipo": tipo, "nombre": nombre or (prefijo + f["nombre"]),
         "formato": formato, "ancho": int(ancho or f["ancho"]), "alto": int(alto or f["alto"]),
         "fondo": fondo_defecto(tipo),
         "cajas": {"portada": cajas_portada, "animacion": cajas_animacion, "cierre": cajas_cierre}.get(tipo, cajas_iniciales)(),
         "duracion": 5 if tipo == "cierre" else 8, "musica": "", "musica_inicio": 0, "musica_fundido": 1.5, "musica_volumen": 100,
         "cierre_modo": "encima", "cierre_video": "", "cierre_video_dur": 0, "cierre_video_textos": True,
         "modificado": time.time()}
    if tipo == "animacion":
        p["fondo"].update(tipo="degradado", color="#1B1464", color2="#E8552D", angulo=160, mov=True)
    if tipo == "cierre":
        p["fondo"].update(tipo="color", color="#000000", opacidad=65)
    if plantilla:
        aplicar_plantilla(p, plantilla)
    return p


def normalizar_pieza(p):
    """Completa piezas de versiones anteriores."""
    p.setdefault("tipo", "cartel")
    fo = p.setdefault("fondo", fondo_defecto(p["tipo"]))
    if "tipo" not in fo:
        fo["tipo"] = "imagen" if fo.get("imagen") else "color"
    fo.setdefault("intensidad", "medio")   # las animaciones de antes se movían con intensidad media
    for k, v in fondo_defecto(p["tipo"]).items():
        fo.setdefault(k, v)
    if not fo["fotos"] and fo.get("imagen") and p["tipo"] in TIPOS_ANIMADOS:
        fo["fotos"] = [{"imagen": fo["imagen"], "kb": fo.get("kenburns", "no")}]
    for k, v in (("duracion", 8), ("musica", ""), ("musica_inicio", 0), ("musica_fundido", 1.5), ("musica_volumen", 100),
                 ("cierre_modo", "encima"), ("cierre_video", ""), ("cierre_video_dur", 0), ("cierre_video_textos", True)):
        p.setdefault(k, v)
    for c in p.get("cajas", []):
        c["anim"] = limpiar_anim(c.get("anim"))
        c.setdefault("efectos", [])
    return p


def recurso_ok(nombre):
    return (isinstance(nombre, str) and re.fullmatch(r"[A-Za-z0-9_.-]+", nombre or "")
            and (RECURSOS / nombre).exists())


def color_ok(c, defecto):
    return c if isinstance(c, str) and re.fullmatch(r"#[0-9A-Fa-f]{6}", c) else defecto


def limpiar_caja(d):
    c = caja_defecto(d.get("tipo") if d.get("tipo") in ENUMS["tipo"] else "texto")
    for k, v in list(c.items()):
        if k not in d or k == "anim":
            continue
        x = d[k]
        if isinstance(v, bool):
            c[k] = bool(x)
        elif isinstance(v, (int, float)):
            c[k] = numero(x, v)
        else:
            c[k] = str(x)[:3000]
    for k, opciones in ENUMS.items():
        if c[k] not in opciones:
            c[k] = opciones[0]
    for k in ("color", "borde_color", "sombra_color", "relleno_color", "marco_color"):
        c[k] = color_ok(c[k], caja_defecto()[k])
    if not recurso_ok(c["imagen"]):
        c["imagen"] = ""
    if not re.fullmatch(r"[A-Za-z0-9_]{1,20}", c["id"]):
        c["id"] = nuevo_id()[:6]
    c["w"] = max(0.5, c["w"])
    c["h"] = max(0.5, c["h"])
    c["tam"] = min(60, max(0.3, c["tam"]))
    c["interlineado"] = min(4, max(0.5, c["interlineado"]))
    c["giro"] = ((c["giro"] + 180) % 360) - 180
    if c["tipo"] == "imagen" and c["forma"] == "linea":
        c["forma"] = "rect"
    c["anim"] = limpiar_anim(d.get("anim"))
    c["efectos"] = limpiar_efectos(d.get("efectos")) if c["tipo"] == "imagen" else []
    return c


def limpiar_fotos(lista):
    """Fotos del fondo de una animación: [{"imagen": recurso, "kb": movimiento}, ...]"""
    fotos = []
    for f in (lista if isinstance(lista, list) else [])[:MAX_FOTOS]:
        if isinstance(f, dict) and recurso_ok(f.get("imagen")):
            fotos.append({"imagen": f["imagen"], "kb": f.get("kb") if f.get("kb") in KENBURNS else "no"})
    return fotos


def fotos_cambiadas(t, form):
    """Al usar una animación o un cierre se pueden cambiar las fotos del fondo."""
    try:
        fotos = limpiar_fotos(json.loads(form.get("fotos") or "null"))
    except Exception:
        fotos = []
    if fotos:
        t = copy.deepcopy(t)
        t["fondo"].update(tipo="imagen", fotos=fotos, imagen=fotos[0]["imagen"], kenburns=fotos[0]["kb"])
    return t


def limpiar_pieza(d, previa=None):
    p = previa.copy() if previa else pieza_nueva()
    if isinstance(d.get("nombre"), str):
        p["nombre"] = d["nombre"][:120] or "Pieza"
    p["ancho"] = int(min(8000, max(64, numero(d.get("ancho"), p["ancho"]))))
    p["alto"] = int(min(8000, max(64, numero(d.get("alto"), p["alto"]))))
    fd = d.get("fondo") or {}
    p["fondo"] = {"tipo": fd.get("tipo") if fd.get("tipo") in ("color", "degradado", "imagen") else "color",
                  "color": color_ok(fd.get("color"), "#141414"),
                  "color2": color_ok(fd.get("color2"), "#E8552D"),
                  "color3": color_ok(fd.get("color3"), "") if fd.get("color3") else "",
                  "angulo": numero(fd.get("angulo"), 180) % 360,
                  "opacidad": min(100, max(0, numero(fd.get("opacidad"), 100))),
                  "imagen": fd.get("imagen") if recurso_ok(fd.get("imagen")) else "",
                  "oscurecer": min(95, max(0, numero(fd.get("oscurecer"), 35))),
                  "desenfoque": min(20, max(0, numero(fd.get("desenfoque"), 0))),
                  "kenburns": fd.get("kenburns") if fd.get("kenburns") in KENBURNS else "no",
                  "mov": bool(fd.get("mov")),
                  "intensidad": fd.get("intensidad") if fd.get("intensidad") in INTENSIDAD_KB else "medio",
                  "fotos": limpiar_fotos(fd.get("fotos")) if p.get("tipo") in TIPOS_ANIMADOS else [],
                  "efectos": limpiar_efectos(fd.get("efectos")),
                  "animar": bool(fd.get("animar", True))}
    fo = p["fondo"]
    if fo["fotos"]:
        fo["imagen"], fo["kenburns"] = fo["fotos"][0]["imagen"], fo["fotos"][0]["kb"]
    elif fo["imagen"] and p.get("tipo") in TIPOS_ANIMADOS and "fotos" not in fd:
        fo["fotos"] = [{"imagen": fo["imagen"], "kb": fo["kenburns"]}]
    elif p.get("tipo") in TIPOS_ANIMADOS:
        fo["imagen"] = ""
    p["duracion"] = min(60, max(1, numero(d.get("duracion"), p.get("duracion", 8))))
    p["musica"] = d.get("musica") if recurso_ok(d.get("musica")) else ""
    p["musica_inicio"] = max(0, numero(d.get("musica_inicio"), 0))
    p["musica_fundido"] = min(10, max(0, numero(d.get("musica_fundido"), 1.5)))
    p["musica_volumen"] = min(200, max(0, numero(d.get("musica_volumen"), 100)))
    p["cierre_modo"] = "final" if d.get("cierre_modo") == "final" else "encima"
    p["cierre_video"] = d.get("cierre_video") if recurso_ok(d.get("cierre_video")) else ""
    p["cierre_video_dur"] = max(0, numero(d.get("cierre_video_dur"), 0)) if p["cierre_video"] else 0
    p["cierre_video_textos"] = bool(d.get("cierre_video_textos", True))
    p["cajas"] = [limpiar_caja(c) for c in (d.get("cajas") or []) if isinstance(c, dict)][:80]
    p["modificado"] = time.time()
    return p


_bloqueo = threading.RLock()


def ruta_proyecto(pid):
    if not re.fullmatch(r"[a-f0-9]{10}", pid or ""):
        abort(404)
    return PROYECTOS / f"{pid}.json"


def cargar_proyecto(pid):
    ruta = ruta_proyecto(pid)
    if not ruta.exists():
        abort(404)
    with _bloqueo:
        pr = json.loads(ruta.read_text("utf-8"))
    for t in pr.get("piezas", []):
        normalizar_pieza(t)
    return pr


def guardar_proyecto(pr):
    with _bloqueo:
        ruta = ruta_proyecto(pr["id"])
        tmp = ruta.with_suffix(".tmp")
        tmp.write_text(json.dumps(pr, ensure_ascii=False, indent=1), "utf-8")
        tmp.replace(ruta)


def listar_proyectos():
    lista = []
    for f in PROYECTOS.glob("*.json"):
        try:
            lista.append(json.loads(f.read_text("utf-8")))
        except Exception:
            pass
    return sorted(lista, key=lambda x: x.get("modificado", 0), reverse=True)


def buscar_pieza(pr, tid):
    for t in pr["piezas"]:
        if t["id"] == tid:
            return t
    abort(404)


# ============================================================
#  TEXTOS
# ============================================================
DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def fecha_bonita(txt, estilo="largo"):
    txt = (txt or "").strip()
    try:
        d = datetime.date.fromisoformat(txt)
    except ValueError:
        return txt
    if estilo == "corto":
        return f"{DIAS[d.weekday()][:3].capitalize()} {d.day} {MESES[d.month - 1][:3]}"
    if estilo == "numerico":
        return f"{d.day:02d}/{d.month:02d}/{d.year}"
    return f"{DIAS[d.weekday()].capitalize()} {d.day} de {MESES[d.month - 1]}"


def hora_bonita(txt):
    txt = (txt or "").strip()
    return f"{txt} h" if re.fullmatch(r"\d{1,2}:\d{2}", txt) else txt


def proximo_sabado():
    hoy = datetime.date.today()
    return (hoy + datetime.timedelta(days=(5 - hoy.weekday()) % 7 or 7)).isoformat()


def slug(txt):
    txt = unicodedata.normalize("NFKD", txt or "").encode("ascii", "ignore").decode()
    return re.sub(r"[^A-Za-z0-9]+", "-", txt).strip("-").lower()[:40]


def texto_de_caja(c, valores, ejemplo):
    if c["campo"] == "fijo":
        t = c["texto"]
    elif ejemplo:
        t = c["texto"] or {"fecha": proximo_sabado(), "hora": "21:00"}.get(c["campo"], c["nombre"])
    else:
        t = str(valores.get(c["id"], ""))
    if c["campo"] == "fecha":
        t = fecha_bonita(t, c["fmt_fecha"])
    elif c["campo"] == "hora":
        t = hora_bonita(t)
    t = (t or "").replace("\r", "").strip()
    return t.upper() if c["mayus"] else t


# ============================================================
#  DIBUJO
# ============================================================
def rgb(txt, defecto="#FFFFFF"):
    try:
        return ImageColor.getrgb(txt)[:3]
    except Exception:
        return ImageColor.getrgb(defecto)[:3]


def ancho_linea(linea, f, esp, ep=0):
    return f.getlength(linea) + esp * len(linea) + ep * linea.count(" ")


def partir(parrafo, f, ancho_max, esp, ep=0):
    lineas, actual = [], ""
    for palabra in parrafo.split():
        prueba = (actual + " " + palabra).strip()
        if not actual or ancho_linea(prueba, f, esp, ep) <= ancho_max:
            actual = prueba
        else:
            lineas.append(actual)
            actual = palabra
    lineas.append(actual)
    return lineas


def maquetar(c, texto, iw, ih, base):
    ruta, sb, si = resolver_fuente(c["fuente"], c["negrita"], c["cursiva"])
    lh = float(c["interlineado"])
    es = float(c["espaciado"])
    ep = float(c.get("palabras", 0))

    def medir(t):
        f = _fuente(ruta, t)
        lineas = []
        for parrafo in texto.split("\n"):
            lineas += partir(parrafo, f, iw, es * t, ep * t)
        anchos = [ancho_linea(l, f, es * t, ep * t) for l in lineas]
        return f, lineas, anchos, len(lineas) * t * lh

    tmax = max(4, int(round(base * float(c["tam"]) / 100)))
    if c["auto"]:
        lo, hi, mejor = 4, tmax, None
        while lo <= hi:
            mid = (lo + hi) // 2
            r = medir(mid)
            if r[3] <= ih + 1 and max(r[2] or [0]) <= iw + 1:
                mejor, lo = (mid, r), mid + 1
            else:
                hi = mid - 1
        t, r = mejor or (4, medir(4))
    else:
        t, r = tmax, medir(tmax)
    f, lineas, anchos, total = r
    return t, f, lineas, anchos, total, lh, es, ep, sb, si


def mascara_redondeada(w, h, radio):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius=radio, fill=255)
    return m


def dibujar_caja(lienzo, c, valores, ejemplo):
    r = capa_de_caja(lienzo.size[0], lienzo.size[1], c, valores, ejemplo)
    if r:
        capa, x, y, (bx, by, bw, bh) = r
        if abs(float(c.get("giro", 0))) > 0.01:
            capa, x, y = rotar_capa(capa, x, y, bx + bw / 2, by + bh / 2, float(c["giro"]))
        componer(lienzo, capa, x, y)


def componer(destino, capa, x, y):
    """Pega una capa RGBA aunque se salga del lienzo por algún lado."""
    x, y = int(round(x)), int(round(y))
    W, H = destino.size
    x0, y0, x1, y1 = max(0, x), max(0, y), min(W, x + capa.width), min(H, y + capa.height)
    if x1 <= x0 or y1 <= y0:
        return
    trozo = capa if (x0, y0, x1, y1) == (x, y, x + capa.width, y + capa.height) else capa.crop((x0 - x, y0 - y, x1 - x, y1 - y))
    destino.alpha_composite(trozo, (x0, y0))


def partes_forma(forma):
    """Piezas de cada forma en % de la caja (0-100). Igual que en el editor (JavaScript)."""
    if forma == "elipse":
        return [("elipse", (0, 0, 100, 100))]
    if forma == "triangulo":
        return [("poli", [(50, 0), (100, 100), (0, 100)])]
    if forma == "estrella":
        pts = []
        for i in range(10):
            ang = math.radians(-90 + i * 36)
            r = 50 if i % 2 == 0 else 19.1
            pts.append((50 + r * math.cos(ang), 50 + r * math.sin(ang)))
        return [("poli", pts)]
    if forma == "flecha":
        return [("poli", [(0, 30), (60, 30), (60, 5), (100, 50), (60, 95), (60, 70), (0, 70)])]
    if forma == "bocadillo":
        return [("elipse", (0, 0, 100, 80)), ("poli", [(22, 66), (12, 100), (44, 76)])]
    if forma == "rombo":
        return [("poli", [(50, 0), (100, 50), (50, 100), (0, 50)])]
    if forma == "hexagono":
        return [("poli", [(25, 0), (75, 0), (100, 50), (75, 100), (25, 100), (0, 50)])]
    if forma == "corazon":
        pts = []
        for i in range(48):
            a = i * 2 * math.pi / 48
            x = 16 * math.sin(a) ** 3
            y = 13 * math.cos(a) - 5 * math.cos(2 * a) - 2 * math.cos(3 * a) - math.cos(4 * a)
            pts.append(((x + 16) / 32 * 100, (11.9233 - y) / 28.9233 * 100))
        return [("poli", pts)]
    return []


def mascara_forma(rw, rh, forma, lx, ly, bw, bh):
    """Máscara (L) con la forma dentro de la caja, con los bordes suaves."""
    k = 2
    m = Image.new("L", (rw * k, rh * k), 0)
    d = ImageDraw.Draw(m)
    P = lambda px, py: ((lx + bw * px / 100) * k, (ly + bh * py / 100) * k)
    for tipo, datos in partes_forma(forma):
        if tipo == "elipse":
            d.ellipse((*P(datos[0], datos[1]), *P(datos[2], datos[3])), fill=255)
        else:
            d.polygon([P(px, py) for px, py in datos], fill=255)
    return m.resize((rw, rh), Image.LANCZOS)


def dibujar_forma(capa, forma, x, y, w, h, relleno, trazo, grosor):
    """Dibuja la forma (relleno + contorno) en la capa; la caja ocupa x, y, w, h."""
    P = lambda px, py: (x + w * px / 100, y + h * py / 100)
    partes = partes_forma(forma)
    lineas = Image.new("RGBA", capa.size, (0, 0, 0, 0))
    rellenos = Image.new("RGBA", capa.size, (0, 0, 0, 0))
    dl, dr = ImageDraw.Draw(lineas), ImageDraw.Draw(rellenos)
    for tipo, datos in partes:
        if tipo == "elipse":
            x0, y0 = P(datos[0], datos[1])
            x1, y1 = P(datos[2], datos[3])
            if grosor > 0:
                dl.ellipse((x0 - grosor / 2, y0 - grosor / 2, x1 + grosor / 2, y1 + grosor / 2), outline=trazo, width=int(grosor))
            if relleno:
                dr.ellipse((x0, y0, x1, y1), fill=relleno)
        else:
            pts = [P(px, py) for px, py in datos]
            if grosor > 0:
                dl.line(pts + pts[:2], fill=trazo, width=int(grosor), joint="curve")
            if relleno:
                dr.polygon(pts, fill=relleno)
    capa.alpha_composite(Image.alpha_composite(lineas, rellenos))


def rotar_capa(capa, rx, ry, cx, cy, giro):
    """Gira una capa alrededor de (cx, cy) del lienzo. Devuelve (capa, x, y)."""
    lcx, lcy = cx - rx, cy - ry
    R = int(math.ceil(max(math.hypot(px - lcx, py - lcy) for px in (0, capa.width) for py in (0, capa.height)))) + 2
    grande = Image.new("RGBA", (2 * R, 2 * R), (0, 0, 0, 0))
    grande.paste(capa, (int(round(R - lcx)), int(round(R - lcy))))
    grande = grande.rotate(-giro, resample=Image.BICUBIC, center=(R, R))
    return grande, cx - R, cy - R


def unidades_texto(texto, modo):
    """Cuántas 'piezas' tiene un texto para animarlo: letras (sin espacios) o palabras."""
    return len(texto.split()) if modo == "palabras" else len("".join(texto.split()))


def capa_de_caja(Wc, Hc, c, valores, ejemplo, revelar=None):
    """Dibuja una caja en su propia capa. Devuelve (capa, x, y, (bx, by, bw, bh)) o None.
    revelar = cuántas letras o palabras se ven (para la máquina de escribir); None = todo."""
    if c["tipo"] == "imagen":   # al usar la plantilla se puede cambiar la foto de la caja
        nueva = (valores or {}).get(c["id"])
        if isinstance(nueva, str) and nueva and recurso_ok(nueva):
            c = dict(c, imagen=nueva)
    base = min(Wc, Hc)
    bx, by = Wc * float(c["x"]) / 100, Hc * float(c["y"]) / 100
    bw, bh = max(1.0, Wc * float(c["w"]) / 100), max(1.0, Hc * float(c["h"]) / 100)
    pad = base * float(c["margen"]) / 100
    radio = int(base * float(c["radio"]) / 100)
    sx, sy = base * float(c["sombra_x"]) / 100, base * float(c["sombra_y"]) / 100
    sblur = base * float(c["sombra_blur"]) / 100

    # --- preparar contenido ---
    marco = base * float(c.get("marco", 0)) / 100
    hay_forma = float(c["relleno_op"]) > 0 or marco > 0
    forma = c.get("forma", "rect")
    forma_especial = forma not in ("rect", "linea") and not (c["tipo"] == "imagen" and forma == "elipse")
    if not forma_especial:
        pad += marco
    texto = None
    if c["tipo"] == "texto":
        texto = texto_de_caja(c, valores, ejemplo)
        if not texto and not hay_forma:
            return
    elif not (c["imagen"] and (RECURSOS / c["imagen"]).exists()) and not hay_forma:
        return

    iw, ih = max(1.0, bw - 2 * pad), max(1.0, bh - 2 * pad)
    maq = maquetar(c, texto, iw, ih, base) if texto else None

    # zona de trabajo (caja + márgenes para sombra, borde y texto que se sale)
    extra = base * 0.06 + abs(sx) + abs(sy) + sblur * 2
    top, bottom = by, by + bh
    if maq:
        t, f, lineas, anchos, total, lh, es, ep, sb, si = maq
        y_texto = by + pad + {"arriba": 0, "medio": (ih - total) / 2, "abajo": ih - total}[c["alin_v"]]
        top, bottom = min(top, y_texto), max(bottom, y_texto + total)
        extra += t * (float(c["borde"]) / 100 + 0.3)
    rx0, ry0 = max(0, int(bx - extra)), max(0, int(top - extra))
    rx1, ry1 = min(Wc, int(bx + bw + extra) + 1), min(Hc, int(bottom + extra) + 1)
    if rx1 <= rx0 or ry1 <= ry0:
        return
    rw, rh = rx1 - rx0, ry1 - ry0
    lx, ly = bx - rx0, by - ry0                   # caja en coordenadas locales
    capa = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))

    # --- fondo de la caja (rectángulo, elipse o forma) ---
    color_relleno = rgb(c["relleno_color"]) + (int(255 * float(c["relleno_op"]) / 100),) if float(c["relleno_op"]) > 0 else None
    elipse_img = c["tipo"] == "imagen" and forma == "elipse"
    mascara_img = c["tipo"] == "imagen" and forma_especial
    grosor_forma = 2 * max(1, int(round(marco))) if marco > 0 else 0
    if forma_especial:
        dibujar_forma(capa, forma, lx, ly, bw, bh, color_relleno, rgb(c["marco_color"]) + (255,),
                      0 if mascara_img else grosor_forma)
    else:
        if color_relleno:
            d = ImageDraw.Draw(capa)
            if elipse_img:
                d.ellipse((lx, ly, lx + bw, ly + bh), fill=color_relleno)
            else:
                d.rounded_rectangle((lx, ly, lx + bw, ly + bh), radius=radio, fill=color_relleno)
        if marco > 0:
            if elipse_img:
                ImageDraw.Draw(capa).ellipse((lx, ly, lx + bw - 1, ly + bh - 1), outline=rgb(c["marco_color"]) + (255,), width=max(1, int(round(marco))))
            else:
                ImageDraw.Draw(capa).rounded_rectangle((lx, ly, lx + bw - 1, ly + bh - 1), radius=radio,
                                                       outline=rgb(c["marco_color"]) + (255,), width=max(1, int(round(marco))))

    # --- imagen ---
    if c["tipo"] == "imagen" and c["imagen"] and (RECURSOS / c["imagen"]).exists():
        im = ImageOps.exif_transpose(Image.open(RECURSOS / c["imagen"])).convert("RGBA")
        ax = {"izquierda": 0, "centro": 0.5, "derecha": 1}[c["alin_h"]]
        ay = {"arriba": 0, "medio": 0.5, "abajo": 1}[c["alin_v"]]
        cw, ch = max(1, int(round(iw))), max(1, int(round(ih)))
        if c["ajuste"] == "cubrir":
            im = ImageOps.fit(im, (cw, ch), Image.LANCZOS, centering=(ax, ay))
            px, py = lx + pad, ly + pad
        else:
            esc = min(cw / im.width, ch / im.height)
            im = im.resize((max(1, int(im.width * esc)), max(1, int(im.height * esc))), Image.LANCZOS)
            px, py = lx + pad + (cw - im.width) * ax, ly + pad + (ch - im.height) * ay
        im = aplicar_efectos(im, c.get("efectos"))
        cont = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
        cont.paste(im, (int(round(px)), int(round(py))))
        if mascara_img:   # foto dentro de una forma (triángulo, estrella, corazón...)
            m = mascara_forma(rw, rh, forma, lx, ly, bw, bh)
            cont.putalpha(ImageChops.multiply(cont.getchannel("A"), m))
        elif elipse_img:
            m = Image.new("L", (rw, rh), 0)
            ImageDraw.Draw(m).ellipse((lx + marco, ly + marco, lx + bw - marco, ly + bh - marco), fill=255)
            cont.putalpha(Image.composite(cont.getchannel("A"), Image.new("L", (rw, rh), 0), m))
        elif radio > 0:
            m = Image.new("L", (rw, rh), 0)
            ImageDraw.Draw(m).rounded_rectangle((lx, ly, lx + bw, ly + bh), radius=radio, fill=255)
            a = cont.getchannel("A")
            cont.putalpha(Image.composite(a, Image.new("L", (rw, rh), 0), m))
        capa = Image.alpha_composite(capa, cont)
    if mascara_img and grosor_forma:   # el contorno de la máscara va por encima de la foto
        dibujar_forma(capa, forma, lx, ly, bw, bh, None, rgb(c["marco_color"]) + (255,), grosor_forma)

    # --- texto ---
    if maq:
        capa_t = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
        d = ImageDraw.Draw(capa_t)
        asc, desc = f.getmetrics()
        esp = es * t
        espal = ep * t
        anch_neg = max(1, round(t * 0.035)) if sb else 0
        borde = int(round(t * float(c["borde"]) / 100))
        col = rgb(c["color"]) + (255,)
        colb = rgb(c["borde_color"]) + (255,)
        y0 = y_texto - ry0

        def pintar(x, y, txt, relleno, grosor, color_grosor):
            if not esp and not espal:
                d.text((x, y), txt, font=f, fill=relleno, anchor="ls",
                       stroke_width=grosor, stroke_fill=color_grosor)
                return
            for ch_ in txt:
                d.text((x, y), ch_, font=f, fill=relleno, anchor="ls",
                       stroke_width=grosor, stroke_fill=color_grosor)
                x += f.getlength(ch_) + esp + (espal if ch_ == " " else 0)

        quedan = None
        if revelar is not None:
            if c["anim"].get("texto") == "palabras":
                quedan = sum(len(p) for p in " ".join(lineas).split()[:revelar])
            else:
                quedan = revelar
        for i, (linea, aw) in enumerate(zip(lineas, anchos)):
            x = lx + pad + {"izquierda": 0, "centro": (iw - aw) / 2, "derecha": iw - aw}[c["alin_h"]]
            yb = y0 + i * t * lh + (t * lh - (asc + desc)) / 2 + asc
            if quedan is not None:
                k, vistas = 0, 0
                while k < len(linea) and (vistas < quedan or linea[k] == " "):
                    if linea[k] != " ":
                        vistas += 1
                    k += 1
                quedan -= vistas
                linea = linea[:k].rstrip()
                if not linea:
                    continue
            if borde > 0:
                pintar(x, yb, linea, colb, borde + anch_neg, colb)
            pintar(x, yb, linea, col, anch_neg, col)
        if si:
            cy = y0 + total / 2
            k = 0.22
            capa_t = capa_t.transform(capa_t.size, Image.AFFINE, (1, k, -k * cy, 0, 1, 0), resample=Image.BICUBIC)
        capa = Image.alpha_composite(capa, capa_t)

    # --- opacidad y sombra ---
    op = float(c["opacidad"]) / 100
    if op < 1:
        capa.putalpha(capa.getchannel("A").point(lambda v: int(v * op)))
    if c["sombra"]:
        alfa = capa.getchannel("A").point(lambda v: int(v * float(c["sombra_op"]) / 100))
        sombra = Image.new("RGBA", (rw, rh), rgb(c["sombra_color"]) + (0,))
        sombra.putalpha(alfa)
        if sblur > 0:
            sombra = sombra.filter(ImageFilter.GaussianBlur(sblur / 2))
        movida = Image.new("RGBA", (rw, rh), (0, 0, 0, 0))
        movida.paste(sombra, (int(round(sx)), int(round(sy))))
        capa = Image.alpha_composite(movida, capa)
    return capa, rx0, ry0, (bx, by, bw, bh)


def degradado(Wc, Hc, colores, angulo):
    """Degradado lineal idéntico al linear-gradient(<angulo>deg, ...) del navegador."""
    a = math.radians(angulo)
    largo = abs(Wc * math.sin(a)) + abs(Hc * math.cos(a)) or 1
    D = int(math.ceil(math.hypot(Wc, Hc))) + 4
    cols = [rgb(c, "#000000") for c in colores]
    n = len(cols) - 1
    fila = Image.new("RGB", (D, 1))
    px = fila.load()
    for x in range(D):
        t = min(1.0, max(0.0, (x + 0.5 - D / 2) / largo + 0.5))
        pos = t * n
        i = min(int(pos), n - 1)
        f = pos - i
        px[x, 0] = tuple(int(round(cols[i][k] + (cols[i + 1][k] - cols[i][k]) * f)) for k in range(3))
    cuadro = fila.resize((D, D), Image.NEAREST).rotate(90 - angulo, resample=Image.BICUBIC)
    izq, arr = (D - Wc) // 2, (D - Hc) // 2
    return cuadro.crop((izq, arr, izq + Wc, arr + Hc)).convert("RGBA")


def fondo_color_o_degradado(fo, Wc, Hc, angulo=None):
    alfa = int(255 * float(fo["opacidad"]) / 100)
    if fo.get("tipo") == "degradado":
        colores = [fo["color"], fo["color2"]] + ([fo["color3"]] if fo.get("color3") else [])
        lienzo = degradado(Wc, Hc, colores, float(fo.get("angulo", 180)) if angulo is None else angulo)
        lienzo.putalpha(alfa)
        return lienzo
    return Image.new("RGBA", (Wc, Hc), rgb(fo["color"], "#141414") + (alfa,))


# ============================================================
#  EFECTOS DE FOTO (cómic, película antigua, dibujo...)
# ============================================================
# Cada efecto: nombre interno -> (etiqueta, familia, colores que usa, ¿se mueve en vídeo?)
EFECTOS_FOTO = {
    "bn": ("Blanco y negro", "color", 0, False),
    "bn_contraste": ("B/N con mucho contraste", "color", 0, False),
    "sepia": ("Sepia", "color", 0, False),
    "duotono": ("Duotono (dos colores)", "color", 2, False),
    "virado": ("Virado a un color", "color", 1, False),
    "saturar": ("Colores vivos", "color", 0, False),
    "desaturar": ("Desaturado suave", "color", 0, False),
    "negativo": ("Negativo", "color", 0, False),
    "punteado": ("Punteado de cómic", "comic", 2, False),
    "lineas": ("Trama de líneas (grabado)", "comic", 2, False),
    "comic": ("Cómic (colores planos y contorno)", "comic", 0, False),
    "popart": ("Pop art", "comic", 0, False),
    "poster": ("Póster / serigrafía", "comic", 0, False),
    "fotocopia": ("Fotocopia / fanzine", "comic", 0, False),
    "riso": ("Risografía (dos tintas)", "comic", 2, False),
    "pelicula": ("Película antigua", "pelicula", 0, True),
    "grano": ("Grano de película", "pelicula", 0, True),
    "polaroid": ("Polaroid / años 70", "pelicula", 0, False),
    "vineta": ("Viñeteado", "pelicula", 0, False),
    "fuga": ("Fuga de luz", "pelicula", 1, False),
    "vhs": ("VHS", "pelicula", 0, True),
    "glitch": ("Glitch digital", "pelicula", 0, True),
    "lapiz": ("Dibujo a lápiz", "dibujo", 0, False),
    "tinta": ("Boceto a tinta", "dibujo", 0, False),
    "oleo": ("Pintura al óleo", "dibujo", 0, False),
    "acuarela": ("Acuarela", "dibujo", 0, False),
    "pixelado": ("Pixelado retro", "dibujo", 0, False),
    "tiltshift": ("Efecto maqueta (tilt-shift)", "retoque", 0, False),
    "resplandor": ("Resplandor suave", "retoque", 0, False),
    "nitidez": ("Nitidez dramática", "retoque", 0, False),
}
COLORES_EFECTO = {"duotono": ("#1B1464", "#F6B800"), "virado": ("#2347C6", ""), "punteado": ("#111111", "#FFF6D8"),
                  "lineas": ("#14245E", "#F4EFE2"), "riso": ("#FF4F8B", "#2347C6"), "fuga": ("#FF7A1A", "")}
MAX_EFECTOS = 4


def limpiar_efectos(lista):
    res = []
    for e in (lista if isinstance(lista, list) else [])[:MAX_EFECTOS]:
        if not isinstance(e, dict) or e.get("e") not in EFECTOS_FOTO:
            continue
        c1, c2 = COLORES_EFECTO.get(e["e"], ("#000000", "#FFFFFF"))
        res.append({"e": e["e"], "i": min(100, max(0, numero(e.get("i"), 70))),
                    "c1": color_ok(e.get("c1"), c1 or "#000000"), "c2": color_ok(e.get("c2"), c2 or "#FFFFFF")})
    return res


def efectos_moviles(efectos):
    return any(EFECTOS_FOTO[e["e"]][3] for e in efectos or [])


def _escala(im):
    """Tamaño de referencia del efecto (para que se vea igual en la vista previa y en el tamaño final)."""
    return max(1.0, (im.width * im.height) ** 0.5 / 100)


def _lum(im):
    return im.convert("L")


def _dodge(a, b):
    if hasattr(ImageMath, "lambda_eval"):
        r = ImageMath.lambda_eval(lambda d: d["min"](d["a"] * 255 / (256 - d["b"]), 255), a=a, b=b)
    else:  # Pillow antiguo
        r = ImageMath.eval("min(a*255/(256-b),255)", a=a, b=b)
    return r.convert("L")


def _trama(W, H, celda, angulo, tipo="puntos"):
    """Patrón en gris para tramas: puntos (distancia al centro de cada celda) o líneas."""
    celda = max(3, int(round(celda)))
    if tipo == "puntos":
        base = Image.radial_gradient("L").point(lambda v: min(255, int(v * 255 / 181)))
    else:
        base = Image.linear_gradient("L").point(lambda v: min(255, abs(v - 128) * 2))
    tesela = base.resize((celda, celda), Image.BILINEAR)
    lado = int((W ** 2 + H ** 2) ** 0.5) + celda * 2
    grande = Image.new("L", (lado, lado))
    for y in range(0, lado, celda):
        for x in range(0, lado, celda):
            grande.paste(tesela, (x, y))
    grande = grande.rotate(angulo, resample=Image.BILINEAR)
    x0, y0 = (lado - W) // 2, (lado - H) // 2
    return grande.crop((x0, y0, x0 + W, y0 + H))


def _tramado(im, k, c1, c2, tipo, angulo):
    """Tinta c1 sobre papel c2, con puntos o líneas que engordan en las zonas oscuras."""
    W, H = im.size
    oscuro = ImageOps.invert(ImageOps.autocontrast(_lum(im), cutoff=1))
    patron = _trama(W, H, _escala(im) * (0.8 + 1.8 * k), angulo, tipo)
    mascara = ImageChops.subtract(oscuro, patron).point(lambda v: min(255, v * 6))
    return Image.composite(Image.new("RGB", im.size, rgb(c1)), Image.new("RGB", im.size, rgb(c2)), mascara)


def _vineta(im, fuerza):
    W, H = im.size
    m = Image.radial_gradient("L").resize((W, H), Image.BILINEAR)
    m = m.point(lambda v: int(max(0, min(255, (v - 60) * 2.4)) * fuerza))
    return Image.composite(Image.new("RGB", im.size, (0, 0, 0)), im, m)


def _grano(im, k, semilla):
    random.seed(semilla)
    W, H = im.size
    f = 2 if W * H > 900000 else 1
    ruido = Image.effect_noise((max(1, W // f), max(1, H // f)), 10 + 50 * k)
    if f > 1:
        ruido = ruido.resize((W, H), Image.NEAREST)
    return ImageChops.add(im, Image.merge("RGB", (ruido, ruido, ruido)), 1, -128)


def _comic(im, k):
    s = _escala(im)
    peq = im.resize((max(1, im.width // 2), max(1, im.height // 2)), Image.LANCZOS).filter(ImageFilter.MedianFilter(5))
    plano = peq.quantize(colors=max(4, int(12 - 6 * k)), method=Image.MEDIANCUT).convert("RGB").resize(im.size, Image.NEAREST)
    plano = ImageEnhance.Color(plano).enhance(1.4)
    bordes = _lum(im).filter(ImageFilter.GaussianBlur(s * 0.15)).filter(ImageFilter.FIND_EDGES)
    bordes = bordes.point(lambda v: 255 if v > 28 - 12 * k else 0).filter(ImageFilter.MaxFilter(3 if s < 8 else 5))
    return Image.composite(Image.new("RGB", im.size, (15, 15, 15)), plano, bordes)


def _riso(im, k, c1, c2, semilla):
    W, H = im.size
    s = _escala(im)
    l1 = ImageOps.invert(ImageOps.autocontrast(_lum(im))).point(lambda v: int(v * 0.9))
    r, g, b = im.split()
    l2 = ImageOps.invert(ImageOps.autocontrast(b)).point(lambda v: int(v * 0.8))
    d = int(s * (0.3 + 0.8 * k))
    l2 = ImageChops.offset(l2, d, -d // 2)
    papel = Image.new("RGB", im.size, (244, 240, 230))
    t1 = Image.composite(Image.new("RGB", im.size, rgb(c1)), Image.new("RGB", im.size, (255, 255, 255)), l1)
    t2 = Image.composite(Image.new("RGB", im.size, rgb(c2)), Image.new("RGB", im.size, (255, 255, 255)), l2)
    return _grano(ImageChops.multiply(ImageChops.multiply(papel, t1), t2), 0.25, semilla)


def _pelicula(im, k, semilla):
    rnd = random.Random(semilla)
    W, H = im.size
    s = _escala(im)
    base = ImageOps.colorize(ImageOps.autocontrast(_lum(im), cutoff=1), "#1E140C", "#EEDFC2", mid="#9C7A55")
    base = Image.blend(im, base, 0.85).point(lambda v: int(25 + v * 0.85))
    base = ImageEnhance.Brightness(base).enhance(1 + (rnd.random() - 0.5) * 0.12 * k)  # parpadeo
    base = _grano(base, 0.35 + 0.4 * k, semilla)
    d = ImageDraw.Draw(base)
    for _ in range(int(1 + 4 * k)):  # rayas
        x = rnd.randrange(W)
        tono = rnd.choice([(30, 25, 20), (230, 225, 210)])
        d.line([(x + rnd.uniform(-s, s), 0), (x, H)], fill=tono, width=max(1, int(s * 0.12)))
    for _ in range(int(3 + 25 * k)):  # motas de polvo
        x, y, r = rnd.randrange(W), rnd.randrange(H), rnd.uniform(0.1, 0.6) * s
        d.ellipse((x - r, y - r, x + r, y + r), fill=rnd.choice([(20, 15, 10), (240, 235, 220)]))
    return _vineta(base, 0.5 + 0.4 * k)


def _vhs(im, k, semilla):
    rnd = random.Random(semilla)
    W, H = im.size
    s = _escala(im)
    peq = im.resize((max(1, int(W / (1.5 + 2 * k))), H), Image.BILINEAR).resize((W, H), Image.BILINEAR)
    r, g, b = peq.split()
    d = int(s * (0.3 + 0.8 * k))
    im2 = Image.merge("RGB", (ImageChops.offset(r, -d, 0), g, ImageChops.offset(b, d, 0)))
    im2 = ImageEnhance.Color(im2).enhance(1.3)
    lineas = Image.new("L", (1, 4))
    lineas.putdata([255, 255, 255, int(255 - 90 * k)])
    lineas = lineas.resize((W, 4), Image.NEAREST)
    trama = Image.new("L", (W, H))
    for y in range(0, H, 4):
        trama.paste(lineas, (0, y))
    im2 = ImageChops.multiply(im2, Image.merge("RGB", (trama, trama, trama)))
    alto = int(H * 0.06)  # franja de ruido que se mueve
    y0 = int((rnd.random()) * (H - alto))
    franja = im2.crop((0, y0, W, y0 + alto))
    im2.paste(ImageChops.offset(franja, int(s * 2 * k), 0), (0, y0))
    return _grano(im2, 0.25, semilla)


def _glitch(im, k, semilla):
    rnd = random.Random(semilla)
    W, H = im.size
    s = _escala(im)
    r, g, b = im.split()
    d = int(s * (0.5 + 1.5 * k))
    out = Image.merge("RGB", (ImageChops.offset(r, d, 0), g, ImageChops.offset(b, -d, 0)))
    for _ in range(int(3 + 12 * k)):
        alto = rnd.randint(max(1, int(H * 0.005)), max(2, int(H * 0.06)))
        y = rnd.randrange(max(1, H - alto))
        franja = out.crop((0, y, W, y + alto))
        out.paste(ImageChops.offset(franja, int(rnd.uniform(-1, 1) * s * 6 * k), 0), (0, y))
    return out


def _lapiz(im, k):
    g = _lum(im)
    inv = ImageOps.invert(g).filter(ImageFilter.GaussianBlur(_escala(im) * (0.3 + 0.7 * k)))
    out = ImageOps.autocontrast(_dodge(g, inv), cutoff=1)
    return Image.merge("RGB", (out, out, out))


def _tinta(im, k):
    s = _escala(im)
    g = _lum(im).filter(ImageFilter.GaussianBlur(s * 0.12))
    umbral = 16 - 9 * k
    bordes = g.filter(ImageFilter.FIND_EDGES).point(lambda v: 255 - int(min(255, max(0, v - umbral) * 18)))
    if s >= 6:
        bordes = bordes.filter(ImageFilter.MinFilter(3))
    return Image.merge("RGB", (bordes, bordes, bordes))


def _oleo(im, k):
    W, H = im.size
    f = 2 if W * H > 400000 else 1
    peq = im.resize((W // f, H // f), Image.LANCZOS)
    tam = 3 + 2 * int(round(2 * k))
    for _ in range(2):
        peq = peq.filter(ImageFilter.ModeFilter(tam))
    out = peq.resize((W, H), Image.BICUBIC)
    return ImageEnhance.Color(out).enhance(1.25)


def _acuarela(im, k, semilla):
    W, H = im.size
    s = _escala(im)
    peq = im.resize((max(1, W // 3), max(1, H // 3)), Image.LANCZOS)
    for _ in range(1 + int(2 * k)):
        peq = peq.filter(ImageFilter.MedianFilter(5))
    out = ImageEnhance.Color(peq.resize((W, H), Image.BICUBIC)).enhance(1.15)
    out = out.point(lambda v: int(40 + v * 0.85))
    bordes = ImageOps.invert(_lum(out).filter(ImageFilter.FIND_EDGES)).point(lambda v: max(180, v))
    out = ImageChops.multiply(out, Image.merge("RGB", (bordes, bordes, bordes)))
    random.seed(semilla)
    papel = Image.effect_noise((max(1, W // 4), max(1, H // 4)), 30).resize((W, H), Image.BICUBIC).point(lambda v: 215 + v // 7)
    return ImageChops.multiply(out, Image.merge("RGB", (papel, papel, papel)))


def _efecto(im, e, semilla=0):
    n, k = e["e"], float(e["i"]) / 100
    W, H = im.size
    if n == "bn":
        return Image.blend(im, _lum(im).convert("RGB"), k)
    if n == "bn_contraste":
        g = ImageEnhance.Contrast(ImageOps.autocontrast(_lum(im), cutoff=2)).enhance(1 + 1.2 * k)
        return g.convert("RGB")
    if n == "sepia":
        return Image.blend(im, ImageOps.colorize(_lum(im), "#2B1A0E", "#F3E3C3", mid="#A7805A"), k)
    if n == "duotono":
        return Image.blend(im, ImageOps.colorize(ImageOps.autocontrast(_lum(im), cutoff=1), e["c1"], e["c2"]), max(k, 0.01))
    if n == "virado":
        return Image.blend(im, ImageOps.colorize(_lum(im), "#000000", "#FFFFFF", mid=e["c1"]), k)
    if n == "saturar":
        return ImageEnhance.Contrast(ImageEnhance.Color(im).enhance(1 + 1.3 * k)).enhance(1 + 0.15 * k)
    if n == "desaturar":
        return ImageEnhance.Color(im).enhance(1 - 0.7 * k)
    if n == "negativo":
        return Image.blend(im, ImageOps.invert(im), k)
    if n == "punteado":
        return _tramado(im, k, e["c1"], e["c2"], "puntos", 45)
    if n == "lineas":
        return _tramado(im, k, e["c1"], e["c2"], "lineas", 30)
    if n == "comic":
        return _comic(im, k)
    if n == "popart":
        niveles = ImageOps.autocontrast(_lum(im).filter(ImageFilter.MedianFilter(3)), cutoff=2).point(lambda v: min(3, v // 64))
        p = niveles.convert("P")
        paleta = [20, 20, 40, 255, 45, 120, 255, 214, 0, 0, 200, 230] if k >= 0.5 else [20, 20, 40, 230, 60, 60, 255, 214, 0, 255, 250, 235]
        p.putpalette(paleta + [0] * (768 - len(paleta)))
        return p.convert("RGB")
    if n == "poster":
        out = ImageOps.posterize(ImageEnhance.Color(im).enhance(1.3), 3 - int(round(2 * k)) or 1)
        return out.filter(ImageFilter.ModeFilter(3))
    if n == "fotocopia":
        g = ImageOps.autocontrast(_lum(im), cutoff=3)
        g = _grano(Image.merge("RGB", (g, g, g)), 0.6, semilla).convert("L")
        g = g.point(lambda v: 255 if v > 150 - 50 * k else 15)
        return Image.merge("RGB", (g, g, g))
    if n == "riso":
        return _riso(im, k, e["c1"], e["c2"], semilla)
    if n == "pelicula":
        return _pelicula(im, k, semilla)
    if n == "grano":
        return _grano(im, k, semilla)
    if n == "polaroid":
        out = ImageEnhance.Contrast(im).enhance(1 - 0.3 * k)
        tinte = Image.new("RGB", im.size, (255, 226, 160))
        out = Image.blend(out, ImageChops.multiply(out, tinte), 0.5 * k).point(lambda v: int(22 * k + v * (1 - 0.12 * k)))
        return _vineta(ImageEnhance.Color(out).enhance(1 - 0.25 * k), 0.3 * k)
    if n == "vineta":
        return _vineta(im, k)
    if n == "fuga":
        lado = int(max(W, H) * 2)
        g = ImageOps.invert(Image.radial_gradient("L").resize((lado, lado), Image.BILINEAR)).point(lambda v: max(0, v - 60) * 255 // 195)
        g = g.crop((lado // 2 - int(W * 0.15), lado // 2 - int(H * 0.1), lado // 2 - int(W * 0.15) + W, lado // 2 - int(H * 0.1) + H))
        luz = Image.composite(Image.new("RGB", im.size, rgb(e["c1"])), Image.new("RGB", im.size, (0, 0, 0)), g.point(lambda v: int(v * k)))
        return ImageChops.screen(im, luz)
    if n == "vhs":
        return _vhs(im, k, semilla)
    if n == "glitch":
        return _glitch(im, k, semilla)
    if n == "lapiz":
        return _lapiz(im, k)
    if n == "tinta":
        return _tinta(im, k)
    if n == "oleo":
        return _oleo(im, k)
    if n == "acuarela":
        return _acuarela(im, k, semilla)
    if n == "pixelado":
        b = max(2, int(_escala(im) * (0.3 + 1.7 * k)))
        return im.resize((max(1, W // b), max(1, H // b)), Image.BILINEAR).resize((W, H), Image.NEAREST)
    if n == "tiltshift":
        borroso = im.filter(ImageFilter.GaussianBlur(_escala(im) * (0.3 + 0.8 * k)))
        m = Image.linear_gradient("L").point(lambda v: min(255, max(0, abs(v - 128) * 4 - 120))).resize(im.size, Image.BILINEAR)
        return ImageEnhance.Color(Image.composite(borroso, im, m)).enhance(1 + 0.4 * k)
    if n == "resplandor":
        brillo = im.filter(ImageFilter.GaussianBlur(_escala(im) * 1.5))
        return Image.blend(im, ImageChops.screen(im, brillo), 0.85 * k)
    if n == "nitidez":
        out = im.filter(ImageFilter.UnsharpMask(radius=max(1, _escala(im) * 0.2), percent=int(80 + 220 * k), threshold=2))
        return ImageEnhance.Contrast(out).enhance(1 + 0.25 * k)
    return im


def aplicar_efectos(im, efectos, semilla=0, partes="todos"):
    """Aplica los efectos en orden. partes: "todos", "fijos" (los que no se mueven) o "moviles"."""
    if not efectos:
        return im
    alfa = im.getchannel("A") if im.mode == "RGBA" else None
    out = im.convert("RGB")
    for e in efectos:
        movil = EFECTOS_FOTO.get(e.get("e"), ("", "", 0, False))[3]
        if partes == "fijos" and movil or partes == "moviles" and not movil:
            continue
        try:
            out = _efecto(out, e, semilla)
        except Exception as ex:  # un efecto que falla no rompe la pieza
            print("Efecto con problemas:", e.get("e"), ex)
    if alfa is not None:
        out = out.convert("RGBA")
        out.putalpha(alfa)
    return out


def imagen_de_fondo(fo, Wc, Hc, factor=1.0, partes="todos"):
    """Foto de fondo ya recortada, con sus efectos, desenfocada y oscurecida (más grande si factor > 1, para el Ken Burns)."""
    if not (fo.get("tipo") == "imagen" and fo["imagen"] and (RECURSOS / fo["imagen"]).exists()):
        return None
    w, h = int(round(Wc * factor)), int(round(Hc * factor))
    img = ImageOps.exif_transpose(Image.open(RECURSOS / fo["imagen"])).convert("RGB")
    img = ImageOps.fit(img, (w, h), Image.LANCZOS)
    img = aplicar_efectos(img, fo.get("efectos"), 0, partes)
    if float(fo["desenfoque"]) > 0:
        img = img.filter(ImageFilter.GaussianBlur(min(Wc, Hc) * factor * float(fo["desenfoque"]) / 200))
    img = img.convert("RGBA")
    if float(fo["oscurecer"]) > 0:
        img = Image.alpha_composite(img, Image.new("RGBA", (w, h), (0, 0, 0, int(255 * float(fo["oscurecer"]) / 100))))
    return img


ZOOM_KB = 1.15        # cuánto se acerca la foto en el efecto Ken Burns
GIRO_DEGRADADO = 120  # grados que gira el degradado animado en toda la duración


def tramos_fotos(n, dur, t, fotos):
    """Qué fotos del fondo se ven en el segundo t: [(foto, movimiento, avance 0-1, opacidad)].
    Misma cuenta que el editor (JavaScript)."""
    L = dur / n
    F = min(FUNDIDO_FOTOS, L / 3) if n > 1 else 0
    res = []
    for i in range(n):
        ini = 0 if i == 0 else i * L - F / 2
        fin = dur if i == n - 1 else (i + 1) * L + F / 2
        if ini <= t <= fin or (i == n - 1 and t > fin):
            p = min(1.0, max(0.0, (t - ini) / max(0.001, fin - ini)))
            alfa = 1.0 if (i == 0 or not res) else min(1.0, max(0.0, (t - ini) / max(0.001, F)))
            res.append((fotos[i][0], fotos[i][1], p, alfa))
    return res


def mover_foto(foto, kb, p, Z, W, H):
    """Encuadre de la foto (preparada a tamaño Z) en el instante p del movimiento."""
    if kb == "no":
        return foto.resize((W, H), Image.BILINEAR) if foto.size != (W, H) else foto.copy()
    z, ux, uy = Z, 0.0, 0.0
    a = (1 - 1 / Z) / 2
    if kb == "acercar":
        z = 1 + (Z - 1) * p
    elif kb == "alejar":
        z = Z - (Z - 1) * p
    elif kb == "izq":
        ux = -a + 2 * a * p
    elif kb == "der":
        ux = a - 2 * a * p
    elif kb == "subir":
        uy = -a + 2 * a * p
    elif kb == "bajar":
        uy = a - 2 * a * p
    bw, bh = foto.size
    cw, ch = bw / z, bh / z
    cx, cy = bw / 2 + ux * bw, bh / 2 + uy * bh
    return foto.resize((W, H), Image.BILINEAR, box=(cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2))


def ease_out(p):
    return 1 - (1 - p) ** 3


def ease_back(p):
    return 1 + 2.70158 * (p - 1) ** 3 + 1.70158 * (p - 1) ** 2


def estado_caja(a, t, dur):
    """Cómo está una caja en el segundo t. Misma fórmula que el editor (JavaScript).
    Devuelve opacidad, desplazamiento (en % del lienzo), escala y barrido (0-1), o None si no se ve."""
    e0, s1 = float(a["entra"]), float(a["sale"])
    hasta_final = s1 >= dur
    if t < e0 or (not hasta_final and t >= s1):
        return None
    op, dx, dy, esc, barr = 1.0, 0.0, 0.0, 1.0, 1.0

    def efecto(tipo, p):
        nonlocal op, dx, dy, esc, barr
        q = ease_out(p)
        if tipo == "fundido":
            op *= q
        elif tipo == "deslizar_izq":
            dx -= 20 * (1 - q); op *= q
        elif tipo == "deslizar_der":
            dx += 20 * (1 - q); op *= q
        elif tipo == "deslizar_arriba":
            dy -= 15 * (1 - q); op *= q
        elif tipo == "deslizar_abajo":
            dy += 15 * (1 - q); op *= q
        elif tipo == "zoom":
            esc *= 0.5 + 0.5 * q; op *= q
        elif tipo == "pop":
            esc *= max(0.0, ease_back(p)); op *= min(1.0, p * 3)
        elif tipo == "barrido":
            barr = q

    ed, sd = float(a["ent_dur"]), float(a["sal_dur"])
    if a["ent"] != "ninguna" and ed > 0 and t < e0 + ed:
        efecto(a["ent"], (t - e0) / ed)
    elif a["sal"] != "ninguna" and not hasta_final and sd > 0 and t > s1 - sd:
        efecto(a["sal"], (s1 - t) / sd)
    tt = t - e0
    if a["durante"] == "latido":
        esc *= 1 + 0.035 * math.sin(2 * math.pi * tt / 1.1)
    elif a["durante"] == "flotar":
        dy += 0.8 * math.sin(2 * math.pi * tt / 2.6)
    elif a["durante"] == "zoom_lento":
        fin = dur if hasta_final else s1
        esc *= 1 + 0.08 * min(1.0, tt / max(0.1, fin - e0))
    return op, dx, dy, esc, barr


class Escena:
    """Prepara una pieza animada una sola vez y luego dibuja cualquier fotograma rápido."""

    def __init__(self, pieza, valores=None, escala=1.0, ejemplo=False):
        self.p = pieza
        self.W = max(16, int(round(pieza["ancho"] * escala)))
        self.H = max(16, int(round(pieza["alto"] * escala)))
        self.dur = float(pieza.get("duracion", 8))
        fo = pieza["fondo"]
        self.fo = fo
        self.z = INTENSIDAD_KB.get(fo.get("intensidad"), ZOOM_KB)
        animar = fo.get("animar", True) is not False   # con el fondo quieto: sin movimiento de fotos, degradado ni grano
        self.fotos = []   # [(imagen preparada, movimiento)]
        if fo.get("tipo") == "imagen":
            lista = fo.get("fotos") or ([{"imagen": fo["imagen"], "kb": fo.get("kenburns", "no")}] if fo.get("imagen") else [])
            for i, f in enumerate(lista[:MAX_FOTOS]):
                kb = KB_AUTO[i % len(KB_AUTO)] if f.get("kb") == "auto" else f.get("kb", "no")
                if not animar:
                    kb = "no"
                im = imagen_de_fondo(dict(fo, imagen=f["imagen"]), self.W, self.H, self.z if kb != "no" else 1.0, "fijos" if animar else "todos")
                if im is not None:
                    self.fotos.append((im, kb))
        self.mov = animar and fo.get("tipo") == "degradado" and fo.get("mov")
        quieta = len(self.fotos) == 1 and self.fotos[0][1] == "no"
        self.base = None if self.mov else (self.fotos[0][0] if quieta else fondo_color_o_degradado(fo, self.W, self.H))
        self.animar_fotos = bool(self.fotos) and not quieta
        self.fx_moviles = fo.get("efectos") if (animar and self.fotos and efectos_moviles(fo.get("efectos"))) else None
        self._grad = {}
        self.valores, self.ejemplo = valores or {}, ejemplo
        self.capas = []
        for c in pieza["cajas"]:
            try:
                r = capa_de_caja(self.W, self.H, c, self.valores, ejemplo)
            except Exception as e:
                print("Caja con problemas:", c.get("nombre"), e)
                r = None
            info = None
            if c["tipo"] == "texto" and c["anim"].get("texto", "no") != "no":
                total = unidades_texto(texto_de_caja(c, self.valores, ejemplo), c["anim"]["texto"])
                info = {"total": total, "cache": {total: r}}
            if r or info:
                self.capas.append((c, r, info))

    def capa_parcial(self, c, info, t):
        a = c["anim"]
        dur = max(0.05, float(a.get("texto_dur", 1.5)))
        n = min(info["total"], int(math.floor(max(0.0, (t - float(a["entra"])) / dur) * info["total"])))
        if n not in info["cache"]:
            info["cache"][n] = capa_de_caja(self.W, self.H, c, self.valores, self.ejemplo, revelar=n)
        return info["cache"][n]

    def fondo(self, t):
        im = self._fondo(t)
        if self.fx_moviles:   # grano, película antigua, VHS o glitch: cambian 12 veces por segundo
            im = aplicar_efectos(im, self.fx_moviles, int(t * 12), "moviles")
        return im

    def _fondo(self, t):
        if self.mov:
            ang = round(float(self.fo.get("angulo", 180)) + GIRO_DEGRADADO * t / self.dur)
            if ang not in self._grad:
                self._grad[ang] = fondo_color_o_degradado(self.fo, self.W, self.H, ang)
            return self._grad[ang].copy()
        if self.animar_fotos:
            lienzo = self.base.copy()
            for foto, kb, p, alfa in tramos_fotos(len(self.fotos), self.dur, t, self.fotos):
                cuadro = mover_foto(foto, kb, p, self.z, self.W, self.H)
                if alfa < 1:
                    cuadro.putalpha(cuadro.getchannel("A").point(lambda v: int(v * alfa)))
                lienzo.alpha_composite(cuadro)
            return lienzo
        return self.base.copy()

    def fotograma(self, t):
        lienzo = self.fondo(t)
        for c, r, info in self.capas:
            e = estado_caja(c["anim"], t, self.dur)
            if not e:
                continue
            if info:
                r = self.capa_parcial(c, info, t)
            if not r:
                continue
            capa, rx, ry, (bx, by, bw, bh) = r
            op, dx, dy, esc, barr = e
            if op <= 0.003 or esc <= 0.01:
                continue
            L = capa
            if barr < 1:
                visible = Image.new("RGBA", L.size, (0, 0, 0, 0))
                x0, y0 = max(0, int(bx - rx)), max(0, int(by - ry))
                x1, y1 = min(L.width, int(round(bx - rx + bw * barr))), min(L.height, int(round(by - ry + bh)))
                if x1 <= x0 or y1 <= y0:
                    continue
                visible.paste(L.crop((x0, y0, x1, y1)), (x0, y0))
                L = visible
            x, y = rx, ry
            giro = float(c.get("giro", 0))
            if abs(giro) > 0.01:
                L, x, y = rotar_capa(L, x, y, bx + bw / 2, by + bh / 2, giro)
                rx, ry = x, y
            if abs(esc - 1) > 0.001:
                cx, cy = bx + bw / 2, by + bh / 2
                L = L.resize((max(1, int(round(L.width * esc))), max(1, int(round(L.height * esc)))), Image.BILINEAR)
                x, y = cx - (cx - rx) * esc, cy - (cy - ry) * esc
            if op < 0.999:
                L = L.copy()
                L.putalpha(L.getchannel("A").point(lambda v: int(v * op)))
            componer(lienzo, L, x + dx * self.W / 100, y + dy * self.H / 100)
        return lienzo


def instante_completo(pieza):
    """Un momento en el que ya han entrado todas las cajas (para miniaturas y vistas previas)."""
    dur = float(pieza.get("duracion", 8))
    fin = max([float(c["anim"]["entra"]) + max(float(c["anim"]["ent_dur"]),
                                                float(c["anim"].get("texto_dur", 0)) if c["anim"].get("texto", "no") != "no" else 0)
               for c in pieza["cajas"]] or [0])
    return min(dur - 0.01, fin + 0.05)


def renderizar(pieza, valores=None, escala=1.0, ejemplo=False, t=None):
    """Dibuja la pieza. Devuelve imagen RGBA. En las animaciones, el instante t (o uno con todo visible)."""
    valores = valores or {}
    if es_animada(pieza):
        return Escena(pieza, valores, escala, ejemplo).fotograma(instante_completo(pieza) if t is None else float(t))
    Wc = max(16, int(round(pieza["ancho"] * escala)))
    Hc = max(16, int(round(pieza["alto"] * escala)))
    fo = pieza["fondo"]
    lienzo = imagen_de_fondo(fo, Wc, Hc) or fondo_color_o_degradado(fo, Wc, Hc)
    for c in pieza["cajas"]:
        try:
            dibujar_caja(lienzo, c, valores, ejemplo)
        except Exception as e:  # una caja rota no debe romper todo
            print("Caja con problemas:", c.get("nombre"), e)
    return lienzo


def renderizar_para_video(pieza, valores, w, h):
    """Encaja la pieza en el tamaño del vídeo (sin deformar)."""
    esc = min(w / pieza["ancho"], h / pieza["alto"])
    im = renderizar(pieza, valores, esc)
    if im.size == (w, h):
        return im
    fo = pieza["fondo"]
    lienzo = Image.new("RGBA", (w, h), rgb(fo["color"]) + (int(255 * float(fo["opacidad"]) / 100),))
    lienzo.alpha_composite(im, ((w - im.width) // 2, (h - im.height) // 2))
    return lienzo


# ============================================================
#  VÍDEO
# ============================================================
def analizar_video(ruta):
    r = subprocess.run([FFPROBE, "-v", "error", "-print_format", "json",
                        "-show_format", "-show_streams", str(ruta)],
                       capture_output=True, text=True, timeout=120, **SIN_VENTANA)
    info = json.loads(r.stdout or "{}")
    streams = info.get("streams", [])
    v = next((s for s in streams if s.get("codec_type") == "video"), None)
    if not v:
        raise ValueError("El archivo no parece un vídeo.")
    w, h = int(v["width"]), int(v["height"])
    rot = 0
    try:
        rot = int(float(v.get("tags", {}).get("rotate", 0)))
    except Exception:
        pass
    for sd in v.get("side_data_list") or []:
        if "rotation" in sd:
            try:
                rot = int(float(sd["rotation"]))
            except Exception:
                pass
    if abs(rot) % 180 == 90:
        w, h = h, w
    dur = float(info.get("format", {}).get("duration") or v.get("duration") or 0)
    fps = 30.0
    try:
        n, d = (v.get("avg_frame_rate") or v.get("r_frame_rate") or "30/1").split("/")
        fps = float(n) / float(d) if float(d) else 30.0
    except Exception:
        pass
    if not 1 < fps < 121:
        fps = 30.0
    return w, h, dur, fps, any(s.get("codec_type") == "audio" for s in streams)


TRABAJOS = {}
COLA = queue.Queue()


def ejecutar_ffmpeg(cmd, duracion, trabajo):
    log = TEMP / f"{trabajo['id']}.log"
    with open(log, "w", encoding="utf-8", errors="ignore") as flog:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=flog, text=True, **SIN_VENTANA)
        for linea in proc.stdout:
            m = re.match(r"out_time_(?:us|ms)=(\d+)", linea.strip())
            if m and duracion > 0:
                trabajo["progreso"] = max(5, min(99, int(int(m.group(1)) / 1e6 / duracion * 100)))
        proc.wait()
    if proc.returncode != 0:
        try:
            txt = log.read_text("utf-8", errors="ignore").strip().splitlines()[-3:]
        except Exception:
            txt = []
        raise RuntimeError(" | ".join(txt) or "FFmpeg ha fallado.")
    log.unlink(missing_ok=True)


def procesar(trabajo):
    w, h, dur, fps, audio = analizar_video(trabajo["video"])
    if dur <= 0:
        raise ValueError("No se ha podido leer la duración del vídeo.")
    w2, h2 = w - w % 2, h - h % 2
    seg = max(0.1, numero(trabajo["segundos"], 5))
    fundido = max(0.0, numero(trabajo["fundido"], 0.6))
    png = TEMP / f"{trabajo['id']}.png"
    renderizar_para_video(trabajo["pieza"], trabajo["valores"], w2, h2).save(png)
    trabajo["progreso"] = 5
    salida = SALIDAS / trabajo["archivo"]
    comunes = ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(CALIDAD_CRF),
               "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-progress", "pipe:1", "-nostats"]

    if trabajo["modo"] == "final":
        total = dur + seg
        fundido = min(fundido, seg)
        fade = f",fade=t=in:st=0:d={fundido:.3f}" if fundido > 0 else ""
        filtro = (f"[0:v]scale={w2}:{h2},setsar=1,format=yuv420p,fps={fps:.3f}[v0];"
                  f"[1:v]scale={w2}:{h2},setsar=1,format=yuv420p{fade}[v1];"
                  f"[v0][v1]concat=n=2:v=1:a=0[v]")
        cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(trabajo["video"]),
               "-loop", "1", "-framerate", f"{fps:.3f}", "-t", f"{seg:.3f}", "-i", str(png)]
        if audio:
            filtro += f";[0:a]apad=whole_dur={total:.3f}[a]"
            cmd += ["-filter_complex", filtro, "-map", "[v]", "-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
        else:
            cmd += ["-filter_complex", filtro, "-map", "[v]"]
        cmd += comunes + ["-t", f"{total:.3f}", str(salida)]
        ejecutar_ffmpeg(cmd, total, trabajo)
    else:
        seg = min(seg, dur)
        inicio = max(0.0, dur - seg)
        fundido = min(fundido, seg)
        fade = f"fade=t=in:st=0:d={fundido:.3f}:alpha=1," if fundido > 0 else ""
        filtro = (f"[0:v]scale={w2}:{h2},setsar=1[base];"
                  f"[1:v]format=rgba,{fade}setpts=PTS-STARTPTS+{inicio:.3f}/TB[cierre];"
                  f"[base][cierre]overlay=0:0:shortest=1,format=yuv420p[v]")

        def comando(copiar):
            cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(trabajo["video"]),
                   "-loop", "1", "-framerate", f"{fps:.3f}", "-i", str(png),
                   "-filter_complex", filtro, "-map", "[v]"]
            if audio:
                cmd += ["-map", "0:a:0"] + (["-c:a", "copy"] if copiar else ["-c:a", "aac", "-b:a", "192k"])
            return cmd + comunes + ["-t", f"{dur:.3f}", str(salida)]
        try:
            ejecutar_ffmpeg(comando(True), dur, trabajo)        # audio tal cual
        except RuntimeError:
            ejecutar_ffmpeg(comando(False), dur, trabajo)
    png.unlink(missing_ok=True)


FPS_ANIM = 30


def procesar_animacion(trabajo):
    """Dibuja la animación fotograma a fotograma y se la pasa a FFmpeg (con la música, si hay)."""
    pieza = trabajo["pieza"]
    esc = Escena(pieza, trabajo["valores"])
    W, H = esc.W - esc.W % 2, esc.H - esc.H % 2
    dur = esc.dur
    n = max(1, int(round(dur * FPS_ANIM)))
    salida = SALIDAS / trabajo["archivo"]
    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS_ANIM), "-i", "-"]
    musica = RECURSOS / pieza["musica"] if pieza.get("musica") and recurso_ok(pieza["musica"]) else None
    if musica:
        fundido = min(float(pieza.get("musica_fundido", 1.5)), dur)
        filtro_a = f"volume={float(pieza.get('musica_volumen', 100)) / 100:.2f}"
        if fundido > 0:
            filtro_a += f",afade=t=out:st={max(0, dur - fundido):.3f}:d={fundido:.3f}"
        cmd += ["-ss", f"{float(pieza.get('musica_inicio', 0)):.3f}", "-i", str(musica),
                "-map", "0:v", "-map", "1:a", "-af", filtro_a, "-c:a", "aac", "-b:a", "192k"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(CALIDAD_CRF), "-pix_fmt", "yuv420p",
            "-movflags", "+faststart", "-t", f"{dur:.3f}", str(salida)]
    log = TEMP / f"{trabajo['id']}.log"
    with open(log, "w", encoding="utf-8", errors="ignore") as flog:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=flog, **SIN_VENTANA)
        try:
            for i in range(n):
                im = esc.fotograma(i / FPS_ANIM)
                fondo = Image.new("RGB", im.size, (0, 0, 0))
                fondo.paste(im, mask=im.getchannel("A"))
                if fondo.size != (W, H):
                    fondo = fondo.crop((0, 0, W, H))
                proc.stdin.write(fondo.tobytes())
                trabajo["progreso"] = max(2, min(99, int((i + 1) / n * 100)))
            proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        proc.wait()
    if proc.returncode != 0:
        try:
            txt = log.read_text("utf-8", errors="ignore").strip().splitlines()[-3:]
        except Exception:
            txt = []
        raise RuntimeError(" | ".join(txt) or "FFmpeg ha fallado.")
    log.unlink(missing_ok=True)


TRANSICION = 0.5   # segundos del fundido entre el vídeo y el cierre añadido


def lanzar_ffmpeg(cmd, trabajo, escena=None, n=0, w2=0, h2=0):
    """Ejecuta FFmpeg; si hay escena, le va pasando los fotogramas del cierre por la entrada estándar."""
    log = TEMP / f"{trabajo['id']}.log"
    with open(log, "w", encoding="utf-8", errors="ignore") as flog:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE if escena else subprocess.DEVNULL, stderr=flog, **SIN_VENTANA)
        if escena:
            ox, oy = (w2 - escena.W) // 2, (h2 - escena.H) // 2
            fps = float(trabajo["_fps"])
            try:
                for i in range(n):
                    im = escena.fotograma(i / fps)
                    if im.size != (w2, h2):
                        lienzo = Image.new("RGBA", (w2, h2), (0, 0, 0, 0))
                        lienzo.paste(im, (ox, oy))
                        im = lienzo
                    proc.stdin.write(im.tobytes())
                    trabajo["progreso"] = max(2, min(99, int((i + 1) / n * 100)))
                proc.stdin.close()
            except (BrokenPipeError, OSError):
                pass
        else:
            trabajo["progreso"] = 50
        proc.wait()
    if proc.returncode != 0:
        try:
            txt = log.read_text("utf-8", errors="ignore").strip().splitlines()[-3:]
        except Exception:
            txt = []
        raise RuntimeError(" | ".join(txt) or "FFmpeg ha fallado.")
    log.unlink(missing_ok=True)


def procesar_cierre_final(trabajo):
    """Añade el cierre detrás del vídeo: sobre su último fotograma congelado o sobre un vídeo de cierre,
    con transición (corte, fundido o a negro) y, si la plantilla la tiene, con música."""
    ruta_video = str(trabajo["video"])
    w, h, dur, fps, audio = analizar_video(ruta_video)
    if dur <= 0:
        raise ValueError("No se ha podido leer la duración del vídeo.")
    fps = fps or 25.0
    trabajo["_fps"] = fps
    w2, h2 = w - w % 2, h - h % 2
    pieza = copy.deepcopy(trabajo["pieza"])
    modo_tr = trabajo.get("transicion") if trabajo.get("transicion") in ("corte", "fundido", "negro") else "fundido"
    TR = 0.0 if modo_tr == "corte" else min(TRANSICION, dur / 2)
    cv = pieza.get("cierre_video") if recurso_ok(pieza.get("cierre_video")) else ""
    audio_cv = False
    temp_png = None
    if cv:
        _, _, dcv, _, audio_cv = analizar_video(RECURSOS / cv)
        D = min(float(pieza["duracion"]), dcv) if dcv > 0 else float(pieza["duracion"])
        textos = bool(trabajo.get("textos", True))
    else:
        D = float(pieza["duracion"])
        textos = True
        temp_png = TEMP / f"{trabajo['id']}_ultimo.png"
        for desde in (["-sseof", "-1"], ["-ss", f"{max(0, dur - 0.2):.3f}"]):
            subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error"] + desde +
                           ["-i", ruta_video, "-update", "1", "-q:v", "2", str(temp_png)],
                           capture_output=True, timeout=300, **SIN_VENTANA)
            if temp_png.exists() and temp_png.stat().st_size > 0:
                break
        else:
            raise RuntimeError("No he podido sacar el último fotograma del vídeo.")
    D = max(0.5, D)
    pieza["duracion"] = D
    t0 = dur - TR if modo_tr == "fundido" else dur
    total = t0 + D

    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", ruta_video]
    if cv:
        cmd += ["-i", str(RECURSOS / cv)]
    else:
        cmd += ["-loop", "1", "-framerate", f"{fps:.3f}", "-t", f"{D + 0.5:.3f}", "-i", str(temp_png)]
    sig = 2
    musica = RECURSOS / pieza["musica"] if trabajo.get("musica", True) and recurso_ok(pieza.get("musica")) else None
    if musica:
        cmd += ["-ss", f"{float(pieza.get('musica_inicio', 0)):.3f}", "-i", str(musica)]
        i_mus = sig
        sig += 1
    escena = n = None
    if textos:
        escena = Escena(pieza, trabajo["valores"], min(w2 / pieza["ancho"], h2 / pieza["alto"]))
        n = max(1, int(round(D * fps)))
        cmd += ["-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w2}x{h2}", "-r", f"{fps:.3f}", "-i", "-"]
        i_raw = sig

    ajuste = (f"fps={fps:.3f},scale={w2}:{h2}:force_original_aspect_ratio=decrease,"
              f"pad={w2}:{h2}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,format=yuv420p,settb=AVTB")
    v0 = f"[0:v]{ajuste},tpad=stop_mode=clone:stop_duration=2,trim=duration={dur:.3f},setpts=PTS-STARTPTS"
    v1 = f"[1:v]{ajuste},tpad=stop_mode=clone:stop_duration=2,trim=duration={D:.3f},setpts=PTS-STARTPTS"
    AF = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"
    a0 = (f"[0:a]{AF},apad,atrim=duration={dur:.3f},asetpts=PTS-STARTPTS" if audio
          else f"anullsrc=r=48000:cl=stereo,atrim=duration={dur:.3f}")
    if musica:
        f = min(float(pieza.get("musica_fundido", 1.5)), D)
        vol = float(pieza.get("musica_volumen", 100)) / 100
        a1 = f"[{i_mus}:a]{AF},volume={vol:.2f},apad,atrim=duration={D:.3f},asetpts=PTS-STARTPTS"
        if f > 0:
            a1 += f",afade=t=out:st={D - f:.3f}:d={f:.3f}"
    elif cv and audio_cv:
        a1 = f"[1:a]{AF},apad,atrim=duration={D:.3f},asetpts=PTS-STARTPTS"
    else:
        a1 = f"anullsrc=r=48000:cl=stereo,atrim=duration={D:.3f}"
    if modo_tr == "negro":
        v0 += f",fade=t=out:st={dur - TR:.3f}:d={TR:.3f}"
        v1 += f",fade=t=in:st=0:d={TR:.3f}"
        a0 += f",afade=t=out:st={dur - TR:.3f}:d={TR:.3f}"
        a1 += f",afade=t=in:st=0:d={TR:.3f}"
    partes = [v0 + "[v0]", v1 + "[v1]", a0 + "[a0]", a1 + "[a1]"]
    if modo_tr == "fundido":
        partes += [f"[v0][v1]xfade=transition=fade:duration={TR:.3f}:offset={t0:.3f}[vb]",
                   f"[a0][a1]acrossfade=d={TR:.3f}[au]"]
    else:
        partes += ["[v0][v1]concat=n=2:v=1:a=0[vb]", "[a0][a1]concat=n=2:v=0:a=1[au]"]
    if textos:
        partes += [f"[{i_raw}:v]setpts=PTS-STARTPTS+{t0:.3f}/TB[cap]",
                   "[vb][cap]overlay=0:0:eof_action=pass,format=yuv420p[v]"]
    else:
        partes += ["[vb]null[v]"]
    salida = SALIDAS / trabajo["archivo"]
    cmd += ["-filter_complex", ";".join(partes), "-map", "[v]", "-map", "[au]",
            "-c:a", "aac", "-b:a", "192k", "-c:v", "libx264", "-preset", "veryfast", "-crf", str(CALIDAD_CRF),
            "-movflags", "+faststart", "-t", f"{total:.3f}", str(salida)]
    try:
        lanzar_ffmpeg(cmd, trabajo, escena, n or 0, w2, h2)
    finally:
        if temp_png:
            temp_png.unlink(missing_ok=True)


def procesar_cierre(trabajo):
    """Pone la animación del cierre encima del final del vídeo, o la añade después."""
    if trabajo.get("cierre_modo") == "final":
        return procesar_cierre_final(trabajo)
    w, h, dur, fps, audio = analizar_video(trabajo["video"])
    if dur <= 0:
        raise ValueError("No se ha podido leer la duración del vídeo.")
    w2, h2 = w - w % 2, h - h % 2
    pieza = trabajo["pieza"]
    escena = Escena(pieza, trabajo["valores"], min(w2 / pieza["ancho"], h2 / pieza["alto"]))
    D = escena.dur
    final = trabajo.get("cierre_modo") == "final"
    t0 = dur if final else max(0.0, dur - D)
    total = dur + D if final else dur
    n = max(1, int(round((total - t0) * fps)))
    ox, oy = (w2 - escena.W) // 2, (h2 - escena.H) // 2
    base = f"[0:v]scale={w2}:{h2},setsar=1,format=yuv420p" + (f",tpad=stop_mode=clone:stop_duration={D:.3f}" if final else "")
    filtro = (f"{base}[b];[1:v]setpts=PTS-STARTPTS+{t0:.3f}/TB[a];"
              f"[b][a]overlay=0:0:eof_action=pass,format=yuv420p[v]")
    cmd = [FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(trabajo["video"]),
           "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{w2}x{h2}", "-r", f"{fps:.3f}", "-i", "-"]
    if audio:
        if final:
            filtro += f";[0:a]apad=whole_dur={total:.3f}[au]"
            mapa_audio = ["-map", "[au]"]
        else:
            mapa_audio = ["-map", "0:a:0"]
        cmd += ["-filter_complex", filtro, "-map", "[v]"] + mapa_audio + ["-c:a", "aac", "-b:a", "192k"]
    else:
        cmd += ["-filter_complex", filtro, "-map", "[v]"]
    salida = SALIDAS / trabajo["archivo"]
    cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(CALIDAD_CRF), "-movflags", "+faststart",
            "-t", f"{total:.3f}", str(salida)]
    log = TEMP / f"{trabajo['id']}.log"
    with open(log, "w", encoding="utf-8", errors="ignore") as flog:
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=flog, **SIN_VENTANA)
        try:
            for i in range(n):
                im = escena.fotograma(i / fps)
                if im.size != (w2, h2):
                    lienzo = Image.new("RGBA", (w2, h2), (0, 0, 0, 0))
                    lienzo.paste(im, (ox, oy))
                    im = lienzo
                proc.stdin.write(im.tobytes())
                trabajo["progreso"] = max(2, min(99, int((i + 1) / n * 100)))
            proc.stdin.close()
        except (BrokenPipeError, OSError):
            pass
        proc.wait()
    if proc.returncode != 0:
        try:
            txt = log.read_text("utf-8", errors="ignore").strip().splitlines()[-3:]
        except Exception:
            txt = []
        raise RuntimeError(" | ".join(txt) or "FFmpeg ha fallado.")
    log.unlink(missing_ok=True)


def trabajador():
    while True:
        trabajo = COLA.get()
        trabajo["estado"] = "procesando"
        try:
            {"animacion": procesar_animacion, "cierre": procesar_cierre}.get(trabajo.get("modo"), procesar)(trabajo)
            trabajo["drive"] = copiar_a_drive(SALIDAS / trabajo["archivo"], trabajo.get("proyecto", ""))
            trabajo["estado"], trabajo["progreso"] = "listo", 100
        except Exception as e:
            trabajo["estado"], trabajo["error"] = "error", str(e)[:400]
        finally:
            COLA.task_done()


def limpiar_antiguos():
    while True:
        limite = time.time() - DIAS_GUARDAR * 86400
        for carpeta in (ENTRADAS, SALIDAS, TEMP):
            for f in carpeta.glob("*"):
                try:
                    if f.is_file() and f.stat().st_mtime < limite:
                        f.unlink()
                except Exception:
                    pass
        time.sleep(6 * 3600)


# ============================================================
#  AJUSTES GUARDADOS, GOOGLE DRIVE Y ACTUALIZACIONES
# ============================================================
AJUSTES_JSON = DATOS / "ajustes.json"
AJUSTES_BASE = {"drive_activo": True, "carpeta_drive": "", "token_github": ""}


def cargar_ajustes():
    try:
        a = json.loads(AJUSTES_JSON.read_text("utf-8"))
    except Exception:
        a = {}
    return {**AJUSTES_BASE, **{k: v for k, v in a.items() if k in AJUSTES_BASE}}


def guardar_ajustes(a):
    AJUSTES_JSON.write_text(json.dumps(a, ensure_ascii=False, indent=1), "utf-8")


def detectar_drive():
    """Busca la carpeta de Google Drive para ordenador (Mi unidad / My Drive)."""
    nombres = ("Mi unidad", "My Drive")
    candidatos = []
    if os.name == "nt":
        for letra in "GHIJKLMNOPQRSTUVWXYZDEF":
            candidatos += [Path(f"{letra}:/{n}") for n in nombres]
    casa = Path.home()
    candidatos += [casa / n for n in nombres] + [casa / "Google Drive" / n for n in nombres] + [casa / "Google Drive"]
    for c in candidatos:
        try:
            if c.is_dir():
                return c
        except OSError:
            pass
    return None


def carpeta_drive():
    """Carpeta de Drive donde se guardan las copias, o None si no hay."""
    a = cargar_ajustes()
    if not a["drive_activo"]:
        return None
    base = Path(a["carpeta_drive"]) if a["carpeta_drive"].strip() else detectar_drive()
    if not base or not base.is_dir():
        return None
    return base / "plantiYA!"


def nombre_carpeta(txt):
    txt = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", txt or "").strip(" .")
    return txt[:80] or "Sin proyecto"


def copiar_a_drive(archivo, proyecto):
    destino = carpeta_drive()
    if not destino:
        return False
    try:
        carpeta = destino / nombre_carpeta(proyecto)
        carpeta.mkdir(parents=True, exist_ok=True)
        shutil.copy2(archivo, carpeta / Path(archivo).name)
        return True
    except Exception as e:
        print("No se pudo copiar a Drive:", e)
        return False


def version_tupla(v):
    try:
        return tuple(int(x) for x in v.split("."))
    except Exception:
        return (0,)


def descargar_de_github(ruta):
    import urllib.request
    url = f"https://api.github.com/repos/{REPO_GITHUB}/contents/{ruta}?ref=main"
    pet = urllib.request.Request(url, headers={"Accept": "application/vnd.github.raw",
                                               "User-Agent": "Cartel-Express"})
    token = cargar_ajustes()["token_github"].strip()
    if token:
        pet.add_header("Authorization", f"Bearer {token}")
    with urllib.request.urlopen(pet, timeout=30) as r:
        return r.read().decode("utf-8")


ACTUALIZACION = {"comprobado": 0, "disponible": "", "error": ""}


def comprobar_actualizacion():
    try:
        codigo = descargar_de_github("cartel_express.py")
        m = re.search(r'^VERSION = "([\d.]+)"', codigo, re.M)
        remota = m.group(1) if m else ""
        ACTUALIZACION.update(comprobado=time.time(), error="",
                             disponible=remota if version_tupla(remota) > version_tupla(VERSION) else "")
        return codigo if ACTUALIZACION["disponible"] else None
    except Exception as e:
        txt = str(e)
        if "404" in txt:
            txt = f"no encuentro el repositorio {REPO_GITHUB} en GitHub (¿está creado y es público?)"
        ACTUALIZACION.update(comprobado=time.time(), error=txt[:200])
        return None


def vigilar_actualizaciones():
    time.sleep(20)
    while True:
        comprobar_actualizacion()
        time.sleep(6 * 3600)


def reiniciar():
    """Arranca una copia nueva del programa y cierra esta."""
    time.sleep(1.5)
    opciones = {"cwd": str(BASE)}
    if os.name == "nt":
        opciones["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        opciones["start_new_session"] = True
    subprocess.Popen([sys.executable, str(BASE / "cartel_express.py")], **opciones)
    os._exit(0)


# ============================================================
#  WEB
# ============================================================
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 2 * 1024 * 1024 * 1024


def guardar_subida(archivo, carpeta, nombre, permitidas=None):
    if not archivo or not archivo.filename:
        return None
    ext = Path(archivo.filename).suffix.lower()
    if permitidas and ext not in permitidas:
        return None
    destino = carpeta / f"{nombre}{ext}"
    archivo.save(destino)
    return destino


def enviar_imagen(img, max_lado=None):
    if max_lado and max(img.size) > max_lado:
        img = img.copy()
        img.thumbnail((max_lado, max_lado), Image.LANCZOS)
    ruta = TEMP / f"previa_{nuevo_id()}.png"
    img.save(ruta)
    resp = send_file(ruta, mimetype="image/png", max_age=0)
    resp.call_on_close(lambda: ruta.unlink(missing_ok=True))
    return resp


def pagina(titulo, seccion, contenido):
    return render_template_string(HTML_BASE, titulo=titulo, pagina=seccion, contenido=contenido, logo=LOGO_SVG)


def nombre_salida(base, valores, pieza, ext):
    partes = []
    for c in pieza["cajas"]:
        v = str(valores.get(c["id"], "")).strip()
        if v and c["campo"] != "fijo":
            partes.append(slug(v))
        if len(partes) == 2:
            break
    return "_".join([x for x in [slug(base) or "pieza"] + partes if x] + [nuevo_id()[:4]]) + ext


def etiqueta_valores(valores, pieza):
    partes = []
    for c in pieza["cajas"]:
        v = str(valores.get(c["id"], "")).strip()
        if v and c["campo"] != "fijo":
            partes.append(fecha_bonita(v, c["fmt_fecha"]) if c["campo"] == "fecha" else hora_bonita(v) if c["campo"] == "hora" else v)
    return " · ".join(partes[:3]) or pieza["nombre"]


# ---------- proyectos ----------
@app.get("/")
def inicio():
    return pagina("Proyectos", "proyectos", render_template_string(HTML_PROYECTOS, proyectos=listar_proyectos(),
                                                           actualizacion=ACTUALIZACION["disponible"]))


@app.post("/proyectos/nuevo")
def proyecto_nuevo():
    pr = {"id": nuevo_id(), "nombre": (request.form.get("nombre") or "").strip()[:100] or "Proyecto nuevo",
          "piezas": [], "modificado": time.time()}
    guardar_proyecto(pr)
    return redirect(url_for("proyecto", pid=pr["id"]))


@app.get("/p/<pid>")
def proyecto(pid):
    pr = cargar_proyecto(pid)
    return pagina(pr["nombre"], "proyectos",
                  render_template_string(HTML_PROYECTO, pr=pr, formatos=FORMATOS, tipos=TIPOS_PIEZA,
                                         plantillas={k: [[c, n] for c, n, _ in v] for k, v in PLANTILLAS_SALIDA.items()}))


@app.post("/p/<pid>/renombrar")
def proyecto_renombrar(pid):
    pr = cargar_proyecto(pid)
    pr["nombre"] = (request.form.get("nombre") or "").strip()[:100] or pr["nombre"]
    guardar_proyecto(pr)
    return redirect(url_for("proyecto", pid=pid))


@app.post("/p/<pid>/borrar")
def proyecto_borrar(pid):
    ruta_proyecto(pid).unlink(missing_ok=True)
    return redirect(url_for("inicio"))


@app.get("/plantilla/<tipo>/<clave>.png")
def plantilla_miniatura(tipo, clave):
    tipo = tipo if tipo in TIPOS_PIEZA else "cartel"
    fmt = request.args.get("f") if request.args.get("f") in FORMATOS else "v916"
    ancho = int(min(8000, max(64, numero(request.args.get("w"), 1080)))) if fmt == "custom" else None
    alto = int(min(8000, max(64, numero(request.args.get("h"), 1080)))) if fmt == "custom" else None
    im = miniatura_plantilla(tipo, clave if clave != "blanco" else None, fmt, ancho, alto)
    resp = enviar_imagen(im)
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@app.post("/p/<pid>/nueva")
def pieza_crear(pid):
    pr = cargar_proyecto(pid)
    fmt = request.form.get("formato") if request.form.get("formato") in FORMATOS else "v916"
    ancho = alto = None
    if fmt == "custom":
        ancho = int(min(8000, max(64, numero(request.form.get("ancho"), 1080))))
        alto = int(min(8000, max(64, numero(request.form.get("alto"), 1080))))
    tipo = request.form.get("tipo") if request.form.get("tipo") in TIPOS_PIEZA else "cartel"
    t = pieza_nueva(fmt, ancho, alto, tipo=tipo, plantilla=request.form.get("plantilla"))
    if fmt == "custom" and not t.get("plantilla"):
        t["nombre"] = ("Portada · " if tipo == "portada" else "") + f"Personalizado {ancho}×{alto}"
    pr["piezas"].append(t)
    pr["modificado"] = time.time()
    guardar_proyecto(pr)
    return redirect(url_for("pieza_editar", pid=pid, tid=t["id"]))


@app.post("/p/<pid>/t/<tid>/duplicar")
def pieza_duplicar(pid, tid):
    pr = cargar_proyecto(pid)
    t = copy.deepcopy(buscar_pieza(pr, tid))
    fmt = request.form.get("formato")
    t["id"] = nuevo_id()
    if fmt in FORMATOS and fmt != "custom":
        t["formato"], t["ancho"], t["alto"] = fmt, FORMATOS[fmt]["ancho"], FORMATOS[fmt]["alto"]
        t["nombre"] = f"{t['nombre']} → {FORMATOS[fmt]['nombre']}"
    else:
        t["nombre"] += " (copia)"
    t["modificado"] = time.time()
    pr["piezas"].append(t)
    guardar_proyecto(pr)
    return redirect(url_for("pieza_editar", pid=pid, tid=t["id"]))


@app.post("/p/<pid>/t/<tid>/borrar")
def pieza_borrar(pid, tid):
    pr = cargar_proyecto(pid)
    pr["piezas"] = [t for t in pr["piezas"] if t["id"] != tid]
    guardar_proyecto(pr)
    return redirect(url_for("proyecto", pid=pid))


@app.get("/p/<pid>/t/<tid>/editar")
def pieza_editar(pid, tid):
    pr = cargar_proyecto(pid)
    t = buscar_pieza(pr, tid)
    return pagina(t["nombre"], "proyectos",
                  render_template_string(HTML_EDITOR, pr=pr, t=t, fuentes=lista_fuentes_js(),
                                         formato_nombre=FORMATOS.get(t["formato"], FORMATOS["custom"])["nombre"]))


@app.post("/p/<pid>/t/<tid>/guardar")
def pieza_guardar(pid, tid):
    pr = cargar_proyecto(pid)
    for i, t in enumerate(pr["piezas"]):
        if t["id"] == tid:
            nueva = limpiar_pieza(request.get_json(force=True, silent=True) or {}, t)
            nueva["id"], nueva["formato"] = t["id"], t["formato"]
            pr["piezas"][i] = nueva
            pr["modificado"] = time.time()
            guardar_proyecto(pr)
            return jsonify(ok=True)
    abort(404)


@app.post("/p/<pid>/t/<tid>/previa")
def pieza_previa(pid, tid):
    t = limpiar_pieza(request.get_json(force=True, silent=True) or {}, buscar_pieza(cargar_proyecto(pid), tid))
    esc = min(1.0, 1400 / max(t["ancho"], t["alto"]))
    instante = request.args.get("t")
    return enviar_imagen(renderizar(t, {}, esc, ejemplo=True, t=float(instante) if instante else None))


@app.get("/p/<pid>/t/<tid>/mini.png")
def pieza_mini(pid, tid):
    t = buscar_pieza(cargar_proyecto(pid), tid)
    return enviar_imagen(renderizar(t, {}, 360 / max(t["ancho"], t["alto"]), ejemplo=True))


@app.get("/p/<pid>/t/<tid>/usar")
def pieza_usar(pid, tid):
    pr = cargar_proyecto(pid)
    t = buscar_pieza(pr, tid)
    plantilla = {"portada": HTML_PORTADA, "animacion": HTML_ANIM_USAR, "cierre": HTML_CIERRE_USAR}.get(t.get("tipo"), HTML_USAR)
    return pagina(t["nombre"], "proyectos", render_template_string(plantilla, pr=pr, t=t))


@app.post("/p/<pid>/t/<tid>/previa_usar")
def pieza_previa_usar(pid, tid):
    t = buscar_pieza(cargar_proyecto(pid), tid)
    try:
        valores = json.loads(request.form.get("valores") or "{}")
    except Exception:
        valores = {}
    esc = min(1.0, 1400 / max(t["ancho"], t["alto"]))
    return enviar_imagen(renderizar(t, valores, esc))


def datos_de_fila(t, fila):
    """Pasa una fila de datos (por id de caja) a {nombre del campo: valor} para poder usarla en otras piezas."""
    valores, fotos = {}, {}
    for c in t.get("cajas", []):
        v = fila.get(c["id"]) if isinstance(fila, dict) else None
        if not isinstance(v, str) or not v.strip():
            continue
        nombre = (c.get("nombre") or "").strip() or c["id"]
        if c["tipo"] == "imagen":
            if recurso_ok(v):
                fotos[nombre] = v
            continue
        elif c.get("campo") != "fijo":
            valores[nombre] = v[:2000]
    return valores, fotos


def etiqueta_datos(valores):
    partes = [v.replace("\n", " ").strip() for v in valores.values() if v.strip()][:3]
    return (" · ".join(partes) or "Datos")[:60]


def fondo_de_formulario(form):
    try:
        return limpiar_fotos(json.loads(form.get("fotos") or "null"))
    except Exception:
        return []


def recordar_uso(pid, t, filas):
    """Guarda solos los datos de lo último que se ha generado (los 8 más recientes del proyecto)."""
    try:
        pr = cargar_proyecto(pid)
        recientes = pr.setdefault("datos_auto", [])
        for fila in filas[:3]:
            valores, fotos = datos_de_fila(t, fila)
            fondo = fondo_de_formulario(request.form) if request else []
            if not valores and not fotos and not fondo:
                continue
            firma = json.dumps([valores, fotos, fondo], sort_keys=True, ensure_ascii=False)
            recientes[:] = [d for d in recientes if json.dumps([d["valores"], d["fotos"], d.get("fondo", [])], sort_keys=True, ensure_ascii=False) != firma]
            recientes.insert(0, {"id": nuevo_id(), "nombre": etiqueta_datos(valores), "valores": valores, "fotos": fotos, "fondo": fondo,
                                 "pieza": t.get("nombre", ""), "fecha": time.time()})
        del recientes[8:]
        guardar_proyecto(pr)
    except Exception as e:
        print("No se pudieron recordar los datos:", e)


@app.get("/p/<pid>/datos")
def datos_listar(pid):
    pr = cargar_proyecto(pid)
    return jsonify(guardados=pr.get("datos", []), recientes=pr.get("datos_auto", []))


@app.post("/p/<pid>/datos/guardar")
def datos_guardar(pid):
    d = request.get_json(silent=True) or {}
    nombre = str(d.get("nombre") or "").strip()[:60] or "Datos"
    valores = {str(k)[:60]: str(v)[:2000] for k, v in (d.get("valores") or {}).items() if str(v).strip()}
    fotos = {str(k)[:60]: v for k, v in (d.get("fotos") or {}).items() if isinstance(v, str) and recurso_ok(v)}
    fondo = limpiar_fotos(d.get("fondo"))
    pr = cargar_proyecto(pid)
    lista = [x for x in pr.setdefault("datos", []) if x["nombre"].lower() != nombre.lower()]
    lista.insert(0, {"id": nuevo_id(), "nombre": nombre, "valores": valores, "fotos": fotos, "fondo": fondo, "fecha": time.time()})
    pr["datos"] = lista[:50]
    guardar_proyecto(pr)
    return jsonify(ok=True)


@app.post("/p/<pid>/datos/borrar")
def datos_borrar(pid):
    d = request.get_json(silent=True) or {}
    pr = cargar_proyecto(pid)
    pr["datos"] = [x for x in pr.get("datos", []) if x["id"] != d.get("id")]
    guardar_proyecto(pr)
    return jsonify(ok=True)


@app.post("/p/<pid>/t/<tid>/renombrar")
def pieza_renombrar(pid, tid):
    d = request.get_json(silent=True) or {}
    nombre = str(d.get("nombre") or "").strip()[:80]
    if not nombre:
        return jsonify(error="Escribe un nombre."), 400
    pr = cargar_proyecto(pid)
    t = buscar_pieza(pr, tid)
    t["nombre"] = nombre
    t["modificado"] = time.time()
    pr["modificado"] = time.time()
    guardar_proyecto(pr)
    return jsonify(ok=True, nombre=nombre)


def filas_de(formulario):
    try:
        filas = json.loads(formulario.get("filas") or "[]")
    except Exception:
        filas = []
    filas = [f for f in filas if isinstance(f, dict)]
    return filas or [{}]


@app.post("/p/<pid>/t/<tid>/fotograma")
def pieza_fotograma(pid, tid):
    """Animaciones: vista previa o exportación de la foto de un instante."""
    pr = cargar_proyecto(pid)
    t = buscar_pieza(pr, tid)
    instante = min(float(t.get("duracion", 8)) - 0.001, max(0.0, numero(request.form.get("t"), 0)))
    if request.form.get("guardar") != "1":
        try:
            valores = json.loads(request.form.get("valores") or "{}")
        except Exception:
            valores = {}
        esc = min(1.0, 1000 / max(t["ancho"], t["alto"]))
        return enviar_imagen(renderizar(fotos_cambiadas(t, request.form), valores, esc, t=instante))
    ext = ".png" if request.form.get("tipo") == "png" else ".jpg"
    archivos = []
    t = fotos_cambiadas(t, request.form)
    recordar_uso(pid, t, filas_de(request.form))
    for valores in filas_de(request.form)[:30]:
        im = renderizar(t, valores, t=instante)
        nombre = nombre_salida(t["nombre"], valores, t, ext)
        if ext == ".jpg":
            fondo = Image.new("RGB", im.size, (0, 0, 0))
            fondo.paste(im, mask=im.getchannel("A"))
            fondo.save(SALIDAS / nombre, quality=CALIDAD_JPG)
        else:
            im.save(SALIDAS / nombre)
        archivos.append({"archivo": nombre, "etiqueta": etiqueta_valores(valores, t),
                         "drive": copiar_a_drive(SALIDAS / nombre, pr["nombre"])})
    return jsonify(archivos=archivos)


@app.post("/p/<pid>/t/<tid>/animar")
def pieza_animar(pid, tid):
    pr = cargar_proyecto(pid)
    t = fotos_cambiadas(buscar_pieza(pr, tid), request.form)
    ids = []
    recordar_uso(pid, t, filas_de(request.form))
    for valores in filas_de(request.form)[:30]:
        tid2 = nuevo_id()
        TRABAJOS[tid2] = {"id": tid2, "estado": "en cola", "progreso": 0, "error": "", "modo": "animacion",
                          "pieza": copy.deepcopy(t), "valores": {k: str(v) for k, v in valores.items()},
                          "etiqueta": etiqueta_valores(valores, t), "proyecto": pr["nombre"], "drive": False,
                          "archivo": nombre_salida(t["nombre"], valores, t, ".mp4")}
        COLA.put(TRABAJOS[tid2])
        ids.append(tid2)
    return jsonify(trabajos=ids)


@app.post("/p/<pid>/t/<tid>/cierre")
def pieza_cierre(pid, tid):
    pr = cargar_proyecto(pid)
    t = fotos_cambiadas(buscar_pieza(pr, tid), request.form)
    video = request.files.get("video")
    if not video or not video.filename:
        return jsonify(error="Falta el vídeo."), 400
    lote = nuevo_id()
    ruta_video = guardar_subida(video, ENTRADAS, lote)
    try:
        analizar_video(ruta_video)
    except Exception as e:
        return jsonify(error=f"No puedo leer ese vídeo: {e}"), 400
    modo = "final" if request.form.get("modo") == "final" else "encima"
    extra = {"transicion": request.form.get("transicion") if request.form.get("transicion") in ("corte", "fundido", "negro") else "fundido",
             "textos": request.form.get("textos", "1") == "1", "musica": request.form.get("musica", "1") == "1"}
    ids = []
    recordar_uso(pid, t, filas_de(request.form))
    for valores in filas_de(request.form)[:30]:
        tid2 = nuevo_id()
        TRABAJOS[tid2] = {"id": tid2, "estado": "en cola", "progreso": 0, "error": "", "modo": "cierre",
                          "cierre_modo": modo, "pieza": copy.deepcopy(t), "video": str(ruta_video), **extra,
                          "valores": {k: str(v) for k, v in valores.items()},
                          "etiqueta": etiqueta_valores(valores, t), "proyecto": pr["nombre"], "drive": False,
                          "archivo": nombre_salida(Path(video.filename).stem, valores, t, ".mp4")}
        COLA.put(TRABAJOS[tid2])
        ids.append(tid2)
    return jsonify(trabajos=ids)


@app.post("/p/<pid>/t/<tid>/portada")
def pieza_portada(pid, tid):
    """Recibe el fotograma elegido en el móvil y le pone la plantilla encima."""
    pr = cargar_proyecto(pid)
    t = buscar_pieza(pr, tid)
    archivo = request.files.get("fotograma")
    if not archivo:
        return jsonify(error="Falta el fotograma."), 400
    try:
        fot = ImageOps.exif_transpose(Image.open(archivo.stream)).convert("RGB")
    except Exception:
        return jsonify(error="No puedo leer el fotograma."), 400
    W, H = t["ancho"], t["alto"]
    fot = ImageOps.fit(fot, (W, H), Image.LANCZOS)
    tam = request.form.get("tamano", "completa")
    ext = ".png" if request.form.get("tipo") == "png" else ".jpg"
    archivos = []
    recordar_uso(pid, t, filas_de(request.form))
    for valores in filas_de(request.form)[:30]:
        im = fot.convert("RGBA")
        im.alpha_composite(renderizar(t, valores))
        if tam == "cuadricula":                      # recorte 3:4 centrado, como el perfil de Instagram
            if W / H < 3 / 4:
                h2 = round(W * 4 / 3)
                im = im.crop((0, (H - h2) // 2, W, (H - h2) // 2 + h2))
            else:
                w2 = round(H * 3 / 4)
                im = im.crop(((W - w2) // 2, 0, (W - w2) // 2 + w2, H))
        elif tam == "personal":
            pw = int(min(8000, max(64, numero(request.form.get("ancho"), W))))
            ph = int(min(8000, max(64, numero(request.form.get("alto"), H))))
            im = ImageOps.fit(im, (pw, ph), Image.LANCZOS)
        nombre = nombre_salida(t["nombre"], valores, t, ext)
        if ext == ".jpg":
            im.convert("RGB").save(SALIDAS / nombre, quality=CALIDAD_JPG)
        else:
            im.save(SALIDAS / nombre)
        archivos.append({"archivo": nombre, "etiqueta": etiqueta_valores(valores, t), "medidas": f"{im.width}×{im.height}",
                         "drive": copiar_a_drive(SALIDAS / nombre, pr["nombre"])})
    return jsonify(archivos=archivos)


@app.post("/p/<pid>/t/<tid>/exportar")
def pieza_exportar(pid, tid):
    pr = cargar_proyecto(pid)
    t = buscar_pieza(pr, tid)
    ext = ".jpg" if request.form.get("tipo") == "jpg" else ".png"
    archivos = []
    recordar_uso(pid, t, filas_de(request.form))
    for valores in filas_de(request.form)[:50]:
        im = renderizar(t, valores)
        nombre = nombre_salida(t["nombre"], valores, t, ext)
        dpi = (300, 300) if t["formato"] in ("a4", "a4h") else (72, 72)
        if ext == ".jpg":
            fondo = Image.new("RGB", im.size, rgb(t["fondo"]["color"]))
            fondo.paste(im, mask=im.getchannel("A"))
            fondo.save(SALIDAS / nombre, quality=CALIDAD_JPG, dpi=dpi)
        else:
            im.save(SALIDAS / nombre, dpi=dpi)
        archivos.append({"archivo": nombre, "etiqueta": etiqueta_valores(valores, t),
                         "drive": copiar_a_drive(SALIDAS / nombre, pr["nombre"])})
    return jsonify(archivos=archivos)


@app.post("/p/<pid>/t/<tid>/video")
def pieza_video(pid, tid):
    pr = cargar_proyecto(pid)
    t = buscar_pieza(pr, tid)
    video = request.files.get("video")
    if not video or not video.filename:
        return jsonify(error="Falta el vídeo."), 400
    lote = nuevo_id()
    ruta_video = guardar_subida(video, ENTRADAS, lote)
    try:
        analizar_video(ruta_video)
    except Exception as e:
        return jsonify(error=f"No puedo leer ese vídeo: {e}"), 400
    ids = []
    recordar_uso(pid, t, filas_de(request.form))
    for valores in filas_de(request.form)[:30]:
        tid2 = nuevo_id()
        TRABAJOS[tid2] = {"id": tid2, "estado": "en cola", "progreso": 0, "error": "",
                          "pieza": copy.deepcopy(t), "valores": {k: str(v) for k, v in valores.items()},
                          "modo": "final" if request.form.get("modo") == "final" else "encima",
                          "segundos": request.form.get("segundos") or 5, "fundido": request.form.get("fundido") or 0.5,
                          "video": str(ruta_video), "etiqueta": etiqueta_valores(valores, t),
                          "proyecto": pr["nombre"], "drive": False,
                          "archivo": nombre_salida(Path(video.filename).stem, valores, t, ".mp4")}
        COLA.put(TRABAJOS[tid2])
        ids.append(tid2)
    return jsonify(trabajos=ids)


@app.get("/api/estado")
def api_estado():
    ids = [i for i in (request.args.get("ids") or "").split(",") if i]
    return jsonify([{k: TRABAJOS[i][k] for k in ("id", "estado", "progreso", "error", "archivo", "etiqueta", "drive")}
                    for i in ids if i in TRABAJOS])


@app.post("/api/subir")
def api_subir():
    ruta = guardar_subida(request.files.get("archivo"), RECURSOS, nuevo_id(), {".png", ".jpg", ".jpeg", ".webp"})
    if not ruta:
        return jsonify(error="Usa una imagen PNG, JPG o WEBP."), 400
    try:
        with Image.open(ruta) as im:
            im.verify()
    except Exception:
        ruta.unlink(missing_ok=True)
        return jsonify(error="No puedo leer esa imagen."), 400
    return jsonify(archivo=ruta.name)


@app.post("/api/subir_audio")
def api_subir_audio():
    ruta = guardar_subida(request.files.get("archivo"), RECURSOS, nuevo_id(), {".mp3", ".m4a", ".aac", ".wav", ".ogg", ".opus"})
    if not ruta:
        return jsonify(error="Usa un audio MP3, M4A, WAV u OGG."), 400
    try:
        r = subprocess.run([FFPROBE, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ruta)],
                           capture_output=True, text=True, timeout=60, **SIN_VENTANA)
        duracion = float(r.stdout.strip() or 0)
    except Exception:
        duracion = 0
    if duracion <= 0:
        ruta.unlink(missing_ok=True)
        return jsonify(error="No puedo leer ese audio."), 400
    return jsonify(archivo=ruta.name, duracion=duracion)


@app.post("/api/subir_video")
def api_subir_video():
    ruta = guardar_subida(request.files.get("archivo"), RECURSOS, nuevo_id(), {".mp4", ".mov", ".m4v", ".webm", ".mkv"})
    if not ruta:
        return jsonify(error="Usa un vídeo MP4, MOV o WEBM."), 400
    try:
        w, h, dur, fps, audio = analizar_video(ruta)
    except Exception:
        dur = 0
    if dur <= 0:
        ruta.unlink(missing_ok=True)
        return jsonify(error="No puedo leer ese vídeo."), 400
    return jsonify(archivo=ruta.name, duracion=round(dur, 2), audio=bool(audio))


@app.get("/fx/<nombre>")
def recurso_con_efectos(nombre):
    """Vista previa de una foto con efectos (para el editor). Se guarda en caché."""
    if not recurso_ok(nombre):
        abort(404)
    try:
        efectos = limpiar_efectos(json.loads(request.args.get("e") or "[]"))
    except Exception:
        efectos = []
    lado = int(min(1600, max(100, numero(request.args.get("l"), 900))))
    clave = hashlib.md5(f"{nombre}|{json.dumps(efectos, sort_keys=True)}|{lado}".encode()).hexdigest()[:16]
    carpeta = TEMP / "fx"
    carpeta.mkdir(exist_ok=True)
    ruta = carpeta / f"{clave}.png"
    if not ruta.exists():
        im = ImageOps.exif_transpose(Image.open(RECURSOS / nombre))
        im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
        im.thumbnail((lado, lado), Image.LANCZOS)
        aplicar_efectos(im, efectos).save(ruta)
        viejos = sorted(carpeta.glob("*.png"), key=lambda x: x.stat().st_mtime)
        for v in viejos[:-300]:
            v.unlink(missing_ok=True)
    return send_file(ruta, mimetype="image/png", max_age=86400)


@app.get("/recurso/<path:nombre>")
def recurso(nombre):
    return send_from_directory(RECURSOS, nombre)


# ---------- archivos generados ----------
@app.get("/archivos")
def archivos():
    ocupados = {t["archivo"] for t in TRABAJOS.values() if t["estado"] != "listo"}
    lista = []
    for f in sorted(SALIDAS.glob("*"), key=lambda x: x.stat().st_mtime, reverse=True)[:60]:
        if f.name in ocupados or not f.is_file():
            continue
        lista.append({"nombre": f.name, "video": f.suffix == ".mp4",
                      "fecha": datetime.datetime.fromtimestamp(f.stat().st_mtime).strftime("%d/%m %H:%M"),
                      "mb": f"{f.stat().st_size / 1048576:.1f}"})
    return pagina("Archivos", "archivos", render_template_string(HTML_ARCHIVOS, lista=lista))


@app.get("/ver/<path:nombre>")
def ver(nombre):
    return send_from_directory(SALIDAS, nombre, conditional=True)


@app.get("/descargar/<path:nombre>")
def descargar(nombre):
    return send_from_directory(SALIDAS, nombre, as_attachment=True)


@app.post("/borrar/<path:nombre>")
def borrar(nombre):
    ruta = (SALIDAS / nombre).resolve()
    if ruta.parent == SALIDAS.resolve() and ruta.exists():
        ruta.unlink()
    return redirect(url_for("archivos"))


# ---------- marca plantiYA! e instalación como app (PWA) ----------
AZUL_MARCA, AMARILLO_MARCA, NOCHE_MARCA = "#2347C6", "#F6B800", "#14245E"

LOGO_SVG = """<svg class="logo" viewBox="22 36 320 86" role="img" aria-label="plantiYA!" fill="none" stroke-width="8" stroke-linecap="round" stroke-linejoin="round">
<g stroke="#FFFFFF"><circle cx="48" cy="78" r="18"/><path d="M30 60 V114 M80 44 V96"/><circle cx="110" cy="78" r="18"/>
<path d="M128 60 V96 M142 96 V76 A16 16 0 0 1 174 76 V96 M190 48 V86 A10 10 0 0 0 200 96 H204 M182 64 H202 M216 66 V96"/></g>
<g stroke="#F6B800"><path d="M230 60 V78 A16 16 0 0 0 262 78 V60 M262 78 V100 A14 14 0 0 1 248 114 H240"/><circle cx="292" cy="78" r="18"/>
<path d="M310 60 V96 M328 44 V78"/></g>
<circle cx="216" cy="50" r="5.5" fill="#F6B800" stroke="none"/><rect x="322" y="88" width="12" height="12" rx="2" fill="#F6B800" stroke="none"/></svg>"""


def dibujar_ya(d, k, ox, oy, color_ya, color_ex):
    """Dibuja "ya!" con trazo redondeado. k = escala; (ox, oy) = desplazamiento."""
    w = 10 * k
    P = lambda x, y: (ox + x * k, oy + y * k)

    def linea(x0, y0, x1, y1, col):
        d.line((P(x0, y0), P(x1, y1)), fill=col, width=int(round(w)))
        for x, y in ((x0, y0), (x1, y1)):
            cx, cy = P(x, y)
            d.ellipse((cx - w / 2, cy - w / 2, cx + w / 2, cy + w / 2), fill=col)

    def arco(cx, cy, r, a0, a1, col):
        c = P(cx, cy)
        R = r * k + w / 2
        d.arc((c[0] - R, c[1] - R, c[0] + R, c[1] + R), a0, a1, fill=col, width=int(round(w)))

    linea(230, 60, 230, 78, color_ya)
    arco(246, 78, 16, 0, 180, color_ya)
    linea(262, 60, 262, 100, color_ya)
    arco(248, 100, 14, 0, 90, color_ya)
    linea(248, 114, 240, 114, color_ya)
    arco(292, 78, 18, 0, 360, color_ya)
    linea(310, 60, 310, 96, color_ya)
    linea(328, 44, 328, 78, color_ex)
    x0, y0 = P(321, 87)
    x1, y1 = P(335, 101)
    d.rounded_rectangle((x0, y0, x1, y1), radius=2.5 * k, fill=color_ex)


def dibujar_icono(lado, maskable=False):
    """Icono de la app: fondo azul, "ya" en blanco y "!" en amarillo."""
    L = lado * 4
    im = Image.new("RGBA", (L, L), rgb(AZUL_MARCA) + (255,))
    d = ImageDraw.Draw(im)
    ancho = L * (0.50 if maskable else 0.62)      # el icono "maskable" deja margen para el recorte de Android
    k = ancho / 114
    dibujar_ya(d, k, L / 2 - 280 * k, L / 2 - 79 * k, (255, 255, 255, 255), rgb(AMARILLO_MARCA) + (255,))
    return im.resize((lado, lado), Image.LANCZOS)


@functools.lru_cache(maxsize=8)
def icono_png(lado, maskable):
    ruta = TEMP / f"icono_{lado}_{int(maskable)}.png"
    dibujar_icono(lado, maskable).save(ruta)
    return ruta.read_bytes()


@app.get("/icono-<int:lado>.png")
def icono(lado):
    if lado not in (192, 512):
        abort(404)
    return app.response_class(icono_png(lado, False), mimetype="image/png")


@app.get("/icono-mask-<int:lado>.png")
def icono_mask(lado):
    if lado not in (192, 512):
        abort(404)
    return app.response_class(icono_png(lado, True), mimetype="image/png")


@app.get("/manifest.webmanifest")
def manifest():
    return app.response_class(json.dumps({
        "name": "plantiYA!", "short_name": "plantiYA!",
        "description": "Carteles, portadas, animaciones y cierres de vídeo a partir de plantillas",
        "start_url": "/", "scope": "/", "display": "standalone",
        "background_color": AZUL_MARCA, "theme_color": NOCHE_MARCA, "lang": "es",
        "icons": [
            {"src": "/icono-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "/icono-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "/icono-mask-192.png", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
            {"src": "/icono-mask-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
        ]}, ensure_ascii=False), mimetype="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    # Siempre pide al servidor (nada de copias viejas): solo sirve para que se pueda instalar.
    codigo = "self.addEventListener('install',e=>self.skipWaiting());" \
             "self.addEventListener('activate',e=>e.waitUntil(self.clients.claim()));" \
             "self.addEventListener('fetch',e=>{});"
    resp = app.response_class(codigo, mimetype="application/javascript")
    resp.headers["Cache-Control"] = "no-cache"
    return resp


# ---------- ajustes, Drive y actualizaciones ----------
@app.get("/ajustes")
def ajustes():
    a = cargar_ajustes()
    anterior = (BASE / "cartel_express.anterior.py").exists()
    return pagina("Ajustes", "ajustes", render_template_string(
        HTML_AJUSTES, a=a, detectada=detectar_drive(), destino=carpeta_drive(), version=VERSION,
        repo=REPO_GITHUB, act=ACTUALIZACION, anterior=anterior, mensaje=request.args.get("m", "")))


@app.post("/ajustes/guardar")
def ajustes_guardar():
    a = cargar_ajustes()
    a["drive_activo"] = "drive_activo" in request.form
    a["carpeta_drive"] = (request.form.get("carpeta_drive") or "").strip().strip('"')
    if request.form.get("token_github") is not None and request.form.get("token_github") != "••••":
        a["token_github"] = request.form.get("token_github", "").strip()
    guardar_ajustes(a)
    return redirect(url_for("ajustes", m="Ajustes guardados."))


@app.post("/ajustes/probar_drive")
def ajustes_probar_drive():
    destino = carpeta_drive()
    if not destino:
        return redirect(url_for("ajustes", m="No encuentro la carpeta de Drive."))
    try:
        destino.mkdir(parents=True, exist_ok=True)
        (destino / "LEEME.txt").write_text(
            "Aquí guarda plantiYA! una copia de todo lo que generas, en una carpeta por proyecto.\n", "utf-8")
        return redirect(url_for("ajustes", m=f"✅ Funciona. Mira en Drive la carpeta «plantiYA!»."))
    except Exception as e:
        return redirect(url_for("ajustes", m=f"No se pudo escribir en Drive: {e}"))


@app.post("/ajustes/comprobar")
def ajustes_comprobar():
    comprobar_actualizacion()
    if ACTUALIZACION["error"]:
        m = "No pude conectar con GitHub: " + ACTUALIZACION["error"]
    elif ACTUALIZACION["disponible"]:
        m = f"Hay una versión nueva: {ACTUALIZACION['disponible']}."
    else:
        m = "Ya tienes la última versión."
    return redirect(url_for("ajustes", m=m))


def instalar_codigo(codigo):
    """Valida el código nuevo, guarda copia del actual y lo sustituye."""
    nuevo = BASE / "cartel_express.nuevo.py"
    nuevo.write_text(codigo, "utf-8")
    import py_compile
    try:
        py_compile.compile(str(nuevo), doraise=True)
    except py_compile.PyCompileError:
        nuevo.unlink(missing_ok=True)
        raise RuntimeError("La versión descargada tiene errores; no se ha instalado.")
    actual = BASE / "cartel_express.py"
    shutil.copy2(actual, BASE / "cartel_express.anterior.py")
    nuevo.replace(actual)


@app.post("/ajustes/actualizar")
def ajustes_actualizar():
    if any(t["estado"] in ("en cola", "procesando") for t in TRABAJOS.values()):
        return redirect(url_for("ajustes", m="Hay vídeos generándose. Espera a que terminen y vuelve a intentarlo."))
    codigo = comprobar_actualizacion()
    if not codigo:
        return redirect(url_for("ajustes", m=ACTUALIZACION["error"] or "Ya tienes la última versión."))
    try:
        instalar_codigo(codigo)
    except Exception as e:
        return redirect(url_for("ajustes", m=str(e)))
    threading.Thread(target=reiniciar, daemon=True).start()
    return render_template_string(HTML_REINICIANDO, texto=f"Instalando la versión {ACTUALIZACION['disponible']}…")


@app.post("/ajustes/volver")
def ajustes_volver():
    anterior = BASE / "cartel_express.anterior.py"
    if not anterior.exists():
        return redirect(url_for("ajustes"))
    actual = BASE / "cartel_express.py"
    tmp = BASE / "cartel_express.tmp.py"
    shutil.copy2(actual, tmp)
    shutil.copy2(anterior, actual)
    tmp.replace(anterior)
    threading.Thread(target=reiniciar, daemon=True).start()
    return render_template_string(HTML_REINICIANDO, texto="Volviendo a la versión anterior…")


@app.post("/ajustes/reiniciar")
def ajustes_reiniciar():
    threading.Thread(target=reiniciar, daemon=True).start()
    return render_template_string(HTML_REINICIANDO, texto="Reiniciando…")


@app.get("/api/version")
def api_version():
    return jsonify(version=VERSION)


# ---------- fuentes ----------
@app.get("/fuentes")
def fuentes():
    return pagina("Fuentes", "fuentes", render_template_string(HTML_FUENTES, fuentes=lista_fuentes_js()))


@app.post("/fuentes/subir")
def fuentes_subir():
    fid = nuevo_id()
    ruta = guardar_subida(request.files.get("archivo"), FUENTES_DIR, fid, {".ttf", ".otf"})
    if ruta:
        try:
            f = ImageFont.truetype(str(ruta), 20)
            familia, estilo = f.getname()
            nombre = (request.form.get("nombre") or "").strip() or f"{familia} {estilo if estilo not in ('Regular', 'Normal') else ''}".strip()
            lista = fuentes_propias()
            lista.append({"id": fid, "archivo": ruta.name, "nombre": nombre[:60]})
            FUENTES_JSON.write_text(json.dumps(lista, ensure_ascii=False, indent=1), "utf-8")
        except Exception:
            ruta.unlink(missing_ok=True)
    return redirect(url_for("fuentes"))


@app.post("/fuentes/<fid>/borrar")
def fuentes_borrar(fid):
    lista = fuentes_propias()
    for f in lista:
        if "u_" + f["id"] == fid:
            (FUENTES_DIR / f["archivo"]).unlink(missing_ok=True)
    FUENTES_JSON.write_text(json.dumps([f for f in lista if "u_" + f["id"] != fid], ensure_ascii=False), "utf-8")
    return redirect(url_for("fuentes"))


@app.get("/fuente/<fid>/<var>")
def fuente_archivo(fid, var):
    f = catalogo_fuentes().get(fid)
    if not f or var not in f["rutas"]:
        abort(404)
    return send_file(f["rutas"][var], max_age=86400)


# ============================================================
#  PÁGINAS
# ============================================================
HTML_BASE = r"""<!doctype html>
<html lang="es"><head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name="theme-color" content="#14245E">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" href="/icono-192.png">
<link rel="apple-touch-icon" href="/icono-192.png">
<meta name="mobile-web-app-capable" content="yes">
<title>{{ titulo }} · plantiYA!</title>
<style>
:root{--fondo:#F2F4FA;--carta:#FFFFFF;--tinta:#14245E;--suave:#5E6A8C;--linea:#DCE2F2;--noche:#14245E;--campo:#F7F9FD;
      --acento:#2347C6;--acento2:#E4EAFB;--amarillo:#F6B800;--ok:#2E8B57;--mal:#C0392B;--r:14px}
*{box-sizing:border-box}
html,body{margin:0;background:var(--fondo);color:var(--tinta);font:16px/1.4 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header{position:sticky;top:0;z-index:20;background:var(--noche);border-bottom:0;
  display:flex;align-items:center;gap:10px;padding:10px 14px}
.marca{display:flex;align-items:center;text-decoration:none}
.marca .logo{height:26px;width:auto;display:block}
@media(max-width:480px){.marca .logo{height:19px} nav a{padding:7px 7px;font-size:13.5px} header{gap:6px}}
.marca i{display:inline-block;width:20px;height:20px;border-radius:6px;background:var(--acento);box-shadow:inset -7px 0 0 var(--tinta)}
nav{margin-left:auto;display:flex;gap:4px}
nav a{color:#C9D3F5;text-decoration:none;padding:7px 10px;border-radius:999px;font-weight:600;font-size:14px}
nav a.on{background:rgba(255,255,255,.16);color:#fff}
main{max-width:820px;margin:0 auto;padding:14px 12px 110px}
.fotosFila{display:flex;flex-direction:column;gap:8px}
.fotoU{display:flex;align-items:center;gap:10px;background:var(--campo);border:1px solid var(--linea);border-radius:10px;padding:6px 8px}
.fotoU .mi{width:52px;height:52px;flex:0 0 auto;border-radius:8px;overflow:hidden;display:flex;align-items:center;justify-content:center;
  background:repeating-conic-gradient(#E3E8F3 0 25%,#F4F6FB 0 50%) 50%/10px 10px}
.fotoU img{max-width:100%;max-height:100%}
.fotoU b{flex:1;font-size:14px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.pegado{position:sticky;top:var(--cab,56px);z-index:12;background:var(--fondo);margin:0 -12px;padding:8px 12px 10px;
  box-shadow:0 8px 10px -9px rgba(20,36,94,.35)}
.pegado #previa{display:block!important;max-width:100%;max-height:34vh!important;margin:0 auto!important;border-radius:8px;min-height:60px;
  background:repeating-conic-gradient(#E3E8F3 0 25%,#F4F6FB 0 50%) 50%/16px 16px}
h1{font-size:22px;margin:6px 4px 12px}
h2{font-size:13px;text-transform:uppercase;letter-spacing:.06em;color:var(--suave);margin:22px 4px 10px}
.carta{background:var(--carta);border:1px solid var(--linea);border-radius:var(--r);padding:14px;margin-bottom:12px}
label{display:block;font-size:13px;font-weight:600;color:var(--suave);margin:12px 0 5px}
input[type=text],input[type=date],input[type=time],input[type=number],select,textarea{
  width:100%;font:inherit;padding:10px 12px;border:1px solid var(--linea);border-radius:10px;background:#F7F9FD;color:var(--tinta)}
textarea{min-height:70px;resize:vertical}
input:focus,select:focus,textarea:focus{outline:2px solid var(--acento);border-color:transparent}
input[type=color]{width:100%;height:42px;border:1px solid var(--linea);border-radius:10px;padding:3px;background:#fff}
input[type=range]{width:100%;accent-color:var(--acento)}
.fila{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.fila3{display:grid;grid-template-columns:1fr 1fr 1fr;gap:10px}
.btn{display:inline-flex;align-items:center;justify-content:center;gap:6px;border:0;border-radius:12px;
  padding:11px 15px;font:inherit;font-weight:700;cursor:pointer;text-decoration:none;background:var(--acento);color:#fff}
.btn.grande{width:100%;padding:15px;font-size:17px;background:var(--amarillo);color:var(--noche)}
.btn.claro{background:var(--acento2);color:var(--acento)}
.btn.borde{background:transparent;color:var(--tinta);border:1px solid var(--linea)}
.btn.mini{padding:8px 11px;font-size:14px;border-radius:10px}
.btn:disabled{opacity:.5}
.nota{font-size:13px;color:var(--suave);margin:6px 2px 0}
.acciones{display:flex;gap:8px;margin-top:10px;flex-wrap:wrap;align-items:center}
.chip{font-size:12px;background:var(--fondo);border-radius:99px;padding:3px 9px;color:var(--suave)}
.check{display:flex;align-items:center;gap:10px;font-weight:600;color:var(--tinta);margin-top:12px;font-size:15px}
.check input{width:20px;height:20px;accent-color:var(--acento)}
.fija{position:fixed;left:0;right:0;bottom:0;z-index:15;padding:10px 12px calc(10px + env(safe-area-inset-bottom));
  background:linear-gradient(transparent,var(--fondo) 30%)}
.fija > div{max-width:820px;margin:0 auto;display:flex;gap:8px}
.fija .btn{flex:1}
.rejilla{display:grid;grid-template-columns:repeat(auto-fill,minmax(150px,1fr));gap:12px}
.pieza img{width:100%;aspect-ratio:1;object-fit:contain;background:repeating-conic-gradient(#E3E8F3 0 25%,#F4F6FB 0 50%) 50%/16px 16px;border-radius:10px}
.subir{display:block;border:2px dashed var(--linea);border-radius:var(--r);padding:22px 14px;text-align:center;
  background:var(--carta);cursor:pointer;color:var(--suave);font-weight:600}
.subir.ok{border-color:var(--acento);color:var(--tinta);background:var(--acento2)}
.subir input{display:none}
.barra{height:8px;background:var(--linea);border-radius:99px;overflow:hidden;margin-top:8px}
.barra b{display:block;height:100%;width:0;background:var(--acento);transition:width .4s}
.estado{font-size:13px;color:var(--suave)} .estado.mal{color:var(--mal)} .estado.ok{color:var(--ok)}
video.res{width:100%;max-height:60vh;border-radius:10px;background:#000;margin-top:10px}
.aviso{position:fixed;left:50%;top:64px;transform:translateX(-50%);z-index:40;background:var(--tinta);color:#fff;
  padding:10px 18px;border-radius:99px;font-weight:600;opacity:0;transition:opacity .3s;pointer-events:none;white-space:nowrap}
.aviso.ver{opacity:1}
.seg{display:flex;gap:6px}
.seg button{flex:1;padding:9px 4px;border:1px solid var(--linea);border-radius:10px;background:#F7F9FD;font:inherit;font-size:14px;cursor:pointer}
.seg button.on{background:var(--acento);color:#fff;border-color:var(--acento)}
.guias{position:absolute;inset:0;pointer-events:none;z-index:45;overflow:hidden}
.g-l{position:absolute;border:0 dashed}
.g-c{border-color:rgba(0,229,255,.9)} .g-t{border-color:rgba(255,255,255,.55);border-style:dotted}
.g-r{position:absolute;border:1.5px dashed}
.g-r span,.g-z span{position:absolute;font:700 10px system-ui;color:#fff;text-shadow:0 0 3px #000,0 0 2px #000;white-space:nowrap}
.g-r span{top:2px;left:4px}
.g-azul{border-color:#4DA3FF}.g-azul span{color:#BFE0FF}
.g-verde{border-color:#2EE59D}.g-verde span{color:#BFFFE6;top:auto;bottom:2px;right:4px;left:auto}
.g-rojo{border-color:#FF4D4D}.g-rojo span{color:#FFC4C4}
.g-z{position:absolute;background:rgba(255,0,80,.18);border:1px dashed rgba(255,0,80,.75)}
.g-z span{left:50%;top:50%;transform:translate(-50%,-50%)}
</style>
<script>
/* Guías por formato (no salen nunca en lo exportado) */
function definirGuias(fmt, W, H){
  const r = W / H, g = [], cerca = (a, b) => Math.abs(a - b) < 0.02;
  [100/3, 200/3].forEach(p => { g.push({k: 'v', p, c: 't'}); g.push({k: 'h', p, c: 't'}); });
  g.push({k: 'v', p: 50, c: 'c'}); g.push({k: 'h', p: 50, c: 'c'});
  if(fmt === 'a4' || fmt === 'a4h'){
    const mw = fmt === 'a4' ? 210 : 297, mh = fmt === 'a4' ? 297 : 210;
    g.push({k: 'r', x: 300/mw, y: 300/mh, w: 100 - 600/mw, h: 100 - 600/mh, c: 'rojo', t: 'Corte (sangrado 3 mm)'});
    g.push({k: 'r', x: 1000/mw, y: 1000/mh, w: 100 - 2000/mw, h: 100 - 2000/mh, c: 'azul', t: 'Margen seguro (10 mm)'});
  } else if(cerca(r, 16/9)){
    g.push({k: 'r', x: 5, y: 5, w: 90, h: 90, c: 'azul', t: 'Zona segura de títulos (90%)'});
  } else {
    g.push({k: 'r', x: 5, y: 5, w: 90, h: 90, c: 'azul', t: cerca(r, 9/16) ? '' : 'Margen de seguridad'});
  }
  if(cerca(r, 9/16)){
    g.push({k: 'z', x: 0, y: 0, w: 100, h: 12, t: 'Lo tapa Instagram'});
    g.push({k: 'z', x: 0, y: 80, w: 84, h: 20, t: 'Textos de Instagram'});
    g.push({k: 'z', x: 84, y: 48, w: 16, h: 52, t: 'Botones'});
    g.push({k: 'r', x: 0, y: 12.5, w: 100, h: 75, c: 'verde', t: 'Se ve en el perfil (3:4)'});
  } else if(cerca(r, 4/5)){
    const w = (H * 3 / 4) / W * 100; g.push({k: 'r', x: (100 - w) / 2, y: 0, w, h: 100, c: 'verde', t: 'Se ve en el perfil (3:4)'});
  } else if(cerca(r, 1)){
    g.push({k: 'r', x: 12.5, y: 0, w: 75, h: 100, c: 'verde', t: 'Puede recortarse en el perfil (3:4)'});
  }
  return g;
}
function pintarGuias(cont, fmt, W, H){
  cont.innerHTML = definirGuias(fmt, W, H).map(o => {
    if(o.k === 'v') return `<div class="g-l g-${o.c}" style="left:${o.p}%;top:0;bottom:0;border-left-width:1px"></div>`;
    if(o.k === 'h') return `<div class="g-l g-${o.c}" style="top:${o.p}%;left:0;right:0;border-top-width:1px"></div>`;
    const pos = `left:${o.x}%;top:${o.y}%;width:${o.w}%;height:${o.h}%`;
    if(o.k === 'z') return `<div class="g-z" style="${pos}"><span>${o.t}</span></div>`;
    return `<div class="g-r g-${o.c}" style="${pos}">${o.t ? `<span>${o.t}</span>` : ''}</div>`;
  }).join('');
}
function guiasActivas(v){ try{ if(v !== undefined) localStorage.setItem('guias', v ? '1' : '0'); return localStorage.getItem('guias') !== '0'; }catch(e){ return v !== undefined ? v : true; } }
if('serviceWorker' in navigator && window.isSecureContext) navigator.serviceWorker.register('/sw.js').catch(()=>{});
/* Al usar una plantilla: cambiar las fotos de sus cajas de imagen (por cada versión) */
function anadirFotosFila(n, ant){
  if(typeof T === 'undefined') return;
  const imgs = T.cajas.filter(c => c.tipo === 'imagen' && c.editable !== false);
  if(!imgs.length) return;
  n.insertAdjacentHTML('beforeend', '<label>Fotos e imágenes</label>');
  const cont = document.createElement('div'); cont.className = 'fotosFila';
  imgs.forEach(c => {
    const prev = ant && ant.querySelector(`[data-k="${c.id}"]`);
    const d = document.createElement('div'); d.className = 'fotoU';
    d.innerHTML = `<span class="mi"><img alt=""></span><b></b><label class="btn mini borde" style="margin:0">Cambiar<input type="file" accept="image/*" style="display:none"></label>
      <button type="button" class="btn mini borde q" title="Volver a la de la plantilla">↺</button><input type="hidden" data-k="${c.id}" data-base="${c.imagen || ''}">`;
    d.querySelector('b').textContent = c.nombre || 'Imagen';
    const h = d.querySelector('input[type=hidden]'), im = d.querySelector('img');
    const pintar = () => { const v = h.value || c.imagen; im.src = v ? '/recurso/' + v : ''; im.style.visibility = v ? '' : 'hidden';
      d.querySelector('.q').style.display = h.value ? '' : 'none'; };
    h.value = prev ? prev.value : ''; pintar(); h.addEventListener('cambio', pintar);
    d.querySelector('input[type=file]').onchange = async e => {
      const f = e.target.files[0]; if(!f) return; avisar('Subiendo…');
      const fd = new FormData(); fd.append('archivo', f);
      const r = await fetch('/api/subir', {method: 'POST', body: fd}); const j = await r.json().catch(() => ({}));
      if(!r.ok){ alert(j.error || 'No se pudo subir'); return; }
      h.value = j.archivo; pintar(); avisar('✅ Imagen cambiada'); refrescarUsar(); };
    d.querySelector('.q').onclick = () => { h.value = ''; pintar(); refrescarUsar(); };
    cont.appendChild(d);
  });
  n.appendChild(cont);
}
async function renombrarPieza(pid, tid, el){
  const n = prompt('Nombre de la pieza:', el.textContent.trim()); if(n === null || !n.trim()) return;
  const r = await fetch(`/p/${pid}/t/${tid}/renombrar`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({nombre: n.trim()})});
  const j = await r.json().catch(() => ({})); if(!r.ok){ alert(j.error || 'No se pudo cambiar'); return; }
  el.textContent = j.nombre; avisar('✅ Nombre cambiado');
}
/* ---- Datos guardados del proyecto (al usar una pieza) ---- */
const normN = s => (s || '').toLowerCase().normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-z0-9]+/g, ' ').trim();
let _datosG = {guardados: [], recientes: []};
const pidUsar = () => (typeof URLP !== 'undefined' ? URLP.split('/')[2] : '');
async function cargarDatosG(){
  const s = document.getElementById('selDatos'); if(!s) return;
  const r = await fetch(`/p/${pidUsar()}/datos`); if(!r.ok) return; _datosG = await r.json();
  const fecha = t => new Date(t * 1000).toLocaleDateString('es-ES', {day: 'numeric', month: 'short'});
  const op = (d, g) => `<option value="${g}:${d.id}">${(d.nombre || 'Datos').replace(/</g, '&lt;')}${g === 'r' ? ' · ' + fecha(d.fecha) : ''}</option>`;
  s.innerHTML = '<option value="">— Recuperar datos —</option>' +
    (_datosG.guardados.length ? '<optgroup label="Guardados">' + _datosG.guardados.map(d => op(d, 'g')).join('') + '</optgroup>' : '') +
    (_datosG.recientes.length ? '<optgroup label="Últimos usados">' + _datosG.recientes.map(d => op(d, 'r')).join('') + '</optgroup>' : '');
  if(!_datosG.guardados.length && !_datosG.recientes.length) s.innerHTML = '<option value="">Todavía no hay datos guardados</option>';
  s.onchange = () => { const v = s.value; document.getElementById('borrarDatos').style.display = v.startsWith('g:') ? '' : 'none'; if(v) recuperarDatos(v); };
}
function recuperarDatos(v){
  const [g, id] = v.split(':'), d = (g === 'g' ? _datosG.guardados : _datosG.recientes).find(x => x.id === id); if(!d) return;
  const fila = document.querySelector('#filas .fila-datos'); if(!fila) return;
  const busca = (obj, nombre) => { const k = Object.keys(obj).find(x => normN(x) === normN(nombre)); return k === undefined ? undefined : obj[k]; };
  let n = 0;
  const imgs = T.cajas.filter(c => c.tipo === 'imagen' && fila.querySelector(`[data-k="${c.id}"]`));
  const fotosG = Object.values(d.fotos || {});
  T.cajas.forEach(c => {
    const inp = fila.querySelector(`[data-k="${c.id}"]`); if(!inp) return;
    let val = busca(c.tipo === 'imagen' ? (d.fotos || {}) : d.valores, c.nombre || '');
    // si la pieza solo tiene una foto editable y los datos solo una, se usan aunque las cajas se llamen distinto
    if(val === undefined && c.tipo === 'imagen' && imgs.length === 1 && fotosG.length === 1) val = fotosG[0];
    if(val === undefined) return;
    inp.value = c.tipo === 'imagen' && val === c.imagen ? '' : val; n++;
    inp.dispatchEvent(new Event(c.tipo === 'imagen' ? 'cambio' : 'input', {bubbles: true}));
  });
  if((d.fondo || []).length && typeof fotosU !== 'undefined' && document.getElementById('fotosUsar')){
    fotosU = d.fondo.map(f => ({...f})); fotosTocadas = true; pintarFotosU(); n++; }
  refrescarUsar(); avisar(n ? `✅ Datos recuperados (${n} campos)` : 'Ningún campo coincide con esta pieza');
}
function datosDeFila(){
  const fila = document.querySelector('#filas .fila-datos'), valores = {}, fotos = {};
  if(fila) T.cajas.forEach(c => { const inp = fila.querySelector(`[data-k="${c.id}"]`); if(!inp) return;
    const v = c.tipo === 'imagen' ? (inp.value || c.imagen || '') : inp.value;   // la foto que se ve (cambiada o la de la plantilla)
    if(!v.trim()) return;
    (c.tipo === 'imagen' ? fotos : valores)[c.nombre || c.id] = v; });
  const fondo = (typeof fotosU !== 'undefined' && fotosU.length) ? fotosU.map(f => ({imagen: f.imagen, kb: f.kb})) : [];
  return {valores, fotos, fondo};
}
async function guardarDatos(){
  const d = datosDeFila();
  if(!Object.keys(d.valores).length && !Object.keys(d.fotos).length && !d.fondo.length){ alert('Rellena algún campo primero.'); return; }
  const sug = Object.values(d.valores).map(v => v.replace(/\n/g, ' ')).slice(0, 2).join(' · ').slice(0, 40);
  const nombre = prompt('Nombre para estos datos (p. ej. "Burgos 12 dic"):', sug); if(nombre === null) return;
  const r = await fetch(`/p/${pidUsar()}/datos/guardar`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(Object.assign({nombre}, d))});
  if(!r.ok){ alert('No se pudieron guardar'); return; }
  avisar('✅ Datos guardados'); cargarDatosG();
}
async function borrarDatos(){
  const s = document.getElementById('selDatos'), v = s.value; if(!v.startsWith('g:')) return;
  if(!confirm('¿Borrar estos datos guardados?')) return;
  await fetch(`/p/${pidUsar()}/datos/borrar`, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({id: v.slice(2)})});
  avisar('Borrados'); document.getElementById('borrarDatos').style.display = 'none'; cargarDatosG();
}
document.addEventListener('DOMContentLoaded', () => { if(document.getElementById('datosG')) cargarDatosG(); });
function refrescarUsar(){ if(typeof refrescarCapa === 'function') refrescarCapa(); else if(typeof pedirPrevia === 'function') pedirPrevia(); }
function avisar(t){ const a=document.getElementById('aviso'); a.textContent=t; a.classList.add('ver');
  clearTimeout(window._av); window._av=setTimeout(()=>a.classList.remove('ver'),2200); }
</script>
</head><body>
<header>
  <a class="marca" href="/" aria-label="plantiYA! — inicio">{{ logo|safe }}</a>
  <nav>
    <a href="/" class="{{ 'on' if pagina=='proyectos' }}">Proyectos</a>
    <a href="/archivos" class="{{ 'on' if pagina=='archivos' }}">Archivos</a>
    <a href="/fuentes" class="{{ 'on' if pagina=='fuentes' }}">Fuentes</a>
    <a href="/ajustes" class="{{ 'on' if pagina=='ajustes' }}" title="Ajustes">⚙️</a>
  </nav>
</header>
<main>{{ contenido|safe }}</main>
<script>(function(){ const h = document.querySelector('header'); const f = () => document.documentElement.style.setProperty('--cab', h.offsetHeight + 'px');
  f(); window.addEventListener('resize', f); })();</script>
<div class="aviso" id="aviso"></div>
</body></html>"""


HTML_PROYECTOS = r"""
{% if actualizacion %}<a class="carta" href="/ajustes" style="display:block;text-decoration:none;color:inherit;border-color:var(--acento);background:var(--acento2)">
  🆕 <b>Hay una versión nueva ({{ actualizacion }}).</b> Toca aquí para actualizar.</a>{% endif %}
<h1>Proyectos</h1>
<form class="carta" method="post" action="/proyectos/nuevo">
  <label style="margin-top:0">Nuevo proyecto</label>
  <div style="display:flex;gap:8px"><input type="text" name="nombre" placeholder="Ej.: Gira de invierno" required>
  <button class="btn">Crear</button></div>
</form>
<div class="rejilla">
{% for pr in proyectos %}
  <a class="carta pieza" href="/p/{{ pr.id }}" style="color:inherit;text-decoration:none;margin:0">
    {% if pr.piezas %}<img src="/p/{{ pr.id }}/t/{{ pr.piezas[0].id }}/mini.png?v={{ pr.piezas[0].modificado|int }}" alt="">
    {% else %}<img alt="" src="data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7">{% endif %}
    <b style="display:block;margin-top:8px">{{ pr.nombre }}</b>
    <span class="nota">{{ pr.piezas|length }} pieza{{ '' if pr.piezas|length == 1 else 's' }}</span>
  </a>
{% else %}
  <p class="nota">Todavía no hay proyectos. Crea el primero arriba.</p>
{% endfor %}
</div>
"""


HTML_PROYECTO = r"""
<form method="post" action="/p/{{ pr.id }}/renombrar" style="display:flex;gap:8px;align-items:center;margin:4px 0 12px">
  <input type="text" name="nombre" value="{{ pr.nombre }}" style="font-size:20px;font-weight:800">
  <button class="btn mini borde">Renombrar</button>
</form>

<h2>Piezas</h2>
<div class="rejilla">
{% for t in pr.piezas %}
  <div class="carta pieza" style="margin:0">
    <a href="/p/{{ pr.id }}/t/{{ t.id }}/editar"><img src="/p/{{ pr.id }}/t/{{ t.id }}/mini.png?v={{ t.modificado|int }}" alt=""></a>
    <div style="display:flex;align-items:flex-start;gap:6px;margin-top:8px"><b style="flex:1;font-size:15px" id="n_{{ t.id }}">{{ t.nombre }}</b>
      <button class="btn mini borde" type="button" title="Cambiar el nombre" style="padding:4px 9px" onclick="renombrarPieza('{{ pr.id }}', '{{ t.id }}', document.getElementById('n_{{ t.id }}'))">✎</button></div>
    <span class="chip">{{ tipos.get(t.tipo, '🖼️ Cartel') }}</span> <span class="nota">{{ t.ancho }}×{{ t.alto }}</span>
    <div class="acciones">
      <a class="btn mini" href="/p/{{ pr.id }}/t/{{ t.id }}/usar">▶ Usar</a>
      <a class="btn mini borde" href="/p/{{ pr.id }}/t/{{ t.id }}/editar">✏️</a>
    </div>
    <details style="margin-top:8px"><summary class="nota" style="cursor:pointer">Más…</summary>
      <form method="post" action="/p/{{ pr.id }}/t/{{ t.id }}/duplicar"><button class="btn mini borde" style="width:100%;margin-top:6px">Duplicar</button></form>
      <form method="post" action="/p/{{ pr.id }}/t/{{ t.id }}/duplicar">
        <select name="formato" style="margin-top:6px;padding:7px">
          {% for k, f in formatos.items() if k != 'custom' %}<option value="{{ k }}">{{ f.nombre }}</option>{% endfor %}
        </select>
        <button class="btn mini borde" style="width:100%;margin-top:6px">Copiar a otro formato</button></form>
      <form method="post" action="/p/{{ pr.id }}/t/{{ t.id }}/borrar" onsubmit="return confirm('¿Borrar esta pieza?')">
        <button class="btn mini borde" style="width:100%;margin-top:6px;color:var(--mal)">Borrar</button></form>
    </details>
  </div>
{% else %}
  <p class="nota">Este proyecto aún no tiene piezas.</p>
{% endfor %}
</div>

<h2>Nueva pieza</h2>
<form class="carta" method="post" action="/p/{{ pr.id }}/nueva">
  <label style="margin-top:0">¿Qué quieres crear?</label>
  <div class="seg" id="segTipoPieza" style="display:grid;grid-template-columns:1fr 1fr">
    <button type="button" data-v="cartel" class="on">🖼️ Cartel</button>
    <button type="button" data-v="portada">📸 Portada</button>
    <button type="button" data-v="animacion">🎬 Animación</button>
    <button type="button" data-v="cierre">🔚 Cierre</button>
  </div>
  <input type="hidden" name="tipo" id="tipoPieza" value="cartel">
  <p class="nota" id="explTipo">Diseño estático: se exporta como imagen o se añade a un vídeo.</p>
  <label>Formato</label>
  <select name="formato" id="selFormato" onchange="document.getElementById('medidas').style.display=this.value==='custom'?'grid':'none'">
    {% for k, f in formatos.items() %}<option value="{{ k }}">{{ f.nombre }}{% if k != 'custom' %} · {{ f.ancho }}×{{ f.alto }}{% endif %}</option>{% endfor %}
  </select>
  <div class="fila" id="medidas" style="display:none">
    <div><label>Ancho (px)</label><input type="number" name="ancho" id="medAncho" value="1080" min="64" max="8000"></div>
    <div><label>Alto (px)</label><input type="number" name="alto" id="medAlto" value="1080" min="64" max="8000"></div>
  </div>
  <label>Diseño de partida</label>
  <div class="galeria" id="galeria"></div>
  <input type="hidden" name="plantilla" id="plantillaSel" value="">
  <button class="btn grande" style="margin-top:14px">＋ Crear pieza</button>
</form>
<style>
.galeria{display:grid;grid-template-columns:repeat(auto-fill,minmax(96px,1fr));gap:8px}
.galeria button{border:2px solid var(--linea);border-radius:10px;background:var(--campo);padding:4px;cursor:pointer;font:inherit;font-size:12px;
  font-weight:700;color:var(--tinta);display:flex;flex-direction:column;align-items:center;gap:4px}
.galeria button.on{border-color:var(--acento);background:var(--acento2);color:var(--acento)}
.galeria .mi{width:100%;aspect-ratio:var(--ar,9/16);display:flex;align-items:center;justify-content:center;overflow:hidden;border-radius:6px;
  background:repeating-conic-gradient(#E3E8F3 0 25%,#F4F6FB 0 50%) 50%/12px 12px}
.galeria img{max-width:100%;max-height:100%;display:block}
</style>
<script>
const PLANT = {{ plantillas|tojson }};
function pintarGaleria(){
  const tipo = document.getElementById('tipoPieza').value, fmt = document.getElementById('selFormato').value;
  const extra = fmt === 'custom' ? `&w=${document.getElementById('medAncho').value}&h=${document.getElementById('medAlto').value}` : '';
  const lista = [['', tipo === 'cierre' ? 'Cierre básico' : 'Básica']].concat(PLANT[tipo] || []);
  const sel = document.getElementById('plantillaSel');
  if(!lista.find(x => x[0] === sel.value)) sel.value = '';
  const g = document.getElementById('galeria');
  const fm = {{ formatos|tojson }}[fmt] || {ancho: 1080, alto: 1920};
  const w = fmt === 'custom' ? +document.getElementById('medAncho').value : fm.ancho, h = fmt === 'custom' ? +document.getElementById('medAlto').value : fm.alto;
  g.style.setProperty('--ar', `${w}/${h}`);
  g.innerHTML = lista.map(([k, n]) => `<button type="button" data-k="${k}" class="${sel.value === k ? 'on' : ''}">
    <span class="mi"><img loading="lazy" alt="" src="/plantilla/${tipo}/${k || 'blanco'}.png?f=${fmt}${extra}"></span>${n}</button>`).join('');
  g.querySelectorAll('button').forEach(b => b.onclick = () => { sel.value = b.dataset.k;
    g.querySelectorAll('button').forEach(x => x.classList.toggle('on', x === b)); });
}
document.getElementById('selFormato').addEventListener('change', pintarGaleria);
document.getElementById('medAncho').addEventListener('change', pintarGaleria);
document.getElementById('medAlto').addEventListener('change', pintarGaleria);
</script>
<script>
document.querySelectorAll('#segTipoPieza button').forEach(b => b.onclick = () => {
  document.querySelectorAll('#segTipoPieza button').forEach(x => x.classList.toggle('on', x === b));
  document.getElementById('tipoPieza').value = b.dataset.v;
  document.getElementById('explTipo').textContent = {
    portada: 'Plantilla (textos, marcos, bandas…) que va encima de un fotograma de tu vídeo. Se exporta como imagen de portada.',
    animacion: 'Vídeo con textos e imágenes que entran y salen animados, fondo en movimiento y música. Se exporta como MP4 o foto.',
    cierre: 'Animación para el final de tus vídeos: subes el vídeo, rellenas los datos y la pone encima de los últimos segundos o añadida al final.',
    cartel: 'Diseño estático: se exporta como imagen o se añade a un vídeo.'}[b.dataset.v];
  if(b.dataset.v !== 'cartel'){ const s = document.getElementById('selFormato'); s.value = 'v916'; s.onchange(); }
  pintarGaleria();
});
pintarGaleria();
</script>

<form method="post" action="/p/{{ pr.id }}/borrar" onsubmit="return confirm('¿Borrar el proyecto entero con todas sus piezas?')" style="margin-top:30px">
  <button class="btn mini borde" style="color:var(--mal)">Borrar proyecto</button>
</form>
"""


HTML_ARCHIVOS = r"""
<h1>Archivos generados</h1>
<p class="nota">Se borran solos a los pocos días. Descarga lo que quieras guardar.</p>
{% for a in lista %}
<div class="carta">
  {% if a.video %}<video class="res" src="/ver/{{ a.nombre }}" controls playsinline preload="metadata"></video>
  {% else %}<img src="/ver/{{ a.nombre }}" style="max-width:100%;max-height:50vh;display:block;border-radius:8px" loading="lazy" alt="">{% endif %}
  <div style="word-break:break-all;margin-top:8px;font-size:14px">{{ a.nombre }}</div>
  <div class="acciones">
    <span class="chip">{{ a.fecha }}</span><span class="chip">{{ a.mb }} MB</span>
    <a class="btn mini" href="/descargar/{{ a.nombre }}">⬇️ Descargar</a>
    <form method="post" action="/borrar/{{ a.nombre }}" style="margin:0" onsubmit="return confirm('¿Borrar?')"><button class="btn mini borde">Borrar</button></form>
  </div>
</div>
{% else %}<p class="nota">Aún no has generado nada.</p>{% endfor %}
"""


HTML_FUENTES = r"""
<h1>Fuentes</h1>
<form class="carta" method="post" action="/fuentes/subir" enctype="multipart/form-data">
  <label style="margin-top:0">Subir fuente propia (.ttf u .otf)</label>
  <input type="file" name="archivo" accept=".ttf,.otf" required>
  <label>Nombre (opcional)</label><input type="text" name="nombre" placeholder="Se lee del archivo si lo dejas vacío">
  <button class="btn" style="margin-top:12px">Subir</button>
  <p class="nota">Consejo: si una fuente tiene negrita o cursiva en archivos separados, súbelos como fuentes distintas.</p>
</form>
<h2>Disponibles</h2>
<div class="carta">
{% for f in fuentes %}
  <div style="display:flex;justify-content:space-between;align-items:center;gap:10px;padding:8px 0;border-bottom:1px solid var(--linea)">
    <span style="font-family:'FX_{{ f.id }}';font-size:24px">{{ f.nombre }}</span>
    {% if f.id.startswith('u_') %}
    <form method="post" action="/fuentes/{{ f.id }}/borrar" style="margin:0" onsubmit="return confirm('¿Quitar esta fuente?')"><button class="btn mini borde">Quitar</button></form>
    {% else %}<span class="chip">del sistema</span>{% endif %}
  </div>
{% endfor %}
</div>
<script>const FUENTES = {{ fuentes|tojson }};
FUENTES.forEach(f => new FontFace('FX_'+f.id, `url(/fuente/${f.id}/r)`).load().then(x => document.fonts.add(x)).catch(()=>{}));</script>
"""


HTML_USAR = r"""
<div style="display:flex;align-items:center;gap:8px;margin:4px 0 8px">
  <a class="btn mini borde" href="/p/{{ pr.id }}">←</a>
  <h1 style="margin:0;font-size:19px" id="nombrePieza">{{ t.nombre }}</h1>
  <button class="btn mini borde" type="button" title="Cambiar el nombre" onclick="renombrarPieza('{{ pr.id }}', '{{ t.id }}', document.getElementById('nombrePieza'))">✎</button>
</div>
<p class="nota">{{ pr.nombre }} · {{ t.ancho }}×{{ t.alto }}</p>
<div class="pegado"><img id="previa" alt=""></div>

<div class="carta datosG" id="datosG">
  <b style="font-size:15px">Datos guardados</b>
  <p class="nota" style="margin-top:2px">Sirven para todas las piezas de este proyecto (cartel, animación, cierre, portada…).</p>
  <select id="selDatos"><option value="">— Recuperar datos —</option></select>
  <div class="acciones">
    <button class="btn mini" type="button" onclick="guardarDatos()">💾 Guardar estos datos</button>
    <button class="btn mini borde" type="button" id="borrarDatos" onclick="borrarDatos()" style="display:none">Borrar los elegidos</button>
  </div>
</div>

<h2>Datos</h2>
<div id="filas"></div>
<button class="btn borde" style="width:100%" type="button" onclick="anadirFila()">＋ Añadir otra fecha (una pieza por cada una)</button>
<p class="nota">La vista de arriba se actualiza sola mientras escribes (muestra la primera fecha).</p>

<h2>Exportar imagen</h2>
<div class="carta">
  <div class="seg" id="segTipo"><button type="button" data-v="png" class="on">PNG</button><button type="button" data-v="jpg">JPG</button></div>
  <button class="btn grande" style="margin-top:12px" type="button" onclick="exportar()">⬇️ Exportar imagen</button>
  <div id="resImg"></div>
</div>

<h2>Añadir a un vídeo</h2>
<div class="carta">
  <label class="subir" id="cajaVideo"><input type="file" id="video" accept="video/*"><span id="txtVideo">📹 Elegir vídeo</span></label>
  <p class="nota" id="infoVideo"></p>
  <label>Cómo se añade</label>
  <div class="seg" id="segModo">
    <button type="button" data-v="encima" class="on">Encima del final</button>
    <button type="button" data-v="final">Añadir al final</button>
  </div>
  <p class="nota" id="explModo"></p>
  <div class="fila">
    <div><label id="lblSeg">Segundos</label><input type="number" id="segundos" value="5" min="0.5" step="0.5"></div>
    <div><label>Fundido de entrada (s)</label><input type="number" id="fundido" value="0.5" min="0" step="0.1"></div>
  </div>
  <button class="btn grande" style="margin-top:14px" id="btnVideo" type="button" onclick="generarVideo()">🎬 Generar vídeo</button>
  <div id="resVideo"></div>
</div>

<script>const T = {{ t|tojson }}; const URLP = '/p/{{ pr.id }}/t/{{ t.id }}';</script>
<script>{% raw %}
const $ = id => document.getElementById(id);
const campos = T.cajas.filter(c => c.tipo === 'texto' && c.campo !== 'fijo');
let tipo = 'png', modo = 'encima', info = null;

function seg(id, fn){ document.querySelectorAll(`#${id} button`).forEach(b => b.onclick = () => {
  document.querySelectorAll(`#${id} button`).forEach(x => x.classList.toggle('on', x === b)); fn(b.dataset.v); }); }
seg('segTipo', v => tipo = v);
seg('segModo', v => { modo = v; explicar(); });
function explicar(){
  $('lblSeg').textContent = modo === 'encima' ? 'Segundos antes del final' : 'Segundos que dura al final';
  $('explModo').textContent = modo === 'encima'
    ? 'La pieza aparece encima de los últimos segundos del vídeo. El audio queda intacto.'
    : 'La pieza se añade después del vídeo durante esos segundos (el vídeo dura más). El audio original se mantiene y el final queda en silencio.';
  infoVideo();
}
function infoVideo(){
  if(!info){ $('infoVideo').textContent = ''; return; }
  const s = parseFloat($('segundos').value || 0), coma = n => n.toFixed(1).replace('.', ',');
  $('infoVideo').textContent = `Dura ${coma(info.d)} s · ${info.w}×${info.h} · ` + (modo === 'encima'
    ? `la pieza entra en el segundo ${coma(Math.max(0, info.d - s))}` : `el resultado durará ${coma(info.d + s)} s`);
}
$('segundos').oninput = infoVideo;
$('video').onchange = e => {
  const f = e.target.files[0]; if(!f) return;
  $('cajaVideo').classList.add('ok'); $('txtVideo').textContent = '📹 ' + f.name;
  const v = document.createElement('video'); v.preload = 'metadata'; v.muted = true;
  v.onloadedmetadata = () => { info = {w: v.videoWidth, h: v.videoHeight, d: v.duration || 0}; infoVideo(); URL.revokeObjectURL(v.src); };
  v.src = URL.createObjectURL(f);
};

function renumerar(){ const t = document.querySelectorAll('#filas .fila-datos');
  t.forEach((c, i) => { c.querySelector('.num').textContent = t.length > 1 ? 'Versión ' + (i+1) : 'Datos';
    c.querySelector('.x').style.visibility = t.length > 1 ? 'visible' : 'hidden'; }); }
function anadirFila(){
  const ant = document.querySelector('#filas .fila-datos:last-child');
  const n = document.createElement('div'); n.className = 'carta fila-datos'; n.style.borderLeft = '4px solid var(--acento)';
  n.innerHTML = '<div style="display:flex;justify-content:space-between;font-weight:700"><span class="num"></span><button type="button" class="x" style="background:none;border:0;font-size:24px;color:var(--suave)">×</button></div>';
  if(!campos.length && !T.cajas.some(c => c.tipo === 'imagen')) n.insertAdjacentHTML('beforeend', '<p class="nota">Esta pieza no tiene campos para rellenar: todo es fijo.</p>');
  campos.forEach(c => {
    const l = document.createElement('label'); l.textContent = c.nombre || 'Texto';
    let i;
    if(c.campo === 'fecha'){ i = document.createElement('input'); i.type = 'date'; }
    else if(c.campo === 'hora'){ i = document.createElement('input'); i.type = 'time'; }
    else { i = document.createElement('textarea'); i.rows = 1; i.style.minHeight = '44px'; i.placeholder = c.texto || ''; }
    i.dataset.k = c.id;
    if(ant && c.campo !== 'fecha'){ const a = ant.querySelector(`[data-k="${c.id}"]`); if(a) i.value = a.value; }
    else if(!ant && c.campo === 'texto') i.value = c.texto || '';
    n.append(l, i);
  });
  anadirFotosFila(n, ant);
  n.querySelector('.x').onclick = () => { n.remove(); renumerar(); };
  $('filas').appendChild(n); renumerar();
}
function filas(){ return [...document.querySelectorAll('#filas .fila-datos')].map(f => {
  const o = {}; f.querySelectorAll('[data-k]').forEach(i => o[i.dataset.k] = i.value); return o; }); }

async function verPrevia(){
  const fd = new FormData(); fd.append('valores', JSON.stringify(filas()[0] || {}));
  const r = await fetch(URLP + '/previa_usar', {method: 'POST', body: fd}); if(!r.ok) return;
  const img = $('previa'); img.src = URL.createObjectURL(await r.blob());
}
let _pv = null; function pedirPrevia(){ clearTimeout(_pv); _pv = setTimeout(verPrevia, 600); }
$('filas').addEventListener('input', pedirPrevia); $('filas').addEventListener('change', pedirPrevia);
setTimeout(verPrevia, 300);
async function exportar(){
  avisar('Generando…');
  const fd = new FormData(); fd.append('tipo', tipo); fd.append('filas', JSON.stringify(filas()));
  const r = await fetch(URLP + '/exportar', {method: 'POST', body: fd});
  const j = await r.json().catch(() => ({}));
  if(!r.ok){ alert(j.error || 'Error al exportar'); return; }
  $('resImg').innerHTML = j.archivos.map(a => `<div style="margin-top:14px"><b style="font-size:14px">${a.etiqueta}</b>
    <img src="/ver/${a.archivo}" style="max-width:100%;max-height:50vh;display:block;margin-top:6px;border-radius:8px" alt="">
    <div class="acciones"><a class="btn mini" href="/descargar/${a.archivo}">⬇️ Descargar ${tipo.toUpperCase()}</a>${a.drive ? '<span class="chip">☁️ Copiado a Drive</span>' : ''}</div></div>`).join('');
  $('resImg').scrollIntoView({behavior: 'smooth'});
}
function generarVideo(){
  const f = $('video').files[0]; if(!f){ alert('Primero elige el vídeo.'); return; }
  const fd = new FormData(); fd.append('video', f); fd.append('filas', JSON.stringify(filas()));
  fd.append('modo', modo); fd.append('segundos', $('segundos').value); fd.append('fundido', $('fundido').value);
  const btn = $('btnVideo'); btn.disabled = true;
  const caja = $('resVideo');
  caja.innerHTML = `<div style="margin-top:12px"><div class="estado">Subiendo vídeo… <b>0%</b></div><div class="barra"><b></b></div></div>`;
  const xhr = new XMLHttpRequest(); xhr.open('POST', URLP + '/video');
  xhr.upload.onprogress = e => { if(e.lengthComputable){ const p = Math.round(e.loaded / e.total * 100);
    caja.querySelector('.estado b').textContent = p + '%'; caja.querySelector('.barra b').style.width = p + '%'; } };
  xhr.onload = () => {
    btn.disabled = false; let r = {}; try{ r = JSON.parse(xhr.responseText); }catch(e){}
    if(xhr.status !== 200){ caja.innerHTML = `<p class="estado mal">❌ ${r.error || 'Error al subir'}</p>`; return; }
    caja.innerHTML = r.trabajos.map(id => `<div id="t_${id}" style="margin-top:14px"><b class="et">En cola…</b><div class="estado">Esperando</div><div class="barra"><b></b></div></div>`).join('');
    vigilar(r.trabajos);
  };
  xhr.onerror = () => { btn.disabled = false; caja.innerHTML = '<p class="estado mal">❌ Se cortó la conexión</p>'; };
  xhr.send(fd);
}
function vigilar(ids){
  const pend = new Set(ids);
  const t = setInterval(async () => {
    let d = []; try{ d = await (await fetch('/api/estado?ids=' + [...pend].join(','))).json(); }catch(e){ return; }
    d.forEach(x => { const c = $('t_' + x.id); if(!c) return;
      c.querySelector('.et').textContent = x.etiqueta; const e = c.querySelector('.estado');
      if(x.estado === 'listo'){ pend.delete(x.id); e.textContent = '✅ Listo'; e.className = 'estado ok'; c.querySelector('.barra').remove();
        c.insertAdjacentHTML('beforeend', `<video class="res" src="/ver/${x.archivo}" controls playsinline preload="metadata"></video>
          <div class="acciones"><a class="btn" href="/descargar/${x.archivo}">⬇️ Descargar vídeo</a>${x.drive ? '<span class="chip">☁️ Copiado a Drive</span>' : ''}</div>`); }
      else if(x.estado === 'error'){ pend.delete(x.id); e.textContent = '❌ ' + x.error; e.className = 'estado mal'; }
      else { e.textContent = x.estado === 'en cola' ? 'En cola…' : `Procesando… ${x.progreso}%`; c.querySelector('.barra b').style.width = x.progreso + '%'; }
    });
    if(!pend.size) clearInterval(t);
  }, 1500);
}
explicar(); anadirFila();
{% endraw %}</script>
"""


HTML_PORTADA = r"""
<style>
#visor{position:relative;z-index:0;isolation:isolate;margin:0 auto;overflow:hidden;background:#111;border-radius:8px;box-shadow:0 2px 12px rgba(0,0,0,.2)}
#visor video,#visor img.fondo{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
#capa{position:absolute;inset:0;width:100%;height:100%;pointer-events:none}
#vacio{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:#bbb;font-weight:600;text-align:center;padding:20px}
.tiempo{display:flex;gap:8px;align-items:center;margin-top:10px}
.tiempo input{flex:1}
.tiempo .btn{padding:8px 12px}
#sugeridos{display:grid;grid-template-columns:repeat(4,1fr);gap:6px;margin-top:10px}
#sugeridos img{width:100%;border-radius:6px;cursor:pointer;border:2px solid transparent}
#sugeridos img.on{border-color:var(--acento)}
</style>
<div style="display:flex;align-items:center;gap:8px;margin:4px 0 8px">
  <a class="btn mini borde" href="/p/{{ pr.id }}">←</a>
  <h1 style="margin:0;font-size:19px" id="nombrePieza">{{ t.nombre }}</h1>
  <button class="btn mini borde" type="button" title="Cambiar el nombre" onclick="renombrarPieza('{{ pr.id }}', '{{ t.id }}', document.getElementById('nombrePieza'))">✎</button>
  <a class="btn mini borde" href="/p/{{ pr.id }}/t/{{ t.id }}/editar" style="margin-left:auto">✏️</a>
</div>

<label class="subir" id="cajaVideo"><input type="file" id="video" accept="video/*,image/*"><span id="txtVideo">🎬 Elegir el vídeo del reel (o una foto)</span></label>
<p class="nota">El vídeo no se sube entero: solo se envía el fotograma que elijas.</p>

<div class="pegado" style="margin-top:12px">
  <div id="visor"><div id="vacio">Elige un vídeo para ver la portada</div><img id="capa" alt="" style="display:none"><div class="guias" id="guias"></div></div>
  <div class="tiempo">
    <button class="btn borde" type="button" onclick="paso(-1)">◀</button>
    <input type="range" id="barra" min="0" max="0" step="0.01" value="0" disabled>
    <button class="btn borde" type="button" onclick="paso(1)">▶</button>
  </div>
  <div class="acciones" style="justify-content:space-between">
    <span class="chip" id="instante">0,00 s</span>
    <button class="btn mini borde" type="button" id="bGuias" onclick="alternar()">📐 Guías</button>
    <button class="btn mini claro" type="button" onclick="sugerir()">✨ Sugerir fotogramas</button>
  </div>
  <div id="sugeridos"></div>
</div>

<div class="carta datosG" id="datosG">
  <b style="font-size:15px">Datos guardados</b>
  <p class="nota" style="margin-top:2px">Sirven para todas las piezas de este proyecto (cartel, animación, cierre, portada…).</p>
  <select id="selDatos"><option value="">— Recuperar datos —</option></select>
  <div class="acciones">
    <button class="btn mini" type="button" onclick="guardarDatos()">💾 Guardar estos datos</button>
    <button class="btn mini borde" type="button" id="borrarDatos" onclick="borrarDatos()" style="display:none">Borrar los elegidos</button>
  </div>
</div>

<h2>Textos</h2>
<div id="filas"></div>
<button class="btn borde" style="width:100%" type="button" onclick="anadirFila()">＋ Otra versión (una portada por cada una)</button>

<h2>Exportar portada</h2>
<div class="carta">
  <label style="margin-top:0">Tamaño</label>
  <div class="seg" id="segTam">
    <button type="button" data-v="completa" class="on">Completa {{ t.ancho }}×{{ t.alto }}</button>
    <button type="button" data-v="cuadricula">Cuadrícula 3:4</button>
    <button type="button" data-v="personal">Otro</button>
  </div>
  <div class="fila" id="medidas" style="display:none">
    <div><label>Ancho (px)</label><input type="number" id="pAncho" value="1080"></div>
    <div><label>Alto (px)</label><input type="number" id="pAlto" value="1920"></div>
  </div>
  <label>Formato</label>
  <div class="seg" id="segTipo"><button type="button" data-v="jpg" class="on">JPG</button><button type="button" data-v="png">PNG</button></div>
  <button class="btn grande" style="margin-top:14px" type="button" id="bExportar" onclick="exportar()">📸 Exportar portada</button>
  <div id="resultado"></div>
</div>

<script>const T = {{ t|tojson }}; const URLP = '/p/{{ pr.id }}/t/{{ t.id }}';</script>
<script>{% raw %}
const $ = id => document.getElementById(id);
const campos = T.cajas.filter(c => c.tipo === 'texto' && c.campo !== 'fijo');
let medio = null, esVideo = false, tam = 'completa', tipo = 'jpg', verGuias = guiasActivas();

function seg(id, fn){ document.querySelectorAll(`#${id} button`).forEach(b => b.onclick = () => {
  document.querySelectorAll(`#${id} button`).forEach(x => x.classList.toggle('on', x === b)); fn(b.dataset.v); }); }
seg('segTam', v => { tam = v; $('medidas').style.display = v === 'personal' ? 'grid' : 'none'; });
seg('segTipo', v => tipo = v);

function medirVisor(){
  const v = $('visor'), maxW = v.parentElement.clientWidth, maxH = window.innerHeight * 0.34;
  let w = maxW, h = w * T.alto / T.ancho; if(h > maxH){ h = maxH; w = h * T.ancho / T.alto; }
  v.style.width = Math.round(w) + 'px'; v.style.height = Math.round(h) + 'px';
}
function alternar(){ verGuias = guiasActivas(!verGuias); pintar(); }
function pintar(){
  medirVisor(); $('bGuias').classList.toggle('on', verGuias);
  if(verGuias) pintarGuias($('guias'), T.formato, T.ancho, T.alto); else $('guias').innerHTML = '';
}
window.addEventListener('resize', pintar);

/* ---- vídeo ---- */
$('video').onchange = e => {
  const f = e.target.files[0]; if(!f) return;
  $('cajaVideo').classList.add('ok'); $('txtVideo').textContent = '🎬 ' + f.name;
  if(medio) medio.remove(); $('vacio').style.display = 'none'; $('sugeridos').innerHTML = '';
  esVideo = f.type.startsWith('video');
  medio = document.createElement(esVideo ? 'video' : 'img'); medio.className = 'fondo';
  if(esVideo){ medio.muted = true; medio.playsInline = true; medio.preload = 'auto';
    medio.onloadedmetadata = () => { const b = $('barra'); b.max = medio.duration; b.disabled = false; b.value = 0; irA(Math.min(0.5, medio.duration / 2)); }; }
  medio.src = URL.createObjectURL(f);
  $('visor').insertBefore(medio, $('capa'));
};
$('barra').oninput = e => irA(parseFloat(e.target.value));
function irA(s){ if(!esVideo) return; medio.currentTime = Math.max(0, Math.min(medio.duration - 0.01, s));
  $('barra').value = medio.currentTime; $('instante').textContent = medio.currentTime.toFixed(2).replace('.', ',') + ' s'; }
function paso(n){ if(esVideo) irA(medio.currentTime + n / 30); }
function esperarSalto(){ return new Promise(r => { if(!medio.seeking) return r(); medio.addEventListener('seeked', () => r(), {once: true}); }); }

async function sugerir(){
  if(!esVideo){ alert('Primero elige un vídeo.'); return; }
  const cont = $('sugeridos'); cont.innerHTML = '<p class="nota">Buscando fotogramas…</p>';
  const c = document.createElement('canvas'); c.width = 180; c.height = Math.round(180 * T.alto / T.ancho);
  const ctx = c.getContext('2d'), imgs = [], vuelta = medio.currentTime;
  for(let i = 0; i < 8; i++){
    const s = medio.duration * (0.06 + i * 0.125);
    medio.currentTime = s; await esperarSalto();
    dibujarCubriendo(ctx, medio, c.width, c.height);
    imgs.push(`<img src="${c.toDataURL('image/jpeg', 0.7)}" data-s="${s}" alt="">`);
  }
  cont.innerHTML = imgs.join('');
  cont.querySelectorAll('img').forEach(im => im.onclick = () => {
    cont.querySelectorAll('img').forEach(x => x.classList.toggle('on', x === im)); irA(parseFloat(im.dataset.s)); });
  irA(vuelta);
}
function dibujarCubriendo(ctx, fuente, W, H){
  const sw = fuente.videoWidth || fuente.naturalWidth, sh = fuente.videoHeight || fuente.naturalHeight;
  const esc = Math.max(W / sw, H / sh), dw = sw * esc, dh = sh * esc;
  ctx.drawImage(fuente, (W - dw) / 2, (H - dh) / 2, dw, dh);
}

/* ---- campos ---- */
function renumerar(){ const t = document.querySelectorAll('#filas .fila-datos');
  t.forEach((c, i) => { c.querySelector('.num').textContent = t.length > 1 ? 'Versión ' + (i+1) : 'Textos de la portada';
    c.querySelector('.x').style.visibility = t.length > 1 ? 'visible' : 'hidden'; }); }
function anadirFila(){
  const ant = document.querySelector('#filas .fila-datos:last-child');
  const n = document.createElement('div'); n.className = 'carta fila-datos'; n.style.borderLeft = '4px solid var(--acento)';
  n.innerHTML = '<div style="display:flex;justify-content:space-between;font-weight:700"><span class="num"></span><button type="button" class="x" style="background:none;border:0;font-size:24px;color:var(--suave)">×</button></div>';
  if(!campos.length && !T.cajas.some(c => c.tipo === 'imagen')) n.insertAdjacentHTML('beforeend', '<p class="nota">Esta plantilla no tiene campos para rellenar: todo es fijo.</p>');
  campos.forEach(c => {
    const l = document.createElement('label'); l.textContent = c.nombre || 'Texto';
    let i;
    if(c.campo === 'fecha'){ i = document.createElement('input'); i.type = 'date'; }
    else if(c.campo === 'hora'){ i = document.createElement('input'); i.type = 'time'; }
    else { i = document.createElement('textarea'); i.rows = 1; i.style.minHeight = '44px'; i.placeholder = c.texto || ''; }
    i.dataset.k = c.id;
    if(ant){ const a = ant.querySelector(`[data-k="${c.id}"]`); if(a) i.value = a.value; }
    else if(c.campo === 'texto') i.value = c.texto || '';
    i.addEventListener('input', refrescarCapa);
    n.append(l, i);
  });
  anadirFotosFila(n, ant);
  n.querySelector('.x').onclick = () => { n.remove(); renumerar(); refrescarCapa(); };
  $('filas').appendChild(n); renumerar();
}
function filas(){ return [...document.querySelectorAll('#filas .fila-datos')].map(f => {
  const o = {}; f.querySelectorAll('[data-k]').forEach(i => o[i.dataset.k] = i.value); return o; }); }
let _rc = null;
function refrescarCapa(){ clearTimeout(_rc); _rc = setTimeout(async () => {
  const fd = new FormData(); fd.append('valores', JSON.stringify(filas()[0] || {}));
  const r = await fetch(URLP + '/previa_usar', {method: 'POST', body: fd}); if(!r.ok) return;
  const img = $('capa'), viejo = img.src; img.src = URL.createObjectURL(await r.blob()); img.style.display = 'block';
  if(viejo.startsWith('blob:')) URL.revokeObjectURL(viejo);
}, 500); }

/* ---- exportar ---- */
async function exportar(){
  if(!medio){ alert('Primero elige el vídeo o la foto.'); return; }
  const btn = $('bExportar'); btn.disabled = true; avisar('Generando…');
  try{
    if(esVideo) await esperarSalto();
    const c = document.createElement('canvas'); c.width = T.ancho; c.height = T.alto;
    dibujarCubriendo(c.getContext('2d'), medio, c.width, c.height);
    const blob = await new Promise(r => c.toBlob(r, 'image/jpeg', 0.95));
    const fd = new FormData(); fd.append('fotograma', blob, 'fotograma.jpg');
    fd.append('filas', JSON.stringify(filas())); fd.append('tamano', tam); fd.append('tipo', tipo);
    fd.append('ancho', $('pAncho').value); fd.append('alto', $('pAlto').value);
    const r = await fetch(URLP + '/portada', {method: 'POST', body: fd}); const j = await r.json().catch(() => ({}));
    if(!r.ok){ alert(j.error || 'No se pudo exportar'); return; }
    $('resultado').innerHTML = j.archivos.map(a => `<div style="margin-top:14px"><b style="font-size:14px">${a.etiqueta}</b> <span class="chip">${a.medidas}</span>
      <img src="/ver/${a.archivo}" style="max-width:100%;max-height:55vh;display:block;margin-top:6px;border-radius:8px" alt="">
      <div class="acciones"><a class="btn mini" href="/descargar/${a.archivo}">⬇️ Descargar</a>${a.drive ? '<span class="chip">☁️ Copiada a Drive</span>' : ''}</div></div>`).join('');
    $('resultado').scrollIntoView({behavior: 'smooth'});
  } finally { btn.disabled = false; }
}
pintar(); anadirFila(); refrescarCapa();
{% endraw %}</script>
"""


HTML_ANIM_USAR = r"""
<div style="display:flex;align-items:center;gap:8px;margin:4px 0 8px">
  <a class="btn mini borde" href="/p/{{ pr.id }}">←</a>
  <h1 style="margin:0;font-size:19px" id="nombrePieza">{{ t.nombre }}</h1>
  <button class="btn mini borde" type="button" title="Cambiar el nombre" onclick="renombrarPieza('{{ pr.id }}', '{{ t.id }}', document.getElementById('nombrePieza'))">✎</button>
  <a class="btn mini borde" href="/p/{{ pr.id }}/t/{{ t.id }}/editar" style="margin-left:auto">✏️</a>
</div>
<p class="nota">{{ pr.nombre }} · {{ t.ancho }}×{{ t.alto }} · {{ t.duracion }} s{% if t.musica %} · 🎵 con música{% endif %}</p>

<div class="pegado"><img id="previa" alt="">
  <div style="display:flex;gap:8px;align-items:center;margin-top:8px">
    <input type="range" id="barra" min="0" max="{{ t.duracion }}" step="0.05" style="flex:1;margin:0">
    <span class="chip" id="instante">0,0 s</span>
  </div></div>

{% if t.fondo.tipo == 'imagen' and t.fondo.fotos %}
<h2>Fotos del fondo</h2>
<div class="carta">
  <style>.fotosFondo{display:flex;flex-direction:column;gap:8px;margin:8px 0}
  .fotoF{display:flex;gap:8px;align-items:center;background:var(--campo);border:1px solid var(--linea);border-radius:10px;padding:6px}
  .fotoF img{width:56px;height:42px;object-fit:cover;border-radius:6px;flex:0 0 auto}
  .fotoF select{flex:1;min-width:0;margin:0}.fotoF .btn{flex:0 0 auto}</style>
  <p class="nota" style="margin-top:0">Son las de la plantilla. Puedes cambiarlas, quitarlas o añadir más solo para este vídeo (la plantilla no cambia).</p>
  <div class="fotosFondo" id="fotosUsar"></div>
  <label>＋ Añadir fotos</label><input type="file" accept="image/*" multiple id="masFotos">
</div>
{% endif %}

<div class="carta datosG" id="datosG">
  <b style="font-size:15px">Datos guardados</b>
  <p class="nota" style="margin-top:2px">Sirven para todas las piezas de este proyecto (cartel, animación, cierre, portada…).</p>
  <select id="selDatos"><option value="">— Recuperar datos —</option></select>
  <div class="acciones">
    <button class="btn mini" type="button" onclick="guardarDatos()">💾 Guardar estos datos</button>
    <button class="btn mini borde" type="button" id="borrarDatos" onclick="borrarDatos()" style="display:none">Borrar los elegidos</button>
  </div>
</div>

<h2>Datos</h2>
<div id="filas"></div>
<button class="btn borde" style="width:100%" type="button" onclick="anadirFila()">＋ Otra versión (un vídeo por cada una)</button>

<h2>Vídeo</h2>
<div class="carta">
  <p class="nota" style="margin-top:0">Se genera en el servidor. Un vídeo de {{ t.duracion }} s tarda más o menos lo mismo o un poco más.</p>
  <button class="btn grande" type="button" id="bVideo" onclick="generarVideo()">🎬 Generar vídeo MP4</button>
  <div id="resVideo"></div>
</div>

<h2>Foto de un instante (portada)</h2>
<div class="carta">
  <p class="nota" style="margin-top:0">Exporta como foto el instante que ves arriba (muévelo con la barra).</p>
  <label>Formato</label>
  <div class="seg" id="segTipo"><button type="button" data-v="jpg" class="on">JPG</button><button type="button" data-v="png">PNG</button></div>
  <button class="btn" style="width:100%;margin-top:12px" type="button" onclick="exportarFoto()">📸 Exportar esta foto</button>
  <div id="resFoto"></div>
</div>

<script>const T = {{ t|tojson }}; const URLP = '/p/{{ pr.id }}/t/{{ t.id }}';</script>
<script>{% raw %}
const $ = id => document.getElementById(id);
const campos = T.cajas.filter(c => c.tipo === 'texto' && c.campo !== 'fijo');
let tipo = 'jpg';
document.querySelectorAll('#segTipo button').forEach(b => b.onclick = () => {
  document.querySelectorAll('#segTipo button').forEach(x => x.classList.toggle('on', x === b)); tipo = b.dataset.v; });

function renumerar(){ const t = document.querySelectorAll('#filas .fila-datos');
  t.forEach((c, i) => { c.querySelector('.num').textContent = t.length > 1 ? 'Versión ' + (i+1) : 'Datos';
    c.querySelector('.x').style.visibility = t.length > 1 ? 'visible' : 'hidden'; }); }
function anadirFila(){
  const ant = document.querySelector('#filas .fila-datos:last-child');
  const n = document.createElement('div'); n.className = 'carta fila-datos'; n.style.borderLeft = '4px solid var(--acento)';
  n.innerHTML = '<div style="display:flex;justify-content:space-between;font-weight:700"><span class="num"></span><button type="button" class="x" style="background:none;border:0;font-size:24px;color:var(--suave)">×</button></div>';
  if(!campos.length && !T.cajas.some(c => c.tipo === 'imagen')) n.insertAdjacentHTML('beforeend', '<p class="nota">Esta animación no tiene campos para rellenar: todo es fijo.</p>');
  campos.forEach(c => {
    const l = document.createElement('label'); l.textContent = c.nombre || 'Texto';
    let i;
    if(c.campo === 'fecha'){ i = document.createElement('input'); i.type = 'date'; }
    else if(c.campo === 'hora'){ i = document.createElement('input'); i.type = 'time'; }
    else { i = document.createElement('textarea'); i.rows = 1; i.style.minHeight = '44px'; i.placeholder = c.texto || ''; }
    i.dataset.k = c.id;
    if(ant && c.campo !== 'fecha'){ const a = ant.querySelector(`[data-k="${c.id}"]`); if(a) i.value = a.value; }
    else if(!ant && c.campo === 'texto') i.value = c.texto || '';
    i.addEventListener('input', pedirPrevia);
    n.append(l, i);
  });
  anadirFotosFila(n, ant);
  n.querySelector('.x').onclick = () => { n.remove(); renumerar(); pedirPrevia(); };
  $('filas').appendChild(n); renumerar();
}
function filas(){ return [...document.querySelectorAll('#filas .fila-datos')].map(f => {
  const o = {}; f.querySelectorAll('[data-k]').forEach(i => o[i.dataset.k] = i.value); return o; }); }

let _p = null;
function pedirPrevia(){ clearTimeout(_p); _p = setTimeout(async () => {
  const fd = new FormData(); fd.append('valores', JSON.stringify(filas()[0] || {})); fd.append('t', $('barra').value);
  anadirFotos(fd); const r = await fetch(URLP + '/fotograma', {method: 'POST', body: fd}); if(!r.ok) return;
  const img = $('previa'), viejo = img.src; img.src = URL.createObjectURL(await r.blob());
  if(viejo.startsWith('blob:')) URL.revokeObjectURL(viejo);
}, 350); }
$('barra').oninput = () => { $('instante').textContent = parseFloat($('barra').value).toFixed(1).replace('.', ',') + ' s'; pedirPrevia(); };

async function exportarFoto(){
  avisar('Generando…');
  const fd = new FormData(); fd.append('guardar', '1'); fd.append('t', $('barra').value); fd.append('tipo', tipo); fd.append('filas', JSON.stringify(filas()));
  anadirFotos(fd); const r = await fetch(URLP + '/fotograma', {method: 'POST', body: fd}); const j = await r.json().catch(() => ({}));
  if(!r.ok){ alert(j.error || 'No se pudo exportar'); return; }
  $('resFoto').innerHTML = j.archivos.map(a => `<div style="margin-top:14px"><b style="font-size:14px">${a.etiqueta}</b>
    <img src="/ver/${a.archivo}" style="max-width:100%;max-height:50vh;display:block;margin-top:6px;border-radius:8px" alt="">
    <div class="acciones"><a class="btn mini" href="/descargar/${a.archivo}">⬇️ Descargar</a>${a.drive ? '<span class="chip">☁️ Copiada a Drive</span>' : ''}</div></div>`).join('');
}
async function generarVideo(){
  const btn = $('bVideo'); btn.disabled = true;
  const fd = new FormData(); fd.append('filas', JSON.stringify(filas()));
  anadirFotos(fd); const r = await fetch(URLP + '/animar', {method: 'POST', body: fd}); const j = await r.json().catch(() => ({}));
  btn.disabled = false;
  if(!r.ok){ alert(j.error || 'No se pudo empezar'); return; }
  $('resVideo').innerHTML = j.trabajos.map(id => `<div id="t_${id}" style="margin-top:14px"><b class="et">En cola…</b><div class="estado">Esperando</div><div class="barra"><b></b></div></div>`).join('');
  vigilar(j.trabajos);
}
function vigilar(ids){
  const pend = new Set(ids);
  const t = setInterval(async () => {
    let d = []; try{ d = await (await fetch('/api/estado?ids=' + [...pend].join(','))).json(); }catch(e){ return; }
    d.forEach(x => { const c = $('t_' + x.id); if(!c) return;
      c.querySelector('.et').textContent = x.etiqueta; const e = c.querySelector('.estado');
      if(x.estado === 'listo'){ pend.delete(x.id); e.textContent = '✅ Listo'; e.className = 'estado ok'; c.querySelector('.barra').remove();
        c.insertAdjacentHTML('beforeend', `<video class="res" src="/ver/${x.archivo}" controls playsinline preload="metadata"></video>
          <div class="acciones"><a class="btn" href="/descargar/${x.archivo}">⬇️ Descargar vídeo</a>${x.drive ? '<span class="chip">☁️ Copiado a Drive</span>' : ''}</div>`); }
      else if(x.estado === 'error'){ pend.delete(x.id); e.textContent = '❌ ' + x.error; e.className = 'estado mal'; }
      else { e.textContent = x.estado === 'en cola' ? 'En cola…' : `Generando… ${x.progreso}%`; c.querySelector('.barra b').style.width = x.progreso + '%'; }
    });
    if(!pend.size) clearInterval(t);
  }, 1500);
}
const tCompleto = Math.min(T.duracion - 0.05, Math.max(0, ...T.cajas.map(c => +c.anim.entra + +c.anim.ent_dur)) + 0.05);
$('barra').value = tCompleto; $('instante').textContent = tCompleto.toFixed(1).replace('.', ',') + ' s';
anadirFila(); pedirPrevia();
{% endraw %}</script>
"""


HTML_CIERRE_USAR = r"""
<div style="display:flex;align-items:center;gap:8px;margin:4px 0 8px">
  <a class="btn mini borde" href="/p/{{ pr.id }}">←</a>
  <h1 style="margin:0;font-size:19px" id="nombrePieza">{{ t.nombre }}</h1>
  <button class="btn mini borde" type="button" title="Cambiar el nombre" onclick="renombrarPieza('{{ pr.id }}', '{{ t.id }}', document.getElementById('nombrePieza'))">✎</button>
  <a class="btn mini borde" href="/p/{{ pr.id }}/t/{{ t.id }}/editar" style="margin-left:auto">✏️</a>
</div>
<p class="nota">{{ pr.nombre }} · cierre de {{ t.duracion }} s{% if t.cierre_video %} · 🎞 con vídeo de cierre{% endif %}{% if t.musica %} · 🎵 con música{% endif %}</p>

<div class="pegado"><img id="previa" alt=""></div>

<h2>Tu vídeo</h2>
<div class="carta">
  <label class="subir" id="cajaVideo"><input type="file" id="video" accept="video/*"><span id="txtVideo">📹 Elegir el vídeo montado</span></label>
  <p class="nota" id="infoVideo"></p>
  <label>Cómo se pone el cierre</label>
  <div class="seg" id="segModo">
    <button type="button" data-v="encima">Encima del final</button>
    <button type="button" data-v="final">Añadido al final</button>
  </div>
  <p class="nota" id="explModo"></p>
  <div id="opcFinal" style="display:none">
    <label>Paso de tu vídeo al cierre</label>
    <div class="seg" id="segTr">
      <button type="button" data-v="corte">✂️ Corte</button>
      <button type="button" data-v="fundido">🌫️ Fundido</button>
      <button type="button" data-v="negro">⬛ A negro</button>
    </div>
    {% if t.cierre_video %}<label class="check"><input type="checkbox" id="chTextos"> 🎞 Poner los textos encima del vídeo de cierre</label>{% endif %}
    {% if t.musica %}<label class="check"><input type="checkbox" id="chMusica" checked> 🎵 Poner la música de la plantilla</label>{% endif %}
  </div>
</div>

{% if t.fondo.tipo == 'imagen' and t.fondo.fotos %}
<h2>Fotos del fondo</h2>
<div class="carta">
  <style>.fotosFondo{display:flex;flex-direction:column;gap:8px;margin:8px 0}
  .fotoF{display:flex;gap:8px;align-items:center;background:var(--campo);border:1px solid var(--linea);border-radius:10px;padding:6px}
  .fotoF img{width:56px;height:42px;object-fit:cover;border-radius:6px;flex:0 0 auto}
  .fotoF select{flex:1;min-width:0;margin:0}.fotoF .btn{flex:0 0 auto}</style>
  <p class="nota" style="margin-top:0">Son las de la plantilla. Puedes cambiarlas, quitarlas o añadir más solo para este vídeo (la plantilla no cambia).</p>
  <div class="fotosFondo" id="fotosUsar"></div>
  <label>＋ Añadir fotos</label><input type="file" accept="image/*" multiple id="masFotos">
</div>
{% endif %}

<div class="carta datosG" id="datosG">
  <b style="font-size:15px">Datos guardados</b>
  <p class="nota" style="margin-top:2px">Sirven para todas las piezas de este proyecto (cartel, animación, cierre, portada…).</p>
  <select id="selDatos"><option value="">— Recuperar datos —</option></select>
  <div class="acciones">
    <button class="btn mini" type="button" onclick="guardarDatos()">💾 Guardar estos datos</button>
    <button class="btn mini borde" type="button" id="borrarDatos" onclick="borrarDatos()" style="display:none">Borrar los elegidos</button>
  </div>
</div>

<h2>Datos</h2>
<div id="filas"></div>
<button class="btn borde" style="width:100%" type="button" onclick="anadirFila()">＋ Otra fecha (un vídeo por cada una)</button>
<p class="nota">La vista de arriba muestra cómo queda el cierre y se actualiza sola mientras escribes.</p>

<button class="btn grande" style="margin-top:16px" id="bVideo" type="button" onclick="generar()">🎬 Generar vídeo con el cierre</button>
<div id="resVideo"></div>

<script>const T = {{ t|tojson }}; const URLP = '/p/{{ pr.id }}/t/{{ t.id }}';</script>
<script>{% raw %}
const $ = id => document.getElementById(id);
const campos = T.cajas.filter(c => c.tipo === 'texto' && c.campo !== 'fijo');
let modo = T.cierre_modo || 'encima', info = null, trans = 'fundido';
document.querySelectorAll('#segModo button').forEach(b => { b.classList.toggle('on', b.dataset.v === modo);
  b.onclick = () => { modo = b.dataset.v; document.querySelectorAll('#segModo button').forEach(x => x.classList.toggle('on', x === b)); explicar(); }; });
document.querySelectorAll('#segTr button').forEach(b => { b.classList.toggle('on', b.dataset.v === trans);
  b.onclick = () => { trans = b.dataset.v; document.querySelectorAll('#segTr button').forEach(x => x.classList.toggle('on', x === b)); explicar(); }; });
if($('chTextos')){ $('chTextos').checked = T.cierre_video_textos !== false; $('chTextos').onchange = explicar; }
if($('chMusica')) $('chMusica').onchange = explicar;
const marcado = id => $(id) ? $(id).checked : false;
function explicar(){
  const cv = modo === 'final' && T.cierre_video;
  const D = cv ? Math.min(+T.duracion, +T.cierre_video_dur || +T.duracion) : +T.duracion, coma = n => n.toFixed(1).replace('.', ',');
  const solape = modo === 'final' && trans === 'fundido' ? 0.5 : 0;
  $('opcFinal').style.display = modo === 'final' ? '' : 'none';
  let txt;
  if(modo === 'encima') txt = `La animación aparece encima de los últimos ${coma(D)} s del vídeo. El audio queda igual.`;
  else {
    txt = cv ? `Después de tu vídeo va el vídeo de cierre (${coma(D)} s)` + (marcado('chTextos') ? ' con tus textos encima.' : ', tal cual, sin textos.')
             : `La animación se añade después del vídeo (${coma(D)} s más), sobre su último fotograma congelado.`;
    txt += marcado('chMusica') ? ' Durante el cierre suena la música de la plantilla.'
         : cv ? ' Durante el cierre se oye el sonido del vídeo de cierre (si tiene).' : ' El cierre queda en silencio.';
  }
  $('explModo').textContent = txt;
  if(info) $('infoVideo').textContent = `Dura ${coma(info.d)} s · ${info.w}×${info.h} · ` +
    (modo === 'encima' ? `el cierre empieza en el segundo ${coma(Math.max(0, info.d - D))}` : `el resultado durará ${coma(info.d + D - solape)} s`);
}
$('video').onchange = e => {
  const f = e.target.files[0]; if(!f) return;
  $('cajaVideo').classList.add('ok'); $('txtVideo').textContent = '📹 ' + f.name;
  const v = document.createElement('video'); v.preload = 'metadata'; v.muted = true;
  v.onloadedmetadata = () => { info = {w: v.videoWidth, h: v.videoHeight, d: v.duration || 0}; explicar(); URL.revokeObjectURL(v.src); };
  v.src = URL.createObjectURL(f);
};
function renumerar(){ const t = document.querySelectorAll('#filas .fila-datos');
  t.forEach((c, i) => { c.querySelector('.num').textContent = t.length > 1 ? 'Versión ' + (i+1) : 'Datos del cierre';
    c.querySelector('.x').style.visibility = t.length > 1 ? 'visible' : 'hidden'; }); }
function anadirFila(){
  const ant = document.querySelector('#filas .fila-datos:last-child');
  const n = document.createElement('div'); n.className = 'carta fila-datos'; n.style.borderLeft = '4px solid var(--acento)';
  n.innerHTML = '<div style="display:flex;justify-content:space-between;font-weight:700"><span class="num"></span><button type="button" class="x" style="background:none;border:0;font-size:24px;color:var(--suave)">×</button></div>';
  if(!campos.length && !T.cajas.some(c => c.tipo === 'imagen')) n.insertAdjacentHTML('beforeend', '<p class="nota">Este cierre no tiene campos para rellenar: todo es fijo.</p>');
  campos.forEach(c => {
    const l = document.createElement('label'); l.textContent = c.nombre || 'Texto';
    let i;
    if(c.campo === 'fecha'){ i = document.createElement('input'); i.type = 'date'; }
    else if(c.campo === 'hora'){ i = document.createElement('input'); i.type = 'time'; }
    else { i = document.createElement('textarea'); i.rows = 1; i.style.minHeight = '44px'; i.placeholder = c.texto || ''; }
    i.dataset.k = c.id;
    if(ant && c.campo !== 'fecha'){ const a = ant.querySelector(`[data-k="${c.id}"]`); if(a) i.value = a.value; }
    else if(!ant && c.campo === 'texto') i.value = c.texto || '';
    n.append(l, i);
  });
  anadirFotosFila(n, ant);
  n.querySelector('.x').onclick = () => { n.remove(); renumerar(); };
  $('filas').appendChild(n); renumerar();
}
function filas(){ return [...document.querySelectorAll('#filas .fila-datos')].map(f => {
  const o = {}; f.querySelectorAll('[data-k]').forEach(i => o[i.dataset.k] = i.value); return o; }); }
async function verPrevia(){
  const fd = new FormData(); fd.append('valores', JSON.stringify(filas()[0] || {}));
  fd.append('t', Math.min(T.duracion - 0.05, Math.max(0, ...T.cajas.map(c => +c.anim.entra + Math.max(+c.anim.ent_dur, c.anim.texto !== 'no' ? +c.anim.texto_dur : 0))) + 0.05));
  anadirFotos(fd); const r = await fetch(URLP + '/fotograma', {method: 'POST', body: fd}); if(!r.ok) return;
  const img = $('previa'); img.src = URL.createObjectURL(await r.blob());
}
let _pv = null; function pedirPrevia(){ clearTimeout(_pv); _pv = setTimeout(verPrevia, 600); }
$('filas').addEventListener('input', pedirPrevia); $('filas').addEventListener('change', pedirPrevia);
setTimeout(verPrevia, 300);
function generar(){
  const f = $('video').files[0]; if(!f){ alert('Primero elige el vídeo.'); return; }
  const fd = new FormData(); fd.append('video', f); fd.append('filas', JSON.stringify(filas())); fd.append('modo', modo);
  fd.append('transicion', trans); fd.append('textos', !$('chTextos') || $('chTextos').checked ? '1' : '0');
  fd.append('musica', !$('chMusica') || $('chMusica').checked ? '1' : '0');
  const btn = $('bVideo'); btn.disabled = true;
  const caja = $('resVideo');
  caja.innerHTML = `<div class="carta" style="margin-top:12px"><div class="estado">Subiendo vídeo… <b>0%</b></div><div class="barra"><b></b></div></div>`;
  anadirFotos(fd); const xhr = new XMLHttpRequest(); xhr.open('POST', URLP + '/cierre');
  xhr.upload.onprogress = e => { if(e.lengthComputable){ const p = Math.round(e.loaded / e.total * 100);
    caja.querySelector('.estado b').textContent = p + '%'; caja.querySelector('.barra b').style.width = p + '%'; } };
  xhr.onload = () => {
    btn.disabled = false; let r = {}; try{ r = JSON.parse(xhr.responseText); }catch(e){}
    if(xhr.status !== 200){ caja.innerHTML = `<p class="estado mal">❌ ${r.error || 'Error al subir'}</p>`; return; }
    caja.innerHTML = r.trabajos.map(id => `<div class="carta" id="t_${id}" style="margin-top:12px"><b class="et">En cola…</b><div class="estado">Esperando</div><div class="barra"><b></b></div></div>`).join('');
    vigilar(r.trabajos);
  };
  xhr.onerror = () => { btn.disabled = false; caja.innerHTML = '<p class="estado mal">❌ Se cortó la conexión</p>'; };
  xhr.send(fd);
}
function vigilar(ids){
  const pend = new Set(ids);
  const t = setInterval(async () => {
    let d = []; try{ d = await (await fetch('/api/estado?ids=' + [...pend].join(','))).json(); }catch(e){ return; }
    d.forEach(x => { const c = $('t_' + x.id); if(!c) return;
      c.querySelector('.et').textContent = x.etiqueta; const e = c.querySelector('.estado');
      if(x.estado === 'listo'){ pend.delete(x.id); e.textContent = '✅ Listo'; e.className = 'estado ok'; c.querySelector('.barra').remove();
        c.insertAdjacentHTML('beforeend', `<video class="res" src="/ver/${x.archivo}" controls playsinline preload="metadata"></video>
          <div class="acciones"><a class="btn" href="/descargar/${x.archivo}">⬇️ Descargar vídeo</a>${x.drive ? '<span class="chip">☁️ Copiado a Drive</span>' : ''}</div>`); }
      else if(x.estado === 'error'){ pend.delete(x.id); e.textContent = '❌ ' + x.error; e.className = 'estado mal'; }
      else { e.textContent = x.estado === 'en cola' ? 'En cola…' : `Generando… ${x.progreso}%`; c.querySelector('.barra b').style.width = x.progreso + '%'; }
    });
    if(!pend.size) clearInterval(t);
  }, 1500);
}
explicar(); anadirFila();
{% endraw %}</script>
"""


FOTOS_USAR_JS = r"""
<script>{% raw %}
const MOVS_U = [['auto', '🔀 Automático'], ['acercar', '🔎 Zoom in'], ['alejar', '🔍 Zoom out'], ['izq', '⬅ Panorámica izq.'],
  ['der', '➡ Panorámica der.'], ['subir', '⬆ Hacia arriba'], ['bajar', '⬇ Hacia abajo'], ['no', '⏸ Quieta']];
let fotosU = (T.fondo && T.fondo.tipo === 'imagen' && T.fondo.fotos) ? T.fondo.fotos.map(f => ({...f})) : [], fotosTocadas = false;
function anadirFotos(fd){ if(fotosTocadas && fotosU.length) fd.append('fotos', JSON.stringify(fotosU)); }
async function subirU(archivo){
  const fd = new FormData(); fd.append('archivo', archivo);
  const r = await fetch('/api/subir', {method: 'POST', body: fd}); const j = await r.json().catch(() => ({}));
  if(!r.ok){ alert(j.error || 'No se pudo subir'); return null; } return j.archivo;
}
function tocarFotos(){ fotosTocadas = true; pintarFotosU(); if(typeof pedirPrevia === 'function') pedirPrevia(); }
function pintarFotosU(){
  const c = document.getElementById('fotosUsar'); if(!c) return;
  c.innerHTML = fotosU.map((f, i) => `<div class="fotoF"><img src="/recurso/${f.imagen}" alt="">
    <select data-u="${i}">${MOVS_U.map(([v, l]) => `<option value="${v}"${f.kb === v ? ' selected' : ''}>${l}</option>`).join('')}</select>
    <label class="btn mini borde" style="margin:0">🔄<input type="file" accept="image/*" data-c="${i}" style="display:none"></label>
    ${fotosU.length > 1 ? `<button class="btn mini borde" type="button" data-q="${i}">✕</button>` : ''}</div>`).join('');
  c.querySelectorAll('[data-u]').forEach(x => x.onchange = () => { fotosU[+x.dataset.u].kb = x.value; tocarFotos(); });
  c.querySelectorAll('[data-q]').forEach(x => x.onclick = () => { fotosU.splice(+x.dataset.q, 1); tocarFotos(); });
  c.querySelectorAll('[data-c]').forEach(x => x.onchange = async () => {
    const f = x.files[0]; if(!f) return; avisar('Subiendo…'); const r = await subirU(f);
    if(r){ fotosU[+x.dataset.c].imagen = r; tocarFotos(); avisar('✅ Foto cambiada'); } });
  const m = document.getElementById('masFotos'); if(m) m.style.display = fotosU.length >= 8 ? 'none' : '';
}
const masF = document.getElementById('masFotos');
if(masF) masF.onchange = async () => {
  const lista = [...masF.files].slice(0, 8 - fotosU.length); if(!lista.length) return; avisar('Subiendo…');
  for(const f of lista){ const r = await subirU(f); if(r) fotosU.push({imagen: r, kb: 'auto'}); }
  masF.value = ''; tocarFotos(); avisar('✅ Fotos añadidas');
};
pintarFotosU();
{% endraw %}</script>
"""
HTML_ANIM_USAR += FOTOS_USAR_JS
HTML_CIERRE_USAR += FOTOS_USAR_JS


HTML_EDITOR = r"""
<style>
main{padding-top:8px}
.cab{display:flex;gap:8px;align-items:center;margin-bottom:8px}
.cab input{font-weight:800}
.herr{display:flex;gap:6px;overflow-x:auto;padding-bottom:6px;margin-bottom:6px}
.herr .btn{white-space:nowrap;flex:0 0 auto}
#zona{display:flex;justify-content:center}
#esc{position:relative;z-index:0;isolation:isolate;overflow:hidden;touch-action:none;user-select:none;-webkit-user-select:none;
  background:repeating-conic-gradient(#cfcac2 0 25%,#ece8e1 0 50%) 50%/20px 20px;box-shadow:0 2px 12px rgba(0,0,0,.15)}
#bgColor,#bgImg,#bgImg2,#bgVelo{position:absolute;inset:0;pointer-events:none}
#bgImg,#bgImg2{background-size:cover;background-position:center}
.fotosFondo{display:flex;flex-direction:column;gap:8px;margin:8px 0}
.fotoF{display:flex;gap:8px;align-items:center;background:var(--campo);border:1px solid var(--linea);border-radius:10px;padding:6px}
.fotoF img{width:56px;height:42px;object-fit:cover;border-radius:6px;flex:0 0 auto}
.fotoF select{flex:1;min-width:0;margin:0}
.fotoF .btn{flex:0 0 auto}
.efx{background:var(--campo);border:1px solid var(--linea);border-radius:10px;padding:8px 10px;margin:8px 0}
.efx1{display:flex;align-items:center;gap:6px}.efx1 b{flex:1;font-size:14px}
.efx2{display:flex;align-items:center;gap:10px;margin-top:6px;flex-wrap:wrap}.efx2 input[type=range]{flex:1;min-width:120px}
.efx2 input[type=color]{width:38px;height:30px;padding:0;border:0;vertical-align:middle}
#bgVelo{background:#000}
.el{position:absolute;touch-action:none;box-sizing:border-box;display:flex;flex-direction:column;cursor:move}
.el .tx{width:100%;white-space:pre-line;overflow-wrap:normal;paint-order:stroke fill}
.el img{width:100%;height:100%;display:block;pointer-events:none}
.el.vacia{outline:1px dashed rgba(255,255,255,.6);outline-offset:-1px}
.el.vacia::after{content:attr(data-n);position:absolute;inset:0;display:flex;align-items:center;justify-content:center;color:rgba(255,255,255,.8);font:600 11px system-ui;text-shadow:0 0 3px #000}
#esc.editando .el{outline:1px dashed rgba(255,255,255,.35);outline-offset:0}
#esc.editando .el.editable::before{content:"";position:absolute;right:3px;top:3px;width:9px;height:9px;border-radius:50%;
  background:#4F72FF;border:1.5px solid #fff;z-index:3;pointer-events:none;box-shadow:0 0 2px rgba(0,0,0,.5)}
#marco{position:absolute;display:none;z-index:55;outline:2px solid var(--acento);box-sizing:border-box;touch-action:none;cursor:move;background:transparent}
.asa{display:none;position:absolute;right:-11px;bottom:-11px;width:24px;height:24px;border-radius:50%;
  background:var(--acento);border:3px solid #fff;box-shadow:0 1px 4px rgba(0,0,0,.4);cursor:nwse-resize;z-index:60}
#marco .asa{display:block}
.rot{display:none;position:absolute;left:50%;top:-40px;width:28px;height:28px;margin-left:-14px;border-radius:50%;
  background:#fff;border:2px solid var(--acento);color:var(--acento);font:700 16px/24px system-ui;text-align:center;
  box-shadow:0 1px 4px rgba(0,0,0,.35);cursor:grab;z-index:61;touch-action:none}
.rot::after{content:"";position:absolute;left:50%;top:26px;height:12px;border-left:2px solid var(--acento)}
#marco .rot{display:block}
.el > svg.fm{position:absolute;left:0;top:0;width:100%;height:100%;overflow:visible;pointer-events:none;z-index:0}
.el .tx{position:relative;z-index:1}
.chip-giro{position:absolute;left:50%;top:-70px;transform:translateX(-50%);background:var(--tinta);color:#fff;font:700 12px system-ui;padding:3px 8px;border-radius:99px;display:none;z-index:62;white-space:nowrap}
.guia{position:absolute;pointer-events:none;z-index:70;display:none}
#guiaV{top:0;bottom:0;width:0;border-left:1px dashed #00E5FF}
#guiaH{left:0;right:0;height:0;border-top:1px dashed #00E5FF}
#bgPrueba{position:absolute;inset:0;width:100%;height:100%;object-fit:cover;pointer-events:none;display:none}
.herr .btn.on{background:var(--tinta);color:#fff}
.capas{display:flex;gap:6px;overflow-x:auto;margin-top:10px;padding-bottom:4px}
.capas button{flex:0 0 auto;border:1px solid var(--linea);background:var(--carta);border-radius:99px;padding:7px 12px;font:inherit;font-size:14px;cursor:pointer;white-space:nowrap}
.capas button.on{border-color:var(--acento);background:var(--acento2);color:var(--acento);font-weight:700}
.pestanas{display:flex;gap:4px;margin:-4px -4px 6px}
.pestanas button{flex:1;padding:10px 4px;border:0;border-bottom:3px solid transparent;background:none;font:inherit;font-weight:700;color:var(--suave);cursor:pointer}
.pestanas button.on{color:var(--tinta);border-bottom-color:var(--acento)}
.estilos{display:flex;gap:6px;margin-top:10px}
.estilos button{flex:1;padding:10px;border:1px solid var(--linea);border-radius:10px;background:#F7F9FD;font:inherit;font-size:17px;cursor:pointer}
.estilos button.on{background:var(--tinta);color:#fff}
.pos9{display:grid;grid-template-columns:repeat(3,1fr);gap:6px;max-width:220px}
.pos9 button{aspect-ratio:1.6;border:1px solid var(--linea);border-radius:8px;background:#F7F9FD;cursor:pointer;font-size:16px}
.bloque{border-top:1px solid var(--linea);margin-top:14px;padding-top:4px}
.bloque > b{display:block;margin-top:8px;font-size:14px}
#real{display:none;max-width:100%;max-height:70vh;margin:10px auto 0;border-radius:6px;box-shadow:0 2px 10px rgba(0,0,0,.2)}
.transporte{display:flex;gap:8px;align-items:center;margin-top:10px}
.transporte input{flex:1}
.transporte .btn{width:52px;padding:10px 0;font-size:18px}
.linea{padding:8px 10px;margin:8px 0 0}
.linea .fl{display:flex;align-items:center;gap:8px;height:26px}
.linea .nm{width:92px;font-size:12px;font-weight:600;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;cursor:pointer;color:var(--suave)}
.linea .fl.on .nm{color:var(--acento)}
.linea .pista{position:relative;flex:1;height:14px;background:#E9EDF7;border-radius:7px;cursor:pointer;touch-action:none}
.transporte input[type=range]{height:32px}
.linea .bar{position:absolute;top:0;bottom:0;background:#BCC6E0;border-radius:7px}
.linea .fl.on .bar{background:var(--acento)}
.linea .bar i{position:absolute;top:0;bottom:0;background:rgba(0,0,0,.18)}
.linea .cab{position:absolute;top:-4px;bottom:-4px;width:2px;background:var(--tinta);pointer-events:none}
#esc.pausa .el.fuera{opacity:.18!important;outline:1px dashed rgba(255,255,255,.7)}
#esc.pausa .el.fuera.sel{opacity:.6!important}
body{overflow:hidden}
#ed{position:fixed;inset:0;z-index:30;display:flex;flex-direction:column;background:var(--fondo)}
#edTop{display:flex;gap:6px;align-items:center;padding:8px 10px;padding-top:calc(8px + env(safe-area-inset-top));background:var(--noche)}
#edTop input{flex:1;min-width:0;margin:0;background:rgba(255,255,255,.12);border:0;color:#fff;font-weight:700;padding:9px 10px;border-radius:9px}
.ib{flex:0 0 auto;min-width:38px;height:38px;border:0;border-radius:10px;background:rgba(255,255,255,.12);color:#fff;font:inherit;font-size:18px;
  cursor:pointer;display:inline-flex;align-items:center;justify-content:center;text-decoration:none;padding:0 9px}
.ib.g{background:var(--amarillo);color:var(--noche)}
.ib.u{background:var(--acento);font-size:14px;font-weight:700}
#zona{flex:1;min-height:0;position:relative;display:flex;align-items:center;justify-content:center;overflow:hidden}
#capaSelec{position:absolute;pointer-events:none;z-index:3}
#capaSelec #marco{pointer-events:auto}
#flota{position:absolute;display:none;z-index:5;background:#fff;border-radius:99px;box-shadow:0 2px 12px rgba(20,36,94,.3);padding:3px;gap:0}
#flota button{border:0;background:none;width:40px;height:36px;border-radius:99px;font-size:17px;cursor:pointer;color:var(--tinta)}
#flota button:active{background:var(--acento2)}
#tira{display:flex;align-items:center;gap:8px;padding:6px 10px;background:var(--carta);border-top:1px solid var(--linea)}
#tira input{flex:1;margin:0;height:30px}
#tira #bPlay{width:42px;height:36px;border:0;border-radius:10px;background:var(--acento);color:#fff;font-size:16px;cursor:pointer}
#tira #tiempoT{font-size:13px;font-weight:700;min-width:44px;text-align:right}
#tira .ib,.hcab .ib{background:var(--acento2);color:var(--acento)}
#hoja{display:none;flex-direction:column;flex:0 0 auto;max-height:46vh;background:var(--carta);border-radius:16px 16px 0 0;
  box-shadow:0 -3px 14px rgba(20,36,94,.13);position:relative;z-index:2}
#hoja.abierta{display:flex}
.hcab{display:flex;align-items:center;justify-content:space-between;padding:8px 12px 2px}
.hcab b{font-size:15px}
#panel{overflow-y:auto;padding:0 14px 14px;overscroll-behavior:contain}
#panel > label:first-child{margin-top:4px}
#barra{display:flex;gap:2px;overflow-x:auto;background:var(--carta);border-top:1px solid var(--linea);
  padding:6px 6px calc(6px + env(safe-area-inset-bottom));scrollbar-width:none;flex:0 0 auto}
#barra::-webkit-scrollbar{display:none}
#barra button{flex:0 0 auto;min-width:62px;border:0;background:none;border-radius:10px;padding:5px 4px;display:flex;flex-direction:column;
  align-items:center;gap:1px;font:inherit;font-size:11.5px;font-weight:700;color:var(--tinta);cursor:pointer;white-space:nowrap}
#barra button .ico{width:23px;height:23px}
.ico{width:20px;height:20px;display:block;flex:0 0 auto}
.ib .ico{width:21px;height:21px}
#flota button{display:inline-flex;align-items:center;justify-content:center}
#flota .ico{width:19px;height:19px}
.hcab b{display:flex;align-items:center;gap:8px}
.hcab b .ico{width:19px;height:19px;color:var(--acento)}
.rejilla button .ico{width:30px;height:30px}
#barra button.on{background:var(--acento2);color:var(--acento)}
#barra .sep{flex:0 0 1px;background:var(--linea);margin:8px 3px}
.rejilla{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-top:8px}
.rejilla button{display:flex;flex-direction:column;align-items:center;gap:2px;padding:8px 2px;border:1px solid var(--linea);border-radius:10px;background:var(--campo);font:inherit;font-size:11.5px;cursor:pointer;color:var(--tinta)}

.rejilla button.on{border-color:var(--acento);background:var(--acento2);color:var(--acento)}
.fuentes{display:grid;grid-template-columns:repeat(2,1fr);gap:6px;margin-top:10px}
.fuentes button{padding:10px 8px;border:1px solid var(--linea);border-radius:10px;background:var(--campo);font-size:17px;cursor:pointer;color:var(--tinta);overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.fuentes button.on{border-color:var(--acento);background:var(--acento2)}
.miniImg{background:repeating-conic-gradient(#d6dbe8 0 25%,#eef1f8 0 50%) 50%/16px 16px;border-radius:10px;padding:6px;margin-top:6px;text-align:center}
.miniImg img{max-height:90px;max-width:100%}
.listaCapas .capa{display:flex;align-items:center;gap:6px;padding:6px 8px;border:1px solid var(--linea);border-radius:10px;margin-top:6px;background:var(--campo)}
.listaCapas .capa.on{border-color:var(--acento);background:var(--acento2)}
.listaCapas .nm{flex:1;font-weight:600;cursor:pointer;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.listaCapas button{width:36px;height:32px;border:1px solid var(--linea);border-radius:8px;background:#fff;cursor:pointer}
.listaCapas button:disabled{opacity:.3}
#realModal{position:fixed;inset:0;z-index:90;background:rgba(10,16,40,.9);display:none;flex-direction:column;align-items:center;justify-content:center;padding:16px}
#realModal img{max-width:100%;max-height:82vh;border-radius:6px;display:block}
#realModal p{color:#fff;font-size:14px}
@media (min-width:900px){ #hoja{max-width:720px;width:100%;margin:0 auto} }
</style>

<div id="ed">
  <div id="edTop">
    <a class="ib" href="/p/{{ pr.id }}" title="Volver al proyecto" data-ico="volver"></a>
    <input type="text" id="nombre" placeholder="Nombre de la pieza">
    <button class="ib" type="button" onclick="deshacer()" title="Deshacer" data-ico="deshacer"></button>
    <button class="ib" type="button" onclick="rehacer()" title="Rehacer" data-ico="rehacer"></button>
    <button class="ib g" type="button" onclick="guardar()" title="Guardar" data-ico="guardar"></button>
    <button class="ib u" type="button" onclick="guardar(true)" title="Guardar y usar">Usar</button>
  </div>
  <div id="zona">
    <div id="esc" class="editando">
      <div id="bgPruebaCaja"></div><div id="bgColor"></div><div id="bgImg"></div><div id="bgImg2"></div><div id="bgVelo"></div>
      <div class="guias" id="guias"></div>
      <div class="guia" id="guiaV"></div><div class="guia" id="guiaH"></div>
    </div>
    <div id="flota">
      <button type="button" onclick="duplicarSel()" title="Duplicar" data-ico="duplicar"></button>
      <button type="button" onclick="capaSel('subir')" title="Subir una capa" data-ico="subir"></button>
      <button type="button" onclick="capaSel('bajar')" title="Bajar una capa" data-ico="bajar"></button>
      <button type="button" onclick="borrarSel()" title="Borrar" style="color:var(--mal)" data-ico="borrar"></button>
      <button type="button" onclick="elegir(null)" title="Soltar" data-ico="cerrar"></button>
    </div>
  </div>
  {% if t.tipo in ('animacion', 'cierre') %}
  <div id="tira">
    <button type="button" id="bPlay" onclick="reproducir()">▶</button>
    <input type="range" id="barraT" min="0" step="0.01" value="0">
    <span id="tiempoT">0,0 s</span>
    <button class="ib" type="button" onclick="abrir('tiempo')" title="Línea de tiempo" data-ico="pistas"></button>
  </div>
  <audio id="audioPrevia" preload="auto"></audio>
  {% endif %}
  <div id="hoja"><div class="hcab"><b id="hojaTit"></b><button class="ib" type="button" onclick="cerrarHoja()" title="Cerrar" data-ico="ok"></button></div><div id="panel"></div></div>
  <div id="barra"></div>
</div>
<div id="realModal" onclick="this.style.display='none'"><img id="real" alt=""><p>Así queda de verdad · toca para cerrar</p></div>

<script>
let T = {{ t|tojson }};
const FUENTES = {{ fuentes|tojson }};
const URLP = '/p/{{ pr.id }}/t/{{ t.id }}';
const ES_PORTADA = {{ 'true' if t.tipo == 'portada' else 'false' }};
const ES_ANIM = {{ 'true' if t.tipo in ('animacion', 'cierre') else 'false' }};
const ES_CIERRE = {{ 'true' if t.tipo == 'cierre' else 'false' }};
</script>
<script>{% raw %}
const $ = id => document.getElementById(id);
const esc = $('esc');
/* Marco de selección: va por encima de todo, pero la caja elegida se queda en su capa (así no tapa a las de arriba) */
const marco = document.createElement('div'); marco.id = 'marco';
marco.innerHTML = '<span class="asa"></span><span class="rot">⟳</span><span class="chip-giro"></span>';
const capaSelec = document.createElement('div'); capaSelec.id = 'capaSelec'; capaSelec.appendChild(marco);
$('zona').appendChild(capaSelec);   /* fuera del lienzo, para que los tiradores no se corten en los bordes */
const elSel = () => sel ? esc.querySelector(`.el[data-id="${sel}"]`) : null;
function syncMarco(){
  const d = elSel();
  if(!d){ marco.style.display = 'none'; syncFlota(); return; }
  marco.style.display = 'block';
  Object.assign(capaSelec.style, {left: esc.offsetLeft + 'px', top: esc.offsetTop + 'px', width: esc.clientWidth + 'px', height: esc.clientHeight + 'px'});
  for(const k of ['left', 'top', 'width', 'height', 'transform']) marco.style[k] = d.style[k];
  syncFlota();
}
const DIAS = ['lunes','martes','miércoles','jueves','viernes','sábado','domingo'];
const MESES = ['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'];
let sel = null, pestana = 'texto', sucio = false, verGuias = guiasActivas();
let tiempo = 0, reproduciendo = false;
const ZOOM_KB = 1.15, GIRO = 120;
const INT_KB = {suave: 1.08, medio: 1.15, marcado: 1.25}, KB_AUTO = ['acercar', 'izq', 'alejar', 'der', 'subir', 'bajar'], FUNDIDO_FOTOS = 0.8;
const MOVS_FOTO = [['auto', '🔀 Automático variado'], ['acercar', '🔎 Zoom in (acercar)'], ['alejar', '🔍 Zoom out (alejar)'],
  ['izq', '⬅ Panorámica a la izquierda'], ['der', '➡ Panorámica a la derecha'], ['subir', '⬆ Panorámica hacia arriba'],
  ['bajar', '⬇ Panorámica hacia abajo'], ['no', '⏸ Quieta']];
/* Qué fotos del fondo se ven en un instante (misma cuenta que el servidor) */
/* ---------- efectos de foto ---------- */
const EFX = /*EFX*/[], FAM_EFX = [['color', '🎨 Color y tono'], ['comic', '💥 Cómic e impresión'], ['pelicula', '🎞️ Película y foto antigua'],
  ['dibujo', '✏️ Dibujo y arte'], ['retoque', '🔆 Retoques']];
const EFX_M = Object.fromEntries(EFX.map(x => [x.e, x]));
const ROT_COL = {duotono: ['Oscuros', 'Claros'], punteado: ['Tinta', 'Papel'], lineas: ['Tinta', 'Papel'], riso: ['Tinta 1', 'Tinta 2'], virado: ['Color'], fuga: ['Color de la luz']};
function urlFoto(nombre, efectos){
  return efectos && efectos.length ? `/fx/${nombre}?l=900&e=${encodeURIComponent(JSON.stringify(efectos.map(e => ({e: e.e, i: +e.i, c1: e.c1, c2: e.c2}))))}` : `/recurso/${nombre}`;
}
function efectosHTML(obj){
  const L = obj.efectos || [];
  let h = `<div class="bloque"><b>✨ Efectos de la foto</b><p class="nota">Puedes combinar hasta 4; se aplican en orden.` +
    (L.some(e => EFX_M[e.e] && EFX_M[e.e].movil) && ES_ANIM ? ' Los marcados con 🎞 se mueven en el vídeo.' : '') + `</p>`;
  L.forEach((e, i) => { const d = EFX_M[e.e]; if(!d) return; const nc = ROT_COL[e.e] || [];
    h += `<div class="efx"><div class="efx1"><b>${d.l}</b>${d.movil && ES_ANIM ? ' <span title="Se mueve en el vídeo">🎞</span>' : ''}
      ${i > 0 ? `<button class="btn mini borde" type="button" data-es="${i}" title="Subir">▲</button>` : ''}
      <button class="btn mini borde" type="button" data-ex="${i}" title="Quitar">✕</button></div>
      <div class="efx2"><span class="nota">Intensidad</span><input type="range" min="0" max="100" step="5" value="${e.i}" data-ei="${i}"><span class="nota" data-eo="${i}">${e.i}%</span></div>` +
      (d.n ? `<div class="efx2">` + nc.slice(0, d.n).map((t, j) => `<label class="nota" style="margin:0">${t} <input type="color" value="${j ? e.c2 : e.c1}" data-ec="${i},${j}"></label>`).join('') + `</div>` : '') + `</div>`; });
  if(L.length < 4) h += `<select id="efxNuevo"><option value="">＋ Añadir efecto…</option>` +
    FAM_EFX.map(([f, t]) => `<optgroup label="${t}">` + EFX.filter(x => x.f === f).map(x => `<option value="${x.e}">${x.l}${x.movil && ES_ANIM ? ' 🎞' : ''}</option>`).join('') + `</optgroup>`).join('') + `</select>`;
  return h + `</div>`;
}
function enlazarEfectos(pn, obj){
  obj.efectos = obj.efectos || [];
  const listo = () => { despues(); dibujar(); pintarPanel(); };
  pn.querySelectorAll('[data-ex]').forEach(b => b.onclick = () => { antes(); obj.efectos.splice(+b.dataset.ex, 1); listo(); });
  pn.querySelectorAll('[data-es]').forEach(b => b.onclick = () => { const i = +b.dataset.es; antes();
    [obj.efectos[i - 1], obj.efectos[i]] = [obj.efectos[i], obj.efectos[i - 1]]; listo(); });
  pn.querySelectorAll('[data-ei]').forEach(r => { const i = +r.dataset.ei;
    r.oninput = () => { pn.querySelector(`[data-eo="${i}"]`).textContent = r.value + '%'; };
    r.onchange = () => { antes(); obj.efectos[i].i = +r.value; despues(); dibujar(); }; });
  pn.querySelectorAll('[data-ec]').forEach(x => x.onchange = () => { const [i, j] = x.dataset.ec.split(',').map(Number);
    antes(); obj.efectos[i][j ? 'c2' : 'c1'] = x.value; despues(); dibujar(); });
  const n = pn.querySelector('#efxNuevo'); if(n) n.onchange = () => { const d = EFX_M[n.value]; if(!d) return;
    antes(); obj.efectos.push({e: d.e, i: 70, c1: d.c1, c2: d.c2}); listo(); };
}
function fotosVisibles(fo, t, dur){
  const fs = fo.fotos || [], n = fs.length, res = []; if(!n) return res;
  const L = dur / n, F = n > 1 ? Math.min(FUNDIDO_FOTOS, L / 3) : 0;
  fs.forEach((f, i) => {
    const ini = i === 0 ? 0 : i * L - F / 2, fin = i === n - 1 ? dur : (i + 1) * L + F / 2;
    if((t >= ini && t <= fin) || (i === n - 1 && t > fin)){
      const p = Math.min(1, Math.max(0, (t - ini) / Math.max(0.001, fin - ini)));
      const alfa = (i === 0 || !res.length) ? 1 : Math.min(1, Math.max(0, (t - ini) / Math.max(0.001, F)));
      res.push({img: f.imagen, kb: f.kb === 'auto' ? KB_AUTO[i % KB_AUTO.length] : f.kb, p, alfa});
    }
  });
  return res;
}
function encuadre(kb, p, Z){
  let z = Z, ux = 0, uy = 0; const a = (1 - 1 / Z) / 2;
  if(kb === 'no') z = 1;
  else if(kb === 'acercar') z = 1 + (Z - 1) * p;
  else if(kb === 'alejar') z = Z - (Z - 1) * p;
  else if(kb === 'izq') ux = -a + 2 * a * p;
  else if(kb === 'der') ux = a - 2 * a * p;
  else if(kb === 'subir') uy = -a + 2 * a * p;
  else if(kb === 'bajar') uy = a - 2 * a * p;
  return {z, ux, uy};
}
const easeOut = p => 1 - Math.pow(1 - p, 3);
const easeBack = p => 1 + 2.70158 * Math.pow(p - 1, 3) + 1.70158 * Math.pow(p - 1, 2);
function estadoCaja(a, t, dur){
  const e0 = +a.entra, s1 = +a.sale, final = s1 >= dur;
  if(t < e0 || (!final && t >= s1)) return null;
  const r = {op: 1, dx: 0, dy: 0, s: 1, w: 1};
  const ef = (tipo, p) => { const q = easeOut(p);
    if(tipo === 'fundido') r.op *= q;
    else if(tipo === 'deslizar_izq'){ r.dx -= 20 * (1 - q); r.op *= q; }
    else if(tipo === 'deslizar_der'){ r.dx += 20 * (1 - q); r.op *= q; }
    else if(tipo === 'deslizar_arriba'){ r.dy -= 15 * (1 - q); r.op *= q; }
    else if(tipo === 'deslizar_abajo'){ r.dy += 15 * (1 - q); r.op *= q; }
    else if(tipo === 'zoom'){ r.s *= 0.5 + 0.5 * q; r.op *= q; }
    else if(tipo === 'pop'){ r.s *= Math.max(0, easeBack(p)); r.op *= Math.min(1, p * 3); }
    else if(tipo === 'barrido') r.w = q; };
  const ed = +a.ent_dur, sd = +a.sal_dur;
  if(a.ent !== 'ninguna' && ed > 0 && t < e0 + ed) ef(a.ent, (t - e0) / ed);
  else if(a.sal !== 'ninguna' && !final && sd > 0 && t > s1 - sd) ef(a.sal, (s1 - t) / sd);
  const tt = t - e0;
  if(a.durante === 'latido') r.s *= 1 + 0.035 * Math.sin(2 * Math.PI * tt / 1.1);
  else if(a.durante === 'flotar') r.dy += 0.8 * Math.sin(2 * Math.PI * tt / 2.6);
  else if(a.durante === 'zoom_lento') r.s *= 1 + 0.08 * Math.min(1, tt / Math.max(0.1, (final ? dur : s1) - e0));
  return r;
}
function partesForma(f){
  if(f === 'elipse') return [{e: [0, 0, 100, 100]}];
  if(f === 'triangulo') return [{p: [[50, 0], [100, 100], [0, 100]]}];
  if(f === 'estrella'){ const p = []; for(let i = 0; i < 10; i++){ const a = (-90 + i * 36) * Math.PI / 180, r = i % 2 ? 19.1 : 50;
    p.push([50 + r * Math.cos(a), 50 + r * Math.sin(a)]); } return [{p}]; }
  if(f === 'flecha') return [{p: [[0, 30], [60, 30], [60, 5], [100, 50], [60, 95], [60, 70], [0, 70]]}];
  if(f === 'bocadillo') return [{e: [0, 0, 100, 80]}, {p: [[22, 66], [12, 100], [44, 76]]}];
  if(f === 'rombo') return [{p: [[50, 0], [100, 50], [50, 100], [0, 50]]}];
  if(f === 'hexagono') return [{p: [[25, 0], [75, 0], [100, 50], [75, 100], [25, 100], [0, 50]]}];
  if(f === 'corazon'){ const p = []; for(let i = 0; i < 48; i++){ const a = i * 2 * Math.PI / 48;
    const x = 16 * Math.sin(a) ** 3, y = 13 * Math.cos(a) - 5 * Math.cos(2 * a) - 2 * Math.cos(3 * a) - Math.cos(4 * a);
    p.push([(x + 16) / 32 * 100, (11.9233 - y) / 28.9233 * 100]); } return [{p}]; }
  return [];
}
/* Recorte (máscara) de una foto con la forma: clipPath de SVG en coordenadas 0-1 de la caja */
function clipForma(id, forma){
  const partes = partesForma(forma).map(q => q.e
    ? `<ellipse cx="${(q.e[0] + q.e[2]) / 200}" cy="${(q.e[1] + q.e[3]) / 200}" rx="${(q.e[2] - q.e[0]) / 200}" ry="${(q.e[3] - q.e[1]) / 200}"/>`
    : `<polygon points="${q.p.map(([x, y]) => (x / 100) + ',' + (y / 100)).join(' ')}"/>`).join('');
  return `<svg width="0" height="0" style="position:absolute"><clipPath id="${id}" clipPathUnits="objectBoundingBox">${partes}</clipPath></svg>`;
}
function svgForma(c, bs){
  const relleno = c.relleno_op > 0 ? rgba(c.relleno_color, c.relleno_op / 100) : null;
  const grosor = c.marco > 0 ? 2 * Math.max(1, Math.round(c.marco * bs / 100)) : 0;
  const pieza = (q, extra) => q.e ? `<ellipse cx="${(q.e[0] + q.e[2]) / 2}" cy="${(q.e[1] + q.e[3]) / 2}" rx="${(q.e[2] - q.e[0]) / 2}" ry="${(q.e[3] - q.e[1]) / 2}" ${extra}/>`
                                  : `<polygon points="${q.p.map(x => x.join(',')).join(' ')}" ${extra}/>`;
  const partes = partesForma(c.forma);
  const lineas = grosor ? partes.map(q => pieza(q, `fill="none" stroke="${c.marco_color}" stroke-width="${grosor}" stroke-linejoin="round" vector-effect="non-scaling-stroke"`)).join('') : '';
  const rellenos = relleno ? partes.map(q => pieza(q, `fill="${relleno}"`)).join('') : '';
  return `<svg class="fm" viewBox="0 0 100 100" preserveAspectRatio="none">${lineas}${rellenos}</svg>`;
}
function prepararRevelado(d, tx, c){
  /* Cada letra en su <span>: así se ocultan sin mover nada (igual que en el servidor) */
  const texto = tx.textContent; tx.textContent = '';
  const letras = [];
  for(const ch of texto){
    if(/\s/.test(ch)) tx.appendChild(document.createTextNode(ch));
    else { const sp = document.createElement('span'); sp.textContent = ch; tx.appendChild(sp); letras.push(sp); }
  }
  const palabras = texto.split(/\s+/).filter(Boolean);
  const acum = [0]; palabras.forEach(p => acum.push(acum[acum.length - 1] + [...p].length));
  d._rev = {letras, acum, total: c.anim.texto === 'palabras' ? palabras.length : letras.length};
}
function aplicarRevelado(d, c){
  const r = d._rev; if(!r) return;
  const a = c.anim, dur = Math.max(0.05, +a.texto_dur);
  const n = Math.min(r.total, Math.floor(Math.max(0, (tiempo - a.entra) / dur) * r.total));
  const lim = a.texto === 'palabras' ? r.acum[n] : n;
  r.letras.forEach((sp, i) => { sp.style.visibility = i < lim ? '' : 'hidden'; });
}
function fondoFotos(){
  /* Fondo de fotos de las animaciones: hasta dos capas a la vez (la que se va y la que entra con fundido) */
  const capas = [$('bgImg'), $('bgImg2')], fo = T.fondo;
  if(!ES_ANIM){ capas[1].style.backgroundImage = ''; return; }
  const Ws = esc.clientWidth, Hs = esc.clientHeight, bs = Math.min(Ws, Hs);
  const vis = fo.tipo === 'imagen' ? fotosVisibles(fo, tiempo, +T.duracion).slice(-2) : [];
  const Z = INT_KB[fo.intensidad] || ZOOM_KB;
  capas.forEach((el, j) => {
    const r = vis[j];
    if(!r){ el.style.backgroundImage = ''; el.dataset.src = ''; el.style.opacity = 0; el.style.transform = ''; return; }
    const url = urlFoto(r.img, fo.efectos);
    if(el.dataset.src !== url){ el.style.backgroundImage = `url("${url}")`; el.dataset.src = url; }
    const e = encuadre(fo.animar === false ? 'no' : r.kb, r.p, Z);
    el.style.opacity = j === 0 ? 1 : r.alfa;
    el.style.filter = fo.desenfoque > 0 ? `blur(${bs * fo.desenfoque / 200}px)` : '';
    el.style.transform = `translate(${-e.ux * e.z * Ws}px, ${-e.uy * e.z * Hs}px) scale(${e.z})`;
  });
}
function aplicarTiempo(){
  if(!ES_ANIM) return;
  if(ES_CIERRE) sincronizarCierre();
  const Ws = esc.clientWidth, Hs = esc.clientHeight, dur = +T.duracion, fo = T.fondo;
  esc.classList.toggle('pausa', !reproduciendo);
  if(fo.tipo === 'degradado' && fo.mov && fo.animar !== false) $('bgColor').style.background = fondoCSS(fo, +fo.angulo + GIRO * tiempo / dur);
  fondoFotos();
  esc.querySelectorAll('.el').forEach(d => {
    const c = T.cajas.find(x => x.id === d.dataset.id); if(!c) return;
    const e = estadoCaja(c.anim, tiempo, dur);
    d.classList.toggle('fuera', !e);
    const giro = c.giro ? ` rotate(${c.giro}deg)` : '';
    if(!e){ d.style.opacity = reproduciendo ? 0 : ''; d.style.transform = giro; d.style.clipPath = ''; return; }
    d.style.opacity = c.opacidad / 100 * e.op;
    d.style.transform = `translate(${e.dx * Ws / 100}px, ${e.dy * Hs / 100}px)${giro} scale(${e.s})`;
    d.style.clipPath = e.w < 1 ? `inset(0 ${(1 - e.w) * 100}% 0 0)` : '';
    aplicarRevelado(d, c);
  });
  syncMarco();
  $('barraT').value = tiempo; $('tiempoT').textContent = tiempo.toFixed(1).replace('.', ',') + ' s';
  if(_sinLinea){ document.querySelectorAll('#linea .cab').forEach(x => x.style.left = (tiempo / dur * 100) + '%'); return; }
  pintarLinea();
}
let _sinLinea = false;
function aplicarTiempoSinLinea(){ _sinLinea = true; try{ aplicarTiempo(); } finally { _sinLinea = false; } }
function pintarLinea(){
  const dur = +T.duracion, cont = $('linea'); if(!cont) return;
  cont.innerHTML = T.cajas.map(c => { const a = c.anim, ini = Math.min(dur, a.entra), fin = Math.min(dur, a.sale);
    const ent = Math.min(a.ent_dur, fin - ini), sal = a.sale < dur && a.sal !== 'ninguna' ? Math.min(a.sal_dur, fin - ini) : 0;
    return `<div class="fl ${c.id === sel ? 'on' : ''}" data-id="${c.id}"><span class="nm">${c.nombre || 'Caja'}</span>
      <div class="pista"><div class="bar" style="left:${ini / dur * 100}%;width:${Math.max(0.5, (fin - ini) / dur * 100)}%">
        ${a.ent !== 'ninguna' ? `<i style="left:0;width:${ent / Math.max(0.01, fin - ini) * 100}%"></i>` : ''}
        ${sal ? `<i style="right:0;width:${sal / Math.max(0.01, fin - ini) * 100}%"></i>` : ''}</div>
        <div class="cab" style="left:${tiempo / dur * 100}%"></div></div></div>`; }).join('');
  cont.querySelectorAll('.fl').forEach(f => {
    f.querySelector('.nm').onclick = () => elegir(f.dataset.id);
    const pista = f.querySelector('.pista');
    pista.addEventListener('pointerdown', ev => {
      ev.preventDefault();
      const r = pista.getBoundingClientRect();
      if(reproduciendo){ reproduciendo = false; cancelAnimationFrame(_raf); $('bPlay').textContent = '▶'; const au = $('audioPrevia'); if(au) au.pause(); }
      const ir = e => { tiempo = Math.min(dur - 0.001, Math.max(0, (e.clientX - r.left) / r.width * dur)); aplicarTiempoSinLinea(); };
      ir(ev);
      const mover = e => ir(e);
      const fin = () => { window.removeEventListener('pointermove', mover); window.removeEventListener('pointerup', fin); window.removeEventListener('pointercancel', fin); aplicarTiempo(); };
      window.addEventListener('pointermove', mover); window.addEventListener('pointerup', fin); window.addEventListener('pointercancel', fin);
    });
  });
}
let _raf = null, _t0 = 0, _tIni = 0;
function reproducir(){
  if(reproduciendo){ parar(); return; }
  if(tiempo >= T.duracion - 0.05) tiempo = 0;
  reproduciendo = true; $('bPlay').textContent = '⏸'; _t0 = performance.now(); _tIni = tiempo;
  const au = $('audioPrevia');
  if(T.musica){ au.src.endsWith(T.musica) || (au.src = '/recurso/' + T.musica);
    au.currentTime = +T.musica_inicio + tiempo; au.volume = Math.min(1, T.musica_volumen / 100); au.play().catch(() => {}); }
  const paso = ahora => {
    if(!reproduciendo) return;
    tiempo = _tIni + (ahora - _t0) / 1000;
    if(tiempo >= T.duracion){ tiempo = T.duracion - 0.001; aplicarTiempo(); parar(); return; }
    if(T.musica){ const f = +T.musica_fundido, quedan = T.duracion - tiempo;
      au.volume = Math.min(1, T.musica_volumen / 100) * (f > 0 ? Math.min(1, quedan / f) : 1); }
    aplicarTiempo(); _raf = requestAnimationFrame(paso);
  };
  _raf = requestAnimationFrame(paso);
}
function parar(){
  reproduciendo = false; cancelAnimationFrame(_raf);
  const b = $('bPlay'); if(b) b.textContent = '▶';
  const au = $('audioPrevia'); if(au) au.pause();
  if(ES_ANIM) aplicarTiempo();
}
function alternarGuias(){ verGuias = guiasActivas(!verGuias); dibujar(); }
function fondoCSS(fo, angulo){
  const a = fo.opacidad / 100;
  if(fo.tipo === 'degradado'){
    const cols = [fo.color, fo.color2].concat(fo.color3 ? [fo.color3] : []).map(c => rgba(c, a));
    return `linear-gradient(${angulo === undefined ? fo.angulo : angulo}deg, ${cols.join(', ')})`;
  }
  return rgba(fo.color, a);
}
const lim = (v, a, b) => Math.min(b, Math.max(a, v));
const r1 = v => Math.round(v * 10) / 10;
function rgba(hex, a){ const n = parseInt((hex || '#000000').slice(1), 16); return `rgba(${n>>16&255},${n>>8&255},${n&255},${a})`; }
function nid(){ return Math.random().toString(16).slice(2, 8); }

/* ---------- fuentes ---------- */
FUENTES.forEach(f => f.variantes.forEach(v => {
  new FontFace('FX_' + f.id, `url(/fuente/${f.id}/${v})`, {weight: v.includes('b') ? '700' : '400', style: v.includes('i') ? 'italic' : 'normal'})
    .load().then(x => { document.fonts.add(x); pedirDibujo(); }).catch(() => {});
}));
let _pd = null; function pedirDibujo(){ clearTimeout(_pd); _pd = setTimeout(dibujar, 60); }

/* ---------- textos ---------- */
function proximoSabado(){ const d = new Date(); const dw = (d.getDay() + 6) % 7; d.setDate(d.getDate() + (((5 - dw) + 7) % 7 || 7));
  return d.getFullYear() + '-' + String(d.getMonth()+1).padStart(2,'0') + '-' + String(d.getDate()).padStart(2,'0'); }
function fechaBonita(t, estilo){ const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec((t||'').trim()); if(!m) return (t||'').trim();
  const d = new Date(+m[1], +m[2]-1, +m[3]); const dia = DIAS[(d.getDay()+6)%7], mes = MESES[d.getMonth()];
  if(estilo === 'corto') return dia.slice(0,3)[0].toUpperCase() + dia.slice(1,3) + ' ' + d.getDate() + ' ' + mes.slice(0,3);
  if(estilo === 'numerico') return String(d.getDate()).padStart(2,'0') + '/' + String(d.getMonth()+1).padStart(2,'0') + '/' + d.getFullYear();
  return dia[0].toUpperCase() + dia.slice(1) + ' ' + d.getDate() + ' de ' + mes; }
function horaBonita(t){ t = (t||'').trim(); return /^\d{1,2}:\d{2}$/.test(t) ? t + ' h' : t; }
function textoCaja(c){
  let t = c.campo === 'fijo' ? c.texto : (c.texto || ({fecha: proximoSabado(), hora: '21:00'})[c.campo] || c.nombre);
  if(c.campo === 'fecha') t = fechaBonita(t, c.fmt_fecha); else if(c.campo === 'hora') t = horaBonita(t);
  t = (t || '').replace(/\r/g, '').trim(); return c.mayus ? t.toUpperCase() : t;
}

/* ---------- historial (deshacer) ---------- */
const hist = [], futuro = []; let ultimo = JSON.stringify(T), tHist = 0;
function antes(){ const ahora = Date.now(); if(ahora - tHist > 700){ if(hist[hist.length-1] !== ultimo) hist.push(ultimo); if(hist.length > 60) hist.shift(); } tHist = ahora; futuro.length = 0; }
function despues(){ ultimo = JSON.stringify(T); sucio = true; }
function rehacer(){ if(!futuro.length){ avisar('Nada que rehacer'); return; }
  hist.push(ultimo); T = JSON.parse(futuro.pop()); ultimo = JSON.stringify(T); sucio = true; tHist = 0;
  if(sel && !T.cajas.find(c => c.id === sel)) sel = null; $('nombre').value = T.nombre; dibujar(); pintarPanel(); }
function deshacer(){ if(!hist.length){ avisar('Nada que deshacer'); return; }
  futuro.push(JSON.stringify(T)); T = JSON.parse(hist.pop()); ultimo = JSON.stringify(T); sucio = true; tHist = 0;
  if(sel && !T.cajas.find(c => c.id === sel)) sel = null; $('nombre').value = T.nombre; dibujar(); pintarPanel(); }

/* ---------- escenario ---------- */
function medir(){
  const z = $('zona'), maxW = Math.max(60, z.clientWidth - 24), maxH = Math.max(60, z.clientHeight - 24);
  let w = maxW, h = w * T.alto / T.ancho; if(h > maxH){ h = maxH; w = h * T.ancho / T.alto; }
  esc.style.width = Math.round(w) + 'px'; esc.style.height = Math.round(h) + 'px';
}
function dibujar(){
  medir();
  if(ES_CIERRE){ videoCierre(); sincronizarCierre(); }
  const Ws = esc.clientWidth, Hs = esc.clientHeight, bs = Math.min(Ws, Hs);
  const fo = T.fondo;
  const conImg = fo.tipo === 'imagen' && (ES_ANIM ? (fo.fotos || []).length : fo.imagen);
  $('bgColor').style.background = fondoCSS(fo);
  if(ES_ANIM) fondoFotos();
  else {
    $('bgImg').style.backgroundImage = conImg ? `url("${urlFoto(fo.imagen, fo.efectos)}")` : '';
    $('bgImg').style.filter = conImg && fo.desenfoque > 0 ? `blur(${bs * fo.desenfoque / 200}px)` : '';
  }
  $('bgVelo').style.opacity = conImg ? fo.oscurecer / 100 : 0;
  if(verGuias) pintarGuias($('guias'), T.formato, T.ancho, T.alto); else $('guias').innerHTML = '';
  esc.querySelectorAll('.el').forEach(e => e.remove());
  T.cajas.forEach(c => {
    const d = document.createElement('div'); d.className = 'el' + (c.id === sel ? ' sel' : '') + (esEditable(c) ? ' editable' : ''); d.dataset.id = c.id; d.dataset.n = c.nombre;
    d.style.left = c.x + '%'; d.style.top = c.y + '%'; d.style.width = c.w + '%'; d.style.height = c.h + '%';
    d.style.padding = (c.margen * bs / 100) + 'px';
    d.style.borderRadius = (c.radio * bs / 100) + 'px';
    const especial = c.tipo === 'texto' && c.forma && c.forma !== 'rect' && c.forma !== 'linea';
    const mascara = c.tipo === 'imagen' && c.forma && !['rect', 'elipse', 'linea'].includes(c.forma);
    const elipseImg = c.tipo === 'imagen' && c.forma === 'elipse';
    d.style.background = !especial && !mascara && c.relleno_op > 0 ? rgba(c.relleno_color, c.relleno_op / 100) : 'transparent';
    d.style.border = !especial && !mascara && c.marco > 0 ? `${Math.max(1, c.marco * bs / 100)}px solid ${c.marco_color}` : 'none';
    if(mascara){
      d.insertAdjacentHTML('afterbegin', svgForma(Object.assign({}, c, {marco: 0}), bs) + clipForma('cp_' + c.id, c.forma));
      if(c.marco > 0){ d.insertAdjacentHTML('beforeend', svgForma(Object.assign({}, c, {relleno_op: 0}), bs)); d.lastElementChild.style.zIndex = 2; }
    }
    if(elipseImg) d.style.borderRadius = '50%';
    if(especial) d.insertAdjacentHTML('afterbegin', svgForma(c, bs));
    d.style.transform = c.giro ? `rotate(${c.giro}deg)` : '';
    const forma = c.relleno_op > 0 || c.marco > 0;
    d.style.opacity = c.opacidad / 100;
    d.style.filter = c.sombra ? `drop-shadow(${c.sombra_x*bs/100}px ${c.sombra_y*bs/100}px ${c.sombra_blur*bs/100}px ${rgba(c.sombra_color, c.sombra_op/100)})` : 'none';
    d.style.justifyContent = {arriba: 'flex-start', medio: 'center', abajo: 'flex-end'}[c.alin_v];
    esc.appendChild(d);
    if(c.tipo === 'imagen'){
      if(c.imagen){ d.style.overflow = 'hidden'; const im = new Image(); im.src = urlFoto(c.imagen, c.efectos); im.draggable = false;
        im.style.objectFit = c.ajuste === 'cubrir' ? 'cover' : 'contain';
        im.style.objectPosition = `${{izquierda:'left',centro:'center',derecha:'right'}[c.alin_h]} ${{arriba:'top',medio:'center',abajo:'bottom'}[c.alin_v]}`;
        if(mascara){ d.style.overflow = 'visible'; im.style.clipPath = `url(#cp_${c.id})`; im.style.position = 'relative'; im.style.zIndex = 1; }
        const ultimo = d.querySelector('svg.fm:last-of-type');
        if(mascara && c.marco > 0 && ultimo) d.insertBefore(im, ultimo); else d.appendChild(im); }
      else if(!forma) d.classList.add('vacia');
    } else {
      const tx = document.createElement('div'); tx.className = 'tx'; tx.textContent = textoCaja(c);
      if(ES_ANIM && c.anim.texto && c.anim.texto !== 'no') prepararRevelado(d, tx, c);
      if(!tx.textContent && !forma) d.classList.add('vacia');
      tx.style.fontFamily = `'FX_${c.fuente}', Arial, sans-serif`;
      tx.style.fontWeight = c.negrita ? '700' : '400'; tx.style.fontStyle = c.cursiva ? 'italic' : 'normal';
      tx.style.lineHeight = c.interlineado; tx.style.letterSpacing = c.espaciado + 'em'; tx.style.wordSpacing = (c.palabras || 0) + 'em';
      tx.style.color = c.color; tx.style.textAlign = {izquierda: 'left', centro: 'center', derecha: 'right'}[c.alin_h];
      d.appendChild(tx);
      const bordeCaja = c.marco > 0 ? Math.max(1, c.marco * bs / 100) : 0;
      const iw = d.clientWidth - 2 * (c.margen * bs / 100), ih = d.clientHeight - 2 * (c.margen * bs / 100);
      const ponerTam = s => { tx.style.fontSize = s + 'px'; tx.style.webkitTextStroke = c.borde > 0 ? `${2 * s * c.borde / 100}px ${c.borde_color}` : '0'; };
      const escala = Ws / T.ancho;   // px de pantalla por px reales
      if(c.auto){
        let lo = 4, hi = Math.max(4, Math.round(Math.min(T.ancho, T.alto) * c.tam / 100)), mejor = 4;
        while(lo <= hi){ const mid = (lo + hi) >> 1; ponerTam(mid * escala);
          if(tx.scrollHeight <= ih + 1 && tx.scrollWidth <= iw + 1){ mejor = mid; lo = mid + 1; } else hi = mid - 1; }
        ponerTam(mejor * escala);
      } else ponerTam(Math.max(4, Math.round(Math.min(T.ancho, T.alto) * c.tam / 100)) * escala);
    }
    arrastrable(d, c);
  });
  pintarCapas();
  aplicarTiempo();
  syncMarco();
}

function girable(rot, chip){
  rot.addEventListener('pointerdown', ev => {
    ev.preventDefault(); ev.stopPropagation();
    const c = T.cajas.find(x => x.id === sel), d = elSel(); if(!c || !d) return;
    antes();
    const r = d.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2;
    rot.setPointerCapture(ev.pointerId);
    chip.style.display = 'block'; _arrastrando = true; $('flota').style.display = 'none';
    const mover = e => {
      let a = Math.atan2(e.clientY - cy, e.clientX - cx) * 180 / Math.PI + 90;
      a = ((a + 180) % 360 + 360) % 360 - 180;
      const iman = Math.round(a / 15) * 15; if(Math.abs(a - iman) < 4) a = iman;
      c.giro = Math.round(a * 10) / 10;
      chip.textContent = c.giro + '°';
      if(ES_ANIM) aplicarTiempo(); else d.style.transform = c.giro ? `rotate(${c.giro}deg)` : '';
      syncMarco();
    };
    const fin = () => { rot.removeEventListener('pointermove', mover); rot.removeEventListener('pointerup', fin); rot.removeEventListener('pointercancel', fin);
      chip.style.display = 'none'; _arrastrando = false; despues(); dibujar(); pintarPanel(); };
    rot.addEventListener('pointermove', mover); rot.addEventListener('pointerup', fin); rot.addEventListener('pointercancel', fin);
  });
}
function arrastrable(d, c){
  d.addEventListener('pointerdown', ev => {
    ev.preventDefault(); ev.stopPropagation();
    if(sel !== c.id) elegir(c.id, false);
    moverCaja(ev, c, d, d);
  });
}
marco.addEventListener('pointerdown', ev => {
  if(ev.target.classList.contains('rot')) return;
  ev.preventDefault(); ev.stopPropagation();
  const c = T.cajas.find(x => x.id === sel), d = elSel(); if(c && d) moverCaja(ev, c, d, marco);
});
girable(marco.querySelector('.rot'), marco.querySelector('.chip-giro'));
function moverCaja(ev, c, d, cap){
  {
    antes();
    const Ws = esc.clientWidth, Hs = esc.clientHeight;
    const redim = ev.target.classList.contains('asa');
    const sx = ev.clientX, sy = ev.clientY, x0 = c.x, y0 = c.y, w0 = c.w, h0 = c.h;
    cap.setPointerCapture(ev.pointerId);
    _arrastrando = true; $('flota').style.display = 'none';
    const mover = e => {
      const dx = (e.clientX - sx) / Ws * 100, dy = (e.clientY - sy) / Hs * 100;
      let gv = null, gh = null;
      if(redim){
        c.w = r1(lim(w0 + dx, 1, 200)); c.h = r1(lim(h0 + dy, 1, 200));
        d.style.width = c.w + '%'; d.style.height = c.h + '%';
      } else {
        let nx = x0 + dx, ny = y0 + dy; const u = 1.2;
        for(const [pos, val] of [[nx, 0], [nx + c.w/2, 50], [nx + c.w, 100]]) if(Math.abs(pos - val) < u){ nx += val - pos; gv = val; break; }
        for(const [pos, val] of [[ny, 0], [ny + c.h/2, 50], [ny + c.h, 100]]) if(Math.abs(pos - val) < u){ ny += val - pos; gh = val; break; }
        c.x = r1(lim(nx, -100, 100)); c.y = r1(lim(ny, -100, 100));
        d.style.left = c.x + '%'; d.style.top = c.y + '%';
      }
      syncMarco();
      $('guiaV').style.display = gv === null ? 'none' : 'block'; $('guiaV').style.left = gv + '%';
      $('guiaH').style.display = gh === null ? 'none' : 'block'; $('guiaH').style.top = gh + '%';
    };
    const fin = () => {
      cap.removeEventListener('pointermove', mover); cap.removeEventListener('pointerup', fin); cap.removeEventListener('pointercancel', fin);
      _arrastrando = false;
      $('guiaV').style.display = $('guiaH').style.display = 'none'; despues(); dibujar(); pintarPanel();
    };
    cap.addEventListener('pointermove', mover); cap.addEventListener('pointerup', fin); cap.addEventListener('pointercancel', fin);
  }
}
esc.addEventListener('pointerdown', ev => { if(!ev.target.closest('.el') && !ev.target.closest('#marco')) elegir(null); });
$('zona').addEventListener('pointerdown', ev => { if(ev.target.id === 'zona' && sel) elegir(null); });

function elegir(id, redibujar = true){
  sel = id; esc.querySelectorAll('.el').forEach(e => e.classList.toggle('sel', e.dataset.id === id));
  pintarPanel(); if(redibujar) dibujar(); else syncMarco();
}
/* ---------- panel ---------- */
const opFuentes = () => FUENTES.map(f => [f.id, f.nombre]);
function campoHTML(d){
  const lab = d.l ? `<label>${d.l}${d.t === 'range' ? `: <b data-o="${d.k}"></b>${d.u || ''}` : ''}</label>` : '';
  switch(d.t){
    case 'range': return lab + `<input type="range" data-k="${d.k}" min="${d.min}" max="${d.max}" step="${d.step || 1}">`;
    case 'color': return lab + `<input type="color" data-k="${d.k}">`;
    case 'num':   return lab + `<input type="number" data-k="${d.k}" step="${d.step || 0.1}">`;
    case 'text':  return lab + `<input type="text" data-k="${d.k}" placeholder="${d.ph || ''}">`;
    case 'area':  return lab + `<textarea data-k="${d.k}" rows="2" placeholder="${d.ph || ''}"></textarea>`;
    case 'check': return `<label class="check"><input type="checkbox" data-k="${d.k}"> ${d.l2}</label>`;
    case 'select':return lab + `<select data-k="${d.k}">${d.o.map(([v, n]) => `<option value="${v}">${n}</option>`).join('')}</select>`;
  }
}
const fila = (...h) => `<div class="fila">${h.map(x => `<div>${x}</div>`).join('')}</div>`;
function segHTML(k, ops){ return `<div class="seg" data-seg="${k}">${ops.map(([v, n]) => `<button type="button" data-v="${v}">${n}</button>`).join('')}</div>`; }

function enlazar(pn, obj, reconstruir = []){
  pn.querySelectorAll('[data-k]').forEach(inp => {
    const k = inp.dataset.k;
    if(inp.type === 'checkbox') inp.checked = !!obj[k]; else inp.value = obj[k] ?? '';
    const out = pn.querySelector(`[data-o="${k}"]`); if(out) out.textContent = obj[k];
    const ev = (inp.type === 'checkbox' || inp.tagName === 'SELECT') ? 'change' : 'input';
    inp.addEventListener(ev, () => {
      antes();
      obj[k] = inp.type === 'checkbox' ? inp.checked : (inp.type === 'range' || inp.type === 'number') ? (parseFloat(inp.value) || 0) : inp.value;
      if(out) out.textContent = obj[k];
      despues();
      if(reconstruir.includes(k)) pintarPanel();
      if(k === 'nombre') pintarCapas();
      pedirDibujo();
    });
  });
  pn.querySelectorAll('[data-seg]').forEach(s => {
    const k = s.dataset.seg;
    s.querySelectorAll('button').forEach(b => { b.classList.toggle('on', String(obj[k]) === b.dataset.v);
      b.onclick = () => { antes(); obj[k] = b.dataset.v; despues(); pintarPanel(); dibujar(); }; });
  });
}

/* Iconos sobrios de línea (24×24, trazo del color del texto) */
const ICO = {
  texto: '<path d="M5 7V5h14v2M12 5v14M9 19h6"/>',
  imagen: '<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.6"/><path d="M21 16l-5-5-9 9"/>',
  forma: '<rect x="3" y="11" width="9" height="9" rx="1"/><circle cx="16" cy="8" r="5"/>',
  fondo: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 12l9-9M3 20L20 3M11 21l10-10"/>',
  efectos: '<path d="M10 3l1.6 4.4L16 9l-4.4 1.6L10 15l-1.6-4.4L4 9l4.4-1.6z"/><path d="M18 14l.8 2.2L21 17l-2.2.8L18 20l-.8-2.2L15 17l2.2-.8z"/>',
  cierre: '<path d="M5 21V4M5 4h12l-2.5 4L17 12H5"/>',
  prueba: '<rect x="3" y="6" width="13" height="12" rx="2"/><path d="M16 10l5-3v10l-5-3z"/>',
  estilos: '<path d="M4 20L16 8M14 6l4 4"/><path d="M19 3v3M17.5 4.5h3M7 4v2M6 5h2"/>',
  musica: '<path d="M9 18V5l11-2v13"/><circle cx="6" cy="18" r="3"/><circle cx="17" cy="16" r="3"/>',
  tiempo: '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
  capas: '<path d="M12 3l9 5-9 5-9-5z"/><path d="M3 13l9 5 9-5"/>',
  guias: '<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M9 3v18M15 3v18M3 9h18M3 15h18"/>',
  real: '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
  editar: '<path d="M4 20h4L19 9l-4-4L4 16z"/><path d="M13.5 6.5l4 4"/>',
  fuente: '<path d="M3 19L8 5h1.5l5 14M5 14h8"/><circle cx="18" cy="16" r="3"/><path d="M21 13v6"/>',
  tam: '<path d="M3 7V5h10v2M8 5v14M6 19h4M14 12v-1h7v1M17.5 11v8M16 19h3"/>',
  color: '<path d="M12 3s6 6.5 6 11a6 6 0 0 1-12 0c0-4.5 6-11 6-11z"/>',
  formato: '<path d="M4 6h16M7 10h10M4 14h16M7 18h10"/>',
  contorno: '<rect x="4" y="4" width="16" height="16" rx="3"/><path d="M9 9h6M12 9v7"/>',
  sombra: '<circle cx="10" cy="10" r="6"/><path d="M9.5 18.5A7 7 0 0 0 18.5 9.5"/>',
  caja: '<rect x="3" y="6" width="18" height="12" rx="2"/><path d="M7 10h10M7 14h6"/>',
  pos: '<path d="M12 3v18M3 12h18M12 3l-2.5 2.5M12 3l2.5 2.5M12 21l-2.5-2.5M12 21l2.5-2.5M3 12l2.5-2.5M3 12l2.5 2.5M21 12l-2.5-2.5M21 12l-2.5 2.5"/>',
  anim: '<circle cx="12" cy="12" r="9"/><path d="M10 8.5l5 3.5-5 3.5z"/>',
  relleno: '<path d="M5 11l6.5-6.5L18 11l-6.5 6.5z"/><path d="M19.5 15s2 2.2 2 3.4a2 2 0 0 1-4 0c0-1.2 2-3.4 2-3.4z"/>',
  marco: '<rect x="3" y="3" width="18" height="18" rx="2"/><rect x="8" y="8" width="8" height="8" rx="1"/>',
  ajuste: '<path d="M6 2v14a2 2 0 0 0 2 2h14"/><path d="M2 6h14a2 2 0 0 1 2 2v14"/>',
  opac: '<circle cx="12" cy="12" r="9"/><path d="M12 3a9 9 0 0 1 0 18z" fill="currentColor"/>',
  mascara: '<circle cx="12" cy="12" r="9"/><path d="M12 7l4.5 8h-9z"/>',
  volver: '<path d="M15 18l-6-6 6-6"/>',
  deshacer: '<path d="M9 14L4 9l5-5"/><path d="M4 9h10.5a5.5 5.5 0 0 1 0 11H11"/>',
  rehacer: '<path d="M15 14l5-5-5-5"/><path d="M20 9H9.5a5.5 5.5 0 0 0 0 11H13"/>',
  guardar: '<path d="M5 3h11l3 3v15H5z"/><path d="M8 3v5h7V3M8 21v-7h8v7"/>',
  ok: '<path d="M5 12l5 5L20 7"/>',
  duplicar: '<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M16 8V6a2 2 0 0 0-2-2H6a2 2 0 0 0-2 2v8a2 2 0 0 0 2 2h2"/>',
  subir: '<path d="M12 19V5M6 11l6-6 6 6"/>',
  bajar: '<path d="M12 5v14M6 13l6 6 6-6"/>',
  borrar: '<path d="M4 7h16M10 11v6M14 11v6M5 7l1 13h12l1-13M9 7V4h6v3"/>',
  cerrar: '<path d="M6 6l12 12M18 6L6 18"/>',
  pistas: '<path d="M4 6h10M4 12h16M4 18h7"/><circle cx="17" cy="6" r="2"/><circle cx="14" cy="18" r="2"/>',
  candado: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 8 0v4"/>',
  abierto: '<rect x="5" y="11" width="14" height="10" rx="2"/><path d="M8 11V7a4 4 0 0 1 7.5-2"/><path d="M12 15v2"/>',
};
const ico = (n, cl = '') => `<svg class="ico ${cl}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${ICO[n] || ''}</svg>`;
/* Dibujo pequeño de una forma (para elegir formas y máscaras) */
function miniForma(f){
  const partes = f === 'rect' ? [{p: [[8, 18], [92, 18], [92, 82], [8, 82]]}] : f === 'linea' ? [{p: [[5, 50], [95, 50]]}] : partesForma(f);
  return `<svg class="ico" viewBox="-6 -6 112 112" fill="none" stroke="currentColor" stroke-width="7" stroke-linejoin="round" aria-hidden="true">` +
    partes.map(q => q.e ? `<ellipse cx="${(q.e[0] + q.e[2]) / 2}" cy="${(q.e[1] + q.e[3]) / 2}" rx="${(q.e[2] - q.e[0]) / 2}" ry="${(q.e[3] - q.e[1]) / 2}"/>`
                          : `<polyline points="${q.p.concat(q.p.length > 2 ? [q.p[0]] : []).map(x => x.join(',')).join(' ')}"/>`).join('') + `</svg>`;
}
/* ================= HERRAMIENTAS (barra de abajo) Y HOJA DE AJUSTES ================= */
let herr = null, _ctxBarra = '', _herrHoja = null;
const esFormaCaja = c => c.tipo === 'texto' && ((c.forma && c.forma !== 'rect') || (c.relleno_op > 0 && c.campo === 'fijo' && !(c.texto || '').trim()));
function contexto(){ const c = T.cajas.find(x => x.id === sel); return !c ? 'fondo' : c.tipo === 'imagen' ? 'imagen' : esFormaCaja(c) ? 'forma' : 'texto'; }
function listaHerr(ctx){
  const anim = ES_ANIM ? [['anim', 'anim', 'Animación']] : [];
  if(ctx === 'fondo') return [['+texto', 'texto', 'Texto'], ['+imagen', 'imagen', 'Imagen'], ['formas', 'forma', 'Forma'], '|', ['fondo', 'fondo', 'Fondo'],
    ...(T.fondo.tipo === 'imagen' ? [['fxfondo', 'efectos', 'Efectos']] : []),
    ...(ES_CIERRE ? [['cierre', 'cierre', 'Cierre']] : []), ...(ES_PORTADA ? [['prueba', 'prueba', 'Prueba']] : []),
    ...(ES_ANIM ? [['estilos', 'estilos', 'Estilos'], ['musica', 'musica', 'Música'], ['tiempo', 'tiempo', 'Tiempo']] : []),
    '|', ['capas', 'capas', 'Capas'], ['guias', 'guias', 'Guías'], ['real', 'real', 'Ver real']];
  if(ctx === 'texto') return [['texto', 'editar', 'Texto'], ['fuente', 'fuente', 'Fuente'], ['tam', 'tam', 'Tamaño'], ['color', 'color', 'Color'], ['formato', 'formato', 'Formato'],
    ['borde', 'contorno', 'Contorno'], ['sombra', 'sombra', 'Sombra'], ['caja', 'caja', 'Caja'], ['pos', 'pos', 'Posición'], ...anim];
  if(ctx === 'forma') return [['forma', 'forma', 'Forma'], ['relleno', 'relleno', 'Relleno'], ['marco', 'marco', 'Contorno'], ['sombra', 'sombra', 'Sombra'], ['pos', 'pos', 'Posición'],
    ...anim, '|', ['texto', 'editar', 'Texto dentro'], ['fuente', 'fuente', 'Fuente'], ['tam', 'tam', 'Tamaño'], ['color', 'color', 'Color texto'], ['formato', 'formato', 'Formato']];
  return [['imagen', 'imagen', 'Imagen'], ['mascara', 'mascara', 'Máscara'], ['ajuste', 'ajuste', 'Ajuste'], ['efectos', 'efectos', 'Efectos'], ['opac', 'opac', 'Opacidad'],
    ['marco', 'marco', 'Contorno'], ['sombra', 'sombra', 'Sombra'], ['pos', 'pos', 'Posición'], ...anim];
}
const esEditable = c => c.tipo === 'imagen' ? c.editable !== false : c.campo !== 'fijo';
const ACCIONES = {'+texto': () => anadir('texto'), '+imagen': () => anadir('imagen'), guias: () => { alternarGuias(); pintarBarra(); }, real: () => verReal(),
  editable: () => { const c = T.cajas.find(x => x.id === sel); if(!c) return; antes();
    if(c.tipo === 'imagen') c.editable = c.editable === false;
    else if(c.campo === 'fijo'){ c.campo = 'texto'; if(!c.nombre || /^(Texto|Forma)$/.test(c.nombre)) c.nombre = 'Campo'; }
    else c.campo = 'fijo';
    despues(); pintarPanel(); dibujar();
    avisar(esEditable(c) ? '✏️ Se podrá cambiar al usar' : '🔒 Fija: no se cambia al usar'); }};
function abrir(id){
  if(ACCIONES[id]) return ACCIONES[id]();
  herr = herr === id ? null : id; pintarPanel();
}
function cerrarHoja(){ herr = null; pintarPanel(); }
function pintarPanel(){ pintarBarra(); pintarHoja(); }
function pintarBarra(){
  const b = $('barra'), ctx = contexto(), x = ctx === _ctxBarra ? b.scrollLeft : 0;
  const cs = T.cajas.find(x => x.id === sel);
  const lista = listaHerr(ctx); if(cs) lista.unshift(esEditable(cs) ? ['editable', 'abierto', 'Editable'] : ['editable', 'candado', 'Fija'], '|');
  b.innerHTML = lista.map(h => h === '|' ? '<span class="sep"></span>' :
    `<button type="button" data-h="${h[0]}" class="${herr === h[0] || (h[0] === 'guias' && verGuias) || (h[0] === 'editable' && esEditable(cs)) ? 'on' : ''}">${ico(h[1])}<span>${h[2]}</span></button>`).join('');
  b.querySelectorAll('[data-h]').forEach(x => x.onclick = () => abrir(x.dataset.h));
  b.scrollLeft = x; _ctxBarra = ctx;
}
function pintarHoja(){
  const pn = $('panel'), hoja = $('hoja'), c = T.cajas.find(x => x.id === sel);
  const def = listaHerr(contexto()).find(x => x !== '|' && x[0] === herr);
  if(!herr || !def || !HOJAS[herr]){ herr = null; _herrHoja = null; hoja.classList.remove('abierta'); pn.innerHTML = ''; return; }
  const mismo = _herrHoja === herr + (c ? c.id : ''), sc = pn.scrollTop;
  hoja.classList.add('abierta'); $('hojaTit').innerHTML = ico(def[1]) + def[2];
  HOJAS[herr](pn, c);
  pn.querySelectorAll('[data-tg]').forEach(b => { const k = b.dataset.tg; b.classList.toggle('on', !!c[k]);
    b.onclick = () => { antes(); c[k] = !c[k]; despues(); pintarPanel(); dibujar(); }; });
  pn.scrollTop = mismo ? sc : 0; _herrHoja = herr + (c ? c.id : '');
}

/* --- menú flotante sobre la caja elegida --- */
function syncFlota(){
  const f = $('flota'), d = elSel();
  if(!d || _arrastrando){ f.style.display = 'none'; return; }
  f.style.display = 'flex';
  const z = $('zona').getBoundingClientRect(), r = marco.getBoundingClientRect(), fw = f.offsetWidth, fh = f.offsetHeight;
  let top = r.top - z.top - fh - 48;
  if(top < 4) top = r.bottom - z.top + 16;
  if(top + fh > z.height - 4) top = Math.max(4, Math.min(z.height - fh - 4, r.top - z.top + 8));
  const left = Math.min(z.width - fw - 6, Math.max(6, r.left - z.left + r.width / 2 - fw / 2));
  f.style.left = left + 'px'; f.style.top = top + 'px';
}
let _arrastrando = false;
function duplicarSel(){ const c = T.cajas.find(x => x.id === sel); if(!c) return; antes(); const n = JSON.parse(JSON.stringify(c)); n.id = nid(); n.y = r1(n.y + 3); n.x = r1(n.x + 3);
  T.cajas.push(n); despues(); elegir(n.id); avisar('Caja duplicada'); }
function borrarSel(){ const c = T.cajas.find(x => x.id === sel); if(!c) return; antes(); T.cajas = T.cajas.filter(x => x.id !== c.id); despues(); elegir(null); avisar('Caja borrada (↶ para deshacer)'); }
function capaSel(dir){ const c = T.cajas.find(x => x.id === sel); if(!c) return; antes(); const i = T.cajas.indexOf(c); T.cajas.splice(i, 1);
  const n = {frente: T.cajas.length, fondo: 0, subir: Math.min(T.cajas.length, i + 1), bajar: Math.max(0, i - 1)}[dir];
  T.cajas.splice(n, 0, c); despues(); dibujar(); pintarCapas();
  avisar({frente: 'Al frente', fondo: 'Al fondo', subir: 'Una capa arriba', bajar: 'Una capa abajo'}[dir]); }

/* --- piezas reutilizables de las hojas --- */
const OPS_FORMA_TXT = [['rect', 'Rectángulo'], ['elipse', 'Círculo'], ['linea', 'Línea'], ['triangulo', 'Triángulo'], ['rombo', 'Rombo'],
  ['hexagono', 'Hexágono'], ['estrella', 'Estrella'], ['corazon', 'Corazón'], ['flecha', 'Flecha'], ['bocadillo', 'Bocadillo']];
const OPS_MASCARA = OPS_FORMA_TXT.filter(([k]) => k !== 'linea');
const rejillaFormas = (ops, actual) => `<div class="rejilla">` + ops.map(([k, n]) =>
  `<button type="button" data-f="${k}" class="${actual === k ? 'on' : ''}">${miniForma(k)}${n}</button>`).join('') + `</div>`;
const capasHTML = () => `<label>Capa</label><div class="acciones" style="margin-top:0">
  <button class="btn mini borde" type="button" data-capa="frente">⤒ Al frente</button><button class="btn mini borde" type="button" data-capa="subir">↑ Subir</button>
  <button class="btn mini borde" type="button" data-capa="bajar">↓ Bajar</button><button class="btn mini borde" type="button" data-capa="fondo">⤓ Al fondo</button></div>`;
function enlazarCapas(pn){ pn.querySelectorAll('[data-capa]').forEach(b => b.onclick = () => capaSel(b.dataset.capa)); }

const HOJAS = {
  /* ---------- caja de texto ---------- */
  texto(pn, c){
    let h = campoHTML({k: 'campo', l: '¿Qué es esta caja?', t: 'select', o: [['fijo', '🔤 Texto fijo (siempre igual)'], ['texto', '✏️ Campo a rellenar al usar'], ['fecha', '📅 Fecha a rellenar'], ['hora', '🕘 Hora a rellenar']]});
    if(c.campo === 'fecha') h += campoHTML({k: 'fmt_fecha', l: 'Cómo se escribe la fecha', t: 'select', o: [['largo', 'Sábado 12 de diciembre'], ['corto', 'Sáb 12 dic'], ['numerico', '12/12/2026']]}) +
      campoHTML({k: 'texto', l: 'Fecha de ejemplo (AAAA-MM-DD, opcional)', t: 'text', ph: '2026-12-12'});
    else if(c.campo === 'hora') h += campoHTML({k: 'texto', l: 'Hora de ejemplo (opcional)', t: 'text', ph: '21:00'});
    else h += campoHTML({k: 'texto', l: c.campo === 'fijo' ? 'Texto' : 'Texto de ejemplo / por defecto', t: 'area'});
    if(c.campo !== 'fijo') h += campoHTML({k: 'nombre', l: 'Nombre del campo (así aparece al rellenar)', t: 'text'});
    pn.innerHTML = h; enlazar(pn, c, ['campo']);
    pn.querySelector('[data-k="campo"]').addEventListener('change', () => pintarBarra());
  },
  fuente(pn, c){
    pn.innerHTML = `<div class="estilos" style="margin-top:4px"><button type="button" data-tg="negrita" style="font-weight:800">B</button><button type="button" data-tg="cursiva" style="font-style:italic;font-family:serif">I</button><button type="button" data-tg="mayus">AA</button></div>
      <div class="fuentes">` + FUENTES.map(f => `<button type="button" data-fu="${f.id}" class="${c.fuente === f.id ? 'on' : ''}" style="font-family:'FX_${f.id}',Arial">${f.nombre}</button>`).join('') + `</div>
      <p class="nota">Puedes subir más fuentes en el menú <b>Fuentes</b>.</p>`;
    pn.querySelectorAll('[data-fu]').forEach(b => b.onclick = () => { antes(); c.fuente = b.dataset.fu; despues(); pintarHoja(); dibujar(); });
  },
  tam(pn, c){
    pn.innerHTML = campoHTML({k: 'tam', l: c.auto ? 'Tamaño máximo' : 'Tamaño', t: 'range', min: 0.5, max: 40, step: 0.25}) +
      campoHTML({k: 'auto', t: 'check', l2: 'Ajustar el texto a la caja (crece o encoge según lo largo que sea)'});
    enlazar(pn, c, ['auto']);
  },
  color(pn, c){
    pn.innerHTML = fila(campoHTML({k: 'color', l: 'Color del texto', t: 'color'}), campoHTML({k: 'opacidad', l: 'Opacidad', t: 'range', min: 0, max: 100, u: '%'}));
    enlazar(pn, c);
  },
  formato(pn, c){
    pn.innerHTML = `<label>Alineación</label>` + segHTML('alin_h', [['izquierda', '⬅ Izq.'], ['centro', '↔ Centro'], ['derecha', '➡ Der.']]) +
      `<div style="height:6px"></div>` + segHTML('alin_v', [['arriba', '⬆ Arriba'], ['medio', '↕ Medio'], ['abajo', '⬇ Abajo']]) +
      campoHTML({k: 'interlineado', l: 'Interlineado', t: 'range', min: 0.6, max: 2.5, step: 0.05}) +
      campoHTML({k: 'espaciado', l: 'Espacio entre letras', t: 'range', min: -0.1, max: 0.6, step: 0.01, u: ' em'}) +
      campoHTML({k: 'palabras', l: 'Espacio entre palabras', t: 'range', min: -0.4, max: 1.5, step: 0.02, u: ' em'});
    enlazar(pn, c);
  },
  borde(pn, c){
    pn.innerHTML = fila(campoHTML({k: 'borde', l: 'Grosor del contorno', t: 'range', min: 0, max: 25, step: 0.5}), campoHTML({k: 'borde_color', l: 'Color', t: 'color'}));
    enlazar(pn, c);
  },
  sombra(pn, c){
    let h = campoHTML({k: 'sombra', t: 'check', l2: 'Con sombra'});
    if(c.sombra) h += fila(campoHTML({k: 'sombra_color', l: 'Color', t: 'color'}), campoHTML({k: 'sombra_op', l: 'Intensidad', t: 'range', min: 0, max: 100, u: '%'})) +
      fila(campoHTML({k: 'sombra_x', l: 'Desplaz. X', t: 'range', min: -3, max: 3, step: 0.1}), campoHTML({k: 'sombra_y', l: 'Desplaz. Y', t: 'range', min: -3, max: 3, step: 0.1})) +
      campoHTML({k: 'sombra_blur', l: 'Difuminado', t: 'range', min: 0, max: 5, step: 0.1});
    pn.innerHTML = h; enlazar(pn, c, ['sombra']);
  },
  caja(pn, c){
    pn.innerHTML = `<label>Forma de la caja</label>` + rejillaFormas(OPS_FORMA_TXT, c.forma || 'rect') +
      `<div class="bloque"><b>Fondo de la caja</b>` + fila(campoHTML({k: 'relleno_color', l: 'Color', t: 'color'}), campoHTML({k: 'relleno_op', l: 'Opacidad', t: 'range', min: 0, max: 100, u: '%'})) + `</div>` +
      `<div class="bloque"><b>Marco de la caja</b>` + fila(campoHTML({k: 'marco', l: 'Grosor', t: 'range', min: 0, max: 5, step: 0.1}), campoHTML({k: 'marco_color', l: 'Color', t: 'color'})) + `</div>` +
      fila(campoHTML({k: 'radio', l: 'Esquinas redondas', t: 'range', min: 0, max: 15, step: 0.25}), campoHTML({k: 'margen', l: 'Margen interior', t: 'range', min: 0, max: 10, step: 0.25}));
    enlazar(pn, c); enlazarFormas(pn, c);
  },
  /* ---------- forma ---------- */
  forma(pn, c){
    pn.innerHTML = rejillaFormas(OPS_FORMA_TXT, c.forma || 'rect') +
      `<p class="nota">Tócala en el lienzo para moverla; con el tirador ⟳ la giras y con el punto azul cambias su tamaño.</p>`;
    enlazarFormas(pn, c);
  },
  relleno(pn, c){
    pn.innerHTML = fila(campoHTML({k: 'relleno_color', l: 'Color de relleno', t: 'color'}), campoHTML({k: 'relleno_op', l: 'Opacidad', t: 'range', min: 0, max: 100, u: '%'})) +
      ((c.forma || 'rect') === 'rect' ? campoHTML({k: 'radio', l: 'Esquinas redondas', t: 'range', min: 0, max: 15, step: 0.25}) : '');
    enlazar(pn, c);
  },
  marco(pn, c){
    let h = fila(campoHTML({k: 'marco', l: 'Grosor', t: 'range', min: 0, max: 5, step: 0.1}), campoHTML({k: 'marco_color', l: 'Color', t: 'color'}));
    if((c.forma || 'rect') === 'rect') h += campoHTML({k: 'radio', l: 'Esquinas redondas', t: 'range', min: 0, max: 15, step: 0.25});
    if(c.tipo === 'imagen') h += `<div class="bloque"><b>Fondo detrás de la imagen</b>` +
      fila(campoHTML({k: 'relleno_color', l: 'Color', t: 'color'}), campoHTML({k: 'relleno_op', l: 'Opacidad', t: 'range', min: 0, max: 100, u: '%'})) +
      campoHTML({k: 'margen', l: 'Margen interior', t: 'range', min: 0, max: 10, step: 0.25}) + `</div>`;
    pn.innerHTML = h; enlazar(pn, c);
  },
  /* ---------- imagen ---------- */
  imagen(pn, c){
    pn.innerHTML = (c.imagen ? `<div class="miniImg"><img src="${urlFoto(c.imagen, c.efectos)}" alt=""></div>` : '') +
      `<label>${c.imagen ? 'Cambiar la imagen' : 'Elegir imagen'} (PNG transparente es lo ideal para logos)</label><input type="file" accept="image/*" id="subirImg">` +
      campoHTML({k: 'nombre', l: 'Nombre (así aparece al usar y en los datos guardados)', t: 'text'}) +
      campoHTML({k: 'editable', t: 'check', l2: 'Se puede cambiar la foto al usar la plantilla'});
    enlazar(pn, c, ['editable']);
    $('subirImg').onchange = async e => { const r = await subir(e.target.files[0]); if(r){ antes(); c.imagen = r; despues(); dibujar(); pintarHoja(); } };
  },
  ajuste(pn, c){
    pn.innerHTML = `<label>Cómo encaja</label>` + segHTML('ajuste', [['contener', 'Entera'], ['cubrir', 'Rellenar caja']]) +
      `<label>Colocación dentro de la caja</label>` + segHTML('alin_h', [['izquierda', '⬅'], ['centro', '↔'], ['derecha', '➡']]) +
      `<div style="height:6px"></div>` + segHTML('alin_v', [['arriba', '⬆'], ['medio', '↕'], ['abajo', '⬇']]);
    enlazar(pn, c);
  },
  mascara(pn, c){
    pn.innerHTML = `<p class="nota" style="margin-top:0">La foto se ve dentro de la forma que elijas. Para que la llene entera, en <b>Ajuste</b> usa «Rellenar caja». Con <b>Contorno</b> le pones borde.</p>` +
      rejillaFormas(OPS_MASCARA, c.forma || 'rect') +
      `<p class="nota">Para un círculo perfecto, haz la caja igual de ancha que de alta (o usa el botón de abajo).</p>
       <div class="acciones"><button class="btn mini borde" type="button" id="cuadrar">Hacer la caja cuadrada</button></div>`;
    pn.querySelectorAll('[data-f]').forEach(b => b.onclick = () => { antes(); c.forma = b.dataset.f; if(c.forma !== 'rect') c.ajuste = 'cubrir';
      despues(); dibujar(); pintarHoja(); });
    $('cuadrar').onclick = () => { antes(); const lado = Math.min(c.w * T.ancho, c.h * T.alto);
      const cx = c.x + c.w / 2, cy = c.y + c.h / 2; c.w = r1(lado / T.ancho * 100); c.h = r1(lado / T.alto * 100);
      c.x = r1(cx - c.w / 2); c.y = r1(cy - c.h / 2); despues(); dibujar(); };
  },
  efectos(pn, c){
    if(!c.imagen){ pn.innerHTML = `<p class="nota">Primero elige una imagen (botón 🖼️ Imagen).</p>`; return; }
    pn.innerHTML = efectosHTML(c).replace('<div class="bloque">', '<div>').replace('<b>✨ Efectos de la foto</b>', ''); enlazarEfectos(pn, c);
  },
  opac(pn, c){ pn.innerHTML = campoHTML({k: 'opacidad', l: 'Opacidad', t: 'range', min: 0, max: 100, u: '%'}); enlazar(pn, c); },
  /* ---------- común a las cajas ---------- */
  pos(pn, c){
    pn.innerHTML = `<label>Colocar en el lienzo</label><div class="pos9">${[0,1,2].map(r => [0,1,2].map(col => `<button type="button" data-p="${col},${r}">${['↖','↑','↗','←','•','→','↙','↓','↘'][r*3+col]}</button>`).join('')).join('')}</div>` +
      `<p class="nota">Deja un margen del 5% con el borde.</p>` +
      fila(campoHTML({k: 'x', l: 'X (%)', t: 'num'}), campoHTML({k: 'y', l: 'Y (%)', t: 'num'})) +
      fila(campoHTML({k: 'w', l: 'Ancho (%)', t: 'num'}), campoHTML({k: 'h', l: 'Alto (%)', t: 'num'})) +
      campoHTML({k: 'giro', l: 'Giro', t: 'range', min: -180, max: 180, step: 1, u: '°'}) +
      `<div class="acciones" style="margin-top:6px"><button class="btn mini borde" type="button" data-g="-15">↺ −15°</button>
       <button class="btn mini borde" type="button" data-g="0">Recto</button><button class="btn mini borde" type="button" data-g="15">↻ +15°</button></div>` + capasHTML();
    enlazar(pn, c); enlazarCapas(pn);
    pn.querySelectorAll('[data-g]').forEach(b => b.onclick = () => { antes(); const g = +b.dataset.g;
      c.giro = g === 0 ? 0 : ((Math.round((c.giro || 0) + g) + 180) % 360 + 360) % 360 - 180; despues(); pintarHoja(); dibujar(); });
    pn.querySelectorAll('[data-p]').forEach(b => b.onclick = () => { antes(); const [i, j] = b.dataset.p.split(',').map(Number);
      c.x = r1([5, 50 - c.w/2, 95 - c.w][i]); c.y = r1([5, 50 - c.h/2, 95 - c.h][j]); despues(); dibujar(); pintarHoja(); });
  },
  anim(pn, c){
    const a = c.anim, dur = +T.duracion, img = c.tipo === 'imagen';
    const ops = [['ninguna', 'Ninguno'], ['fundido', 'Fundido'], ['deslizar_izq', '⬅ Deslizar (izquierda)'], ['deslizar_der', '➡ Deslizar (derecha)'],
                 ['deslizar_arriba', '⬆ Deslizar (arriba)'], ['deslizar_abajo', '⬇ Deslizar (abajo)'], ['zoom', '🔍 Zoom'], ['pop', '💥 Pop con rebote'], ['barrido', '▶ Barrido']];
    let h = fila(campoHTML({k: 'entra', l: 'Entra en el segundo', t: 'num', step: 0.1}), `<label>Sale en el segundo</label>
      <div style="display:flex;gap:6px;align-items:center"><input type="number" data-k="sale" step="0.1" ${a.sale >= dur ? 'disabled placeholder="al final"' : ''}></div>`);
    h += `<label class="check"><input type="checkbox" id="hastaFinal" ${a.sale >= dur ? 'checked' : ''}> Se queda hasta el final</label>`;
    h += `<div class="acciones"><button class="btn mini borde" type="button" id="entraAqui">⏱ Que entre en ${tiempo.toFixed(1).replace('.', ',')} s</button>
      <button class="btn mini claro" type="button" id="verCaja">▶ Ver su entrada</button></div>`;
    h += `<div class="bloque"><b>Entrada</b>` + fila(campoHTML({k: 'ent', l: 'Efecto', t: 'select', o: ops}), campoHTML({k: 'ent_dur', l: 'Duración (s)', t: 'num', step: 0.1})) + `</div>`;
    if(a.sale < dur) h += `<div class="bloque"><b>Salida</b>` + fila(campoHTML({k: 'sal', l: 'Efecto', t: 'select', o: ops}), campoHTML({k: 'sal_dur', l: 'Duración (s)', t: 'num', step: 0.1})) + `</div>`;
    h += `<div class="bloque"><b>Mientras está</b>` + campoHTML({k: 'durante', l: '', t: 'select', o: [['nada', 'Quieta'], ['latido', '💓 Latido suave'], ['flotar', '🎈 Flotar'], ['zoom_lento', '🔎 Zoom lento']]}) + `</div>`;
    if(!img) h += `<div class="bloque"><b>Texto animado</b>` + fila(campoHTML({k: 'texto', l: '', t: 'select',
        o: [['no', 'Aparece entero'], ['maquina', '⌨️ Máquina de escribir'], ['palabras', '💬 Palabra a palabra']]}),
        a.texto && a.texto !== 'no' ? campoHTML({k: 'texto_dur', l: 'Tarda (s)', t: 'num', step: 0.1}) : '<div></div>') + `</div>`;
    pn.innerHTML = h;
    enlazar(pn, a, ['texto']);
    if(a.sale >= dur) pn.querySelector('[data-k="sale"]').value = '';
    const hf = $('hastaFinal');
    hf.onchange = () => { antes(); a.sale = hf.checked ? 999 : Math.max(a.entra + 1, Math.min(dur - 0.5, a.entra + 3));
      if(!hf.checked && a.sal === 'ninguna') a.sal = 'fundido'; despues(); pintarHoja(); dibujar(); };
    $('entraAqui').onclick = () => { antes(); a.entra = Math.round(tiempo * 10) / 10; despues(); pintarHoja(); dibujar(); };
    $('verCaja').onclick = () => { parar(); tiempo = Math.max(0, a.entra - 0.3); reproducir(); };
  },
  /* ---------- sin nada elegido ---------- */
  formas(pn){
    pn.innerHTML = rejillaFormas(OPS_FORMA_TXT, '') + `<p class="nota">Después puedes cambiarle el color, el contorno, el giro y escribir texto dentro.</p>`;
    pn.querySelectorAll('[data-f]').forEach(b => b.onclick = () => anadir('forma', b.dataset.f));
  },
  fondo(pn){ panelFondo(pn); },
  fxfondo(pn){
    pn.innerHTML = efectosHTML(T.fondo).replace('<div class="bloque">', '<div>').replace('<b>✨ Efectos de la foto</b>', '') + (ES_ANIM && (T.fondo.fotos || []).length > 1 ? '<p class="nota">Se aplican a todas las fotos del fondo.</p>' : '');
    enlazarEfectos(pn, T.fondo);
  },
  cierre(pn){ panelCierre(pn); },
  prueba(pn){
    pn.innerHTML = `<p class="nota" style="margin-top:0"><b>En una portada el fondo es el vídeo.</b> Este fondo va <b>encima</b> del vídeo: déjalo en 0% de opacidad para verlo limpio, o súbelo un poco para oscurecerlo o teñirlo.</p>
      <label>Vídeo o foto de prueba (solo para ver cómo queda; no se guarda)</label><input type="file" accept="video/*,image/*" id="prueba">`;
    $('prueba').onchange = e => ponerPrueba(e.target.files[0]);
  },
  estilos(pn){
    pn.innerHTML = `<p class="nota" style="margin-top:0">Animan todas las cajas de golpe, de arriba abajo. Luego puedes retocar cada una en 🎬 Animación. Si no te gusta, ↶ deshacer.</p>` +
      Object.entries(ESTILOS).map(([k, e]) => `<button type="button" class="btn borde" data-estilo="${k}" style="width:100%;justify-content:flex-start;text-align:left;margin-top:8px;flex-direction:column;align-items:flex-start;gap:2px">
        <span>${e.n}</span><span class="nota" style="margin:0;font-weight:400">${e.d}</span></button>`).join('');
    pn.querySelectorAll('[data-estilo]').forEach(b => b.onclick = () => aplicarEstilo(b.dataset.estilo));
  },
  musica(pn){ panelMusica(pn); },
  tiempo(pn){
    pn.innerHTML = `<div class="fila"><div><label>Duración total (segundos, máx. 60)</label><input type="number" id="durT" min="1" max="60" step="0.5"></div></div>
      <label>Cuándo sale cada caja</label><p class="nota" style="margin-top:0">Toca el nombre para elegir la caja; toca o arrastra en una pista para ir a ese momento.</p>
      <div class="linea" id="linea"></div>`;
    const dT = $('durT'); dT.value = T.duracion;
    dT.onchange = () => { antes(); T.duracion = Math.min(60, Math.max(1, parseFloat(dT.value) || 8));
      $('barraT').max = T.duracion; tiempo = Math.min(tiempo, T.duracion); despues(); dibujar(); };
    pintarLinea();
  },
  capas(pn){
    pn.innerHTML = `<p class="nota" style="margin-top:0">La de arriba de la lista es la que queda delante. Toca una para elegirla.</p><div id="capas" class="listaCapas"></div>`;
    pintarCapas();
  },
};
function enlazarFormas(pn, c){
  pn.querySelectorAll('[data-f]').forEach(b => b.onclick = () => { antes(); c.forma = b.dataset.f;
    if(c.forma !== 'rect' && c.forma !== 'linea' && !(c.relleno_op > 0 || c.marco > 0)){ c.relleno_op = 100; }
    despues(); dibujar(); pintarPanel(); });
}
function pintarCapas(){
  const l = $('capas'); if(!l) return;
  const lista = [...T.cajas].reverse();
  l.innerHTML = lista.map((c, i) => `<div class="capa ${c.id === sel ? 'on' : ''}" data-id="${c.id}">
    <span class="nm">${c.tipo === 'imagen' ? '🖼️' : esFormaCaja(c) ? '⬛' : (c.campo === 'fijo' ? '🔤' : '✏️')} ${(c.nombre || 'Caja').replace(/</g, '&lt;')}</span>
    <button type="button" data-cu="${c.id}" ${i === 0 ? 'disabled' : ''}>↑</button><button type="button" data-cd="${c.id}" ${i === lista.length - 1 ? 'disabled' : ''}>↓</button></div>`).join('')
    || '<p class="nota">Todavía no hay cajas.</p>';
  l.querySelectorAll('.capa .nm').forEach(n => n.onclick = () => elegir(n.parentElement.dataset.id));
  const mover = (id, d) => { const i = T.cajas.findIndex(x => x.id === id), j = i + d; if(j < 0 || j >= T.cajas.length) return;
    antes(); [T.cajas[i], T.cajas[j]] = [T.cajas[j], T.cajas[i]]; despues(); dibujar(); pintarCapas(); };
  l.querySelectorAll('[data-cu]').forEach(b => b.onclick = () => mover(b.dataset.cu, 1));
  l.querySelectorAll('[data-cd]').forEach(b => b.onclick = () => mover(b.dataset.cd, -1));
}

function panelFondo(pn){
  const fo = T.fondo;
  let h = `<p class="nota" style="margin-top:0">Tamaño de la pieza: <b>${T.ancho}×${T.alto}</b>. Toca una caja del lienzo para editarla.</p>`;
  if(ES_ANIM) h += `<div class="bloque" style="margin-top:0">` + campoHTML({k: 'animar', t: 'check', l2: '<b>Animar el fondo</b>'}) +
    `<p class="nota" style="margin:2px 0 0">${fo.animar === false ? 'El fondo se queda quieto: solo se mueven las cajas. Si pones varias fotos, siguen pasando una tras otra, pero sin moverse.'
      : 'Las fotos se mueven (zoom o panorámica), el degradado puede girar y el grano o la película antigua se agitan.'}</p></div>`;
  h += `<label>Tipo de fondo</label>` + segHTML('tipo', [['color', 'Color'], ['degradado', 'Degradado'], ['imagen', 'Imagen']]);
  if(fo.tipo === 'degradado'){
    h += `<div class="fila3">${campoHTML({k: 'color', l: 'Color 1', t: 'color'})}${campoHTML({k: 'color2', l: 'Color 2', t: 'color'})}
      <div><label>Color 3</label>${fo.color3 ? `<input type="color" data-k="color3">` : `<button class="btn mini borde" type="button" id="c3" style="width:100%;height:42px">＋ Añadir</button>`}</div></div>`;
    if(fo.color3) h += `<div class="acciones" style="margin-top:6px"><button class="btn mini borde" type="button" id="q3">Quitar color 3</button></div>`;
    h += campoHTML({k: 'angulo', l: 'Dirección', t: 'range', min: 0, max: 360, step: 5, u: '°'}) +
      `<div class="seg" id="angulos">${[[180,'⬇'],[0,'⬆'],[90,'➡'],[270,'⬅'],[135,'↘'],[45,'↗']].map(([a,n]) => `<button type="button" data-a="${a}">${n}</button>`).join('')}</div>`;
  } else {
    h += campoHTML({k: 'color', l: fo.tipo === 'imagen' ? 'Color (se ve mientras no haya imagen)' : 'Color', t: 'color'});
  }
  if(ES_ANIM && fo.animar !== false && fo.tipo === 'degradado') h += campoHTML({k: 'mov', t: 'check', l2: 'Degradado en movimiento (va girando poco a poco)'});
  h += campoHTML({k: 'opacidad', l: 'Opacidad', t: 'range', min: 0, max: 100, u: '%'});
  h += `<p class="nota">Por debajo de 100% el fondo es transparente (útil para ponerlo encima de un vídeo).</p>`;
  if(fo.tipo === 'imagen' && ES_ANIM){
    fo.fotos = fo.fotos || [];
    h += `<div class="bloque"><b>📷 Fotos del fondo</b><p class="nota">Pon una sola o varias (hasta 8): se reparten la duración y pasan de una a otra con un fundido. Cada una con su movimiento.</p>
      <div class="fotosFondo">` + fo.fotos.map((f, i) => `<div class="fotoF"><img src="/recurso/${f.imagen}" alt="">
        <select data-fi="${i}" ${fo.animar === false ? 'disabled' : ''}>${MOVS_FOTO.map(([v, l]) => `<option value="${v}"${f.kb === v ? ' selected' : ''}>${l}</option>`).join('')}</select>
        ${i > 0 ? `<button class="btn mini borde" type="button" data-fs="${i}" title="Subir">▲</button>` : ''}
        <button class="btn mini borde" type="button" data-fq="${i}" title="Quitar">✕</button></div>`).join('') + `</div>
      ${fo.fotos.length < 8 ? `<label>＋ Añadir fotos</label><input type="file" accept="image/*" multiple id="subirFotos">` : ''}
      ${fo.fotos.length > 1 ? `<button class="btn mini borde" type="button" id="todasAuto">🔀 Todas en automático variado</button>` : ''}</div>`;
    if(fo.fotos.length) h += (fo.animar === false ? '' : campoHTML({k: 'intensidad', l: 'Fuerza del movimiento', t: 'select', o: [['suave', 'Suave'], ['medio', 'Media'], ['marcado', 'Marcada']]})) +
      campoHTML({k: 'oscurecer', l: 'Oscurecer', t: 'range', min: 0, max: 95, u: '%'}) + campoHTML({k: 'desenfoque', l: 'Desenfocar', t: 'range', min: 0, max: 20, step: 0.5});
  } else if(fo.tipo === 'imagen'){
    h += `<label>Imagen de fondo</label><input type="file" accept="image/*" id="subirFondo">`;
    if(fo.imagen) h += `<div class="acciones"><span class="chip">Imagen puesta</span><button class="btn mini borde" type="button" id="quitarFondo">Quitar imagen</button></div>` +
      campoHTML({k: 'oscurecer', l: 'Oscurecer', t: 'range', min: 0, max: 95, u: '%'}) + campoHTML({k: 'desenfoque', l: 'Desenfocar', t: 'range', min: 0, max: 20, step: 0.5});
  }
  if(fo.tipo === 'imagen') h += `<p class="nota">Los efectos de la foto (cómic, película…) están en el botón ✨ Efectos de abajo.</p>`;
  pn.innerHTML = h;
  enlazar(pn, fo, ['animar']);
  pn.querySelectorAll('[data-a]').forEach(b => b.onclick = () => { antes(); fo.angulo = +b.dataset.a; despues(); pintarPanel(); dibujar(); });
  const c3 = $('c3'); if(c3) c3.onclick = () => { antes(); fo.color3 = '#FFD400'; despues(); pintarPanel(); dibujar(); };
  const q3 = $('q3'); if(q3) q3.onclick = () => { antes(); fo.color3 = ''; despues(); pintarPanel(); dibujar(); };
  const sincF = () => { fo.imagen = fo.fotos.length ? fo.fotos[0].imagen : ''; fo.kenburns = fo.fotos.length ? fo.fotos[0].kb : 'no'; };
  const sfs = $('subirFotos'); if(sfs) sfs.onchange = async e => {
    const lista = [...e.target.files].slice(0, 8 - fo.fotos.length), nuevas = [];
    for(const f of lista){ const r = await subir(f); if(r) nuevas.push({imagen: r, kb: 'auto'}); }
    if(!nuevas.length) return;
    antes(); fo.fotos.push(...nuevas); sincF(); despues(); dibujar(); pintarPanel(); };
  pn.querySelectorAll('[data-fi]').forEach(x => x.onchange = () => { antes(); fo.fotos[+x.dataset.fi].kb = x.value; sincF(); despues(); dibujar(); });
  pn.querySelectorAll('[data-fq]').forEach(x => x.onclick = () => { antes(); fo.fotos.splice(+x.dataset.fq, 1); sincF(); despues(); dibujar(); pintarPanel(); });
  pn.querySelectorAll('[data-fs]').forEach(x => x.onclick = () => { const i = +x.dataset.fs; antes();
    [fo.fotos[i - 1], fo.fotos[i]] = [fo.fotos[i], fo.fotos[i - 1]]; sincF(); despues(); dibujar(); pintarPanel(); });
  const ta = $('todasAuto'); if(ta) ta.onclick = () => { antes(); fo.fotos.forEach(f => f.kb = 'auto'); sincF(); despues(); dibujar(); pintarPanel(); };
  const sf = $('subirFondo'); if(sf) sf.onchange = async e => { const r = await subir(e.target.files[0]); if(r){ antes(); fo.imagen = r; despues(); dibujar(); pintarPanel(); } };
  const q = $('quitarFondo'); if(q) q.onclick = () => { antes(); fo.imagen = ''; despues(); dibujar(); pintarPanel(); };
}


function panelCierre(pn){
  let h = '';
  h += `<b>Cómo va este cierre en tu vídeo</b>
    <div class="seg" id="segCierre"><button type="button" data-cm="encima">Encima del final</button><button type="button" data-cm="final">Añadido al final</button></div>
    <p class="nota" style="margin-top:6px">${T.cierre_modo === 'final'
      ? (T.cierre_video ? 'Se añade después de tu vídeo, sobre el <b>vídeo de cierre</b> de abajo.' : 'Se añade después de tu vídeo, sobre su último fotograma congelado. Con el fondo semitransparente se verá ese fotograma detrás.') +
        ' Si le pones 🎵 Música, sonará durante el cierre. Al usarlo eliges la transición (corte, fundido o a negro).'
      : 'Aparece encima de los últimos segundos del vídeo. Con el fondo semitransparente se ve el vídeo debajo. El audio de tu vídeo se respeta.'}
      Dura lo que pongas en <b>⏱️ Tiempo</b>.</p>
    ${T.cierre_modo === 'final' ? `<div class="bloque"><b>🎞 Vídeo de cierre (opcional)</b>
      <p class="nota">En vez del último fotograma congelado, detrás de tu vídeo se pega este vídeo ya hecho. Al usarlo eliges si lleva tus textos encima o va tal cual.</p>
      <input type="file" accept="video/*" id="subirCV">
      ${T.cierre_video ? `<div class="acciones"><span class="chip">🎞 Vídeo puesto · ${(+T.cierre_video_dur).toFixed(1).replace('.', ',')} s</span>
        <button class="btn mini borde" type="button" id="quitarCV">Quitar vídeo</button></div>
        <label class="check"><input type="checkbox" id="cvTextos"> Poner mis textos encima (se puede cambiar al usarlo)</label>
        <p class="nota">El cierre dura lo que el vídeo. Si bajas la duración (⏱️ Tiempo), el vídeo se corta ahí. Si tiene sonido, se oye (salvo que le pongas música).</p>` : ''}</div>` : ''}
    <label>Vídeo o foto de prueba (solo para ver cómo queda; no se guarda)</label><input type="file" accept="video/*,image/*" id="prueba"></div>`;
  if(ES_PORTADA) h += `<div class="carta" style="background:var(--acento2);border:0;margin:8px 0"><b>📸 En una portada el fondo es el vídeo.</b>
    <p class="nota" style="margin-top:4px">Este fondo va <b>encima</b> del vídeo: déjalo en 0% para verlo limpio, o súbelo un poco para oscurecerlo o teñirlo.</p>
    <label>Vídeo o foto de prueba (solo para ver cómo queda; no se guarda)</label><input type="file" accept="video/*,image/*" id="prueba">`;
  pn.innerHTML = h;
  if(ES_CIERRE) pn.querySelectorAll('[data-cm]').forEach(b => { b.classList.toggle('on', T.cierre_modo === b.dataset.cm);
    b.onclick = () => { antes(); T.cierre_modo = b.dataset.cm; despues(); videoCierre(); pintarPanel(); }; });
  const pr = $('prueba'); if(pr) pr.onchange = e => ponerPrueba(e.target.files[0]);
  const scv = $('subirCV'); if(scv) scv.onchange = async e => {
    const f = e.target.files[0]; if(!f) return; avisar('Subiendo vídeo de cierre…');
    const fd = new FormData(); fd.append('archivo', f);
    const r = await fetch('/api/subir_video', {method: 'POST', body: fd}); const j = await r.json().catch(() => ({}));
    if(!r.ok){ alert(j.error || 'No se pudo subir'); return; }
    antes(); T.cierre_video = j.archivo; T.cierre_video_dur = j.duracion; T.duracion = Math.min(60, Math.max(1, r1(j.duracion)));
    $('barraT').max = T.duracion; tiempo = Math.min(tiempo, T.duracion); despues();
    avisar('✅ Vídeo de cierre puesto'); videoCierre(); pintarPanel(); dibujar(); };
  const qcv = $('quitarCV'); if(qcv) qcv.onclick = () => { antes(); T.cierre_video = ''; T.cierre_video_dur = 0; despues(); videoCierre(); pintarPanel(); dibujar(); };
  const cvt = $('cvTextos'); if(cvt){ cvt.checked = T.cierre_video_textos !== false;
    cvt.onchange = () => { antes(); T.cierre_video_textos = cvt.checked; despues(); }; }
}

let hayPrueba = false;
function videoCierre(){
  /* En el editor, el vídeo de cierre se ve de fondo (si no hay una prueba puesta) */
  if(!ES_CIERRE || hayPrueba) return;
  const caja = $('bgPruebaCaja'), ver = T.cierre_modo === 'final' && T.cierre_video;
  const ya = $('bgPrueba');
  if(!ver){ caja.innerHTML = ''; return; }
  if(ya && ya.dataset.cv === T.cierre_video) return;
  caja.innerHTML = '';
  const el = Object.assign(document.createElement('video'), {muted: true, playsInline: true, preload: 'auto'});
  el.id = 'bgPrueba'; el.dataset.cv = T.cierre_video; el.src = '/recurso/' + T.cierre_video;
  el.style.display = 'block'; el.style.objectFit = 'contain'; el.style.background = '#000';
  el.onloadeddata = () => { try{ el.currentTime = tiempo; }catch(e){} };
  caja.appendChild(el);
}
function sincronizarCierre(){
  const v = $('bgPrueba'); if(!v || !v.dataset.cv) return;
  if(reproduciendo){ if(v.paused){ try{ v.currentTime = tiempo; }catch(e){} v.play().catch(() => {}); } }
  else { if(!v.paused) v.pause(); if(Math.abs(v.currentTime - tiempo) > 0.05){ try{ v.currentTime = tiempo; }catch(e){} } }
}
function ponerPrueba(archivo){
  const caja = $('bgPruebaCaja'); caja.innerHTML = '';
  hayPrueba = !!archivo;
  if(!archivo){ videoCierre(); return; }
  const url = URL.createObjectURL(archivo);
  const el = archivo.type.startsWith('video') ? Object.assign(document.createElement('video'), {muted: true, loop: true, autoplay: true, playsInline: true})
                                               : document.createElement('img');
  el.id = 'bgPrueba'; el.src = url; el.style.display = 'block'; caja.appendChild(el);
  if(el.play) el.play().catch(() => {});
}
const FORMAS = [['rect', '▭', 'Rectángulo'], ['elipse', '⬭', 'Círculo'], ['linea', '─', 'Línea'], ['triangulo', '△', 'Triángulo'],
                ['estrella', '☆', 'Estrella'], ['flecha', '➜', 'Flecha'], ['bocadillo', '💬', 'Bocadillo']];
function anadir(tipo, formaElegida){
  antes();
  const esForma = tipo === 'forma'; if(esForma) tipo = 'texto';
  const c = {id: nid(), tipo, nombre: esForma ? 'Forma' : tipo === 'imagen' ? 'Imagen' : 'Texto', campo: 'fijo', texto: tipo === 'texto' && !esForma ? 'Texto nuevo' : '', fmt_fecha: 'largo',
    imagen: '', ajuste: 'contener', x: 20, y: 40, w: 60, h: tipo === 'imagen' ? 15 : 10, fuente: FUENTES[0] ? FUENTES[0].id : 'arial', tam: 7, auto: true,
    interlineado: 1.15, espaciado: 0, palabras: 0, negrita: true, cursiva: false, mayus: false, alin_h: 'centro', alin_v: 'medio', color: '#FFFFFF',
    borde: 0, borde_color: '#000000', sombra: false, sombra_color: '#000000', sombra_op: 70, sombra_x: 0.4, sombra_y: 0.4, sombra_blur: 0.8,
    relleno_color: esForma ? '#E8552D' : '#000000', relleno_op: esForma ? 100 : 0, radio: 0, margen: 0, marco: 0, marco_color: '#FFFFFF', opacidad: 100,
    anim: {entra: ES_ANIM ? Math.max(0, Math.floor((tiempo - 0.7) * 10) / 10) : 0, sale: 999, ent: 'fundido', ent_dur: 0.6, sal: 'ninguna', sal_dur: 0.5, durante: 'nada', texto: 'no', texto_dur: 1.5},
    forma: esForma ? (formaElegida || 'rect') : 'rect', giro: 0};
  if(esForma){
    const cuadrado = w => Math.round(w * T.ancho / T.alto * 10) / 10;   // mismo ancho y alto en píxeles
    const f = c.forma;
    if(f === 'linea'){ c.w = 60; c.h = Math.max(0.4, Math.round(0.6 * Math.min(T.ancho, T.alto) / T.alto * 10) / 10); c.relleno_color = '#FFFFFF'; }
    else if(['elipse', 'triangulo', 'estrella', 'rombo', 'hexagono', 'corazon'].includes(f)){ c.w = 30; c.h = cuadrado(30); c.x = 35; }
    else if(f === 'flecha'){ c.w = 40; c.h = cuadrado(20); c.x = 30; }
    else if(f === 'bocadillo'){ c.w = 60; c.h = cuadrado(40); c.x = 20; c.relleno_color = '#FFFFFF'; c.marco = 0.6; c.marco_color = '#000000';
      c.texto = '¡Texto!'; c.color = '#000000'; c.margen = 4; c.alin_v = 'arriba'; c.nombre = 'Bocadillo'; }
    if(f !== 'rect') c.nombre = c.nombre === 'Forma' ? ({elipse: 'Círculo', linea: 'Línea', triangulo: 'Triángulo', estrella: 'Estrella', flecha: 'Flecha', rombo: 'Rombo', hexagono: 'Hexágono', corazon: 'Corazón'}[f] || 'Forma') : c.nombre;
  }
  T.cajas.push(c); despues(); herr = esForma ? null : tipo === 'imagen' ? 'imagen' : 'texto'; elegir(c.id);
  if(tipo === 'texto' && !esForma){ const ta = $('panel').querySelector('textarea'); if(ta){ ta.focus(); ta.select(); } }
  if(tipo === 'imagen'){ const si = $('subirImg'); if(si) si.click(); }
}

async function subir(archivo){
  if(!archivo) return null;
  avisar('Subiendo…');
  const fd = new FormData(); fd.append('archivo', archivo);
  const r = await fetch('/api/subir', {method: 'POST', body: fd}); const j = await r.json().catch(() => ({}));
  if(!r.ok){ alert(j.error || 'No se pudo subir'); return null; }
  avisar('✅ Imagen subida'); return j.archivo;
}
async function guardar(ir){
  T.nombre = $('nombre').value || 'Pieza';
  const r = await fetch(URLP + '/guardar', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(T)});
  if(!r.ok){ alert('No se pudo guardar'); return; }
  sucio = false; avisar('✅ Guardado');
  if(ir === true) location.href = URLP + '/usar';
}
const ESTILOS = {
  elegante: {n: '🕊️ Elegante', d: 'Fundidos suaves, uno tras otro. El título se acerca despacio.', paso: 0.5, inicio: 0.3,
    fx: i => ({ent: 'fundido', ent_dur: 1.0, durante: i === 0 ? 'zoom_lento' : 'nada'})},
  comico: {n: '🤡 Cómico', d: 'Todo entra con "pop" y rebote; el título late.', paso: 0.35, inicio: 0.2,
    fx: i => ({ent: 'pop', ent_dur: 0.6, durante: i === 0 ? 'latido' : 'nada'})},
  cine: {n: '🎬 Cine', d: 'Barridos lentos y zoom suave, como unos títulos de crédito.', paso: 0.6, inicio: 0.4,
    fx: i => ({ent: i === 0 ? 'zoom' : 'barrido', ent_dur: 0.9, durante: i === 0 ? 'zoom_lento' : 'nada'}), kb: 'acercar'},
  dinamico: {n: '⚡ Dinámico', d: 'Entran deslizando desde los lados, rápido y alternando.', paso: 0.25, inicio: 0.15,
    fx: i => ({ent: ['deslizar_izq', 'deslizar_der', 'deslizar_abajo'][i % 3], ent_dur: 0.45, durante: 'nada'})},
  maquina: {n: '⌨️ Máquina de escribir', d: 'Los textos se escriben letra a letra; las imágenes aparecen con fundido.', paso: 0.9, inicio: 0.3,
    fx: (i, c) => c.tipo === 'texto' ? {ent: 'ninguna', ent_dur: 0, texto: 'maquina', texto_dur: 0.8} : {ent: 'fundido', ent_dur: 0.6}},
  quieto: {n: '⏸ Sin animación', d: 'Todo visible desde el principio (útil para empezar de cero).', paso: 0, inicio: 0,
    fx: () => ({ent: 'ninguna', ent_dur: 0, durante: 'nada'})},
};
function aplicarEstilo(clave){
  const e = ESTILOS[clave]; antes();
  const orden = T.cajas.filter(c => !(c.tipo === 'texto' && !textoCaja(c) && !(c.relleno_op > 0 || c.marco > 0)))
                       .sort((a, b) => a.y - b.y);
  orden.forEach((c, i) => {
    const fx = e.fx(i, c);
    c.anim = Object.assign({}, c.anim, {entra: Math.round((e.inicio + i * e.paso) * 10) / 10, sale: 999, sal: 'ninguna',
      durante: 'nada', texto: 'no', texto_dur: 1.5}, fx);
  });
  if(e.kb && T.fondo.tipo === 'imagen'){ T.fondo.kenburns = e.kb;
    (T.fondo.fotos || []).forEach((f, i) => f.kb = T.fondo.fotos.length > 1 ? 'auto' : e.kb); }
  despues(); avisar('✅ Estilo aplicado');
  parar(); tiempo = 0; dibujar(); reproducir();
}
function panelMusica(pn){
  let h = `<p class="nota" style="margin-top:0">${ES_CIERRE
    ? 'Suena durante el cierre cuando se <b>añade al final</b> del vídeo (en «Encima del final» se mantiene el audio de tu vídeo). Al usarlo puedes quitarla.'
    : 'Se añade al vídeo al exportarlo.'} Con ▶ la oyes en la vista previa.</p>`;
  h += `<label>Archivo de audio (MP3, M4A, WAV…)</label><input type="file" accept="audio/*" id="subirAudio">`;
  if(T.musica) h += `<div class="acciones"><span class="chip">🎵 Música puesta</span><button class="btn mini borde" type="button" id="quitarAudio">Quitar música</button></div>` +
    `<div class="fila">${campoHTML({k: 'musica_inicio', l: 'Empezar desde el segundo', t: 'num', step: 0.5})}${campoHTML({k: 'musica_fundido', l: 'Fundido final (s)', t: 'num', step: 0.5})}</div>` +
    campoHTML({k: 'musica_volumen', l: 'Volumen', t: 'range', min: 0, max: 150, u: '%'});
  pn.innerHTML = h;
  enlazar(pn, T);
  $('subirAudio').onchange = async e => {
    const f = e.target.files[0]; if(!f) return; avisar('Subiendo audio…');
    const fd = new FormData(); fd.append('archivo', f);
    const r = await fetch('/api/subir_audio', {method: 'POST', body: fd}); const j = await r.json().catch(() => ({}));
    if(!r.ok){ alert(j.error || 'No se pudo subir'); return; }
    antes(); T.musica = j.archivo; despues(); avisar('✅ Música puesta'); pintarHoja(); };
  const q = $('quitarAudio'); if(q) q.onclick = () => { antes(); T.musica = ''; despues(); pintarHoja(); };
}
async function verReal(){
  avisar('Generando…');
  const r = await fetch(URLP + '/previa' + (ES_ANIM ? '?t=' + tiempo.toFixed(3) : ''), {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(T)});
  const img = $('real'); img.src = URL.createObjectURL(await r.blob()); $('realModal').style.display = 'flex';
}
$('nombre').value = T.nombre;
$('nombre').oninput = () => { T.nombre = $('nombre').value; sucio = true; };
window.addEventListener('resize', pedirDibujo);
window.addEventListener('beforeunload', e => { if(sucio){ e.preventDefault(); e.returnValue = ''; } });
if(ES_ANIM){
  const b = $('barraT'); b.max = T.duracion;
  b.oninput = () => { const v = parseFloat(b.value); parar(); tiempo = v; aplicarTiempo(); };
  tiempo = Math.min(T.duracion - 0.01, Math.max(0, ...T.cajas.map(c => +c.anim.entra + Math.max(+c.anim.ent_dur, c.anim.texto && c.anim.texto !== 'no' ? +c.anim.texto_dur : 0))) + 0.05);
}
document.querySelectorAll('[data-ico]').forEach(b => b.innerHTML = ico(b.dataset.ico) + b.innerHTML);
dibujar(); pintarPanel();
if(window.ResizeObserver) new ResizeObserver(() => pedirDibujo()).observe($('zona'));
{% endraw %}</script>
"""

HTML_EDITOR = HTML_EDITOR.replace("/*EFX*/[]", json.dumps(
    [{"e": k, "l": v[0], "f": v[1], "n": v[2], "movil": v[3],
      "c1": COLORES_EFECTO.get(k, ("#000000", ""))[0] or "#000000", "c2": COLORES_EFECTO.get(k, ("", "#FFFFFF"))[1] or "#FFFFFF"}
     for k, v in EFECTOS_FOTO.items()], ensure_ascii=False))

HTML_AJUSTES = r"""
<h1>Ajustes</h1>
{% if mensaje %}<div class="carta" style="background:var(--acento2);border-color:var(--acento)"><b>{{ mensaje }}</b></div>{% endif %}

<h2>Copia en Google Drive</h2>
<form class="carta" method="post" action="/ajustes/guardar">
  <label class="check" style="margin-top:0"><input type="checkbox" name="drive_activo" {{ 'checked' if a.drive_activo }}>
    Guardar una copia de todo lo que genero en Google Drive</label>
  <p class="nota">Necesita <b>Google Drive para ordenador</b> instalado en el servidor. Se guarda en
    <b>Mi unidad › plantiYA! › (nombre del proyecto)</b>.</p>
  {% if detectada %}<p class="nota">✅ Drive encontrado en: <b>{{ detectada }}</b></p>
  {% else %}<p class="nota" style="color:var(--mal)">⚠️ No encuentro Google Drive en este ordenador.</p>{% endif %}
  <label>Carpeta de Drive (déjalo vacío para buscarla sola)</label>
  <input type="text" name="carpeta_drive" value="{{ a.carpeta_drive }}" placeholder="Ej.: G:\Mi unidad">
  <input type="hidden" name="token_github" value="••••">
  <p class="nota">Ahora mismo se guarda en: <b>{{ destino or 'ningún sitio (desactivado o sin Drive)' }}</b></p>
  <div class="acciones"><button class="btn">Guardar</button>
    <button class="btn borde" formaction="/ajustes/probar_drive">Probar</button></div>
</form>

<h2>Versión y actualizaciones</h2>
<div class="carta">
  <p style="margin:0">Versión instalada: <b>{{ version }}</b></p>
  {% if act.disponible %}<p style="margin:8px 0 0">🆕 Hay una versión nueva: <b>{{ act.disponible }}</b></p>{% endif %}
  <p class="nota">Las actualizaciones se descargan de GitHub ({{ repo }}). Tus proyectos, fuentes y ajustes no se tocan.</p>
  <div class="acciones">
    <form method="post" action="/ajustes/comprobar" style="margin:0"><button class="btn borde">🔄 Buscar actualización</button></form>
    {% if act.disponible %}
    <form method="post" action="/ajustes/actualizar" style="margin:0" onsubmit="return confirm('¿Actualizar ahora? La app se reiniciará unos segundos.')">
      <button class="btn">⬇️ Actualizar ahora</button></form>{% endif %}
  </div>
  {% if anterior %}
  <form method="post" action="/ajustes/volver" style="margin-top:14px" onsubmit="return confirm('¿Volver a la versión anterior?')">
    <button class="btn mini borde">↩ Volver a la versión anterior</button>
    <span class="nota">por si la nueva da algún problema</span></form>{% endif %}
  <form method="post" action="/ajustes/reiniciar" style="margin-top:10px"><button class="btn mini borde">↻ Reiniciar la app</button></form>
</div>

<details class="carta"><summary class="nota" style="cursor:pointer">Avanzado: repositorio privado</summary>
  <form method="post" action="/ajustes/guardar">
    <input type="hidden" name="carpeta_drive" value="{{ a.carpeta_drive }}">
    {% if a.drive_activo %}<input type="hidden" name="drive_activo" value="1">{% endif %}
    <label>Token de GitHub (solo si el repositorio es privado)</label>
    <input type="text" name="token_github" value="{{ '••••' if a.token_github else '' }}" placeholder="github_pat_…">
    <button class="btn mini" style="margin-top:10px">Guardar token</button>
  </form>
</details>
"""


HTML_REINICIANDO = r"""<!doctype html><html lang="es"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>plantiYA!</title></head>
<body style="font:17px system-ui;background:#2347C6;color:#FFFFFF;display:flex;align-items:center;justify-content:center;height:100vh;margin:0;text-align:center">
<div><img src="/icono-192.png" alt="" style="width:96px;height:96px;border-radius:22px"><p><b>{{ texto }}</b></p><p id="e" style="color:#CFD9FF">Espera unos segundos…</p></div>
<script>
let n = 0;
async function mirar(){ n++;
  try{ const r = await fetch('/api/version', {cache: 'no-store'}); if(r.ok){ const j = await r.json();
    document.getElementById('e').textContent = 'Listo: versión ' + j.version; setTimeout(() => location.href = '/ajustes', 900); return; } }catch(e){}
  if(n > 60){ document.getElementById('e').textContent = 'Tarda más de la cuenta. Arranca la app en el servidor.'; return; }
  setTimeout(mirar, 1500); }
setTimeout(mirar, 4000);
</script></body></html>"""


# ============================================================
#  ARRANQUE
# ============================================================
if __name__ == "__main__":
    if not shutil.which(FFMPEG) and not Path(FFMPEG).exists():
        print("\n⚠️  No encuentro FFmpeg (necesario para los vídeos). Instálalo con:  winget install Gyan.FFmpeg\n")
    threading.Thread(target=trabajador, daemon=True).start()
    threading.Thread(target=limpiar_antiguos, daemon=True).start()
    threading.Thread(target=vigilar_actualizaciones, daemon=True).start()
    (BASE / "cartel_express.nuevo.py").unlink(missing_ok=True)
    print(f"\n  plantiYA! {VERSION} en marcha")
    print(f"  En este ordenador:   http://localhost:{PUERTO}")
    print(f"  Desde el móvil:      http://IP-DE-TAILSCALE:{PUERTO}")
    drive = carpeta_drive()
    print(f"  Copia en Drive:      {drive or 'no (sin Google Drive o desactivada)'}\n")
    for intento in range(40):          # tras una actualización, espera a que se libere el puerto
        try:
            try:
                from waitress import serve
                serve(app, host="0.0.0.0", port=PUERTO, threads=8,
                      max_request_body_size=app.config["MAX_CONTENT_LENGTH"])
            except ImportError:
                app.run(host="0.0.0.0", port=PUERTO, threaded=True)
            break
        except OSError:
            print("  Puerto ocupado, reintentando…")
            time.sleep(1)
