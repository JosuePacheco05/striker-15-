# Visión del STRIKER-15: cancha verde, LA pelota (blanca con manchas negras, como balón) y las dos porterías
# (la de fondo ROJO y la de fondo NARANJA). Solo procesamiento clásico de imágenes: color (Lab), morfología,
# contornos y geometría. Sin redes neuronales.
#
# Idea general (todo se mide contra el pasto de cada imagen, así aguanta luz cálida, de día o con sombras):
#   1. Pasto: se mide su color en la parte de abajo de la imagen (ahí siempre hay cancha) y se busca ese verde
#      en el espacio de color Lab. El canal a* dice qué tan verde es algo; las paredes, la pelota y las
#      porterías casi no tienen verde, así que no se confunden con el pasto.
#   2. Cancha: las piezas grandes de pasto pegadas entre sí (las líneas blancas lo parten) y su contorno convexo.
#      La orilla de arriba de la cancha es donde empiezan las paredes.
#   3. Pelota: solo hay UNA y es blanca con manchas negras. Se buscan manchas que no son pasto, dentro de la
#      cancha, con forma de círculo (o de su mitad de arriba: con la luz de arriba la parte de abajo queda
#      oscura y verdosa) y con parte blanca. Cada candidata recibe una calificación y se queda la mejor:
#        - redonda, blanca y CON MANCHAS NEGRAS (de cerca y a media distancia se exigen: una línea blanca,
#          un cruce de líneas o un reflejo no tienen negro),
#        - de un tamaño que cuadra con su distancia: lo que está más abajo en la imagen está más cerca y se ve
#          más grande. Se mide contra la línea de la pared del fondo, así no importa cómo esté puesta la cámara,
#        - si está pegada a una línea blanca, debe tener negro (si no, es un pedazo de línea).
#   4. Porterías: atrás de cada portería hay una lámina de color: ROJA en una y NARANJA en la otra. Se buscan
#      esos colores por su tono en Lab (ángulo entre a* y b*) y se acepta solo una mancha de color cuyo borde
#      de abajo toca la orilla de la cancha (donde está la boca de la portería). Así una mochila roja o una
#      playera atrás de la pared no cuentan. En la página se calibra el color de cada una con la luz del momento
#      y se elige en cuál meter gol.
import json
import os

import cv2
import numpy as np

# ---------------- Ajustes ----------------
VERDE_RELATIVO = 0.5        # un pixel es pasto si es al menos la mitad de verde (a*) que el pasto medido
FRANJA_ROBOT = 400          # de esta fila hacia abajo está la garra: siempre cuenta como cancha

# Pelota (blanca con manchas negras)
BLANCO_CROMA = 0.80         # blanco = color más apagado que el pasto (la cámara web le da un tono amarillento)
BLANCO_BRILLO = 0.85        # ... y no más oscuro que 0.85 x el brillo del pasto
PARTE_BLANCA_MIN = 0.15     # al menos esta fracción de la mancha debe ser blanca
PARECIDO_CIRCULO = 0.60     # qué tanto coincide la mancha con un círculo o con su mitad de arriba (0 a 1)
RADIO_MIN = 4               # px (pelota muy lejos)
NEGRO_BRILLO = 0.70         # negro del balón = más oscuro que 0.7 x el brillo del pasto y sin color
NEGRO_DESDE_RADIO = 9       # px: de este radio para arriba (cerca o a media distancia) se exigen manchas negras
NEGRO_MIN = 0.03            # ... al menos esta fracción de la pelota debe verse negra (el balón tiene ~20 %)
RADIO_MIN_PROF = 0.035      # radio mínimo = 0.05 x (px entre la pelota y la línea de la pared del fondo)
NEGRO_MIN_BALON = 0.02      # LA pelota es blanca CON negro: al menos 2 % del círculo debe verse negro
BRILLO_MIN_BALON = 1.35     # ... y su blanco al menos 1.35 veces más claro que el pasto (las manchas del pasto no)
NEGRO_LEJOS = 0.02          # más chica (lejos): con un poquito de negro basta; sin negro debe estar sola en el pasto
ANILLO_CLARO_MAX = 0.03     # ... (casi nada blanco alrededor: una línea sigue de los dos lados)
BLANCO_LEJOS = 1.35         # ... y ser muy blanca (1.55 x el brillo del pasto; las líneas lejanas se ven grises)

ALTO_PERMISO = 70           # px arriba de la línea de la pared donde puede asomarse una pelota pegada a ella
MAS_CLARA_QUE_PARED = 30    # la parte blanca de esa pelota es así de más clara que la pared

# Porterías: color de la lámina de atrás (tono = ángulo en grados entre a* y b* de Lab; rojo ~ 18, naranja ~ 44)
COLORES_META = {
    "roja": {"tono": 15.0, "ancho_tono": 20.0, "croma_min": 14.0, "L_min": 4.0},
    "naranja": {"tono": 46.0, "ancho_tono": 14.0, "croma_min": 40.0, "L_min": 45.0},
}
AREA_MIN_META = 40          # px: la mancha de color de una portería lejana es más grande que esto

k3 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
k5 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5))
k9 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
k15 = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
k_union = cv2.getStructuringElement(cv2.MORPH_RECT, (71, 71))


