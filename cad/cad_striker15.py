"""STRIKER-15 · Robot futbolista 4WD (Raspberry Pi 5) — modelo CAD exacto con CadQuery.
Genera sólidos B-rep (STEP) para SolidWorks: una pieza por archivo + ensamble completo, y STL para imprimir.

Ejes del ensamble: X = ancho (izq-der), Y = largo (+Y = frente), Z = altura desde el piso. Unidades: mm.
Solo estructura: chasis inferior (con cunas de motor y garra integradas), cubierta superior, mástil de cámara
y tornillería de referencia (separadores, tornillos y tuercas). Sin electrónica, ruedas ni balón.
"""
import math
import os

import cadquery as cq

AQUI = os.path.dirname(os.path.abspath(__file__))
OUT = AQUI  # este script vive dentro de cad/
OUT_STEP, OUT_STL = os.path.join(OUT, "STEP"), os.path.join(OUT, "STL_imprimir")
for d in (OUT, OUT_STEP, OUT_STL):
    os.makedirs(d, exist_ok=True)

# ============================== PARÁMETROS ==============================
CH_W, CH_L, CH_T = 104.0, 115.0, 3.0       # chasis inferior (placa)
TOP_L = 100.0                              # cubierta superior (mismo ancho)
R_ESQ = 8.0                                # radio de esquinas de las placas
RUEDA_D, RUEDA_W, HOLG_RUEDA = 42.0, 19.0, 2.0   # rueda supuesta (solo para la huella)
EJE_Y = 40.0                               # ejes en y = ±40 (distancia entre ejes 80)
MOT_W, MOT_H, MOT_L, CAJA_L = 12.0, 10.0, 24.0, 9.0   # Pololu micro metal gearmotor 30:1
HOLG = 0.25                                # holgura del túnel del motor
TUN_W, TUN_H = MOT_W + HOLG, MOT_H + HOLG  # túnel 12.25 x 10.25
PARED = 2.0
EJE_Z = RUEDA_D / 2                        # eje de motor a 21 mm del piso
PLACA_Z = EJE_Z + TUN_H / 2                # cara inferior del chasis: 26.125 mm del piso
SEP_H = 30.0                               # separador hexagonal M3 x 30 H-H
Z_TOP = PLACA_Z + CH_T + SEP_H             # cara inferior de la cubierta superior: 59.125
SEP_XY = [(47, 20), (-47, 20), (47, -20), (-47, -20)]
D_M3 = 3.4                                 # paso libre M3
D_M25_AUTO = 2.2                           # barreno para M2.5 autorroscante en PLA
MOT_POS = [(+1, +EJE_Y), (-1, +EJE_Y), (+1, -EJE_Y), (-1, -EJE_Y)]   # (lado, y)

# Raspberry Pi 5: placa 85 x 56, barrenos Ø2.7 a 58 x 49, a 3.5 mm del borde (lado contrario a USB/Ethernet)
PI_X0, PI_Y0 = -42.5, -36.0
PI_HOLES = [(PI_X0 + 3.5, PI_Y0 + 3.5), (PI_X0 + 61.5, PI_Y0 + 3.5),
            (PI_X0 + 3.5, PI_Y0 + 52.5), (PI_X0 + 61.5, PI_Y0 + 52.5)]
PI_TORRE_D, PI_TORRE_H = 6.5, 5.0          # torretas integradas para la Pi

# Garra (empujador en U) integrada al frente del chasis
GARRA_T = 4.0                              # espesor de pared
GARRA_Z0 = 5.0                             # parte baja de la garra: 5 mm del piso
GARRA_XI = 28.0                            # cara interior de los brazos (hueco de 56 mm para el balón)
GARRA_YB = 61.5                            # cara interior de la barra frontal
GARRA_YA = 76.5                            # fin de los brazos rectos
PUNTA_L, PUNTA_ANG = 10.0, 30.0            # puntas inclinadas hacia adentro

# Mástil de la cámara
MAST_Y = -44.0                             # posición en la cubierta superior
MAST_TORN_X = 16.0                         # 2 x M3 a ±16 mm
BASE_T = 5.0
REPISA_Z = 66.0                            # origen de la repisa sobre la base del mástil
REPISA_DY = 6.0                            # repisa adelantada 6 mm respecto al poste
TILT = 30.0                                # cámara inclinada 30° hacia abajo


