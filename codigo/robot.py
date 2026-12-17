# ==========================================================
#  STRIKER-15 · Robot futbolista autónomo (Sistemas de Visión Artificial, IPN UPIIH)
#  Busca LA pelota (blanca con manchas negras) en toda la cancha, la captura con la garra y la lleva a la
#  portería elegida: la de fondo ROJO o la de fondo NARANJA (se reconocen por el color de su lámina).
#  Sin redes neuronales: solo procesamiento de imágenes.
#
#  En la Pi:   python3 robot.py        Vista en vivo:  http://striker15.local:8000
#  Antes de jugar, en la página: ajusta la luz, guarda las porterías roja y naranja, elige en cuál meter gol
#  y (una vez) guarda dónde se ve la pelota cuando está dentro de la garra.
#  Para empezar: botón INICIAR de la página, botón de inicio del robot (GPIO17, pin 11 y GND) o Enter.
#  Otra vez = detener.  Ctrl + C: salir.  Arranque automático al prender:  bash instalar_arranque.sh
#
#  Cómo anota: empuja la pelota hacia la portería, se echa para atrás, la vuelve a ver y la vuelve a empujar
#  (a golpecitos) hasta meterla.
#  Cómo busca: gira a pasitos (gira, se detiene a ver, gira...). En cuanto ve algo que parece la pelota se
#  detiene y la confirma con varias fotos quietas; si es, va por ella. Si da la vuelta completa y no la ve,
#  se orienta hacia donde se ve más cancha, avanza y vuelve a girar.
# ==========================================================
import csv
import os
import threading
import time
from collections import deque

import cv2
import numpy as np
from gpiozero import Button

import vision as V
import vista_camara as VC
from motores import Chasis

# ---------- Ajustes (se calibran en la cancha con la vista en vivo) ----------
ANCHO, ALTO = 640, 480
PIN_BOTON = 17              # botón de inicio: GPIO17 (pin físico 11) y GND
ESPERA_INICIO = 0           # 0 = espera el botón INICIAR. Pon por ejemplo 3 para que empiece solo a los 3 s
META_CONTRARIA = True       # True: al presionar INICIAR, si ve una portería enfrente, mete gol en la OTRA
                            # (si no ve ninguna, usa la que elegiste en la página)
VELOCIDAD = 0.8             # perilla general: baja este número si el robot va muy rápido (0.5 = mitad)
# búsqueda de la pelota
GIRO_BUSQUEDA = 0.40        # fuerza del giro buscando la pelota
GIRO_PASO_S = 0.25          # gira este tiempo...
PAUSA_S = 0.35              # ...y se detiene este tiempo para tomar fotos nítidas (girando salen barridas)
GIRO_VUELTA_S = 5.4         # segundos GIRANDO (sin contar pausas) que tarda en dar una vuelta completa. Mídelo
VUELTAS_BUSQUEDA = 1.15     # vueltas que da buscando antes de moverse a otro lugar
CONFIRMAR_S = 0.8           # al ver algo que parece la pelota: se detiene hasta este tiempo para confirmarla
CONFIRMAR_VECES = 2         # ... y debe verla en al menos estas fotos (en el mismo lugar)
EXPLORA_S = 1.2             # al cambiar de lugar: segundos avanzando
# ir por la pelota
AVANCE = 0.50               # velocidad hacia la pelota cuando está lejos
AVANCE_CERCA = 0.28         # velocidad hacia la pelota cuando ya está cerca
KP_GIRO = 0.60              # corrección de giro según qué tan chueca está la pelota (control proporcional)
Y_CERCA = 300               # pelota más abajo de esta fila: ya está cerca, baja la velocidad
Y_CAPTURA = 400             # pelota más abajo de esta fila y centrada = dentro de la garra (si no la calibraste)
ERROR_CAPTURA = 0.30        # qué tan centrada debe estar (0 = centro, 1 = orilla de la imagen)
# llevarla a la portería
GIRO_CON_PELOTA = 0.30      # giro buscando la portería con la pelota en la garra (lento para no soltarla)
AVANCE_CONDUCIR = 0.45      # empuje hacia la portería
KP_META = 0.50              # corrección de giro hacia la portería
Y_META = 330                # orilla de la portería más abajo de esta fila = ya estamos frente a ella
PERDIDA_GARRA_S = 1.2       # (si la garra se ve en la cámara) sin ver la pelota en la garra este tiempo = se escapó
TIEMPO_PERDIDA = 0.6        # segundos sin ver la pelota antes de volver a buscarla
RETRO_BUSCAR = 1.5          # si se pasó de la pelota o se le escapó: segundos echándose para atrás buscándola
VEL_RETRO_BUSCAR = 0.30     # velocidad hacia atrás mientras la busca
# paredes
Y_PARED = 330               # orilla de la cancha (enfrente) más abajo de esta fila = pared pegada enfrente
ATORADO_S = 1.5             # segundos avanzando sin que la imagen cambie = chocó con algo: se echa para atrás
UMBRAL_QUIETO = 3.0         # "mov" (en la vista en vivo) menor a esto = la imagen no cambia, el robot no avanza
RETRO_PARED = 0.8           # segundos de reversa al topar con una pared
GIRO_PARED = 0.8            # segundos girando hacia donde hay más cancha, después de la reversa
# anotar
TIEMPO_EMPUJE = 1.5         # segundos de empuje final
# empujar a golpecitos: empuja, se echa para atrás, vuelve a ver la pelota y la vuelve a empujar
GOLPE_S = 0.7               # segundos empujando la pelota hacia la portería en cada golpe
VEL_GOLPE = 0.45            # velocidad del golpe
RETRO_GOLPE_S = 0.35        # segundos hacia atrás después de cada golpe
EMPUJE_CIEGO_S = 2.0        # pelota abajo de la cámara: sigue empujando derecho hasta este tiempo
RETRO_RECTO_S = 1.2         # si ya no la ve: se echa para atrás derecho (misma dirección) buscándola
MIRAR_S = 0.6               # segundos quieto buscando otra vez la pelota antes de ir por ella
TIEMPO_RETROCESO = 0.6      # segundos de reversa para revisar si entró

