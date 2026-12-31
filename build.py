#!/usr/bin/env python3
"""Genera todas las páginas del sitio a partir de productos.json y marcas.json.

    python3 build.py

No edites los .html a mano: se vuelven a escribir cada vez que corre este script.
"""
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
import unicodedata
from concurrent.futures import ProcessPoolExecutor
from html import escape
from pathlib import Path
from urllib.parse import quote

from PIL import Image, ImageChops, ImageDraw

RAIZ = Path(__file__).resolve().parent
sys.path.insert(0, str(RAIZ / "herramientas"))
IMG = RAIZ / "imagesandstuff"
WEB = IMG / "web"
SITIO = "https://fragranceshopsv.com/"
WHATSAPP = "50372881430"

AROMAS = {
    "citrico": ("Cítrico", "cítricos"),
    "fresco": ("Fresco", "frescos"),
    "floral": ("Floral", "florales"),
    "amaderado": ("Amaderado", "amaderados"),
    "especiado": ("Especiado", "especiados"),
    "dulce": ("Dulce", "dulces"),
}
GENEROS = {"caballero": "caballeros", "dama": "damas"}
AROMA_INICIAL = "fresco"
# Los seis perfumes de la repisa de inicio, en orden.
REPISA = {
    "citrico": ["aoudlemonmint", "diorcologne", "termes", "percival", "y", "lunarossaocean"],
    "fresco": ["acquadigio", "greenley", "diorhommesport", "leaudissey", "rojaelysium", "sedley"],
    "floral": ["borninromacoralfantasy", "morethanwords", "borninroma", "libre", "flowerbomb", "guccibloom"],
    "amaderado": ["hacivat", "cedrat", "montblanc", "oudforglory", "hero", "laytonexclusif"],
    "especiado": ["onemillion", "spicebombextreme", "layton", "tomford", "herod", "jazzclub"],
    "dulce": ["blackopium", "lavieestbelle", "naxos", "khamrah", "strongerwithyouintensely", "cloud"],
}
ARABES = "Fragancias Árabes"

e = lambda s: escape(str(s), quote=True)