# ============================== AYUDAS ==============================
def caja(x0, x1, y0, y1, z0, z1):
    x0, x1 = sorted((x0, x1))
    y0, y1 = sorted((y0, y1))
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cil(d, x, y, z0, z1):
    return cq.Workplane("XY").circle(d / 2).extrude(z1 - z0).translate((x, y, z0))


def placa(w, l, t, r):
    return cq.Workplane("XY").rect(w, l).extrude(t).edges("|Z").fillet(r)


def ranura(largo, ancho, x, y, z0, z1, ang=0):
    return cq.Workplane("XY").center(x, y).slot2D(largo, ancho, ang).extrude(z1 - z0).translate((0, 0, z0))


def hexa(af, x, y, z0, z1):
    return cq.Workplane("XY").polygon(6, af / math.cos(math.radians(30))).extrude(z1 - z0).translate((x, y, z0))


def redondear(wp, puntos, r):
    """Redondea las aristas verticales más cercanas a cada punto (si OCC puede)."""
    for p in puntos:
        try:
            wp = wp.edges(cq.selectors.NearestToPointSelector(p)).fillet(r)
        except Exception as e:  # noqa: BLE001
            print("   (sin redondeo en", p, "->", type(e).__name__, ")")
    return wp


def cortar(wp, cortes):
    for c in cortes:
        wp = wp.cut(c)
    return wp


# ====================== 1) CHASIS INFERIOR (cunas + garra integradas) ======================
# Marco local: placa de z = 0 a 3 (z = 0 es la cara de abajo); cunas y garra cuelgan hacia z negativo.
ch = placa(CH_W, CH_L, CH_T, R_ESQ)

# --- cunas de motor: túnel abierto hacia afuera, pared de tope interior, piso de 2 mm
for lado, y in MOT_POS:
    xe, xi = lado * CH_W / 2, lado * (CH_W / 2 - MOT_L)
    xw = xi - lado * PARED
    ch = ch.union(caja(xw, xe, y - TUN_W / 2 - PARED, y + TUN_W / 2 + PARED, -(TUN_H + PARED), 0.5))

# --- garra en U: barra frontal + brazos + puntas inclinadas (perfil 2D extruido)
t, xi_g, xo_g = GARRA_T, GARRA_XI, GARRA_XI + GARRA_T
a = math.radians(PUNTA_ANG)
d = (-math.sin(a), math.cos(a))           # dirección de la punta derecha (hacia adentro y al frente)
n = (math.cos(a), math.sin(a))            # normal exterior de la punta derecha
xc = xi_g + t / 2                         # línea media del brazo
R1 = (xc, GARRA_YA)
R2 = (R1[0] + PUNTA_L * d[0], R1[1] + PUNTA_L * d[1])
o1 = (R1[0] + t / 2 * n[0], R1[1] + t / 2 * n[1]); o2 = (R2[0] + t / 2 * n[0], R2[1] + t / 2 * n[1])
i1 = (R1[0] - t / 2 * n[0], R1[1] - t / 2 * n[1]); i2 = (R2[0] - t / 2 * n[0], R2[1] - t / 2 * n[1])
s_o = (xo_g - o1[0]) / d[0]; esq_o = (xo_g, o1[1] + s_o * d[1])     # esquina exterior brazo-punta
s_i = (xi_g - i1[0]) / d[0]; esq_i = (xi_g, i1[1] + s_i * d[1])     # esquina interior brazo-punta
Y_RAIZ = CH_L / 2 - 4.0                   # la barra se mete 4 mm bajo la placa (raíz de 8 mm)
der = [(xo_g, Y_RAIZ), esq_o, o2, i2, esq_i, (xi_g, GARRA_YB)]
izq = [(-x, y) for x, y in reversed(der)]
perfil = [(-xo_g, Y_RAIZ)] + der + izq[:-1]
z0_g = GARRA_Z0 - PLACA_Z
garra = cq.Workplane("XY").polyline(perfil).close().extrude(CH_T - z0_g).translate((0, 0, z0_g))
zm = (z0_g + CH_T) / 2
garra = redondear(garra, [(xi_g, GARRA_YB, zm), (-xi_g, GARRA_YB, zm)], 3.0)          # esquinas interiores
garra = redondear(garra, [(*o2, zm), (*i2, zm), (-o2[0], o2[1], zm), (-i2[0], i2[1], zm)], 1.5)  # puntas
garra = redondear(garra, [(*esq_o, zm), (-esq_o[0], esq_o[1], zm)], 2.0)
ch = ch.union(garra)
# cartabones que amarran la barra a la placa
for x in (-12.0, 12.0):
    rib = (cq.Workplane("YZ").polyline([(Y_RAIZ - 10.0, 0.5), (Y_RAIZ + 0.5, 0.5), (Y_RAIZ + 0.5, -10.0)])
           .close().extrude(1.5, both=True).translate((x, 0, 0)))
    ch = ch.union(rib)

