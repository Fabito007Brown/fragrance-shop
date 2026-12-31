"""Quita el fondo blanco de las fotos de perfumes a resolución completa.

El borde se busca en la foto original: todo lo blanco conectado con la orilla es fondo.
Cuando la foto trae sombra gris, la máscara de macOS (recortar.swift) solo sirve de guía
para saber de qué lado está la botella; el borde exacto sale de la foto.
"""
import cv2
import numpy as np

def disco(r):
    return cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1))


def rellenar(m):
    """Convierte en botella todo lo que no se alcanza desde la orilla de la foto."""
    g = cv2.copyMakeBorder(m, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0)
    cv2.floodFill(g, None, (0, 0), 128)
    return np.where(g[1:-1, 1:-1] == 128, 0, 255).astype(np.uint8)


def mayores(m, parte=.01):
    n, et, st, _ = cv2.connectedComponentsWithStats(m)
    if n < 2:
        return m
    tope = st[1:, cv2.CC_STAT_AREA].max() * parte
    buenos = [i for i in range(1, n) if st[i, cv2.CC_STAT_AREA] >= tope]
    return np.where(np.isin(et, buenos), 255, 0).astype(np.uint8)


def igualar_fondo(rgb):
    """Fotos con fondo gris muy claro dentro de un margen blanco: devuelve foto y color de fondo."""
    claro = rgb.min(2)
    cuenta = np.bincount(claro.ravel(), minlength=256)
    gris = 238 + int(cuenta[238:254].argmax())
    if cuenta[gris] < .12 * claro.size:
        return rgb, np.array([255, 255, 255])
    fondo = np.median(rgb[claro == gris], axis=0)
    g = cv2.copyMakeBorder((claro >= 254).astype(np.uint8), 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1)
    cv2.floodFill(g, None, (0, 0), 2)
    margen = cv2.dilate((g[1:-1, 1:-1] == 2).astype(np.uint8), disco(3)) > 0
    rgb = rgb.copy()
    rgb[margen] = fondo
    return rgb, fondo


def tinta(rgb, fondo):
    """Cuánto se aleja cada píxel del color de fondo."""
    return np.abs(cv2.medianBlur(rgb, 3).astype(np.int16) - fondo.astype(np.int16)).max(2).astype(np.uint8)


def silueta_blanco(t, guia, cierre=5, minimo=6, relativo=.13, nucleo=5):
    # El umbral sube junto a bordes fuertes, donde el JPG ensucia el blanco
    vecino = cv2.dilate(t, disco(13)).astype(np.float32)
    oscuro = (t > np.maximum(minimo, relativo * vecino)).astype(np.uint8) * 255
    # El centro de la botella nunca se borra, aunque sea blanca
    oscuro |= cv2.erode(guia, disco(nucleo))
    b = cierre + 2
    o = cv2.copyMakeBorder(oscuro, b, b, b, b, cv2.BORDER_CONSTANT, value=0)
    o = rellenar(cv2.morphologyEx(o, cv2.MORPH_CLOSE, disco(cierre)))
    o = cv2.morphologyEx(o, cv2.MORPH_OPEN, disco(3))
    return mayores(o[b:-b, b:-b])


def quitar_astillas(t, m, fondo_max=6, hondo=9):
    """Quita el blanco que queda en rincones junto a bordes oscuros, sin entrar a la botella."""
    dist = cv2.distanceTransform(cv2.copyMakeBorder(m, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=0), cv2.DIST_L2, 5)[1:-1, 1:-1]
    fuerte = cv2.dilate(t, disco(7)) > 70
    libre = (m == 0) | ((t <= fondo_max) & (dist <= hondo) & fuerte)
    libre = cv2.morphologyEx(libre.astype(np.uint8), cv2.MORPH_OPEN, disco(2))
    g = cv2.copyMakeBorder(libre, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=1)
    cv2.floodFill(g, None, (0, 0), 2)
    return mayores(np.where(g[1:-1, 1:-1] == 2, 0, m).astype(np.uint8))


def silueta_sombra(rgb, t, blanca, guia, margen=12, pendiente=9):
    """Quita sombras: gris liso conectado con el fondo, hasta el primer borde marcado."""
    s = cv2.GaussianBlur(rgb, (0, 0), 1).astype(np.float32)
    dx = cv2.Sobel(s, cv2.CV_32F, 1, 0, scale=.25)
    dy = cv2.Sobel(s, cv2.CV_32F, 0, 1, scale=.25)
    borde = np.sqrt(dx ** 2 + dy ** 2).max(2)
    neutro = (rgb.max(2).astype(int) - rgb.min(2)) < 26
    dentro = cv2.erode(guia, disco(margen))
    liso = ((borde < pendiente) & neutro & (t < 150) & (dentro == 0)) | (blanca == 0)
    liso = cv2.morphologyEx(liso.astype(np.uint8) * 255, cv2.MORPH_OPEN, disco(2))
    g = cv2.copyMakeBorder(liso, 1, 1, 1, 1, cv2.BORDER_CONSTANT, value=255)
    cv2.floodFill(g, None, (0, 0), 128)
    fuera = (g[1:-1, 1:-1] == 128) | (cv2.dilate(guia, disco(margen)) == 0)
    marcas = np.zeros(guia.shape, np.int32)
    marcas[fuera] = 1
    marcas[(dentro > 0) & (blanca > 0)] = 2
    cv2.watershed(np.clip(s, 0, 255).astype(np.uint8), marcas)
    m = cv2.dilate(rellenar((marcas == 2).astype(np.uint8) * 255), disco(1))
    return mayores(cv2.morphologyEx(m, cv2.MORPH_OPEN, disco(6)))