# ---------------- 1. Pasto ----------------
def medir_pasto(lab):
    """Color típico del pasto (L, a*, b*), medido abajo de la imagen. None si no se ve pasto."""
    h, w = lab.shape[:2]
    for region in (lab[h // 2:, w // 8: w - w // 8], lab):
        p = region.reshape(-1, 3)[::3].astype(np.int16)
        a, b = p[:, 1] - 128, p[:, 2] - 128
        pasto = p[(a < -5) & (b > 0) & (p[:, 0] > 25)]
        if len(pasto) > 0.03 * len(p):
            L, a, b = np.median(pasto, axis=0)
            return float(L), float(a - 128), float(b - 128)
    return None


def mascara_verde(lab, ref):
    if ref is None:
        return np.zeros(lab.shape[:2], np.uint8)
    a = lab[:, :, 1].astype(np.int16) - 128
    b = lab[:, :, 2].astype(np.int16) - 128
    verde = (a < VERDE_RELATIVO * ref[1]) & (b > 0) & (lab[:, :, 0] > 20)
    return cv2.morphologyEx(verde.astype(np.uint8) * 255, cv2.MORPH_OPEN, k3)


# ---------------- 2. Cancha ----------------
def zona_cancha(verde, L=None):
    """Zona de la cancha (contorno convexo del pasto), la orilla lejana (para cada columna, la fila donde
    empieza el pasto; -1 si ahí no hay cancha) y el permiso: lugares arriba de la orilla donde algo tapa la
    pared (una pelota pegada a la pared o en la esquina) y se permite buscar la parte blanca de la pelota."""
    h, w = verde.shape
    zona = np.zeros_like(verde)
    permiso = np.zeros_like(verde)
    orilla = np.full(w, -1, int)
    linea = np.full(w, float(FRANJA_ROBOT))
    m = cv2.morphologyEx(verde, cv2.MORPH_OPEN, k5)
    n, etiquetas, stats, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    piezas = [i for i in range(1, n) if stats[i, cv2.CC_STAT_AREA] > 0.01 * h * w]
    if piezas:
        # pieza principal: la que tiene más pasto en la mitad de abajo (donde está el robot)
        abajo = [np.count_nonzero(etiquetas[h // 2:] == i) for i in piezas]
        aceptadas = np.isin(etiquetas, [piezas[int(np.argmax(abajo))]])
        resto = [i for i in piezas if i != piezas[int(np.argmax(abajo))]]
        for _ in range(6):                       # las líneas blancas parten el pasto: junta las piezas vecinas
            cerca = cv2.dilate(aceptadas.astype(np.uint8), k_union) > 0    # (de cerca una línea mide 30 px o más)
            nuevas = [i for i in resto if np.any(cerca & (etiquetas == i))]
            if not nuevas:
                break
            aceptadas |= np.isin(etiquetas, nuevas)
            resto = [i for i in resto if i not in nuevas]
        pasto = aceptadas.astype(np.uint8) * 255
        if cv2.countNonZero(pasto) > 0.04 * h * w:
            contornos = cv2.findContours(pasto, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]
            cv2.fillConvexPoly(zona, cv2.convexHull(np.vstack(contornos)), 255)
            cols = pasto[:FRANJA_ROBOT] > 0
            hay = cols.any(axis=0)
            orilla = np.where(hay, np.argmax(cols, axis=0), -1)
            validas = np.where(orilla >= 0)[0]
            if len(validas) > 9:                 # mediana de 9 columnas: quita picos sueltos
                pad = np.pad(orilla[validas], 4, mode="edge")
                orilla[validas] = np.median(np.lib.stride_tricks.sliding_window_view(pad, 9), axis=1)
            # El contorno convexo mete una franjita de pared arriba de la orilla real: se quita.
            o = np.where(orilla >= 0, orilla, FRANJA_ROBOT).astype(np.float32)
            pad = np.pad(o, 30, mode="edge")
            linea = np.median(np.lib.stride_tricks.sliding_window_view(pad, 61), axis=1)   # la pared, sin bultos
            filas = np.arange(h)[:, None]
            zona[filas < np.clip(linea - 2, 0, h)[None, :]] = 0
            # Arriba de la línea de la pared se permite buscar lo que es mucho más claro que la pared
            # (la parte blanca de una pelota pegada a la pared, en la esquina o justo enfrente de la pared).
            if L is not None:
                Lf = L.astype(np.int16)
                k = np.arange(3, 11)[:, None]          # brillo de la pared: justo arriba de la orilla
                yy = np.clip(linea[None, :].astype(int) - k, 0, h - 1)
                pared_col = np.median(Lf[yy, np.arange(w)[None, :]], axis=0)
                pad = np.pad(pared_col, 60, mode="edge")
                pared = np.median(np.lib.stride_tricks.sliding_window_view(pad, 121), axis=1)  # sin la pelota
                # alto de la pared en la imagen: primer borde horizontal fuerte arriba de la orilla (lo de más arriba
                # es el fondo del cuarto y ahí nunca hay pelota: el balón mide 3.5 cm y la pared 4.3 cm)
                Ey = cv2.blur(np.abs(cv2.Sobel(L.astype(np.float32), cv2.CV_32F, 0, 1, ksize=3)), (15, 1))
                kk = np.arange(4, ALTO_PERMISO)[:, None]
                ff = linea[None, :].astype(int) - kk
                P = np.where(ff >= 0, Ey[np.clip(ff, 0, h - 1), np.arange(w)[None, :]], 0)
                fuerte = P >= np.maximum(0.35 * P.max(axis=0), 30)[None, :]
                alto_col = np.where(fuerte.any(axis=0), np.argmax(fuerte, axis=0) + 4, ALTO_PERMISO).astype(np.float32)
                pad = np.pad(alto_col, 60, mode="edge")
                alto_pared = np.median(np.lib.stride_tricks.sliding_window_view(pad, 121), axis=1)   # sin la pelota
                alto_pared = np.clip(alto_pared + 2, 6, ALTO_PERMISO)
                banda = ((filas < linea[None, :] - 2) & (filas >= linea[None, :] - alto_pared[None, :])
                         & (orilla >= 0)[None, :])
                # lo que es mucho más claro (blanco del balón) o mucho más oscuro (negro del balón) que la pared
                permiso[banda & (np.abs(Lf - pared[None, :]) > MAS_CLARA_QUE_PARED)] = 255
                # pelota cerca (grande): su blanco es mucho más claro que todo lo que hay arriba de la orilla
                k2 = np.arange(3, ALTO_PERMISO)[:, None]
                yy2 = np.clip(linea[None, :].astype(int) - k2, 0, h - 1)
                arriba_col = np.median(Lf[yy2, np.arange(w)[None, :]], axis=0)
                pad = np.pad(arriba_col, 40, mode="edge")
                arriba = np.median(np.lib.stride_tricks.sliding_window_view(pad, 81), axis=1)
                banda2 = (filas < linea[None, :] - 2) & (filas >= linea[None, :] - ALTO_PERMISO) & (orilla >= 0)[None, :]
                permiso[banda2 & (Lf > arriba[None, :] + MAS_CLARA_QUE_PARED)] = 255
    zona[FRANJA_ROBOT:, :] = 255                 # la pelota dentro de la garra tapa el pasto: siempre cuenta
    return zona, orilla, permiso, linea


# ---------------- 3. Pelota ----------------
def buscar_pelotas(lab, zona, verde, ref, permiso=None, linea=None, lab_crudo=None, excluir=None):
    """Detector de pelota del lunes (el que sí la veía con la cámara del robot): manchas redondas con parte
    blanca dentro de la cancha. Lista de (x, y, radio, calificación), LA MEJOR PRIMERO: entre varias gana la
    que se parece más al balón (redonda y con manchas negras). Las láminas roja y naranja no cuentan."""
    h, w = verde.shape
    objetos = cv2.bitwise_and(zona, cv2.bitwise_not(verde))
    if excluir is not None:
        objetos[excluir > 0] = 0
    if ref is None:
        return [], objetos
    L = lab[:, :, 0].astype(np.int16)
    a = lab[:, :, 1].astype(np.int16) - 128
    b = lab[:, :, 2].astype(np.int16) - 128
    croma_pasto = np.hypot(ref[1], ref[2])
    croma = np.hypot(a, b)
    blanco = (((croma < BLANCO_CROMA * croma_pasto) & (L > BLANCO_BRILLO * ref[0]))
              | ((croma < max(0.8 * croma_pasto, 45)) & (L > ref[0] + 50) & (a > ref[1] * 0.3)))  # luz cálida
    if permiso is not None and cv2.countNonZero(permiso):            # pelota pegada a la pared o en la esquina
        pegada = ((permiso > 0) & (verde == 0) & blanco).astype(np.uint8) * 255
        pegada = cv2.morphologyEx(pegada, cv2.MORPH_OPEN, k3)
        for c in cv2.findContours(pegada, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            if cv2.contourArea(c) > 20:                              # la sombra de abajo de la pelota deja un hueco:
                cv2.fillConvexPoly(objetos, cv2.convexHull(c), 255)  # se rellena con su contorno convexo
    objetos = cv2.morphologyEx(objetos, cv2.MORPH_OPEN, k3)
    objetos = cv2.morphologyEx(objetos, cv2.MORPH_CLOSE, k5, iterations=2)   # rellena los pentágonos negros
    n_obj, et_obj, st_obj, _ = cv2.connectedComponentsWithStats(objetos, connectivity=8)

    candidatos = []
    # tres versiones: tal cual, y sin líneas delgadas (pelota sobre una línea blanca, cerca o lejos)
    versiones = (objetos, cv2.morphologyEx(objetos, cv2.MORPH_OPEN, k9), cv2.morphologyEx(objetos, cv2.MORPH_OPEN, k15))
    for version, m in enumerate(versiones):
        for c in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            bx, by, bw, bh = cv2.boundingRect(c)
            if bw < 2 * RADIO_MIN or cv2.contourArea(c) < 25:
                continue
            toca_lado = bx == 0 or bx + bw >= w
            r = max(bw, bh) / 2 if toca_lado else bw / 2          # en la orilla de la imagen se ve cortada
            if not 0.3 * 2 * r <= bh <= 1.3 * 2 * r:
                continue                                           # muy aplastada (línea) o muy alta (pata, poste)
            mancha = np.zeros((bh, bw), np.uint8)
            cv2.drawContours(mancha, [c - np.array([bx, by], np.int32)], -1, 1, -1)
            mancha = mancha > 0
            # círculo de ese radio pegado arriba de la mancha (si solo se ve la mitad clara, coincide con su parte de arriba)
            cx = bx + bw / 2 if not toca_lado else (bx + bw - r if bx == 0 else bx + r)
            cy = by + r
            yy, xx = np.mgrid[by:by + bh, bx:bx + bw]
            circulo = (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= r * r
            union = np.count_nonzero(mancha | circulo)
            parecido = np.count_nonzero(mancha & circulo) / union if union else 0
            if parecido < PARECIDO_CIRCULO:
                continue
            cxi = int(min(max(cx, 0), w - 1))
            if linea is not None and by < linea[cxi] - 3:
                # se asoma arriba de la línea de la pared (pelota junto a la pared o en la esquina):
                # se pide una forma más clara, con la parte de arriba bien redonda
                if parecido < 0.72 or (version > 0 and parecido < 0.74) or not tapa_redonda(mancha, cx - bx, r):
                    continue
                if by + bh < linea[cxi] - 0.5 * r:
                    # solo se distingue la parte de arriba: debe ser muy clara y el círculo completo
                    # debe llegar al piso junto a la pared (si flota más arriba, es parte de la pared)
                    muy_clara = np.median(L[by:by + bh, bx:bx + bw][mancha]) > ref[0] + 50
                    if not (muy_clara and by + 2 * r >= linea[cxi] - 0.6 * r):
                        continue
            llena = objetos[by:by + bh, bx:bx + bw][mancha].mean() / 255     # un anillo (círculo central) no está lleno
            parte_blanca = blanco[by:by + bh, bx:bx + bw][mancha].mean()
            if llena < 0.7 or parte_blanca < PARTE_BLANCA_MIN:
                continue
            if not mas_gruesa_que_su_linea(et_obj, st_obj, mancha, bx, by, r):
                continue                                           # cruce de líneas o pedazo de línea curva
            candidatos.append((int(cx), int(cy), int(round(r)), round(float(parecido), 2)))
    # quita repetidos (la misma pelota encontrada en varias versiones): se queda con la de mejor forma
    candidatos.sort(key=lambda p: -p[3])
    pelotas = []
    for p in candidatos:
        if all(np.hypot(p[0] - q[0], p[1] - q[1]) > max(p[2], q[2]) for q in pelotas):
            pelotas.append(p)
    # calificación: redonda + manchas negras del balón (así gana el balón y no una línea o un brillo)
    lc = lab_crudo if lab_crudo is not None else lab
    Lc = lc[:, :, 0].astype(np.int16)
    cc = np.hypot(lc[:, :, 1].astype(np.int16) - 128, lc[:, :, 2].astype(np.int16) - 128)
    croma_pasto = max(float(np.hypot(ref[1], ref[2])), 10.0)
    cerca_obj = cv2.dilate(objetos, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (21, 21)))   # el negro debe ser
                                                 # parte de la pelota (no su sombra lejana ni el fondo de atrás)
    calificadas = []
    for (x, y, r, parecido) in pelotas:
        if linea is not None and r < RADIO_MIN_PROF * (min(y + r, h) - float(linea[min(max(x, 0), w - 1)])):
            continue                                       # muy chica para estar tan cerca: brillo del pasto
        negro, blanco, brillo = patron_balon(Lc, cc, ref, croma_pasto, x, y, r, cerca_obj)
        if not (NEGRO_MIN_BALON <= negro <= 0.6):
            continue                                       # sin manchas negras: mancha blanca de la cancha, línea, papel...
        if blanco < 0.25 or brillo < BRILLO_MIN_BALON:
            continue                                       # no es lo bastante blanco: brillo del pasto o sombra
        calificadas.append((x, y, r, round(float(parecido * (1.0 + 3.0 * min(negro, 0.2))), 3)))
    calificadas.sort(key=lambda p: -p[3])
    return calificadas, objetos


def buscar_pelotas_estricta(lab, zona, verde, ref, permiso=None, linea=None, lab_crudo=None, excluir=None):
    """La pelota: lista de candidatas (x, y, radio, calificación), LA MEJOR PRIMERO (solo hay una pelota).
    También devuelve la máscara de objetos (lo que no es pasto dentro de la cancha).
    excluir: pixeles que no pueden ser pelota (las láminas roja y naranja de las porterías)."""
    h, w = verde.shape
    objetos = cv2.bitwise_and(zona, cv2.bitwise_not(verde))
    if excluir is not None:
        objetos[excluir > 0] = 0
    if ref is None:
        return [], objetos
    L = lab[:, :, 0].astype(np.int16)
    a = lab[:, :, 1].astype(np.int16) - 128
    b = lab[:, :, 2].astype(np.int16) - 128
    croma_pasto = max(float(np.hypot(ref[1], ref[2])), 10.0)
    croma = np.hypot(a, b)
    blanco = (((croma < BLANCO_CROMA * croma_pasto) & (L > BLANCO_BRILLO * ref[0]))
              | ((croma < max(0.8 * croma_pasto, 45)) & (L > ref[0] + 50) & (a > ref[1] * 0.3)))  # luz cálida
    # negro del balón: se mide en la imagen sin suavizar (las manchas lejanas son chiquitas)
    lc = lab_crudo if lab_crudo is not None else lab
    Lc = lc[:, :, 0].astype(np.int16)
    cc = np.hypot(lc[:, :, 1].astype(np.int16) - 128, lc[:, :, 2].astype(np.int16) - 128)
    negro = (Lc < NEGRO_BRILLO * ref[0]) & (cc < croma_pasto)          # (la cámara web le da algo de color al negro)
    claro = (Lc > ref[0] + 25) & (cc < 0.6 * croma_pasto)                 # blanco o casi (líneas, pelota)
    if permiso is not None and cv2.countNonZero(permiso):            # pelota pegada a la pared o en la esquina
        sin_color = croma < max(0.6 * croma_pasto, 25)                   # el balón es blanco y negro (sin color)
        pegada = ((permiso > 0) & (verde == 0) & sin_color)
        if excluir is not None:
            pegada &= excluir == 0
        pegada = cv2.morphologyEx(pegada.astype(np.uint8) * 255, cv2.MORPH_CLOSE, k3)
        for c in cv2.findContours(pegada, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            if cv2.contourArea(c) <= 20:
                continue
            x_, y_, w_, h_ = cv2.boundingRect(c)
            if linea is not None and y_ + h_ < float(np.min(linea[x_:x_ + w_])) - 2:
                continue                                             # no llega al piso: es el fondo, no la pelota
            cv2.fillConvexPoly(objetos, cv2.convexHull(c), 255)      # la sombra de abajo de la pelota deja un hueco:
                                                                     # se rellena con su contorno convexo
    objetos = cv2.morphologyEx(objetos, cv2.MORPH_OPEN, k3)
    objetos = cv2.morphologyEx(objetos, cv2.MORPH_CLOSE, k5, iterations=2)   # rellena las manchas negras
    n_obj, et_obj, st_obj, _ = cv2.connectedComponentsWithStats(objetos, connectivity=8)

    candidatos = []
    # tres versiones: tal cual, y sin líneas delgadas (pelota sobre una línea blanca, cerca o lejos)
    versiones = (objetos, cv2.morphologyEx(objetos, cv2.MORPH_OPEN, k9), cv2.morphologyEx(objetos, cv2.MORPH_OPEN, k15))
    for version, m in enumerate(versiones):
        for c in cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)[0]:
            bx, by, bw, bh = cv2.boundingRect(c)
            if bw < 2 * RADIO_MIN or cv2.contourArea(c) < 25:
                continue
            toca_lado = bx == 0 or bx + bw >= w
            r = max(bw, bh) / 2 if toca_lado else bw / 2          # en la orilla de la imagen se ve cortada
            if not 0.3 * 2 * r <= bh <= 1.3 * 2 * r:
                continue                                           # muy aplastada (línea) o muy alta (pata, poste)
            mancha = np.zeros((bh, bw), np.uint8)
            cv2.drawContours(mancha, [c - np.array([bx, by], np.int32)], -1, 1, -1)
            mancha = mancha > 0
            # círculo de ese radio pegado arriba de la mancha (si solo se ve la mitad clara, coincide con su parte de arriba)
            cx = bx + bw / 2 if not toca_lado else (bx + bw - r if bx == 0 else bx + r)
            cy = by + r
            yy, xx = np.mgrid[by:by + bh, bx:bx + bw]
            circulo = (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= r * r
            union = np.count_nonzero(mancha | circulo)
            parecido = np.count_nonzero(mancha & circulo) / union if union else 0
            if parecido < PARECIDO_CIRCULO:
                continue
            cxi = int(min(max(cx, 0), w - 1))
            # tamaño contra distancia: entre más abajo de la pared del fondo, más cerca y más grande debe verse
            if linea is not None and r < RADIO_MIN_PROF * (min(cy + r, h) - float(linea[cxi])):
                continue                                           # muy chica para estar tan cerca: brillo del pasto
            if linea is not None and by < linea[cxi] - 3:
                # se asoma arriba de la línea de la pared (pelota junto a la pared o en la esquina):
                # se pide una forma más clara, con la parte de arriba bien redonda
                if parecido < 0.72 or (version > 0 and parecido < 0.74) or not tapa_redonda(mancha, cx - bx, r):
                    continue
                if by + bh < linea[cxi] - 0.5 * r:
                    # solo se distingue la parte de arriba: debe ser muy clara y el círculo completo
                    # debe llegar al piso junto a la pared (si flota más arriba, es parte de la pared)
                    muy_clara = np.median(L[by:by + bh, bx:bx + bw][mancha]) > ref[0] + 50
                    if not (muy_clara and by + 2 * r >= linea[cxi] - 0.6 * r):
                        continue
            llena = objetos[by:by + bh, bx:bx + bw][mancha].mean() / 255     # un anillo (círculo central) no está lleno
            parte_blanca = blanco[by:by + bh, bx:bx + bw][mancha].mean()
            if llena < 0.7 or parte_blanca < PARTE_BLANCA_MIN:
                continue
            # manchas negras del balón (dentro del círculo, sin la orillita)
            parte_negra = negro_en_circulo(Lc, cc, ref, croma_pasto, cx, cy, r)
            if r >= NEGRO_DESDE_RADIO and parte_negra < NEGRO_MIN:
                continue                                           # grande y sin negro: línea, reflejo, papel...
            if not mas_gruesa_que_su_linea(et_obj, st_obj, mancha, bx, by, r):
                continue                                           # cruce de líneas o pedazo de línea curva
            if parte_negra < NEGRO_LEJOS and not sola_y_muy_blanca(claro, Lc, ref, cx, cy, r, et_obj, st_obj, mancha, bx, by):
                continue                                           # chiquita y sin negro: pedazo de línea o brillo
            # calificación: redonda + blanca + con negro (+ un poco por tamaño: lo grande se ve más seguro)
            puntos = parecido * (0.6 + 0.4 * min(parte_blanca / 0.5, 1.0)) * (1.0 + 4.0 * min(parte_negra, 0.2))
            puntos *= min(1.0, 0.75 + r / 40.0)
            candidatos.append((int(cx), int(cy), int(round(r)), round(float(puntos), 3)))
    candidatos += centros_por_distancia(objetos, blanco, negro, ref, linea)
    # quita repetidos (la misma pelota encontrada en varias versiones): se queda con la mejor calificada
    candidatos.sort(key=lambda p: -p[3])
    pelotas = []
    for p in candidatos:
        if all(np.hypot(p[0] - q[0], p[1] - q[1]) > max(p[2], q[2]) for q in pelotas):
            pelotas.append(p)
    return pelotas, objetos                                        # la mejor calificada primero


def centros_por_distancia(objetos, blanco, negro, ref, linea, maximo=25):
    """Otra forma de encontrar la pelota cuando su mancha se junta con una línea gruesa o con la pared:
    el centro de un disco es el punto más lejano a su orilla (transformada de distancia). Se prueban esos picos
    como círculos completos y se califican igual (blanca, con negro, tamaño contra distancia)."""
    h, w = objetos.shape
    dist = cv2.distanceTransform(objetos, cv2.DIST_L2, 5)
    picos = (dist >= RADIO_MIN) & (dist >= cv2.dilate(dist, k9) - 1e-3)
    ys, xs = np.nonzero(picos)
    if len(ys) == 0:
        return []
    orden = np.argsort(-dist[ys, xs])
    elegidos = []
    for k in orden:                                   # quita picos repetidos (las líneas tienen muchos)
        y0, x0, d = int(ys[k]), int(xs[k]), float(dist[ys[k], xs[k]])
        if all((x0 - xe) ** 2 + (y0 - ye) ** 2 > max(d, de) ** 2 for xe, ye, de in elegidos):
            elegidos.append((x0, y0, d))
            if len(elegidos) >= maximo:
                break
    res = []
    for x0, y0, d in elegidos:
        r = d + 1.0
        if linea is not None and (r < RADIO_MIN_PROF * (min(y0 + r, h) - float(linea[x0]))
                                  or y0 < float(linea[x0]) - 0.25 * r):
            continue                                  # muy chica para su distancia, o arriba de la pared
        xa, ya, xb, yb = int(max(x0 - 2 * r, 0)), int(max(y0 - 2 * r, 0)), int(min(x0 + 2 * r + 1, w)), int(min(y0 + 2 * r + 1, h))
        yy, xx = np.mgrid[ya:yb, xa:xb]
        dd = (xx - x0) ** 2 + (yy - y0) ** 2
        circulo = dd <= r * r
        if np.count_nonzero(circulo) < 20:
            continue
        cubre = float((objetos[ya:yb, xa:xb][circulo] > 0).mean())
        anillo = (dd >= (1.35 * r) ** 2) & (dd <= (1.9 * r) ** 2)
        grueso_cerca = float(dist[ya:yb, xa:xb][anillo].max()) if anillo.any() else 0.0
        if cubre < 0.85 or grueso_cerca > 0.8 * d:
            continue                                  # no es un disco suelto: es parte de algo igual de grueso
        adentro = dd <= (0.85 * r) ** 2
        parte_blanca = float(blanco[ya:yb, xa:xb][circulo].mean())
        parte_negra = float(negro[ya:yb, xa:xb][adentro].mean())
        if parte_blanca < PARTE_BLANCA_MIN or (r >= NEGRO_DESDE_RADIO and parte_negra < NEGRO_MIN):
            continue
        if parte_negra < NEGRO_MIN:
            continue                                  # por este camino solo cuentan las que se ven con negro
        puntos = 0.9 * cubre * (0.6 + 0.4 * min(parte_blanca / 0.5, 1.0)) * (1.0 + 4.0 * min(parte_negra, 0.2))
        puntos *= min(1.0, 0.75 + r / 40.0)
        res.append((int(x0), int(y0), int(round(r)), round(float(puntos), 3)))
    return res


def negro_en_circulo(Lc, cc, ref, croma_pasto, cx, cy, r):
    """Fracción del círculo de la pelota que es negro del balón: mucho más oscuro que el blanco de la misma
    pelota y casi sin color. Se mide en todo el círculo (las manchas negras de la orilla a veces se pegan al pasto)."""
    h, w = Lc.shape
    xa, ya, xb, yb = int(max(cx - r, 0)), int(max(cy - r, 0)), int(min(cx + r + 1, w)), int(min(cy + r + 1, h))
    if xb <= xa or yb <= ya:
        return 0.0
    yy, xx = np.mgrid[ya:yb, xa:xb]
    adentro = (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= (0.85 * r) ** 2
    if not adentro.any():
        return 0.0
    Lin = Lc[ya:yb, xa:xb][adentro]
    tope = min(NEGRO_BRILLO * ref[0], 0.55 * float(np.percentile(Lin, 95)))
    return float(((Lin < tope) & (cc[ya:yb, xa:xb][adentro] < 0.8 * croma_pasto)).mean())


def patron_balon(Lc, cc, ref, croma_pasto, cx, cy, r, zona_cancha=None):
    """¿Es blanco CON negro, como el balón? Devuelve (parte negra, parte blanca, brillo del blanco / pasto),
    medidos dentro del círculo sin la franja de abajo (ahí cae la sombra de la pelota, que también es oscura)."""
    h, w = Lc.shape
    xa, ya, xb, yb = int(max(cx - r, 0)), int(max(cy - r, 0)), int(min(cx + r + 1, w)), int(min(cy + r + 1, h))
    if xb <= xa or yb <= ya:
        return 0.0, 0.0, 0.0
    yy, xx = np.mgrid[ya:yb, xa:xb]
    zona = ((xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2 <= (0.85 * r) ** 2) & (yy + 0.5 < cy + 0.7 * r)
    if np.count_nonzero(zona) < 6:
        return 0.0, 0.0, 0.0
    Lin = Lc[ya:yb, xa:xb][zona].astype(np.float32)
    cin = cc[ya:yb, xa:xb][zona]
    p95 = float(np.percentile(Lin, 95))
    negro = (Lin < min(NEGRO_BRILLO * ref[0], 0.55 * p95)) & (cin < 0.8 * croma_pasto)
    if zona_cancha is not None:                     # lo oscuro de atrás de la pared (fondo) no es negro del balón
        negro &= zona_cancha[ya:yb, xa:xb][zona] > 0
    blanco = (Lin > max(0.75 * p95, 0.85 * ref[0])) & (cin < max(0.8 * croma_pasto, 30))
    return float(negro.mean()), float(blanco.mean()), p95 / max(float(ref[0]), 1.0)


def sola_y_muy_blanca(claro, Lc, ref, cx, cy, r, etiquetas, stats, mancha, bx, by):
    """Para una pelota lejana donde no se alcanzan a ver las manchas negras: debe estar rodeada de pasto
    (una línea sigue de los dos lados) y ser de lo más blanco de la cancha (las líneas lejanas se ven grises)."""
    h, w = claro.shape
    xa, ya, xb, yb = int(max(cx - 3 * r - 3, 0)), int(max(cy - 3 * r - 3, 0)), int(min(cx + 3 * r + 4, w)), int(min(cy + 3 * r + 4, h))
    yy, xx = np.mgrid[ya:yb, xa:xb]
    d2 = (xx + 0.5 - cx) ** 2 + (yy + 0.5 - cy) ** 2
    anillo = (d2 > (1.3 * r + 1) ** 2) & (d2 < (3 * r + 2) ** 2)
    adentro = d2 <= (0.85 * r) ** 2
    if not anillo.any() or not adentro.any():
        return False
    if float(claro[ya:yb, xa:xb][anillo].mean()) > ANILLO_CLARO_MAX:
        return False
    if float(np.percentile(Lc[ya:yb, xa:xb][adentro], 90)) < BLANCO_LEJOS * ref[0]:
        return False
    return not pegada_a_algo(etiquetas, stats, mancha, bx, by, r)


def pegada_a_algo(etiquetas, stats, mancha, bx, by, r):
    """True si la mancha es parte de algo mucho más grande que ella (una línea blanca, la pared)."""
    bh, bw = mancha.shape
    ids = etiquetas[by:by + bh, bx:bx + bw][mancha]
    ids = ids[ids > 0]
    if len(ids) == 0:
        return False
    i = int(np.bincount(ids).argmax())
    x, y, ww, hh, area = stats[i]
    return area > 2.2 * np.pi * r * r or ww > 3.0 * 2 * r or hh > 3.0 * 2 * r


def tapa_redonda(mancha, cx, r):
    """La orilla de arriba de la mancha sigue el arco de un círculo (no es plana como una pared)."""
    bh, bw = mancha.shape
    xs = np.arange(int(bw * 0.1), int(bw * 0.9))
    xs = xs[mancha[:, xs].any(axis=0)]
    if len(xs) < 5:
        return False
    arriba = np.argmax(mancha[:, xs], axis=0)
    arco = r - np.sqrt(np.maximum(r * r - (xs + 0.5 - cx) ** 2, 0))
    return float(np.mean(np.abs(arriba - arco))) < 0.15 * r


def mas_gruesa_que_su_linea(etiquetas, stats, mancha, bx, by, r):
    """Si la mancha es parte de algo más grande (una línea blanca), la pelota debe ser mucho más gruesa
    que esa línea. Así un cruce de líneas no parece pelota, pero una pelota sobre una línea sí cuenta."""
    bh, bw = mancha.shape
    ids = etiquetas[by:by + bh, bx:bx + bw][mancha]
    ids = ids[ids > 0]
    if len(ids) == 0:
        return True
    i = int(np.bincount(ids).argmax())
    if stats[i, cv2.CC_STAT_AREA] < 1.8 * np.pi * r * r:
        return True                                                # la mancha está sola: no hay línea
    x, y, w, h = stats[i, :4]
    resto = (etiquetas[y:y + h, x:x + w] == i).astype(np.uint8)
    cx, cy = bx + bw / 2 - x, by + r - y
    cv2.circle(resto, (int(cx), int(cy)), int(r + 4), 0, -1)       # quita la pelota: queda la línea
    if cv2.countNonZero(resto) < 20:
        return True
    dist = cv2.distanceTransform(resto, cv2.DIST_L2, 3)
    grosor = 2 * float(np.percentile(dist[resto > 0], 90))
    return 2 * r >= 2.5 * grosor


# ---------------- 4. Porterías (lámina roja / lámina naranja) ----------------
ARCHIVO_PORTERIAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "porterias.json")
NOMBRES_META = ("roja", "naranja")


def cargar_porterias():
    try:
        with open(ARCHIVO_PORTERIAS, encoding="utf-8") as f:
            cal = json.load(f)
    except (OSError, ValueError):
        cal = {}
    if cal.get("objetivo") not in ("roja", "naranja", "cualquiera"):
        cal["objetivo"] = "cualquiera"
    for k in list(cal):                      # calibraciones viejas (A / B por forma) ya no sirven
        if k not in ("objetivo",) + NOMBRES_META:
            cal.pop(k)
    return cal


PORTERIAS = cargar_porterias()


def _guardar_archivo(cal):
    global PORTERIAS
    with open(ARCHIVO_PORTERIAS, "w", encoding="utf-8") as f:
        json.dump(cal, f, indent=1)
    PORTERIAS = cal


def colores_meta(cal=None):
    """Rangos de color de cada portería: los calibrados en la página o, si no, los de fábrica."""
    cal = PORTERIAS if cal is None else cal
    return {k: dict(cal.get(k) or COLORES_META[k]) for k in NOMBRES_META}


def _tono_croma(lab):
    a = lab[:, :, 1].astype(np.float32) - 128
    b = lab[:, :, 2].astype(np.float32) - 128
    croma = cv2.magnitude(a, b)
    tono = cv2.phase(a, b, angleInDegrees=True)                    # 0 a 360
    tono = np.where(tono > 180, tono - 360, tono)                   # -180 a 180 (el rojo queda cerca de 0)
    return tono, croma


def mascaras_meta(lab, cal=None):
    """Máscara de cada color de portería. Si un pixel cabe en las dos, se va con el tono más cercano."""
    tono, croma = _tono_croma(lab)
    L = lab[:, :, 0]
    col = colores_meta(cal)
    dif = {k: np.abs((tono - c["tono"] + 180) % 360 - 180) for k, c in col.items()}
    mas = {}
    for k, c in col.items():
        mas[k] = (dif[k] <= c["ancho_tono"]) & (croma >= c["croma_min"]) & (L >= c["L_min"])
    ambos = mas["roja"] & mas["naranja"]
    if ambos.any():
        roja_cerca = dif["roja"] <= dif["naranja"]
        mas["roja"] &= ~(ambos & ~roja_cerca)
        mas["naranja"] &= ~(ambos & roja_cerca)
    return {k: v.astype(np.uint8) * 255 for k, v in mas.items()}


def buscar_porteria_color(mascara, orilla):
    """La mancha de color de una portería: su borde de abajo debe tocar la orilla de la cancha (la boca de la
    portería está al ras del pasto). Devuelve (x, y, ancho, alto) con el borde de abajo en la orilla, o None."""
    h, w = mascara.shape
    m = cv2.morphologyEx(mascara, cv2.MORPH_OPEN, k3)
    m = cv2.morphologyEx(m, cv2.MORPH_CLOSE, k5)
    n, et, st, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    mejor, mejor_area = None, 0
    for i in range(1, n):
        x, y, ww, hh, area = st[i]
        if area < AREA_MIN_META or ww < 8 or area < mejor_area:
            continue
        sub = et[y:y + hh, x:x + ww] == i
        hay = sub.any(axis=0)
        abajo = (y + hh - 1 - np.argmax(sub[::-1, :], axis=0))[hay]       # fila más baja del color, por columna
        cols = np.arange(x, x + ww)[hay]
        o = np.asarray(orilla)[cols]
        con_pasto = o >= 0
        if con_pasto.mean() >= 0.5:
            sep = o[con_pasto] - abajo[con_pasto]                          # el pasto empieza justo abajo del color
            if not (-4 <= float(np.median(sep)) <= max(8.0, 0.35 * hh)):
                continue                                                   # flota arriba de la pared: no es la boca
            fondo = int(np.median(o[con_pasto]))
        elif y + hh >= h - 2:                                              # muy cerca: el color llega hasta abajo
            fondo = h
        else:
            continue
        mejor, mejor_area = (int(x), int(y), int(ww), max(int(fondo - y), int(hh))), int(area)
    return mejor


def medir_color_meta(lab, rect):
    """Color de la lámina dentro de un recuadro (para calibrar): tono, ancho de tono, croma y brillo mínimos."""
    x, y, w, h = [int(v) for v in rect]
    sub = lab[max(y, 0):y + h, max(x, 0):x + w]
    if sub.size == 0:
        return None
    tono, croma = _tono_croma(sub)
    L = sub[:, :, 0].astype(np.float32)
    rojizo = (croma >= 8) & (tono > -45) & (tono < 80)                    # familia rojo-naranja
    if np.count_nonzero(rojizo) < 30:
        return None
    t, c, l = tono[rojizo], croma[rojizo], L[rojizo]
    # se queda con el grupo de pixeles más colorido (la lámina), no con la orilla del marco
    fuerte = c >= np.percentile(c, 40)
    t, c, l = t[fuerte], c[fuerte], l[fuerte]
    centro = float(np.median(t))
    ancho = float(max(8.0, min(22.0, (np.percentile(t, 90) - np.percentile(t, 10)) / 2 + 7)))
    return {"tono": round(centro, 1), "ancho_tono": round(ancho, 1), "croma_min": round(float(max(8.0, 0.55 * np.percentile(c, 15))), 1),
            "L_min": round(float(max(3.0, 0.5 * np.percentile(l, 10))), 1)}


def calibrar_porteria(frame, nombre, rect=None):
    """Guarda el color de la portería "roja" o "naranja" que ve la cámara. Si no le das recuadro, usa la mancha
    de ese color que encuentra sola. Devuelve (ok, mensaje, recuadro)."""
    if nombre not in NOMBRES_META:
        return False, "Portería desconocida", None
    lab = cv2.cvtColor(cv2.GaussianBlur(frame, (3, 3), 0), cv2.COLOR_BGR2LAB)
    if rect is None:
        suave = cv2.cvtColor(cv2.GaussianBlur(frame, (5, 5), 0), cv2.COLOR_BGR2LAB)
        ref = medir_pasto(suave)
        orilla = zona_cancha(mascara_verde(suave, ref), suave[:, :, 0])[1]
        rect = buscar_porteria_color(mascaras_meta(lab)[nombre], orilla)
        if rect is None:
            return False, (f"No veo la portería {nombre}. Ponla de frente a 40 cm - 1 m, o presiona Dibujar "
                           "recuadro y arrastra sobre su lámina de color."), None
    medida = medir_color_meta(lab, rect)
    if medida is None:
        return False, "En ese recuadro casi no hay rojo ni naranja. Dibújalo sobre la lámina de color.", None
    cal = json.loads(json.dumps(PORTERIAS))
    cal[nombre] = medida
    _guardar_archivo(cal)
    return True, (f"Portería {nombre} guardada (tono {medida['tono']:.0f}°). "
                  "Revisa que el recuadro de la imagen la marque."), tuple(int(v) for v in rect)


def borrar_porterias():
    _guardar_archivo({"objetivo": PORTERIAS.get("objetivo", "cualquiera")})


def poner_objetivo(objetivo):
    if objetivo in ("roja", "naranja", "cualquiera"):
        cal = dict(PORTERIAS)
        cal["objetivo"] = objetivo
        _guardar_archivo(cal)


def estado_porterias():
    return {"objetivo": PORTERIAS.get("objetivo", "cualquiera"),
            "roja": bool(PORTERIAS.get("roja")), "naranja": bool(PORTERIAS.get("naranja"))}


# ---------------- Todo junto ----------------
def analizar(frame):
    suave = cv2.GaussianBlur(frame, (5, 5), 0)
    lab = cv2.cvtColor(suave, cv2.COLOR_BGR2LAB)
    lab_crudo = cv2.cvtColor(frame, cv2.COLOR_BGR2LAB)
    ref = medir_pasto(lab)
    verde = mascara_verde(lab, ref)
    zona, orilla, permiso, linea = zona_cancha(verde, lab[:, :, 0])
    cal = PORTERIAS
    mascaras = mascaras_meta(cv2.cvtColor(cv2.GaussianBlur(frame, (3, 3), 0), cv2.COLOR_BGR2LAB), cal)
    color_meta = cv2.dilate(cv2.bitwise_or(mascaras["roja"], mascaras["naranja"]), k3)
    pelotas, objetos = buscar_pelotas(lab, zona, verde, ref, permiso, linea, lab_crudo, color_meta)
    porterias = {k: buscar_porteria_color(mascaras[k], orilla) for k in NOMBRES_META}
    objetivo = cal.get("objetivo", "cualquiera")
    if objetivo in porterias:
        marcador = porterias[objetivo]
    else:                                                        # cualquiera: la más grande que se vea
        vistas = [p for p in porterias.values() if p]
        marcador = max(vistas, key=lambda p: p[2] * p[3]) if vistas else None
    cual = next((k for k, p in porterias.items() if p is not None and p == marcador), None)
    pelota = pelotas[0][:3] if pelotas else None
    return {"pelota": pelota, "pelotas": pelotas, "marcador": marcador, "fuente_meta": "color" if marcador else None,
            "porterias": porterias, "porteria_cual": cual, "objetivo": objetivo,
            "porteria": marcador or next((p for p in porterias.values() if p), None),
            "zona": zona, "orilla": orilla, "linea": linea, "verde": verde, "blanco": objetos,
            "m_marcador": cv2.bitwise_or(mascaras["roja"], mascaras["naranja"])}


def dibujar(frame, r):
    vista = frame.copy()
    contornos, _ = cv2.findContours(r["zona"], cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    cv2.drawContours(vista, contornos, -1, (0, 255, 0), 2)
    orilla = r.get("orilla")
    if orilla is not None:                                     # orilla lejana de la cancha (amarillo)
        pts = np.array([(x, y) for x, y in enumerate(orilla) if y >= 0], np.int32)
        if len(pts) > 1:
            cv2.polylines(vista, [pts.reshape(-1, 1, 2)], False, (0, 255, 255), 1)
    for nombre, p in r.get("porterias", {}).items():            # porterías: morado = a la que tira, gris = la otra
        if not p:
            continue
        x, y, w, h = p
        meta = r["marcador"] is not None and p == r["marcador"]
        color = (255, 0, 255) if meta else (170, 170, 170)
        cv2.rectangle(vista, (x, y), (x + w, y + h), color, 2)
        cv2.putText(vista, f"porteria {nombre}" + (" = META" if meta else " (no es la meta)"), (x, max(y - 6, 12)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, color, 2)
    for i, (x, y, rad, _) in enumerate(r.get("pelotas", [])[:3]):
        if i == 0:                                              # LA pelota (la mejor calificada)
            cv2.circle(vista, (x, y), rad + 3, (0, 0, 255), 2)
            cv2.circle(vista, (x, y), 3, (0, 0, 255), -1)
            cv2.putText(vista, f"pelota ({x},{y}) r={rad}", (x + rad + 6, y), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)
        else:                                                   # otras candidatas descartadas (gris delgado)
            cv2.circle(vista, (x, y), rad + 2, (150, 150, 150), 1)
    cv2.line(vista, (vista.shape[1] // 2, 0), (vista.shape[1] // 2, vista.shape[0]), (255, 255, 0), 1)
    return vista