# --- cortes
cortes = []
for lado, y in MOT_POS:
    xe, xi = lado * CH_W / 2, lado * (CH_W / 2 - MOT_L)
    xw = xi - lado * PARED
    cortes.append(caja(xi, xe + lado * 2, y - TUN_W / 2, y + TUN_W / 2, -TUN_H, 0))          # túnel del motor
    cortes.append(caja(xw - lado * 1, xi + lado * 1, y - 4, y + 4, -TUN_H / 2 - 3, -TUN_H / 2 + 3))  # ventana terminales
    xm = xe - lado * CAJA_L / 2                                                          # cincho sobre la caja de engranes
    cortes.append(caja(xm - 1.8, xm + 1.8, y - TUN_W / 2 - PARED - 1, y + TUN_W / 2 + PARED + 1,
                       -(TUN_H + PARED) - 1, -TUN_H))
    for s in (-1, 1):
        y0 = y + s * (TUN_W / 2 + PARED + 0.3)
        cortes.append(caja(xm - 1.8, xm + 1.8, y0, y0 + s * 2.4, -1, CH_T + 1))
    cortes.append(cil(7.0, lado * 20, y, -1, CH_T + 1))                                    # pasacables del motor
for x, y in SEP_XY:
    cortes.append(cil(D_M3, x, y, -1, CH_T + 1))                                          # separadores M3
for x in (-41, 41):
    cortes.append(ranura(22, 3.5, x, 0, -1, CH_T + 1, 90))                                # correa de la batería
for y in (-28, 28):
    cortes.append(cil(11.0, 0, y, -1, CH_T + 1))                                          # pasacables centrales
for x, y in [(-14, 35), (14, 35), (-14, -35), (14, -35), (8, -46), (36, -46)]:
    cortes.append(cil(3.0, x, y, -1, CH_T + 1))                                           # cinchos 2.5 mm drivers / buck
chasis = cortar(ch, cortes)

# ====================== 2) CUBIERTA SUPERIOR ======================
# Marco local: placa de z = 0 a 3; torretas de la Pi hacia arriba.
top = placa(CH_W, TOP_L, CH_T, R_ESQ)
for x, y in PI_HOLES:
    top = top.union(cil(PI_TORRE_D, x, y, CH_T - 0.1, CH_T + PI_TORRE_H))
cortes = [cil(D_M3, x, y, -1, CH_T + 1) for x, y in SEP_XY]
cortes += [cil(D_M25_AUTO, x, y, -1, CH_T + PI_TORRE_H + 1) for x, y in PI_HOLES]
cortes += [cil(D_M3, x, MAST_Y, -1, CH_T + 1) for x in (-MAST_TORN_X, MAST_TORN_X)]
cortes.append(cil(12.4, 30, 34, -1, CH_T + 1))                       # botón de INICIO 12 mm
cortes.append(caja(-28 - 9.6, -28 + 9.6, 34 - 6.6, 34 + 6.6, -1, CH_T + 1))   # interruptor KCD1 (19.2 x 13.2)
cortes.append(ranura(30, 8, 0, 30, -1, CH_T + 1))                    # paso de cables drivers -> Pi
cortes.append(ranura(18, 10, 44, -8, -1, CH_T + 1, 90))              # paso cable USB cámara
cubierta = cortar(top, cortes)
try:
    txt = (cq.Workplane("XY").text("STRIKER-15", 6.0, 0.6, kind="bold", halign="center", valign="center")
           .translate((0, 45.0, CH_T - 0.6)))
    cubierta = cubierta.cut(txt)
except Exception as e:  # noqa: BLE001
    print("   (sin grabado de texto:", type(e).__name__, ")")

# ====================== 3) MÁSTIL DE LA CÁMARA ======================
# Marco local: base de z = 0 a 5 centrada en (0, 0); repisa inclinada 30° arriba.
k = math.tan(math.radians(TILT))


def z_plano(y):
    """Altura de la cara inferior de la repisa en función de y (marco del mástil)."""
    return REPISA_Z - k * (y - REPISA_DY)


