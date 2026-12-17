# Prueba y ajuste de los 4 motores del STRIKER-15 — HAZLA CON LAS RUEDAS AL AIRE
# Corre:  python3 prueba_motores.py
#
# Va lento y con calma: cada rueda arranca poco a poco, gira unos segundos y frena poco a poco.
# Después de cada rueda te pregunta qué hizo:
#   - si giró al revés, la corrige al momento;
#   - si se ve débil o lenta, le sube la fuerza (AJUSTE) y la repite;
# luego compara las de adelante contra las de atrás y al final GUARDA los ajustes en motores_config.json
# (motores.py y robot.py los usan solos, no tienes que editar nada). Ctrl + C detiene todo.
#
# Para revisar UNA rueda que falla (gira sin parar mientras mueves sus cables o la giras con la mano):
#   python3 prueba_motores.py del_izq      (o del_der, tra_izq, tra_der)
import sys
import time

import motores as M
from motores import Chasis

# ---------- Ajustes de la prueba ----------
VELOCIDAD = 0.3       # 0 a 1, velocidad pedida en la prueba (lenta). Si no arrancan, súbela a 0.5
RAMPA = 1.5           # segundos para arrancar (y para frenar) poco a poco
TIEMPO = 4.0          # segundos girando a velocidad fija
PAUSA = 1.5           # segundos quieto entre una prueba y otra
PASO_AJUSTE = 0.1     # cuánto se sube o baja la fuerza de una rueda cada vez

NOMBRES = {"del_izq": "delantera IZQUIERDA", "del_der": "delantera DERECHA",
           "tra_izq": "trasera IZQUIERDA", "tra_der": "trasera DERECHA"}
# en qué puente H y canal está cada rueda, y su pin físico de la Raspberry (IN1, IN2, PWM)
CABLES = {"del_izq": ("TB6612 delantero, canal A (AIN1, AIN2, PWMA → salidas A01/A02)", (29, 31, 32)),
          "del_der": ("TB6612 delantero, canal B (BIN1, BIN2, PWMB → salidas B01/B02)", (38, 40, 33)),
          "tra_izq": ("TB6612 trasero, canal A (AIN1, AIN2, PWMA → salidas A01/A02)", (16, 18, 12)),
          "tra_der": ("TB6612 trasero, canal B (BIN1, BIN2, PWMB → salidas B01/B02)", (36, 37, 35))}


def rampa(chasis, izq, der, nombre=None):
    """Sube la velocidad poco a poco, la mantiene TIEMPO segundos y la baja poco a poco."""
    pasos = max(int(RAMPA / 0.05), 1)
    def poner(f):
        if nombre:
            chasis.rueda(nombre, izq * f)
        else:
            chasis.mover(izq * f, der * f)
    for i in range(1, pasos + 1):                       # arranque suave
        poner(i / pasos)
        time.sleep(0.05)
    fin = time.time() + TIEMPO
    while time.time() < fin:                            # velocidad fija, con cuenta regresiva
        print(f"\r   girando... {fin - time.time():3.1f} s ", end="", flush=True)
        time.sleep(0.1)
    print()
    for i in range(pasos - 1, -1, -1):                  # frenado suave
        poner(i / pasos)
        time.sleep(0.05)
    chasis.parar()


def cuenta(texto):
    print(f"\n>>> {texto}")
    for n in (3, 2, 1):
        print(f"   empieza en {n}...", end="\r", flush=True)
        time.sleep(0.7)
    print(" " * 30, end="\r")


def pwm_txt(nombre, v):
    return f"{M.pwm_de(nombre, v):.0%} de PWM (fuerza {M.AJUSTE[nombre]:.1f})"


def probar_ruedas(chasis):
    """Cada rueda sola. Devuelve las que no se movieron."""
    global VELOCIDAD
    muertas = []
    for nombre, texto in NOMBRES.items():
        while True:
            puente, (p1, p2, p3) = CABLES[nombre]
            g1, g2, g3 = M.PINES[nombre]
            cuenta(f"Rueda {texto}: ADELANTE  ({pwm_txt(nombre, VELOCIDAD)})")
            print(f"   {puente}")
            print(f"   Raspberry: IN1 = GPIO{g1} (pin {p1}), IN2 = GPIO{g2} (pin {p2}), PWM = GPIO{g3} (pin {p3})")
            rampa(chasis, VELOCIDAD, 0, nombre)
            r = input("   ¿Qué hizo?  [Enter] adelante bien   [a] al revés   [l] lenta o débil\n"
                      "               [n] no se movió / solo zumbó   [r] repetir:  ").strip().lower()
            if r == "r":
                continue
            if r == "a":
                M.INVERTIR[nombre] = not M.INVERTIR[nombre]
                print("   Corregida: ahora esta rueda va invertida. La repito para que veas que ya va ADELANTE.")
                continue
            if r == "l":
                if M.AJUSTE[nombre] < 1.6:
                    M.AJUSTE[nombre] = round(M.AJUSTE[nombre] + PASO_AJUSTE, 2)
                    print(f"   Le subo la fuerza a {M.AJUSTE[nombre]:.1f} y la repito.")
                else:
                    print("   Ya tiene la fuerza máxima: revisa que no roce y su cableado (ver abajo).")
                    muertas.append(nombre)
                    break
                continue
            if r == "n":
                if VELOCIDAD < 0.8 and input("   ¿La repito más fuerte? [s/n]: ").strip().lower() == "s":
                    VELOCIDAD = min(VELOCIDAD + 0.15, 1.0)
                    continue
                muertas.append(nombre)
            break
        time.sleep(PAUSA)
    return muertas