def alisar_lado(m, alfa, tope, ventana=61):
    """Endereza el perfil izquierdo como lo haría una pluma: línea o curva suave, con
    precisión menor a un píxel. Donde hay detalle real (puntas, adornos) no toca nada."""
    filas = np.nonzero(m.any(1))[0]
    x = np.argmax(m > 0, axis=1).astype(np.float32)
    k = np.arange(-(ventana // 2), ventana // 2 + 1)
    base = np.vander(k / k.max(), 3, increasing=True)
    pinv = np.linalg.pinv(base)
    nuevo = np.full(len(x), np.nan)
    y0, y1 = filas[0], filas[-1]
    for y in range(y0, y1 + 1):
        a = min(max(y + k[0], y0), max(y0, y1 - ventana + 1))
        v = x[a:a + ventana]
        if len(v) < ventana:
            continue
        coef = pinv @ v
        res = v - base @ coef
        if np.abs(res).max() <= tope:
            u = (y - a - ventana // 2) / k.max()
            nuevo[y] = coef[0] + coef[1] * u + coef[2] * u * u
    col = np.arange(m.shape[1], dtype=np.float32)
    for y in np.nonzero(~np.isnan(nuevo))[0]:
        n = int(max(nuevo[y], x[y]) + 4)
        alfa[y, :n] = np.clip(col[:n] - nuevo[y] - .1, 0, 1)


def alisar(m, alfa, tope):
    for giro in (0, 2, 1, 3):
        alisar_lado(np.rot90(m, giro), np.rot90(alfa, giro), tope)


def recortar(rgb, guia, sombra=False, huecos=(), contorno=None, incluir=None, tapa=None, suave=None, tope=None, **ajuste):
    """Devuelve la botella RGBA recortada al ras.

    sombra: la foto trae sombra o reflejo.
    huecos: un punto [x, y] dentro de cada hueco.
    tapa: contorno de la tapa trazado a mano; manda desde arriba hasta su punto más bajo.
    tope: cuántos píxeles de ondulación se enderezan.
    contorno: puntos que limitan la botella a mano.  incluir: zona que siempre es botella.
    Los puntos van en píxeles de la foto original.
    """
    rgb, fondo = igualar_fondo(rgb)
    guia = (guia > 127).astype(np.uint8) * 255
    t = tinta(rgb, fondo)
    b = {k: ajuste.pop(k) for k in ("cierre", "minimo", "relativo", "nucleo") if k in ajuste}
    m = silueta_blanco(t, guia, **b)
    if not sombra:
        m = quitar_astillas(t, m)
    if sombra:
        m = silueta_sombra(rgb, t, m, guia, **ajuste)
    if contorno:
        z = np.zeros_like(m)
        cv2.fillPoly(z, [np.array(contorno, np.int32)], 255)
        m = mayores(m & z)
    if incluir:
        cv2.fillPoly(m, [np.array(incluir, np.int32)], 255)
    if tapa:
        z = np.zeros_like(m)
        cv2.fillPoly(z, [np.array(tapa).round().astype(np.int32)], 255)
        y = int(max(p[1] for p in tapa)) - 1
        m[:y] = z[:y]
    if len(huecos):
        _, et = cv2.connectedComponents((t < 8).astype(np.uint8), connectivity=4)
        for x, y in huecos:
            m[cv2.dilate((et == et[y, x]).astype(np.uint8), disco(1)) > 0] = 0
    suave = suave or (2.6 if sombra else 1.7)
    d = cv2.GaussianBlur(m.astype(np.float32) / 255, (0, 0), suave)
    # Rampa de un píxel y medio, metida medio píxel hacia adentro
    alfa = np.clip((d - .5) * suave * 2.5 / 1.5 - .1, 0, 1)
    alisar(m, alfa, tope or (3.5 if sombra else 2.2))
    # El color de la orilla se toma del interior para que no quede un filo blanco
    nucleo = cv2.erode(m, disco(4 if tapa else 3 if sombra else 2))
    _, et = cv2.distanceTransformWithLabels(255 - nucleo, cv2.DIST_L2, 5, labelType=cv2.DIST_LABEL_PIXEL)
    ys, xs = np.nonzero(nucleo)
    tabla = np.zeros((et.max() + 1, 3), np.uint8)
    tabla[et[ys, xs]] = rgb[ys, xs]
    color = np.where(nucleo[..., None] > 0, rgb, tabla[et])
    ys, xs = np.nonzero(alfa > .02)
    c = np.s_[ys.min():ys.max() + 1, xs.min():xs.max() + 1]
    return np.dstack([color, (alfa * 255).round().astype(np.uint8)])[c]