def a_repisa(wp):
    return wp.rotate((0, 0, 0), (1, 0, 0), -TILT).translate((0, REPISA_DY, REPISA_Z))


base = caja(-22, 22, -6, 6, 0, BASE_T).edges("|Z").fillet(2.0)
poste = caja(-7, 7, -4.5, 4.5, BASE_T - 0.5, 85).edges("|Z").fillet(1.5)
poste = poste.cut(a_repisa(caja(-60, 60, -60, 60, 0.5, 120)))        # poste recortado al ángulo de la repisa
repisa = (caja(-27, 27, -17, 17, 0, 3)
          .union(caja(-27, 27, 14, 17, 0, 9))                         # labio frontal (tope de la cámara)
          .union(caja(-30, -27, -17, 17, 0, 6))
          .union(caja(27, 30, -17, 17, 0, 6)))
repisa = cortar(repisa, [caja(-22, -18, -9, 5, -1, 4), caja(18, 22, -9, 5, -1, 4)])   # ranuras para cincho/velcro
mastil = base.union(poste).union(a_repisa(repisa))
for s in (-1, 1):                                                     # cartabones laterales del poste
    g = (cq.Workplane("XZ").polyline([(s * 6.5, BASE_T - 0.2), (s * 12.5, BASE_T - 0.2), (s * 6.5, BASE_T + 16)])
         .close().extrude(4.5, both=True))
    mastil = mastil.union(g)
# costillas bajo la repisa (adelante y atrás)
for pts in ([(4.0, 50.0), (4.0, z_plano(4.0) + 0.5), (16.0, z_plano(16.0) + 0.5)],
            [(-4.0, 60.0), (-4.0, z_plano(-4.0) + 0.5), (-8.0, z_plano(-8.0) + 0.5)]):
    mastil = mastil.union(cq.Workplane("YZ").polyline(pts).close().extrude(3.0, both=True))
cortes = [cil(D_M3, x, 0, -1, BASE_T + 1) for x in (-MAST_TORN_X, MAST_TORN_X)]
cortes += [hexa(5.7, x, 0, BASE_T - 2.6, BASE_T + 1) for x in (-MAST_TORN_X, MAST_TORN_X)]   # alojamiento tuerca M3
mastil = cortar(mastil, cortes)

# ====================== 4) TORNILLERÍA DE REFERENCIA (comprada) ======================
separador = cortar(hexa(5.5, 0, 0, 0, SEP_H), [cil(2.5, 0, 0, -1, SEP_H + 1)])   # M3 x 30 H-H latón


def tornillo_allen(largo, d=3.0, dk=5.5, k_=3.0, s=2.5):
    """ISO 4762 simplificado: cabeza de z=-k a 0, cuerpo de 0 a +largo."""
    cab = cortar(cil(dk, 0, 0, -k_, 0), [hexa(s, 0, 0, -k_ - 1, -k_ + 1.6)])
    return cab.union(cil(d, 0, 0, -0.01, largo))


tornillo_m3x8 = tornillo_allen(8.0)
tornillo_m3x10 = tornillo_allen(10.0)
tuerca_m3 = cortar(hexa(5.5, 0, 0, 0, 2.4), [cil(3.0, 0, 0, -1, 3.4)])

# ====================== EXPORTAR ======================
piezas = {
    "01_chasis_inferior": chasis,
    "02_cubierta_superior": cubierta,
    "03_mastil_camara": mastil,
    "H1_separador_M3x30_HH": separador,
    "H2_tornillo_M3x8_ISO4762": tornillo_m3x8,
    "H3_tornillo_M3x10_ISO4762": tornillo_m3x10,
    "H4_tuerca_M3_ISO4032": tuerca_m3,
}
print("Piezas (sólido válido, volumen, caja):")
for nombre, wp in piezas.items():
    s = wp.val()
    bb = s.BoundingBox()
    print(f"  {nombre:28s} válido={s.isValid()}  sólidos={len(wp.solids().vals())}  V={s.Volume()/1000:7.2f} cm³  "
          f"{bb.xlen:6.1f} x {bb.ylen:6.1f} x {bb.zlen:6.1f}")
    cq.exporters.export(wp, os.path.join(OUT_STEP, nombre + ".step"))

# STL orientadas para imprimir (PLA, Bambu Lab A1)
cq.exporters.export(chasis.rotate((0, 0, 0), (1, 0, 0), 180), os.path.join(OUT_STL, "01_chasis_inferior.stl"),
                    tolerance=0.02, angularTolerance=0.1)          # boca abajo: placa sobre la cama