carpeta = os.path.dirname(os.path.abspath(__file__))
archivo_registro = os.path.join(carpeta, "registro_pruebas.csv")


def error_x(x):
    """-1 = pelota en la orilla izquierda, 0 = al centro, 1 = orilla derecha."""
    return (x - ANCHO / 2) / (ANCHO / 2)


def limitar(v):
    return max(-1.0, min(1.0, v))


def elegir_pelota(pelotas, anterior):
    """Solo hay una pelota: la mejor calificada. Si venía siguiendo una y sigue ahí (casi tan bien calificada),
    se queda con esa para no brincar entre dos manchas."""
    if not pelotas:
        return None
    mejor = pelotas[0]
    if anterior is not None:
        cerca = min(pelotas, key=lambda q: (q[0] - anterior[0]) ** 2 + (q[1] - anterior[1]) ** 2)
        if abs(cerca[0] - anterior[0]) < 80 and abs(cerca[1] - anterior[1]) < 80 and cerca[3] >= 0.6 * mejor[3]:
            return cerca[:3]
    return mejor[:3]


def en_la_garra(p, garra):
    """¿La pelota se ve dentro de la garra? Con la garra calibrada en la página se usa ese lugar."""
    if p is None:
        return False
    if garra.get("visible") and garra.get("y") is not None:
        return p[1] >= garra["y"] - 0.6 * garra["r"] and abs(p[0] - garra["x"]) < max(60, 1.5 * garra["r"])
    return p[1] > Y_CAPTURA and abs(error_x(p[0])) < ERROR_CAPTURA


def pared_enfrente(orilla):
    """True si la pared está pegada enfrente: en el centro casi no se ve cancha arriba de la garra."""
    centro = np.asarray(orilla[220:420])
    validos = centro[centro >= 0]
    return (centro < 0).mean() > 0.6 or (len(validos) > 0 and float(np.median(validos)) > Y_PARED)


def vista_lejos(linea):
    """Qué tan lejos se ve la pared de enfrente: fila de la orilla al centro (más chica = más cancha enfrente)."""
    return float(np.median(np.asarray(linea)[200:440]))


def ya_cerca_de_meta(m):
    """True si la última vez que vio la portería ya estaba casi enfrente y centrada (de cerca la portería
    no cabe en la imagen y deja de reconocerse)."""
    if m is None:
        return False
    x, y, w, h = m
    return y + h > Y_META - 50 and abs(error_x(x + w / 2)) < 0.4


def lado_con_mas_cancha(verde):
    """1 = hay más cancha a la derecha, -1 = a la izquierda (hacia allá gira al alejarse de la pared)."""
    abajo = verde[200:400]
    mitad = abajo.shape[1] // 2
    return 1 if cv2.countNonZero(abajo[:, mitad:]) >= cv2.countNonZero(abajo[:, :mitad]) else -1


def libre_adelante(verde):
    """Qué tanto pasto hay justo enfrente del robot (0 a 1). Poco pasto = pared u orilla cerca."""
    region = verde[250:400, 200:440]
    return cv2.countNonZero(region) / region.size