def plano(s):
    s = unicodedata.normalize("NFD", s.lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def dinero(n):
    return f"${n:g}" if n == int(n) else f"${n:.2f}"


def ruta(nombre):
    return "imagesandstuff/" + quote(nombre)


# ---------------------------------------------------------------- imágenes

def al_dia(destino, origen):
    return destino.exists() and destino.stat().st_mtime >= origen.stat().st_mtime


def recortar_una(tarea):
    import numpy as np
    from recortar import recortar
    origen, guia, destino, ajustes = tarea
    im = Image.open(origen).convert("RGB")
    if Path(guia).exists():
        g = np.asarray(Image.open(guia).convert("L").resize(im.size))
    else:
        g = np.zeros((im.height, im.width), np.uint8)
    # A tamaño original: no se reduce ni se retoca el color
    Image.fromarray(recortar(np.asarray(im), g, **ajustes)).save(
        destino, "WEBP", quality=93, alpha_quality=100, method=6)


def recortar_botellas(pendientes):
    """Quita el fondo blanco de las fotos nuevas (ver herramientas/recortar.py).

    Los ajustes de fotos difíciles están en herramientas/recortes.json.
    """
    try:
        import cv2  # noqa: F401
        import numpy  # noqa: F401
    except ImportError:
        raise SystemExit("Para recortar fotos nuevas instala: pip3 install numpy opencv-python")
    ajustes = json.loads((RAIZ / "herramientas" / "recortes.json").read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory() as tmp:
        tareas = [(str(RAIZ / p["foto"]), f"{tmp}/{p['id']}.png", str(d), ajustes.get(p["id"], {})) for p, d in pendientes]
        if shutil.which("swift"):
            subprocess.run(["swift", str(RAIZ / "herramientas" / "recortar.swift"), *[x for t in tareas for x in t[:2]]], check=False)
        with ProcessPoolExecutor(6) as grupo:
            list(grupo.map(recortar_una, tareas))


def alto_relativo(w, h):
    """Alto en % del marco para que todas las botellas pesen visualmente lo mismo."""
    prop = w / h
    alto = min(math.sqrt(0.34 / prop), 0.82, 0.76 / prop)
    return round(alto * 100, 1)


def preparar_imagenes(productos, marcas):
    WEB.mkdir(exist_ok=True)
    for p in productos:
        origen = RAIZ / p["foto"]
        if not origen.exists():
            raise SystemExit(f"Falta la foto de {p['marca']} {p['nombre']}: {p['foto']}")
    # Para volver a recortar una foto, borra su .webp de imagesandstuff/web.
    faltan = [(p, WEB / f"{p['id']}.webp") for p in productos if not (WEB / f"{p['id']}.webp").exists()]
    if faltan:
        recortar_botellas(faltan)
    for p in productos:
        destino = WEB / f"{p['id']}.webp"
        with Image.open(destino) as im:
            p["w"], p["h"] = im.size
        p["alto"] = alto_relativo(p["w"], p["h"])
        p["img"] = f"imagesandstuff/web/{p['id']}.webp"

    for m in marcas:
        if m["logo"].endswith(".svg"):
            m["img"] = ruta(m["logo"])
            continue
        destino = WEB / f"marca-{plano(m['pagina'][4:-5]).replace('&', '-')}.webp"
        if not al_dia(destino, IMG / m["logo"]):
            im = Image.open(IMG / m["logo"])
            if im.mode in ("RGBA", "LA", "P"):
                im = im.convert("RGBA")
                fondo = Image.new("RGB", im.size, "white")
                fondo.paste(im, mask=im.getchannel("A"))
                im = fondo
            im = im.convert("RGB")
            im.thumbnail((480, 240), Image.LANCZOS)
            im.save(destino, "WEBP", quality=88)
        m["img"] = f"imagesandstuff/web/{destino.name}"

    def derivar(origen, destino, caja=None, ancho=1600, calidad=82):
        o, d = IMG / origen, WEB / destino
        if al_dia(d, o):
            return
        im = Image.open(o)
        im = im.convert("RGBA" if "A" in im.getbands() else "RGB")
        im = im.crop(caja or (im.getchannel("A").getbbox() if im.mode == "RGBA" else None))
        im.thumbnail((ancho, 4000), Image.LANCZOS)
        im.save(d, "WEBP", quality=calidad, method=6)

    logo = Image.open(IMG / "horizontallogo-removebg-preview.png").convert("RGBA")
    azul = Image.new("RGBA", logo.size, "#041e42")
    azul.putalpha(logo.getchannel("A"))
    azul = azul.crop(azul.getchannel("A").getbbox())
    azul.thumbnail((600, 4000), Image.LANCZOS)
    azul.save(WEB / "logo-azul.webp", "WEBP", lossless=True)
    derivar("footer logo.png", "logo-claro.webp", ancho=600, calidad=92)
    derivar("newsletterBanner.png", "azul.webp")
    derivar("theog.jpg", "palmeras.webp", caja=(0, 0, 1280, 562))
    derivar("infoPico.png", "coleccion.webp", caja=(170, 30, 1100, 680), ancho=1000)
    derivar("phone contact.jpg", "telefono.webp", caja=(290, 40, 990, 660), ancho=900)


# ---------------------------------------------------------------- piezas

ICONOS = {
    "buscar": '<circle cx="11" cy="11" r="7"/><path d="m16.5 16.5 5 5"/>',
    "bolsa": '<path d="M5 8h14l1 13H4L5 8Z"/><path d="M8.5 10V6.5a3.5 3.5 0 0 1 7 0V10"/>',
    "menu": '<path d="M3 7h18M3 12h18M3 17h18"/>',
    "cerrar": '<path d="m5 5 14 14M19 5 5 19"/>',
    "mas": '<path d="M12 5v14M5 12h14"/>',
    "correo": '<path d="M3 5.5h18v13H3z"/><path d="m3.5 6.5 8.5 7 8.5-7"/>',
    "instagram": '<rect x="3.5" y="3.5" width="17" height="17" rx="5"/><circle cx="12" cy="12" r="4"/><path d="M17 7h.01"/>',
    "facebook": '<path d="M14 21v-8h3l.5-3.5H14V7.4c0-1 .4-1.9 2-1.9h1.6V2.6S16.400 2.300 15 2.300c-2.900 0-4.500 1.700-4.500 4.700v2.500H7.500V13h3v8"/>',
}
WA_SVG = ('<svg class="ico ico-lleno" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 2a10 10 0 0 0-8.600 15.100L2 22l5.100-1.300A10 10 0 1 0 12 2Zm0 '
          '18.200a8.200 8.200 0 0 1-4.200-1.200l-.3-.2-3 .8.8-2.900-.2-.3A8.200 8.200 0 1 1 12 20.200Zm4.500-6.100c-.2-.1-1.500-.7-1.700-.8-.2-.1-.4-.1-.6.1l-.8 '
          '1c-.1.200-.3.200-.5.100a6.700 6.700 0 0 1-3.300-2.900c-.3-.4.300-.4.700-1.300.1-.2 0-.3 0-.5l-.8-1.800c-.2-.5-.4-.4-.6-.4h-.5c-.2 0-.5.1-.7.300-.2.300-.9.900-.9 '
          '2.200s.9 2.500 1.100 2.700c.1.200 1.800 2.800 4.500 3.900 1.700.7 2.300.8 3.100.7.500-.1 1.500-.6 1.700-1.200.2-.6.200-1.100.1-1.200l-.8-.9Z"/></svg>')


def ico(n):
    return f'<svg class="ico" viewBox="0 0 24 24" aria-hidden="true">{ICONOS[n]}</svg>'


def wa(texto):
    return f"https://wa.me/{WHATSAPP}?text={quote(texto)}"


WA_CONSULTA = wa("Hola Fragrance Shop SV! Tenía una consulta...")
PAGOS = "efectivo, transferencia electrónica, tarjetas de crédito y débito, y wompi."


def ml(p):
    return "/".join(str(t["ml"]) for t in p["tamanos"]) + "ml"


def precio(p):
    return " / ".join(dinero(t["precio"]) for t in p["tamanos"])


def nombre_completo(p):
    return f"{p['marca']} {p['nombre']}"


def para(p):
    return "Perfume para " + " y ".join(GENEROS[g] for g in ("dama", "caballero") if g in p["genero"])


def foto(p, lazy=True, clase=""):
    carga = 'loading="lazy" ' if lazy else ""
    return (f'<img class="botella {clase}" src="{p["img"]}" width="{p["w"]}" height="{p["h"]}" '
            f'style="--alto:{p["alto"]}%" {carga}alt="">')


def tarjeta(p, lazy=True, nivel=3):
    mn = min(t["precio"] for t in p["tamanos"])
    datos = (f'data-id="{p["id"]}" data-marca="{e(p["marca"])}" data-aromas="{" ".join(p["aromas"])}" '
             f'data-precio="{mn:g}" data-texto="{e(plano(nombre_completo(p) + " " + p.get("busqueda", "")))}"')
    return f'''<li class="tarjeta" {datos}>
  <div class="marco aroma-{p["aromas"][0]}">{foto(p, lazy)}</div>
  <div class="ficha">
    <p class="ficha-marca">{e(p["marca"])}</p>
    <h{nivel} class="ficha-nombre"><a href="{e(p["pagina"])}">{e(p["nombre"])}</a></h{nivel}>
    <p class="ficha-pie"><strong>{precio(p)}</strong> <span>{ml(p)}</span></p>
  </div>
  <button class="agregar" type="button" data-agregar="{p["id"]}" aria-label="Agregar {e(nombre_completo(p))} al pedido">{ico("mas")}</button>
</li>'''


def rejilla(ps, primeras=4, nivel=3):
    return '<ul class="rejilla">\n' + "\n".join(tarjeta(p, i >= primeras, nivel) for i, p in enumerate(ps)) + "\n</ul>"


def chip(clave, activo=False, tipo="button"):
    return (f'<button type="button" class="chip aroma-{clave}" data-aroma="{clave}" '
            f'aria-pressed="{"true" if activo else "false"}">{AROMAS[clave][0]}</button>')


VERSION = ""


def pagina(archivo, titulo, descripcion, cuerpo, activo="", og=None, clase="", canonica=None):
    nav = [("index.html", "Inicio"), ("shop.html", "Tienda"), ("brand.html", "Marcas"),
           ("about.html", "Info"), ("contact.html", "Contacto")]
    enlaces = "".join(f'<li><a href="{h}"{" aria-current=page" if h == activo else ""}>{t}</a></li>' for h, t in nav)
    url = SITIO + quote(canonica or ("" if archivo == "index.html" else archivo))
    og = SITIO + quote(og or "imagesandstuff/horizontallogo.png")
    html = f'''<!DOCTYPE html>
<html lang="es">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(titulo)}</title>
<meta name="description" content="{e(descripcion)}">
<link rel="canonical" href="{url}">
<meta property="og:title" content="{e(titulo)}">
<meta property="og:description" content="{e(descripcion)}">
<meta property="og:image" content="{og}">
<meta property="og:url" content="{url}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Fragrance Shop SV">
<meta name="theme-color" content="#041e42">
<link rel="icon" href="imagesandstuff/logo.JPG">
<link rel="preload" href="fuentes/belleza.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="style.css?v={VERSION}">
</head>
<body class="{clase}">
<a class="saltar" href="#contenido">Ir al contenido</a>
<header class="cabecera">
  <a class="logo" href="index.html"><img src="imagesandstuff/web/logo-azul.webp" width="600" height="193" alt="Fragrance Shop SV, inicio"></a>
  <nav class="nav" id="nav" aria-label="Principal"><ul>{enlaces}</ul></nav>
  <div class="acciones">
    <a class="accion" href="search.html" aria-label="Buscar un producto">{ico("buscar")}</a>
    <button class="accion accion-pedido" type="button" data-abrir-pedido aria-label="Ver mi pedido">{ico("bolsa")}<span class="cuenta" data-cuenta hidden>0</span></button>
    <button class="accion accion-menu" type="button" aria-expanded="false" aria-controls="nav" aria-label="Menú">{ico("menu")}</button>
  </div>
</header>
<main id="contenido">
{cuerpo}
</main>
<footer class="pie">
  <div class="pie-dentro">
    <div>
      <img class="pie-logo" src="imagesandstuff/web/logo-claro.webp" width="600" height="195" loading="lazy" alt="Fragrance Shop SV">
      <p class="pagos">Aceptamos diferentes tipos de pago: <span>{PAGOS}</span></p>
    </div>
    <nav aria-label="Tienda"><ul>
      <li><a href="shop.html">Caballero</a></li>
      <li><a href="fshop.html">Dama</a></li>
      <li><a href="shopfraganciasarabes.html">{ARABES}</a></li>
      <li><a href="brand.html">Marcas</a></li>
      <li><a href="about.html">Info</a></li>
    </ul></nav>
    <ul class="pie-contacto">
      <li><a href="{WA_CONSULTA}">{WA_SVG}7288-1430</a></li>
      <li><a href="mailto:fragranceshopsv@gmail.com">{ico("correo")}fragranceshopsv@gmail.com</a></li>
      <li><a href="https://www.instagram.com/fragranceshop_sv/">{ico("instagram")}@fragranceshop_sv</a></li>
      <li><a href="https://www.facebook.com/profile.php?id=100094362161016">{ico("facebook")}Fragrance Shop SV</a></li>
    </ul>
  </div>
</footer>
<dialog class="pedido" id="pedido" aria-labelledby="pedido-titulo">
  <div class="pedido-cabeza"><h2 id="pedido-titulo">Mi pedido</h2><button type="button" class="accion" data-cerrar-pedido aria-label="Cerrar">{ico("cerrar")}</button></div>
  <ul class="pedido-lista" data-lista></ul>
  <div class="pedido-vacio" data-vacio><p>Todavía no has agregado perfumes.</p><a class="boton" href="shop.html">Ver la tienda</a></div>
  <div class="pedido-pie" data-pie>
    <p class="pedido-total"><span>Total</span><strong data-total></strong></p>
    <a class="boton boton-ancho" data-enviar href="{WA_CONSULTA}" target="_blank" rel="noopener">{WA_SVG}Enviar pedido por WhatsApp</a>
    <p class="nota">Pagas con {PAGOS}</p>
  </div>
</dialog>
<p class="visualmente-oculto" role="status" data-estado></p>
<script src="catalogo.js?v={VERSION}"></script>
<script src="script.js?v={VERSION}"></script>
</body>
</html>
'''
    (RAIZ / archivo).write_text(html, encoding="utf-8")


# ---------------------------------------------------------------- páginas

def para_repisa(productos, aroma):
    por_id = {p["id"]: p for p in productos}
    return [por_id[i] for i in REPISA[aroma] if i in por_id]


def en_repisa(p):
    return (f'<li><a href="{e(p["pagina"])}"><span class="repisa-botella">{foto(p, False)}</span>'
            f'<span class="etiqueta"><span>{e(p["marca"])}</span><b>{e(p["nombre"])}</b><strong>{precio(p)}</strong></span></a></li>')


def inicio(productos, marcas):
    destacados = sorted((p for p in productos if p.get("destacado")), key=lambda p: p["destacado"])
    por_id = {p["id"]: p for p in productos}
    n = sum(AROMA_INICIAL in p["aromas"] for p in productos)

    def puerta(href, titulo, clase, ids, cuantos):
        return (f'<a class="puerta {clase}" href="{href}"><span class="puerta-texto"><b>{titulo}</b><span>{cuantos} perfumes</span></span>'
                f'<span class="puerta-botellas">{"".join(foto(por_id[i]) for i in ids)}</span></a>')

    cta = lambda g: sum(g in p["genero"] for p in productos)
    logos = "".join(f'<li><a href="{e(m["pagina"])}"><img src="{e(m["img"])}" loading="lazy" width="480" height="240" alt="{e(m["nombre"])}"></a></li>'
                    for m in marcas if m["nombre"] in ("Dior", "Versace", "Parfums de Marly", "Yves Saint Laurent", "Tom Ford", "Mancera", "Gucci", "Valentino", "Xerjoff", "Hermès"))
    cuerpo = f'''<section class="vitrina aroma-{AROMA_INICIAL}" id="vitrina">
  <div class="vitrina-texto">
    <h1>Las fragancias más elegantes ahora en El Salvador</h1>
    <div class="vitrina-lado">
      <p>Encuentra una gran variedad de perfumes para caballeros y damas!</p>
      <a class="boton boton-grande" href="shop.html">Comprar</a>
    </div>
  </div>
  <div class="vitrina-aromas" role="group" aria-labelledby="pregunta">
    <h2 id="pregunta">¿A qué quieres oler?</h2>
    <div class="chips">{"".join(chip(a, a == AROMA_INICIAL) for a in AROMAS)}</div>
  </div>
  <ul class="repisa" id="repisa">{"".join(en_repisa(p) for p in para_repisa(productos, AROMA_INICIAL))}</ul>
  <p class="vitrina-mas"><a id="ver-aroma" href="search.html?aroma={AROMA_INICIAL}">Ver los {n} perfumes {AROMAS[AROMA_INICIAL][1]}</a></p>
</section>

<section class="seccion puertas" aria-label="Tienda">
  {puerta("shop.html", "Caballero", "puerta-caballero", ["sauvage", "eros", "layton"], cta("caballero"))}
  {puerta("fshop.html", "Dama", "puerta-dama", ["delinalarosee", "libre", "missdiorrosesnroses"], cta("dama"))}
  {puerta("shopfraganciasarabes.html", ARABES, "puerta-arabe", ["khamrah", "qaedalfursan", "amberrouge"], sum(bool(p.get("arabe")) for p in productos))}
</section>

<section class="seccion">
  <div class="titulo"><h2>Productos destacados</h2><p>Nuestros mejores perfumes</p></div>
  {rejilla(destacados, 0)}
</section>

<section class="seccion seccion-marcas">
  <div class="titulo"><h2>Solo las mejores marcas</h2><p><a href="brand.html">Ver todas las marcas</a></p></div>
  <ul class="logos">{logos}</ul>
</section>

<section class="palmeras">
  <div>
    <h2>Perfumes 100% originales y sellados</h2>
    <p>Si no ves la fragancia que quieres en el catálogo mándanos un mensaje y veremos que podemos hacer!</p>
    <a class="boton" href="{WA_CONSULTA}">{WA_SVG}Mandar un mensaje</a>
  </div>
</section>'''
    pagina("index.html", "Fragrance Shop SV | Perfumes originales en El Salvador",
           "Encuentra una gran variedad de perfumes para caballeros y damas, 100% originales y sellados.",
           cuerpo, "index.html", clase="p-inicio")


def filtros(ps, con_marca=True):
    marcas = sorted({p["marca"] for p in ps}, key=plano)
    sel_marca = ('<label>Marca<select data-filtro="marca"><option value="">Todas</option>'
                 + "".join(f'<option>{e(m)}</option>' for m in marcas) + "</select></label>") if con_marca else ""
    return f'''<div class="filtros" id="filtros">
  <div class="chips" role="group" aria-label="Filtrar por aroma">{"".join(chip(a) for a in AROMAS)}</div>
  <p class="conteo" data-conteo aria-live="polite">{len(ps)} perfumes</p>
  <div class="selects">
    {sel_marca}
    <label>Precio<select data-filtro="precio"><option value="">Todos</option><option value="0-75">Hasta $75</option><option value="75-125">$75 a $125</option><option value="125-200">$125 a $200</option><option value="200-9999">Más de $200</option></select></label>
    <label>Orden<select data-filtro="orden"><option value="">Recomendados</option><option value="menor">Menor precio</option><option value="mayor">Mayor precio</option><option value="nombre">Marca, A a Z</option></select></label>
  </div>
</div>'''


SIN_RESULTADOS = f'''<div class="sin-resultados" data-sin-resultados hidden>
  <h2>No encontramos ese perfume</h2>
  <p>Si no ves la fragancia que quieres en el catálogo mándanos un mensaje y veremos que podemos hacer!</p>
  <p><button class="boton boton-suave" type="button" data-limpiar>Quitar filtros</button> <a class="boton" href="{WA_CONSULTA}">{WA_SVG}Mandar un mensaje</a></p>
</div>'''


def tabs(activo):
    t = [("search.html", "Todos"), ("shop.html", "Caballero"), ("fshop.html", "Dama")]
    return '<nav class="tabs" aria-label="Género">' + "".join(
        f'<a href="{h}"{" aria-current=page" if h == activo else ""}>{n}</a>' for h, n in t) + "</nav>"


def tiendas(productos):
    for archivo, g, nombre in (("shop.html", "caballero", "Caballero"), ("fshop.html", "dama", "Dama")):
        ps = [p for p in productos if g in p["genero"]]
        pagina(archivo, f"Perfumes para {GENEROS[g]} | Fragrance Shop SV",
               f"{len(ps)} perfumes originales para {GENEROS[g]} en El Salvador. Filtra por aroma, marca y precio.",
               f'''<section class="seccion listado">
  <div class="encabezado"><div><h1>{nombre}</h1><p>Solo los mejores perfumes #fragranceshop</p></div>{tabs(archivo)}</div>
  {filtros(ps)}
  {rejilla(ps, nivel=2)}
  {SIN_RESULTADOS}
</section>''', "shop.html")
    pagina("search.html", "Buscar perfumes | Fragrance Shop SV",
           "Busca entre todos los perfumes de Fragrance Shop SV por nombre, marca, aroma o precio.",
           f'''<section class="seccion listado">
  <div class="encabezado"><h1 class="visualmente-oculto">Buscar perfumes</h1>
    <form class="buscador" role="search" onsubmit="return false">{ico("buscar")}<input type="search" id="buscar" placeholder="Busca un producto" aria-label="Busca un producto" autocomplete="off"></form>{tabs("search.html")}</div>
  {filtros(productos)}
  {rejilla(productos, nivel=2)}
  {SIN_RESULTADOS}
</section>''', "search.html")


def de_marca(productos, m):
    return [p for p in productos if (p.get("arabe") if m["nombre"] == ARABES else p["marca"] == m["nombre"])]


def paginas_marca(productos, marcas):
    por_pagina = {m["pagina"]: m for m in marcas}
    for m in marcas:
        ps = de_marca(productos, m)
        if not ps:
            print(f"Aviso: {m['nombre']} ya no tiene perfumes. Quítala de marcas.json y borra {m['pagina']}.")
        sim = "".join(f'<li><a href="{e(s)}"><img src="{e(por_pagina[s]["img"])}" loading="lazy" width="480" height="240" alt="{e(por_pagina[s]["nombre"])}"></a></li>'
                      for s in m["similares"] if s in por_pagina)
        sim = f'<section class="seccion seccion-marcas"><div class="titulo"><h2>Marcas similares</h2><p><a href="brand.html">Ver todas las marcas</a></p></div><ul class="logos">{sim}</ul></section>' if sim else ""
        pagina(m["pagina"], f"{m['nombre']} | Fragrance Shop SV", f"Perfumes de {m['nombre']} originales y sellados en El Salvador.",
               f'''<section class="seccion listado">
  <div class="encabezado"><div><h1>{e(m["nombre"])}</h1><p>{len(ps)} {"perfume" if len(ps) == 1 else "perfumes"}</p></div></div>
  {filtros(ps, m["nombre"] == ARABES) if len(ps) > 12 else ""}
  {rejilla(ps, nivel=2)}
  {SIN_RESULTADOS if len(ps) > 12 else ""}
</section>
{sim}''', "brand.html")

    con_pagina = {m["nombre"] for m in marcas}
    otras = sorted({p["marca"] for p in productos} - con_pagina, key=plano)
    logos = "".join(f'<li><a href="{e(m["pagina"])}"><img src="{e(m["img"])}" loading="lazy" width="480" height="240" alt="{e(m["nombre"])}"><span>{len(de_marca(productos, m))}</span></a></li>'
                    for m in sorted(marcas, key=lambda m: plano(m["nombre"])))
    pagina("brand.html", "Marcas | Fragrance Shop SV", "Solo las mejores marcas de perfumes, originales y selladas, en El Salvador.",
           f'''<section class="seccion">
  <div class="encabezado"><div><h1>Marcas</h1><p>Solo las mejores marcas</p></div></div>
  <ul class="logos logos-todas">{logos}</ul>
  <div class="otras"><h2>Más marcas</h2><ul>{"".join(f'<li><a href="search.html?marca={quote(o)}">{e(o)}</a></li>' for o in otras)}</ul></div>
</section>''', "brand.html")


def parecidos(p, productos):
    def puntos(q):
        s = 3 * (q["aromas"][0] == p["aromas"][0]) + len(set(q["aromas"]) & set(p["aromas"]))
        s -= abs(q["tamanos"][0]["precio"] - p["tamanos"][0]["precio"]) / 60
        return s - (q["marca"] == p["marca"]) * .5
    return sorted((q for q in productos if q is not p and set(q["genero"]) & set(p["genero"])), key=puntos, reverse=True)[:4]


def paginas_producto(productos, marcas):
    pag_marca = {m["nombre"]: m["pagina"] for m in marcas}
    for p in productos:
        full = nombre_completo(p)
        href_marca = pag_marca.get(p["marca"]) or f"search.html?marca={quote(p['marca'])}"
        msg = lambda t: f"¡Hola! Estaba interesado en comprar el perfume {full} de {t['ml']}ml por ${t['precio']:.2f}."
        t0 = p["tamanos"][0]
        if len(p["tamanos"]) > 1:
            tam = '<fieldset class="tamanos"><legend>Tamaño</legend>' + "".join(
                f'<label><input type="radio" name="ml" value="{t["ml"]}" data-precio="{dinero(t["precio"])}" data-wa="{e(wa(msg(t)))}"{" checked" if t is t0 else ""}><span>{t["ml"]}ml</span></label>'
                for t in p["tamanos"]) + "</fieldset>"
        else:
            tam = f'<p class="tamano">{t0["ml"]}ml</p>'
        notas = ""
        if p.get("notas"):
            notas = '<dl class="notas">' + "".join(
                f"<div><dt>{r}</dt><dd>{e(', '.join(p['notas'][k]))}</dd></div>"
                for k, r in (("salida", "Salida"), ("corazon", "Corazón"), ("base", "Base"), ("general", "Notas")) if p["notas"].get(k)) + "</dl>"
        aromas = "".join(f'<li><a class="chip aroma-{a}" href="search.html?aroma={a}">{AROMAS[a][0]}</a></li>' for a in p["aromas"])
        tienda = ("shop.html", "Caballero") if "caballero" in p["genero"] else ("fshop.html", "Dama")
        pagina(p["pagina"], f"{full} - {ml(p)} | Fragrance Shop SV",
               f"{full} de {ml(p)} por {precio(p)}. {para(p)}, 100% original y sellado.",
               f'''<nav class="migas" aria-label="Ruta"><a href="{tienda[0]}">{tienda[1]}</a><span aria-hidden="true">/</span><a href="{e(href_marca)}">{e(p["marca"])}</a></nav>
<article class="producto">
  <div class="marco marco-grande aroma-{p["aromas"][0]}">{foto(p, False)}</div>
  <div class="producto-datos">
    <p class="ficha-marca"><a href="{e(href_marca)}">{e(p["marca"])}</a></p>
    <h1>{e(p["nombre"])}</h1>
    <p class="producto-para">{para(p)}</p>
    <p class="producto-precio" data-precio-actual>{dinero(t0["precio"])}</p>
    {tam}
    <div class="producto-botones">
      <button class="boton" type="button" data-agregar="{p["id"]}">Agregar al pedido</button>
      <a class="boton boton-suave" data-comprar href="{e(wa(msg(t0)))}">{WA_SVG}Comprar por WhatsApp</a>
    </div>
    <ul class="garantias"><li>100% original y sellado</li></ul>
    {notas}
    <h2>Descripción del producto</h2>
    <p class="descripcion">{e(p["descripcion"])}</p>
    <ul class="chips" aria-label="Aromas">{aromas}</ul>
  </div>
</article>
<section class="seccion">
  <div class="titulo"><h2>También te puede gustar</h2></div>
  {rejilla(parecidos(p, productos), 0)}
</section>''', "shop.html", og=p["foto"])
        for a in p.get("alias", []):
            (RAIZ / a).write_text(f'<!DOCTYPE html><html lang="es"><meta charset="UTF-8"><title>{e(full)}</title><link rel="canonical" href="{SITIO}{quote(p["pagina"])}"><meta http-equiv="refresh" content="0; url={e(p["pagina"])}"><a href="{e(p["pagina"])}">{e(full)}</a></html>\n', encoding="utf-8")


def info_y_contacto(marcas):
    pag = {m["nombre"]: m["pagina"] for m in marcas}
    nombres = ["Polo", "Versace", "Dior", "Tom Ford", "Moschino", "Mancera", "Dolce & Gabbana", "Valentino", "Gucci"]
    lista = ", ".join(f'<a href="{e(pag.get(n) or "search.html?marca=" + quote(n))}">{e(n)}</a>' for n in nombres)
    pagina("about.html", "Conócenos | Fragrance Shop SV", "Fragrance Shop nace como una perfumería en línea para damas y caballeros en El Salvador.",
           f'''<section class="panel">
  <div class="panel-texto">
    <h1>Conócenos</h1>
    <p class="entrada">Aquí conocerás un poco sobre quienes somos</p>
    <h2>¿Quiénes somos?</h2>
    <p>Fragrance shop nace como una perfumería en línea para satisfacer todas tus necesidades en perfumes para damas y caballeros. Haciendo tu compra segura y tu entrega 🚚 rápida. Te ofrecemos perfumes 100% originales y sellados.</p>
    <p>Si no ves la fragancia que quieres en el catálogo mándanos un mensaje y veremos que podemos hacer!</p>
    <a class="boton boton-oro" href="{WA_CONSULTA}">{WA_SVG}Mandar un mensaje</a>
  </div>
  <img src="imagesandstuff/web/coleccion.webp" width="930" height="650" alt="Colección de perfumes de la tienda">
</section>
<section class="seccion frase"><p>Tenemos todas las mejores marcas: {lista} y más!</p></section>''', "about.html")

    pagina("contact.html", "Contacto | Fragrance Shop SV", "Escríbenos por WhatsApp al 7288-1430, por correo, Instagram o Facebook.",
           f'''<section class="panel">
  <div class="panel-texto">
    <h1>Contáctanos</h1>
    <p class="entrada">Aquí está nuestro contacto por si tienes alguna duda</p>
    <h2>¡Habla con nosotros!</h2>
    <p>Mándanos un mensaje o correo y te responderemos en seguida</p>
    <ul class="contactos">
      <li><a href="{WA_CONSULTA}">{WA_SVG}<span>Número de WhatsApp<b>7288-1430</b>Aprieta aquí para enviar un mensaje</span></a></li>
      <li><a href="mailto:fragranceshopsv@gmail.com">{ico("correo")}<span>Correo electrónico<b>fragranceshopsv@gmail.com</b></span></a></li>
      <li><a href="https://www.instagram.com/fragranceshop_sv/">{ico("instagram")}<span>Cuenta de Instagram<b>@fragranceshop_sv</b></span></a></li>
      <li><a href="https://www.facebook.com/profile.php?id=100094362161016">{ico("facebook")}<span>Cuenta de Facebook<b>Fragrance Shop SV</b></span></a></li>
    </ul>
  </div>
  <img src="imagesandstuff/web/telefono.webp" width="700" height="620" alt="Un teléfono formado con botellas de perfume">
</section>''', "contact.html")


def main():
    global VERSION
    productos = json.loads((RAIZ / "productos.json").read_text(encoding="utf-8"))
    marcas = json.loads((RAIZ / "marcas.json").read_text(encoding="utf-8"))
    ids = [p["id"] for p in productos] + [p["pagina"] for p in productos]
    if len(ids) != len(set(ids)):
        raise SystemExit("Hay dos perfumes con el mismo id o la misma página en productos.json")
    for p in productos:
        malos = [a for a in p["aromas"] if a not in AROMAS]
        if malos or not p["aromas"] or not re.fullmatch(r"sproduct\w*\.html", p["pagina"]):
            raise SystemExit(f"Revisa aromas y página de {nombre_completo(p)}: {malos or p['pagina']}")

    preparar_imagenes(productos, marcas)
    catalogo = {
        "wa": WHATSAPP, 
        "aromas": {a: {"plural": pl, "total": sum(a in p["aromas"] for p in productos),
                       "repisa": [p["id"] for p in para_repisa(productos, a)]} for a, (_, pl) in AROMAS.items()},
        "productos": {p["id"]: {"m": p["marca"], "n": p["nombre"], "u": p["pagina"], "i": p["img"], "w": p["w"], "h": p["h"],
                                "a": p["alto"], "f": p["aromas"][0], "t": [[t["ml"], t["precio"]] for t in p["tamanos"]]} for p in productos},
    }
    js = "window.CATALOGO=" + json.dumps(catalogo, ensure_ascii=False, separators=(",", ":")) + ";\n"
    (RAIZ / "catalogo.js").write_text(js, encoding="utf-8")
    VERSION = hashlib.sha1((js + (RAIZ / "style.css").read_text() + (RAIZ / "script.js").read_text()).encode()).hexdigest()[:8]

    inicio(productos, marcas)
    tiendas(productos)
    paginas_marca(productos, marcas)
    paginas_producto(productos, marcas)
    info_y_contacto(marcas)

    vigentes = {p["pagina"] for p in productos} | {a for p in productos for a in p.get("alias", [])}
    for f in RAIZ.glob("sproduct*.html"):
        if f.name not in vigentes:
            f.unlink()
            print("Página borrada (ya no está en productos.json):", f.name)
    urls = ["", "shop.html", "fshop.html", "brand.html", "about.html", "contact.html"] + [m["pagina"] for m in marcas] + [p["pagina"] for p in productos]
    (RAIZ / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
                                      + "".join(f"<url><loc>{SITIO}{quote(u)}</loc></url>\n" for u in urls) + "</urlset>\n", encoding="utf-8")
    print(f"Listo: {len(productos)} perfumes, {len(marcas)} páginas de marca.")


if __name__ == "__main__":
    main()
