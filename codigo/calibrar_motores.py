# Calibración de los motores EN EL PISO: que el robot vaya derecho y gire parejo.
# Corre:  python3 calibrar_motores.py        Ctrl + C detiene todo.
#
# Pon el robot en el piso con espacio (unos 1.5 m adelante y atrás). Eliges una prueba, el robot se
# mueve y te pregunta hacia dónde se fue. Si se va chueco, le sube la fuerza al lado que se queda
# atrás y repite. En los giros, si le cuesta girar, le sube la fuerza de giro. Al final GUARDA los ajustes en motores_config.json (robot.py los usa solo).
import time

import motores as M
from motores import Chasis

VELOCIDAD = 0.40      # velocidad de las pruebas adelante / atrás (0 a 1)
VELOCIDAD_GIRO = 0.35 # igual que el giro con el que robot.py busca la pelota
TIEMPO_RECTO = 2.0    # segundos hacia adelante / atrás
TIEMPO_GIRO = 1.5     # segundos girando en su lugar
PASO = 0.03           # corrección "poquito" de la fuerza de un lado (3 %); "mucho" es el triple
FUERZA_MAX = 1.6

IZQ = ("del_izq", "tra_izq")
DER = ("del_der", "tra_der")


def mover(chasis, izq, der, segundos):
    """Arranca suave, se mueve, y frena suave (los arranques bruscos hacen que se desvíe)."""
    for i in range(1, 7):
        chasis.mover(izq * i / 6, der * i / 6)
        time.sleep(0.05)
    fin = time.time() + segundos
    while time.time() < fin:
        chasis.mover(izq, der)
        time.sleep(0.05)
    for i in range(5, -1, -1):
        chasis.mover(izq * i / 6, der * i / 6)
        time.sleep(0.04)
    chasis.parar()


def fuerza_txt():
    return (f"izquierda: del {M.AJUSTE['del_izq']:.2f} / tra {M.AJUSTE['tra_izq']:.2f}   |   "
            f"derecha: del {M.AJUSTE['del_der']:.2f} / tra {M.AJUSTE['tra_der']:.2f}")


def mas_fuerza(lado, otro, paso=PASO):
    """Le sube la fuerza a un lado; si ya está al máximo, le baja al otro."""
    if max(M.AJUSTE[n] for n in lado) * (1 + paso) <= FUERZA_MAX:
        for n in lado:
            M.AJUSTE[n] = round(M.AJUSTE[n] * (1 + paso), 3)
    else:
        for n in otro:
            M.AJUSTE[n] = round(M.AJUSTE[n] * (1 - paso), 3)


def cuenta():
    for n in (3, 2, 1):
        print(f"   se mueve en {n}...", end="\r", flush=True)
        time.sleep(0.6)
    print(" " * 30, end="\r")


def prueba_recta(chasis, sentido):
    nombre = "ADELANTE" if sentido > 0 else "ATRÁS"
    while True:
        print(f"\n>>> {nombre}  ({TIEMPO_RECTO:.1f} s a velocidad {VELOCIDAD:.2f})")
        print("   Fuerza:", fuerza_txt())
        cuenta()
        mover(chasis, sentido * VELOCIDAD, sentido * VELOCIDAD, TIEMPO_RECTO)
        r = input("   ¿Cómo se fue?  [Enter] derecho   [i] poquito a la IZQUIERDA   [ii] mucho a la IZQUIERDA\n"
                  "                  [d] poquito a la DERECHA   [dd] mucho a la DERECHA   [r] repetir   [m] menú:  ").strip().lower()
        if r in ("i", "ii"):             # se va a la izquierda = las ruedas izquierdas van más lento
            mas_fuerza(IZQ, DER, PASO * (3 if r == "ii" else 1))
        elif r in ("d", "dd"):
            mas_fuerza(DER, IZQ, PASO * (3 if r == "dd" else 1))
        elif r == "r":
            pass
        else:
            return
        print("   Corregido:", fuerza_txt())
        if input("   Regresa el robot al inicio y presiona Enter para probar otra vez ([m] menú): ").strip().lower() == "m":
            return