def igualar(chasis):
    """Las 4 juntas: compara las de adelante con las de atrás y ajusta su fuerza."""
    while True:
        cuenta("Las 4 ADELANTE juntas: compara las de ADELANTE con las de ATRÁS")
        rampa(chasis, VELOCIDAD, VELOCIDAD)
        r = input("   ¿Cómo se ven?  [Enter] parejas   [a] las de ADELANTE más lentas"
                  "   [t] las de ATRÁS más lentas:  ").strip().lower()
        if r == "a":
            grupo = ("del_izq", "del_der")
        elif r == "t":
            grupo = ("tra_izq", "tra_der")
        else:
            return
        if max(M.AJUSTE[n] for n in grupo) >= 1.6:
            print("   Ya tienen la fuerza máxima: el problema es mecánico o de cableado (ver resumen).")
            return
        for n in grupo:
            M.AJUSTE[n] = round(M.AJUSTE[n] + PASO_AJUSTE, 2)
        print("   Fuerza ahora:", ", ".join(f"{NOMBRES[n]} {M.AJUSTE[n]:.1f}" for n in grupo))
        time.sleep(PAUSA)


def una_rueda(chasis, nombre):
    """Gira una sola rueda sin parar para buscar falsos contactos o roces."""
    v, sentido = VELOCIDAD, 1
    puente, (p1, p2, p3) = CABLES[nombre]
    print(f"Rueda {NOMBRES[nombre]}  ·  {puente}  ·  Raspberry: pines {p1} (IN1), {p2} (IN2), {p3} (PWM)")
    print("Mientras gira: mueve con cuidado sus cables (motor, TB6612 y Raspberry) y fíjate si se corta o cambia.")
    while True:
        for i in range(1, 21):                           # arranque suave
            chasis.rueda(nombre, sentido * v * i / 20)
            time.sleep(0.05)
        r = input(f"  Girando {'ADELANTE' if sentido > 0 else 'ATRÁS'} a {pwm_txt(nombre, v)}.  "
                  "[+] más fuerte  [-] más suave  [a] cambiar sentido  [Enter] salir:  ").strip().lower()
        if r == "+":
            v = min(v + 0.1, 1.0)
        elif r == "-":
            v = max(v - 0.1, 0.05)
        elif r == "a":
            chasis.parar(); time.sleep(0.5)
            sentido = -sentido
        else:
            break
    chasis.parar()


def main():
    try:
        chasis = Chasis()
    except Exception as e:                              # típico: "GPIO busy" porque otro programa usa los pines
        print("No se pudieron abrir los pines de los motores:", e)
        print("Cierra robot.py u otro programa que use los motores (Ctrl + C en su terminal) y vuelve a intentar.")
        print("Si instalaste el arranque automático del robot, primero:  sudo systemctl stop striker15-robot")
        return

    try:
        if len(sys.argv) > 1:                            # modo de una sola rueda
            if sys.argv[1] not in NOMBRES:
                print("Rueda desconocida. Usa: del_izq, del_der, tra_izq o tra_der")
                return
            input("Ruedas AL AIRE e interruptor de las pilas prendido. Presiona Enter...")
            una_rueda(chasis, sys.argv[1])
            return
        print("Ajustes actuales:  invertir", M.INVERTIR)
        print("                   fuerza  ", M.AJUSTE)
        input("Pon el robot con las ruedas AL AIRE, prende el interruptor de las pilas y presiona Enter...")

        muertas = probar_ruedas(chasis)                  # 1) cada rueda sola
        if not muertas:
            igualar(chasis)                              # 2) adelante contra atrás
            for texto, izq, der in [("Todas ATRÁS", -1, -1),            # 3) los movimientos del robot
                                    ("Giro a la IZQUIERDA (izquierdas atrás, derechas adelante)", -1, 1),
                                    ("Giro a la DERECHA (izquierdas adelante, derechas atrás)", 1, -1)]:
                cuenta(texto)
                rampa(chasis, izq * VELOCIDAD, der * VELOCIDAD)
                time.sleep(PAUSA)

        print("\n========== RESUMEN ==========")
        for n, texto in NOMBRES.items():
            estado = "NO SE MOVIÓ" if n in muertas else "bien"
            print(f"  {texto:22s}: {estado:12s} invertida = {M.INVERTIR[n]!s:5s}  fuerza = {M.AJUSTE[n]:.1f}")
        for n in muertas:
            puente, (p1, p2, p3) = CABLES[n]
            print(f"\nRueda {NOMBRES[n]}: revisa en orden:")
            print("   1. Que gire suave con la mano (que no roce con el chasis ni esté apretado el cople)")
            print(f"   2. Cables de la Raspberry: pin {p1} (IN1), pin {p2} (IN2), pin {p3} (PWM) → {puente}")
            print("   3. STBY de ese TB6612 a 3.3 V, VCC a 3.3 V y GND común con la Raspberry")
            print("   4. VM de ese TB6612 a la batería (+) después del fusible, con cable grueso y bien apretado")
            print("   5. Los 2 cables del motor bien apretados en las salidas del canal")
        if input("\n¿Guardo estos ajustes para el robot? [s/n]: ").strip().lower() == "s":
            M.guardar_config()
            print("Guardado en motores_config.json. robot.py ya los usa.")
        else:
            print("No se guardó nada.")
    except KeyboardInterrupt:
        print("\nDetenido.")
    finally:
        chasis.cerrar()                                 # los motores siempre se detienen al salir


if __name__ == "__main__":
    main()