cq.exporters.export(cubierta, os.path.join(OUT_STL, "02_cubierta_superior.stl"), tolerance=0.02, angularTolerance=0.1)
cq.exporters.export(mastil, os.path.join(OUT_STL, "03_mastil_camara.stl"), tolerance=0.02, angularTolerance=0.1)

# Ensamble con nombres, colores y posiciones reales.
# SolidWorks usa Y hacia arriba: el ensamble se gira para que Planta = vista superior y Alzado = frente del robot
# (robot +Z -> SW +Y, robot +Y (frente) -> SW +Z, robot +X -> SW -X).
NEGRO, NARANJA = cq.Color(0.13, 0.13, 0.15), cq.Color(0.95, 0.45, 0.10)
LATON, ACERO, TUERCA = cq.Color(0.80, 0.64, 0.25), cq.Color(0.08, 0.08, 0.08), cq.Color(0.70, 0.70, 0.72)
SW = cq.Location(cq.Vector(0, 0, 0), cq.Vector(0, 1, 1), 180)


def L(*a):
    return SW * cq.Location(*a)


asm = cq.Assembly(name="STRIKER15_ensamble")
asm.add(chasis, name="01_chasis_inferior", loc=L(cq.Vector(0, 0, PLACA_Z)), color=NEGRO)
asm.add(cubierta, name="02_cubierta_superior", loc=L(cq.Vector(0, 0, Z_TOP)), color=NARANJA)
asm.add(mastil, name="03_mastil_camara", loc=L(cq.Vector(0, MAST_Y, Z_TOP + CH_T)), color=NEGRO)
for i, (x, y) in enumerate(SEP_XY, 1):
    suf = "" if i == 1 else f"_{i}"
    asm.add(separador, name="H1_separador_M3x30_HH" + suf, loc=L(cq.Vector(x, y, PLACA_Z + CH_T)), color=LATON)
    asm.add(tornillo_m3x8, name="H2_tornillo_M3x8" + suf, loc=L(cq.Vector(x, y, PLACA_Z)), color=ACERO)
    asm.add(tornillo_m3x8, name=f"H2_tornillo_M3x8_sup_{i}",
            loc=L(cq.Vector(x, y, Z_TOP + CH_T), cq.Vector(1, 0, 0), 180), color=ACERO)
for i, x in enumerate((-MAST_TORN_X, MAST_TORN_X), 1):
    suf = "" if i == 1 else f"_{i}"
    asm.add(tornillo_m3x10, name="H3_tornillo_M3x10" + suf, loc=L(cq.Vector(x, MAST_Y, Z_TOP)), color=ACERO)
    asm.add(tuerca_m3, name="H4_tuerca_M3" + suf, loc=L(cq.Vector(x, MAST_Y, Z_TOP + CH_T + BASE_T - 2.6)), color=TUERCA)
ruta_asm = os.path.join(OUT, "STRIKER15_ensamble.step")
asm.export(ruta_asm)
print("\nEnsamble:", ruta_asm)

# ====================== RESUMEN ======================
bb = cq.Compound.makeCompound([chasis.val().moved(cq.Location(cq.Vector(0, 0, PLACA_Z))),
                               cubierta.val().moved(cq.Location(cq.Vector(0, 0, Z_TOP))),
                               mastil.val().moved(cq.Location(cq.Vector(0, MAST_Y, Z_TOP + CH_T)))]).BoundingBox()
y_frente = bb.ymax
y_atras = min(bb.ymin, -EJE_Y - RUEDA_D / 2)
ancho = CH_W + 2 * (HOLG_RUEDA + RUEDA_W)
print(f"Caja de las piezas: X {bb.xmin:.1f}..{bb.xmax:.1f}  Y {bb.ymin:.1f}..{bb.ymax:.1f}  Z {bb.zmin:.1f}..{bb.zmax:.1f}")
print(f"Huella con ruedas Ø{RUEDA_D:.0f}x{RUEDA_W:.0f}: {ancho:.1f} x {y_frente - y_atras:.1f} mm (límite 150 x 150)")
print(f"Alturas: garra {GARRA_Z0:.1f} · cunas {EJE_Z - TUN_H/2 - PARED:.3f} · chasis {PLACA_Z:.3f}-{PLACA_Z+CH_T:.3f} · "
      f"cubierta {Z_TOP:.3f}-{Z_TOP+CH_T:.3f} · tope mástil {bb.zmax:.1f} mm")
