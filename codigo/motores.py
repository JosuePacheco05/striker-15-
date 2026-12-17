# Motores del STRIKER-15: 2 puentes TB6612FNG (delantero y trasero), 4 motores Pololu 6 V 30:1
# Cada rueda: PWMx = velocidad (PWM), xIN1 / xIN2 = dirección. STBY y VCC van a 3.3 V.
#
# Los ajustes (INVERTIR, AJUSTE y la fuerza de giro) los guardan prueba_motores.py y calibrar_motores.py
# en motores_config.json; si ese archivo existe, manda sobre los valores de aquí abajo.
import json
import os
import time

from gpiozero import DigitalOutputDevice, PWMOutputDevice

MAX = 0.7           # PWM con la velocidad máxima pedida (motores de 6 V con batería de 8.4 V)
ARRANQUE = 0.15     # PWM mínimo con el que el motor vence la fricción: cualquier velocidad pedida arranca de aquí
LIMITE = 0.85       # ninguna rueda pasa de este PWM, aunque tenga AJUSTE alto
FRECUENCIA_PWM = 1000   # Hz. Si los motores zumban y no arrancan a baja velocidad, prueba 500

# Girar en su lugar cuesta mucho más que avanzar: con 4 ruedas las llantas se arrastran de lado.
GIRO_FUERZA = {"izq": 1.5, "der": 1.5}   # en los giros en su lugar cada rueda recibe esta vez más fuerza
PATADA = 0.75       # al empezar un giro, PWM fuerte por un instante para vencer la fricción (0 = sin patada)
PATADA_S = 0.15     # segundos que dura esa patada

# rueda: (IN1, IN2, PWM) en numeración GPIO (BCM)
PINES = {
    "del_izq": (5, 6, 12),     # TB6612 delantero, canal A  (pines 29, 31, 32)
    "del_der": (20, 21, 13),   # TB6612 delantero, canal B  (pines 38, 40, 33)
    "tra_izq": (23, 24, 18),   # TB6612 trasero,   canal A  (pines 16, 18, 12)
    "tra_der": (16, 26, 19),   # TB6612 trasero,   canal B  (pines 36, 37, 35)
}

# Rueda que gira al revés: True (resultado de prueba_motores.py del 4 de diciembre)
INVERTIR = {"del_izq": False, "del_der": True, "tra_izq": True, "tra_der": False}

# Fuerza de cada rueda: 1.0 = normal. Las de adelante tienen menos fuerza, se les da un poco más.
AJUSTE = {"del_izq": 1.2, "del_der": 1.2, "tra_izq": 1.0, "tra_der": 1.0}

ARCHIVO_CONFIG = os.path.join(os.path.dirname(os.path.abspath(__file__)), "motores_config.json")
if os.path.exists(ARCHIVO_CONFIG):
    try:
        with open(ARCHIVO_CONFIG, encoding="utf-8") as f:
            _cfg = json.load(f)
        INVERTIR.update({k: bool(v) for k, v in _cfg.get("invertir", {}).items() if k in PINES})
        AJUSTE.update({k: float(v) for k, v in _cfg.get("ajuste", {}).items() if k in PINES})
        _g = _cfg.get("giro_fuerza", GIRO_FUERZA)
        if isinstance(_g, (int, float)):
            GIRO_FUERZA = {"izq": float(_g), "der": float(_g)}
        elif isinstance(_g, dict):
            GIRO_FUERZA.update({k: float(v) for k, v in _g.items() if k in ("izq", "der")})
    except (ValueError, OSError) as e:
        print("Aviso: no se pudo leer motores_config.json, uso los valores de motores.py:", e)


def guardar_config():
    """Guarda INVERTIR, AJUSTE y la fuerza de giro en motores_config.json."""
    with open(ARCHIVO_CONFIG, "w", encoding="utf-8") as f:
        json.dump({"invertir": INVERTIR, "ajuste": AJUSTE, "giro_fuerza": GIRO_FUERZA}, f, indent=2)


def pwm_de(nombre, v, extra=1.0):
    """PWM real (0 a LIMITE) para una velocidad pedida v (-1 a 1) en esa rueda."""
    v = abs(max(-1.0, min(1.0, v)))
    if v < 0.03:
        return 0.0
    return min((ARRANQUE + (MAX - ARRANQUE) * v) * AJUSTE[nombre] * extra, LIMITE)


class Rueda:
    def __init__(self, in1, in2, pwm):
        self.in1 = DigitalOutputDevice(in1)
        self.in2 = DigitalOutputDevice(in2)
        self.pwm = PWMOutputDevice(pwm, frequency=FRECUENCIA_PWM)

    def mover(self, adelante, pwm):
        if pwm <= 0:                          # suelta la rueda
            self.in1.off(); self.in2.off(); self.pwm.value = 0
        elif adelante:
            self.in1.on(); self.in2.off(); self.pwm.value = pwm
        else:
            self.in1.off(); self.in2.on(); self.pwm.value = pwm

    def frenar(self):
        # Freno corto del TB6612 con PWM en 0. Con PWM en 0 el motor NUNCA recibe fuerza, aunque un cable
        # IN1/IN2 esté flojo (antes el PWM quedaba en 1: si un IN fallaba, la rueda se iba a toda velocidad).
        self.in1.on(); self.in2.on(); self.pwm.value = 0

    def cerrar(self):
        for d in (self.in1, self.in2, self.pwm):
            d.close()


class Chasis:
    """Tracción diferencial (skid steer): las dos ruedas de cada lado van iguales."""

    def __init__(self):
        self.ruedas = {n: Rueda(*p) for n, p in PINES.items()}
        self.girando = False
        self.patada_hasta = 0.0

    def rueda(self, nombre, v, extra=1.0, patada=False):
        """v de -1 (atrás) a 1 (adelante) para una sola rueda."""
        adelante = (v >= 0) != INVERTIR[nombre]
        pwm = pwm_de(nombre, v, extra)
        if patada and pwm > 0:
            pwm = max(pwm, min(PATADA, LIMITE))
        self.ruedas[nombre].mover(adelante, pwm)

    def mover(self, izq, der):
        """izq y der de -1 (atrás) a 1 (adelante). Si van en sentidos contrarios es un giro en su lugar:
        se le da más fuerza (GIRO_FUERZA) y una patada al empezar para que no se quede atorado."""
        giro = izq * der < 0 and min(abs(izq), abs(der)) >= 0.03
        ahora = time.time()
        if giro and not self.girando:
            self.patada_hasta = ahora + PATADA_S
        self.girando = giro
        extra = GIRO_FUERZA["der" if izq > 0 else "izq"] if giro else 1.0
        patada = giro and ahora < self.patada_hasta
        for n in ("del_izq", "tra_izq"):
            self.rueda(n, izq, extra, patada)
        for n in ("del_der", "tra_der"):
            self.rueda(n, der, extra, patada)

    def parar(self):
        self.girando = False
        for r in self.ruedas.values():
            r.frenar()

    def cerrar(self):
        self.parar()
        for r in self.ruedas.values():
            r.cerrar()