def main():
    cam = VC.abrir_camara()
    if not cam.isOpened():
        print("No se pudo abrir la cámara. Revisa que esté conectada y que ningún otro programa la use")
        print("(vista_camara.py, u otro robot.py; si instalaste el arranque automático: sudo systemctl stop striker15-robot).")
        return
    try:
        chasis = Chasis()
    except Exception as e:                  # típico "GPIO busy": otro programa ya usa los motores
        print("No se pudieron abrir los pines de los motores:", e)
        print("Otro programa los está usando. Si instalaste el arranque automático, primero:"
              "  sudo systemctl stop striker15-robot")
        cam.release()
        return
    ultimo = {"izq": 0.0, "der": 0.0}       # última orden a los motores (para saber si está avanzando o girando)

    def mover(izq, der):
        ultimo["izq"], ultimo["der"] = izq, der
        chasis.mover(izq * VELOCIDAD, der * VELOCIDAD)

    def parar():
        ultimo["izq"] = ultimo["der"] = 0.0
        chasis.parar()
    pedido = {"cambio": False}

    def leer_enter():                       # cada Enter en la terminal detiene o vuelve a arrancar
        while True:
            try:
                input()
            except (EOFError, OSError):         # sin terminal (por ejemplo, arrancado en segundo plano)
                return
            pedido["cambio"] = True

    threading.Thread(target=leer_enter, daemon=True).start()
    try:                                    # botón de inicio (si no está conectado, no pasa nada: se usa Enter)
        boton = Button(PIN_BOTON, bounce_time=0.05)
        boton.when_pressed = lambda: pedido.update(cambio=True)
    except Exception as e:
        boton = None
        print("Aviso: no se pudo usar el botón de inicio, usa Enter:", e)
    VC.al_iniciar = lambda: pedido.update(cambio=True)     # botón INICIAR / DETENER de la página
    threading.Thread(target=VC.servir, daemon=True).start()

    nuevo_archivo = not os.path.exists(archivo_registro)
    registro = open(archivo_registro, "a", newline="", encoding="utf-8")
    escritor = csv.writer(registro)
    if nuevo_archivo:
        escritor.writerow(["fecha", "prueba", "evento", "segundos"])

    s = {"estado": "ESPERA", "desde": time.time(), "prueba": 0, "inicio": time.time(),
         "visto_pelota": 0.0, "visto_garra": 0.0, "visto_meta": 0.0, "lado": 1, "votos": [],
         "y_pelota": 0, "x_pelota": ANCHO / 2, "anterior": None,
         "arranque": time.time() + ESPERA_INICIO if ESPERA_INICIO else None,
         "quieto_desde": None, "lado_libre": 1, "despues": "BUSCAR_PELOTA", "choques": deque(maxlen=5),
         "meta_ultima": None, "giro_total": 0.0, "lejos_min": 999.0, "ver": [], "fase_explora": 0,
         "garra_vista": False, "fuera_garra": 0}
    vistas = deque(maxlen=3)                 # la pelota debe verse en 2 de los últimos 3 cuadros para ir por ella
    historial = deque(maxlen=40)             # imágenes chiquitas recientes, para saber si el robot se mueve

    def cambiar(nuevo):
        t = time.time()
        segundos = round(t - s["inicio"], 2)
        print(f"[{segundos:6.2f} s] {s['estado']} -> {nuevo}")
        escritor.writerow([time.strftime("%Y-%m-%d %H:%M:%S"), s["prueba"], nuevo, segundos])
        registro.flush()
        s["estado"], s["desde"] = nuevo, t
        s["quieto_desde"] = None              # cada estado nuevo empieza a contar de cero si está atorado

    def empezar_busqueda():
        s["giro_total"], s["lejos_min"] = 0.0, 999.0
        s["fase_busqueda"] = 0                    # 0 = media vuelta a un lado, 1 = vuelta al otro lado
        cambiar("BUSCAR_PELOTA")

    def con_pelota():                         # acaba de capturarla
        s["visto_garra"] = time.time()
        s["garra_vista"], s["fuera_garra"] = False, 0
        cambiar("CAPTURAR")

    if ESPERA_INICIO:
        print(f"Robot listo. Empieza a buscar la pelota en {ESPERA_INICIO} s.")
    else:
        print("Robot listo. Para buscar la pelota presiona INICIAR en http://striker15.local:8000,")
        print("el botón de inicio del robot o Enter aquí en la terminal.")
    print("Otra vez = detener / volver a arrancar.   Ctrl + C = salir.")
    cuadros, t_fps, fps = 0, time.time(), 0.0
    t_anterior = time.time()
    try:
        while True:
            ok, frame = cam.read()
            if not ok:
                parar()
                time.sleep(0.05)
                continue
            ahora = time.time()
            paso = min(ahora - t_anterior, 0.3)
            t_anterior = ahora
            girando = ultimo["izq"] * ultimo["der"] < 0           # la orden anterior era girar en su lugar
            r = V.analizar(frame)
            garra = VC.GARRA
            reciente = s["anterior"] if ahora - s["visto_pelota"] < 1.0 else None
            p, m = elegir_pelota(r["pelotas"], reciente), r["marcador"]
            vistas.append(p is not None)
            confirmada = p if sum(vistas) >= 2 else None    # evita ir tras un reflejo de un solo cuadro
            if p:
                s["visto_pelota"] = ahora
                s["lado"] = 1 if p[0] >= ANCHO / 2 else -1
                s["y_pelota"], s["x_pelota"] = p[1], p[0]
                s["anterior"] = p
            en_garra = en_la_garra(p, garra)
            if en_garra:
                s["visto_garra"] = ahora
            if m:
                s["visto_meta"] = ahora
                s["meta_ultima"] = m
            dt = ahora - s["desde"]
            estado = s["estado"]

            # --- ¿se está moviendo? compara con la imagen de hace medio segundo ---
            chica = cv2.resize(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), (80, 60)).astype(np.int16)
            historial.append((ahora, chica))
            vieja = next((img for t, img in historial if ahora - t <= 0.5), None)
            cambio = float(np.abs(chica - vieja).mean()) if vieja is not None else 99.0
            avanzando = ultimo["izq"] * ultimo["der"] > 0 and min(abs(ultimo["izq"]), abs(ultimo["der"])) > 0.12
            if avanzando and cambio < UMBRAL_QUIETO:
                s["quieto_desde"] = s["quieto_desde"] or ahora
            else:
                s["quieto_desde"] = None
            atorado = s["quieto_desde"] is not None and ahora - s["quieto_desde"] > ATORADO_S

            # --- botón de inicio, Enter, página o arranque automático: arranca o detiene ---
            if s["arranque"] is not None and ahora >= s["arranque"] and estado == "ESPERA":
                s["arranque"] = None
                pedido["cambio"] = True
            if pedido["cambio"]:
                pedido["cambio"] = False
                s["arranque"] = None
                if estado in ("ESPERA", "GOL"):
                    s["prueba"] += 1
                    s["inicio"] = ahora
                    vistas_meta = {k: q for k, q in r.get("porterias", {}).items() if q}
                    if META_CONTRARIA and vistas_meta:      # la portería que tiene enfrente es la suya: tira a la otra
                        frente = max(vistas_meta, key=lambda k: vistas_meta[k][2] * vistas_meta[k][3])
                        otra = "naranja" if frente == "roja" else "roja"
                        V.poner_objetivo(otra)
                        print(f"Enfrente veo la portería {frente}: voy a meter gol en la {otra}")
                    print(f"\n=== Prueba {s['prueba']} === (meter gol en: {V.PORTERIAS.get('objetivo')})")
                    empezar_busqueda()
                    cambiar("MEDIA_VUELTA")                # primero se voltea ~180° para ver la otra portería
                else:
                    parar()
                    cambiar("ESPERA")
                estado, dt = s["estado"], 0.0

            # --- paredes: chocó (avanza pero la imagen no cambia) o tiene la pared pegada enfrente ---
            def evitar_pared(motivo):
                print(f"   {motivo}: me echo para atrás")
                s["lado_libre"] = lado_con_mas_cancha(r["verde"])
                s["despues"] = "BUSCAR_PORTERIA" if estado in ("BUSCAR_PORTERIA", "CONDUCIR") else "BUSCAR_PELOTA"
                s["choques"].append(ahora)
                if sum(ahora - t < 20 for t in s["choques"]) >= 3 and s["despues"] == "BUSCAR_PELOTA":
                    s["despues"] = "EXPLORAR"          # ya chocó 3 veces seguidas: mejor se va a otro lado
                cambiar("EVITAR_PARED")

            frente_meta = m is not None and m[1] + m[3] > Y_META           # frente a la portería: ahí sí debe empujar
            meta_centrada = m is not None and abs(error_x(m[0] + m[2] / 2)) < 0.45
            if estado == "EMPUJE_CONTINUO" and meta_centrada and (pared_enfrente(r["orilla"]) or atorado
                                                                    or m[1] + m[3] > Y_META - 80):
                print("   Llegué a la portería: empujón final")
                cambiar("EMPUJAR")                         # lo que tiene enfrente es la portería: ¡a meterla!
            elif estado == "EMPUJE_CONTINUO" and not frente_meta and (atorado or (pared_enfrente(r["orilla"]) and dt > 0.3)):
                print("   La pelota se atoró en la orilla: me hago para atrás y la saco de lado")
                s["lado_libre"] = lado_con_mas_cancha(r["verde"])
                if s["meta_ultima"] is not None:          # si vio la portería, se carga hacia ese lado
                    s["lado_libre"] = 1 if s["meta_ultima"][0] + s["meta_ultima"][2] / 2 >= ANCHO / 2 else -1
                cambiar("SACAR_PELOTA")
            elif atorado and estado in ("IR_PELOTA", "EXPLORAR", "ACERCAR_CIEGO", "CAPTURAR", "BUSCAR_PORTERIA",
                                      "CONDUCIR", "GOLPEAR") and not frente_meta:
                evitar_pared("Choqué con algo")
            elif estado == "EXPLORAR" and s.get("explora_dir", 1) > 0 and pared_enfrente(r["orilla"]):
                evitar_pared("Pared enfrente")
            elif atorado and estado in ("RETRO_RECTO", "SACAR_PELOTA") :     # atorado de reversa: sale hacia adelante girando
                s["lado_libre"] = lado_con_mas_cancha(r["verde"])
                s["despues"] = "BUSCAR_PELOTA"
                s["salir_adelante"] = True
                cambiar("EVITAR_PARED")
            elif atorado and estado == "RETROCEDER_BUSCAR":                 # chocó de reversa: deja de retroceder
                s["quieto_desde"] = None
                empezar_busqueda()
            estado, dt = s["estado"], ahora - s["desde"]

            # --- ¿todavía trae la pelota? (mientras busca la portería o la lleva) ---
            if estado == "BUSCAR_PORTERIA":
                if en_garra:
                    s["garra_vista"], s["fuera_garra"] = True, 0
                elif p is not None and p[1] < Y_CERCA:
                    s["fuera_garra"] += 1                  # la ve lejos, enfrente: se le escapó
                else:
                    s["fuera_garra"] = 0
                garra_se_ve = garra.get("visible") is True   # la garra no se ve en la cámara: solo cuenta si la ve lejos
                if s["fuera_garra"] >= 2:
                    print("   Se me escapó la pelota: la veo enfrente, voy por ella")
                    cambiar("IR_PELOTA")
                elif garra_se_ve and ahora - s["visto_garra"] > PERDIDA_GARRA_S:
                    print("   Ya no veo la pelota en la garra: me echo para atrás a buscarla")
                    cambiar("RETROCEDER_BUSCAR")
                estado, dt = s["estado"], ahora - s["desde"]

            # --- máquina de estados ---
            if estado in ("ESPERA", "GOL"):
                parar()

            elif estado == "BUSCAR_PELOTA":    # gira a pasitos: gira, se detiene a ver, gira...
                if p is not None:               # algo que parece la pelota: se detiene a confirmarla
                    parar()
                    s["ver"] = [(ahora, p)]
                    cambiar("VER_PELOTA")
                elif s.get("fase_busqueda", 0) == 0 and s["giro_total"] >= 0.5 * GIRO_VUELTA_S:
                    print("   No la vi de este lado: busco del otro lado")
                    s["fase_busqueda"], s["giro_total"] = 1, 0.0
                    s["lado"] = -s["lado"]
                    s["desde"] = ahora
                elif s.get("fase_busqueda", 0) == 1 and s["giro_total"] >= 1.0 * GIRO_VUELTA_S:
                    print("   No la vi en ningún lado: me muevo de lugar")
                    s["fase_explora"] = 1
                    s["explora_dir"] = 1 if libre_adelante(r["verde"]) > 0.4 else -1   # adelante si hay cancha, si no atrás
                    cambiar("EXPLORAR")
                elif dt % (GIRO_PASO_S + PAUSA_S) < GIRO_PASO_S:
                    g = GIRO_BUSQUEDA * s["lado"]
                    mover(g, -g)
                    s["giro_total"] += paso if girando else 0.0
                else:
                    parar()
                    if dt % (GIRO_PASO_S + PAUSA_S) > GIRO_PASO_S + 0.12:   # quieto: anota qué tan lejos ve
                        s["lejos_min"] = min(s["lejos_min"], vista_lejos(r["linea"]))

            elif estado == "VER_PELOTA":        # quieto, confirmando con varias fotos nítidas
                parar()
                if p is not None:
                    s["ver"].append((ahora, p))
                ult = s["ver"][-1][1] if s["ver"] else None
                juntas = [q for t, q in s["ver"] if ult and abs(q[0] - ult[0]) < 80 and abs(q[1] - ult[1]) < 80]
                if len(juntas) >= CONFIRMAR_VECES and p is not None:
                    print(f"   ¡Pelota! en x={p[0]} y={p[1]} (radio {p[2]} px)")
                    vistas.extend([True, True])
                    cambiar("IR_PELOTA")
                elif dt > CONFIRMAR_S:
                    cambiar("BUSCAR_PELOTA")    # no era: sigue girando (sin perder la cuenta de la vuelta)

            elif estado == "EXPLORAR":          # se mueve de lugar (adelante o atrás) sin dar vueltas y vuelve a buscar
                if p is not None:
                    parar()
                    s["ver"] = [(ahora, p)]
                    cambiar("VER_PELOTA")
                elif dt < EXPLORA_S:
                    d = s.get("explora_dir", 1)
                    if d > 0 and libre_adelante(r["verde"]) < 0.3:
                        d = s["explora_dir"] = -1           # pared enfrente: mejor para atrás
                    mover(0.40 * d, 0.40 * d)
                else:
                    empezar_busqueda()

            elif estado == "ACERCAR_CIEGO":     # la pelota estaba muy cerca y salió de la vista por abajo
                if en_garra:
                    con_pelota()
                elif p:
                    cambiar("IR_PELOTA")
                elif dt < 0.6:
                    mover(0.25, 0.25)
                elif garra.get("visible") is True:
                    cambiar("RETROCEDER_BUSCAR")         # la garra se ve y no está ahí: se pasó de ella
                else:
                    print("   La pelota se metió abajo de la cámara: la tomo como capturada")
                    con_pelota()                         # la garra no se ve en la cámara: seguramente ya la trae

            elif estado == "EVITAR_PARED":      # topó con la pared: reversa y gira hacia donde hay más cancha
                if dt < RETRO_PARED:
                    d = 1 if s.get("salir_adelante") else -1    # atorado de reversa: sale hacia adelante
                    mover(0.45 * d, 0.45 * d)
                elif confirmada and s["despues"] == "BUSCAR_PELOTA":
                    cambiar("IR_PELOTA")            # ya alejado de la pared vio la pelota: va por ella
                elif s["despues"] == "EXPLORAR" and dt < RETRO_PARED + 2 * GIRO_PARED:
                    g = GIRO_BUSQUEDA * s["lado_libre"]  # chocó varias veces: gira más para irse a otro lado
                    mover(g, -g)
                elif dt < RETRO_PARED + GIRO_PARED:
                    g = GIRO_BUSQUEDA * s["lado_libre"]
                    mover(g, -g)
                elif s["despues"] == "BUSCAR_PELOTA":
                    s["salir_adelante"] = False
                    empezar_busqueda()
                elif s["despues"] == "EXPLORAR":
                    s["fase_explora"] = 1           # ya giró hacia la cancha libre: ahora avanza
                    cambiar("EXPLORAR")
                else:
                    cambiar(s["despues"])

            elif estado == "RETROCEDER_BUSCAR":  # se pasó de la pelota o se le escapó: se echa para atrás viendo
                if en_garra:
                    con_pelota()
                elif confirmada:
                    cambiar("IR_PELOTA")
                elif dt < RETRO_BUSCAR:
                    mover(-VEL_RETRO_BUSCAR, -VEL_RETRO_BUSCAR)
                else:
                    empezar_busqueda()

            elif estado == "IR_PELOTA":
                if p:
                    e = error_x(p[0])
                    avance = AVANCE_CERCA if p[1] > Y_CERCA else AVANCE
                    avance *= max(0.0, 1.0 - 1.2 * abs(e))      # muy chueca: primero gira, luego avanza
                    giro = KP_GIRO * e
                    mover(limitar(avance + giro), limitar(avance - giro))
                    if en_garra:
                        con_pelota()
                elif (ahora - s["visto_pelota"] > 0.3 and s["y_pelota"] > Y_CERCA
                      and abs(error_x(s["x_pelota"])) < 0.4):
                    cambiar("ACERCAR_CIEGO")            # se metió abajo de la cámara: ya está pegada al robot
                elif ahora - s["visto_pelota"] > TIEMPO_PERDIDA:
                    if s["y_pelota"] < Y_CERCA:
                        cambiar("SEGUIR_RECTO")         # estaba lejos: sigue derecho hacia donde la vio
                    else:
                        cambiar("RETRO_RECTO")          # estaba cerca: se echa para atrás para que entre a la vista
                else:
                    parar()

            elif estado == "CAPTURAR":                  # ya está pegada a la pelota: a empujarla derecho
                cambiar("EMPUJE_CONTINUO")

            elif estado == "MEDIA_VUELTA":              # gira a pasitos ~180° (media vuelta) viendo si aparece la pelota
                if p is not None:
                    parar()
                    s["ver"] = [(ahora, p)]
                    cambiar("VER_PELOTA")
                elif s["giro_total"] >= GIRO_VUELTA_S / 2:
                    parar()
                    cambiar("BUSCAR_PELOTA")            # ya ve hacia la otra portería: ahí busca la pelota
                elif dt % (GIRO_PASO_S + PAUSA_S) < GIRO_PASO_S:
                    mover(GIRO_BUSQUEDA, -GIRO_BUSQUEDA)
                    s["giro_total"] += paso if girando else 0.0
                else:
                    parar()

            elif estado == "EMPUJE_CONTINUO":           # empuja la pelota hacia enfrente, sin dar vueltas
                if p is not None and p[1] < Y_CERCA - 40 and not en_garra:
                    e = error_x(p[0])                   # la pelota se adelantó: la sigue
                    mover(limitar(VEL_GOLPE + KP_GIRO * e), limitar(VEL_GOLPE - KP_GIRO * e))
                    s["desde"] = ahora
                elif p is not None:
                    e = error_x(p[0])                   # pegada al robot: la empuja centrada
                    if False:                       # (sin vueltas: va en línea recta sobre la pelota)
                        # la portería está a un lado: gira hacia ese lado con la pelota en la garra (arco lento)
                        g = GIRO_CON_PELOTA * (1 if error_x(m[0] + m[2] / 2) > 0 else -1)
                        mover(0.15 + g, 0.15 - g)
                    else:
                        if m:                           # portería casi enfrente: se carga hacia ella
                            e = 0.6 * e + 0.4 * error_x(m[0] + m[2] / 2)
                        mover(limitar(VEL_GOLPE + KP_META * e), limitar(VEL_GOLPE - KP_META * e))
                    s["desde"] = ahora
                elif frente_meta or (ya_cerca_de_meta(s["meta_ultima"]) and ahora - s["visto_meta"] < 1.0):
                    cambiar("EMPUJAR")                  # ya está en la boca de la portería: empujón final
                elif dt < EMPUJE_CIEGO_S:               # la pelota va abajo de la cámara: sigue derecho
                    if m:
                        e = error_x(m[0] + m[2] / 2)
                        mover(limitar(VEL_GOLPE + KP_META * e), limitar(VEL_GOLPE - KP_META * e))
                    else:
                        mover(VEL_GOLPE, VEL_GOLPE)
                else:
                    parar()
                    cambiar("RETRO_RECTO")              # ya no la ve: se echa para atrás derecho a buscarla

            elif estado == "SACAR_PELOTA":              # pelota atorada en la pared: reversa, gira hacia la cancha,
                if dt < 0.6:                            # avanza en diagonal y vuelve a empujarla desde otro ángulo
                    mover(-0.40, -0.40)
                elif dt < 1.0:
                    g = GIRO_BUSQUEDA * s["lado_libre"]
                    mover(g, -g)
                elif dt < 1.5:
                    mover(0.35, 0.35)
                elif dt < 1.9:
                    g = GIRO_BUSQUEDA * s["lado_libre"]
                    mover(-g, g)                        # regresa a ver hacia la pelota
                elif confirmada:
                    cambiar("IR_PELOTA")
                else:
                    cambiar("RETRO_RECTO")

            elif estado == "SEGUIR_RECTO":              # la pelota lejana se dejó de ver un momento: sigue en línea recta
                if confirmada:
                    cambiar("IR_PELOTA")
                elif dt < 1.2 and libre_adelante(r["verde"]) > 0.3:
                    mover(AVANCE_CERCA, AVANCE_CERCA)
                else:
                    cambiar("RETRO_RECTO")

            elif estado == "RETRO_RECTO":               # para atrás en la misma dirección, buscándola
                if confirmada:
                    cambiar("IR_PELOTA")
                elif dt < RETRO_RECTO_S:
                    mover(-0.35, -0.35)
                else:
                    empezar_busqueda()

            elif estado == "BUSCAR_PORTERIA":           # gira con la pelota hasta ver la portería elegida
                if m:
                    cambiar("GOLPEAR")
                elif dt > 1.4 * GIRO_VUELTA_S / 0.75:   # dio la vuelta y no la vio: avanza un poco y sigue buscando
                    if libre_adelante(r["verde"]) > 0.5:
                        mover(0.35, 0.35)
                    if dt > 1.4 * GIRO_VUELTA_S / 0.75 + 0.6:
                        s["desde"] = ahora
                elif pared_enfrente(r["orilla"]):      # pared enfrente: gira en su lugar sin avanzar
                    mover(GIRO_CON_PELOTA, -GIRO_CON_PELOTA)
                else:
                    mover(0.10 + GIRO_CON_PELOTA, 0.10 - GIRO_CON_PELOTA)   # arco lento, empujando la pelota

            elif estado == "GOLPEAR":                   # empuja la pelota hacia la portería
                if m:
                    x, y, w, h = m
                    e = error_x(x + w / 2)
                    mover(limitar(VEL_GOLPE + KP_META * e), limitar(VEL_GOLPE - KP_META * e))
                else:
                    mover(VEL_GOLPE, VEL_GOLPE)
                if dt > GOLPE_S:
                    if frente_meta or (ya_cerca_de_meta(s["meta_ultima"]) and ahora - s["visto_meta"] < 1.0):
                        cambiar("EMPUJAR")               # ya está en la boca de la portería: empujón final
                    else:
                        cambiar("RETRO_GOLPE")

            elif estado == "RETRO_GOLPE":               # se hace para atrás para volver a ver la pelota
                mover(-0.35, -0.35)
                if dt > RETRO_GOLPE_S:
                    parar()
                    cambiar("MIRAR_GOLPE")

            elif estado == "MIRAR_GOLPE":               # quieto: ¿dónde quedó la pelota?
                parar()
                if confirmada:
                    cambiar("IR_PELOTA")                # va otra vez por ella y la vuelve a empujar
                elif dt > MIRAR_S:
                    empezar_busqueda()

            elif estado == "CONDUCIR":
                if m:
                    x, y, w, h = m
                    e = error_x(x + w / 2)
                    mover(limitar(AVANCE_CONDUCIR + KP_META * e), limitar(AVANCE_CONDUCIR - KP_META * e))
                    if y + h > Y_META and abs(e) < 0.35:
                        cambiar("EMPUJAR")
                elif ya_cerca_de_meta(s["meta_ultima"]) and ahora - s["visto_meta"] < 1.0:
                    cambiar("EMPUJAR")                  # ya estaba casi enfrente y la dejó de ver: está encima, empuja
                elif ahora - s["visto_meta"] > 1.0:
                    cambiar("BUSCAR_PORTERIA")
                else:
                    mover(0.25, 0.25)

            elif estado == "EMPUJAR":
                mover(0.45, 0.45)
                if dt > TIEMPO_EMPUJE:
                    cambiar("RETROCEDER")

            elif estado == "RETROCEDER":
                mover(-0.40, -0.40)
                if dt > TIEMPO_RETROCESO:
                    parar()
                    s["votos"] = []
                    cambiar("VERIFICAR")

            elif estado == "VERIFICAR":                 # verificación visual: ¿la pelota quedó en la portería?
                parar()
                dentro = p is None and m is not None    # dentro de la portería ya no está sobre la cancha
                if p and m:
                    x, y, w, h = m
                    dentro = x - 20 <= p[0] <= x + w + 20 and p[1] < y + h + 40
                s["votos"].append(dentro)
                if dt > 0.8:
                    if sum(s["votos"]) > len(s["votos"]) / 2:
                        print(f"¡GOL! en {ahora - s['inicio']:.1f} s")
                        cambiar("GOL")
                    else:
                        print("No entró, vuelvo a buscar la pelota")
                        if p is not None:
                            cambiar("IR_PELOTA")         # la ve enfrente: va directo a empujarla otra vez
                        else:
                            cambiar("RETRO_RECTO")

            # --- vista en vivo ---
            cuadros += 1
            if ahora - t_fps >= 1.0:
                fps, cuadros, t_fps = cuadros / (ahora - t_fps), 0, ahora
            if cuadros % 2 == 0:
                vista = V.dibujar(frame, r)
                y_capt = int(garra["y"] - 0.6 * garra["r"]) if garra.get("visible") and garra.get("y") else Y_CAPTURA
                cv2.line(vista, (0, Y_CERCA), (ANCHO, Y_CERCA), (0, 255, 255), 1)
                cv2.line(vista, (0, y_capt), (ANCHO, y_capt), (0, 0, 255), 1)
                cv2.line(vista, (0, Y_META), (ANCHO, Y_META), (255, 0, 255), 1)   # orilla de portería = empujar
                cv2.rectangle(vista, (0, 0), (ANCHO, 28), (0, 0, 0), -1)
                cv2.putText(vista, f"Prueba {s['prueba']}  {s['estado']}  {fps:.0f} fps  mov {min(cambio, 99):.1f}"
                            + ("  PARED" if pared_enfrente(r["orilla"]) else ""), (8, 20),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
                VC.publicar(frame, {"normal": vista, "blanco": r["blanco"], "verde": r["verde"],
                                    "marcador": r["m_marcador"]},
                            {"pelota": p, "pelotas": len(r["pelotas"]), "marcador": m, "fps": round(fps, 1),
                             "estado": s["estado"], "mov": round(min(cambio, 99), 1), **VC.info_porteria(r)})
    except KeyboardInterrupt:
        print("\nSaliendo...")
    finally:
        chasis.cerrar()            # los motores siempre se detienen al salir
        cam.release()
        registro.close()


if __name__ == "__main__":
    main()