def prueba_giro(chasis, hacia_derecha):
    nombre = "Giro a la DERECHA" if hacia_derecha else "Giro a la IZQUIERDA"
    s = 1 if hacia_derecha else -1
    lado = "der" if hacia_derecha else "izq"
    while True:
        print(f"\n>>> {nombre} en su lugar  ({TIEMPO_GIRO:.1f} s a velocidad {VELOCIDAD_GIRO:.2f}, "
              f"fuerza de este giro {M.GIRO_FUERZA[lado]:.2f})")
        cuenta()
        mover(chasis, s * VELOCIDAD_GIRO, -s * VELOCIDAD_GIRO, TIEMPO_GIRO)
        r = input("   ¿Cómo giró?  [Enter] bien (fácil y casi en su lugar)   [c] le costó / casi no giró"
                  "   [f] giró demasiado rápido   [r] repetir   [m] menú:  ").strip().lower()
        if r == "c":
            M.GIRO_FUERZA[lado] = round(min(M.GIRO_FUERZA[lado] + 0.15, 2.5), 2)
        elif r == "f":
            M.GIRO_FUERZA[lado] = round(max(M.GIRO_FUERZA[lado] - 0.15, 1.0), 2)
        elif r == "r":
            pass
        else:
            return
        print(f"   Fuerza de este giro ahora: {M.GIRO_FUERZA[lado]:.2f}")
        if input("   Enter para probar otra vez ([m] menú): ").strip().lower() == "m":
            return


def main():
    global VELOCIDAD
    try:
        chasis = Chasis()
    except Exception as e:
        print("No se pudieron abrir los pines de los motores:", e)
        print("Cierra robot.py u otro programa que use los motores y vuelve a intentar.")
        print("Si instalaste el arranque automático del robot, primero:  sudo systemctl stop striker15-robot")
        return
    try:
        print("Robot EN EL PISO con espacio libre. Prende el interruptor de las pilas.")
        while True:
            print(f"\n========== MENÚ ==========   velocidad {VELOCIDAD:.2f}   giro {VELOCIDAD_GIRO:.2f}")
            print("Fuerza:", fuerza_txt(), f"   |   giro: der {M.GIRO_FUERZA['der']:.2f} / izq {M.GIRO_FUERZA['izq']:.2f}")
            r = input("[1] Adelante  [2] Atrás  [3] Giro derecha  [4] Giro izquierda  [5] Las 4 pruebas seguidas\n"
                      "[0] todas las ruedas en 1.0 (empezar de cero)   [+] más rápido  [-] más lento\n"
                      "[g] guardar y salir  [s] salir sin guardar:  ").strip().lower()
            if r == "0":
                for n in M.AJUSTE:
                    M.AJUSTE[n] = 1.0
            elif r == "1":
                prueba_recta(chasis, 1)
            elif r == "2":
                prueba_recta(chasis, -1)
            elif r == "3":
                prueba_giro(chasis, True)
            elif r == "4":
                prueba_giro(chasis, False)
            elif r == "5":
                prueba_recta(chasis, 1)
                prueba_recta(chasis, -1)
                prueba_giro(chasis, True)
                prueba_giro(chasis, False)
            elif r == "+":
                VELOCIDAD = min(round(VELOCIDAD + 0.1, 2), 1.0)
            elif r == "-":
                VELOCIDAD = max(round(VELOCIDAD - 0.1, 2), 0.1)
            elif r == "g":
                M.guardar_config()
                print("Guardado en motores_config.json:", fuerza_txt(),
                      f"| giro der {M.GIRO_FUERZA['der']:.2f} / izq {M.GIRO_FUERZA['izq']:.2f}")
                print("robot.py ya usa estos ajustes.")
                break
            elif r == "s":
                print("No se guardó nada.")
                break
    except KeyboardInterrupt:
        print("\nDetenido. No se guardó nada.")
    finally:
        chasis.cerrar()


if __name__ == "__main__":
    main()
