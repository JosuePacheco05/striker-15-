# Ajustes de luz de la cámara USB (brillo, contraste, exposición, balance de blancos...) para el STRIKER-15.
# Habla directo con el driver de la cámara (V4L2, el sistema de video de Linux), así que no hay que instalar nada.
# La página http://striker15.local:8000 los muestra como barras deslizables; "Guardar luz" los deja en
# camara_config.json y se vuelven a poner solos cada vez que se abre la cámara.
#
# Prueba rápida en la Pi (sin la página):   python3 camara_ajustes.py
import fcntl
import json
import os
import struct

ARCHIVO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "camara_config.json")

# --- Números del driver V4L2 (de linux/videodev2.h) ---
_FMT_QUERY = "<II32siiiiI2I"          # struct v4l2_queryctrl (68 bytes)
_FMT_CTRL = "<Ii"                     # struct v4l2_control (8 bytes)
_FMT_MENU = "<II32sI"                 # struct v4l2_querymenu (44 bytes)


def _iowr(nr, tam):
    return (3 << 30) | (tam << 16) | (ord("V") << 8) | nr


VIDIOC_G_CTRL = _iowr(27, struct.calcsize(_FMT_CTRL))
VIDIOC_S_CTRL = _iowr(28, struct.calcsize(_FMT_CTRL))
VIDIOC_QUERYCTRL = _iowr(36, struct.calcsize(_FMT_QUERY))
VIDIOC_QUERYMENU = _iowr(37, struct.calcsize(_FMT_MENU))
SIGUIENTE = 0x80000000                # V4L2_CTRL_FLAG_NEXT_CTRL
APAGADO, SOLO_LEER, INACTIVO = 0x0001, 0x0004, 0x0010
ENTERO, SI_NO, MENU, BOTON, CLASE, MENU_NUM = 1, 2, 3, 4, 6, 9

NOMBRES = {          # cómo se ven en la página
    "brightness": "Brillo", "contrast": "Contraste", "saturation": "Saturación (color)", "hue": "Tono",
    "gamma": "Gamma", "gain": "Ganancia", "sharpness": "Nitidez", "backlight_compensation": "Compensar contraluz",
    "power_line_frequency": "Frecuencia de la luz (en México: 60 Hz)",
    "white_balance_automatic": "Balance de blancos automático",
    "white_balance_temperature_auto": "Balance de blancos automático",
    "white_balance_temperature": "Temperatura de color (balance de blancos)",
    "auto_exposure": "Exposición", "exposure_auto": "Exposición",
    "exposure_time_absolute": "Tiempo de exposición", "exposure_absolute": "Tiempo de exposición",
    "exposure_dynamic_framerate": "Bajar cuadros/s con poca luz (mejor apagado)",
    "exposure_auto_priority": "Bajar cuadros/s con poca luz (mejor apagado)",
    "focus_automatic_continuous": "Enfoque automático", "focus_auto": "Enfoque automático",
    "focus_absolute": "Enfoque", "zoom_absolute": "Zoom",
}
OPCIONES = {"Manual Mode": "Manual", "Aperture Priority Mode": "Automática", "Shutter Priority Mode":
            "Automática (obturador)", "Auto Mode": "Automática", "Disabled": "Apagado"}


def clave(nombre):
    """'White Balance Temperature, Auto' -> 'white_balance_temperature_auto' (igual que v4l2-ctl)."""
    s = "".join(c.lower() if c.isalnum() else "_" for c in nombre)
    while "__" in s:
        s = s.replace("__", "_")
    return s.strip("_")


class Camara:
    def __init__(self, dispositivo="/dev/video0"):
        self.dispositivo = dispositivo
        self.fd = os.open(dispositivo, os.O_RDWR | os.O_NONBLOCK)
        self.ids = {}

    def cerrar(self):
        os.close(self.fd)

    def _consultar(self, cid):
        buf = bytearray(struct.pack(_FMT_QUERY, cid, 0, b"", 0, 0, 0, 0, 0, 0, 0))
        fcntl.ioctl(self.fd, VIDIOC_QUERYCTRL, buf)
        return struct.unpack(_FMT_QUERY, buf)

    def _ids(self):
        """Todos los controles que tiene esta cámara."""
        ids, cid = [], 0
        while True:
            try:
                q = self._consultar(cid | SIGUIENTE)
            except OSError:
                break
            if q[0] == cid:
                break
            cid = q[0]
            ids.append(q)
        if not ids:          # drivers viejos: se preguntan uno por uno los controles de usuario y de cámara
            for base, n in ((0x00980900, 44), (0x009A0900, 40)):
                for cid in range(base, base + n):
                    try:
                        ids.append(self._consultar(cid))
                    except OSError:
                        pass
        return ids

    def leer(self, cid):
        buf = bytearray(struct.pack(_FMT_CTRL, cid, 0))
        fcntl.ioctl(self.fd, VIDIOC_G_CTRL, buf)
        return struct.unpack(_FMT_CTRL, buf)[1]

    def _menu(self, cid, minimo, maximo, tipo):
        opciones = []
        for i in range(minimo, maximo + 1):
            buf = bytearray(struct.pack(_FMT_MENU, cid, i, b"", 0))
            try:
                fcntl.ioctl(self.fd, VIDIOC_QUERYMENU, buf)
            except OSError:
                continue
            if tipo == MENU_NUM:
                texto = str(struct.unpack("<IIq24xI", buf)[2])
            else:
                texto = struct.unpack(_FMT_MENU, buf)[2].split(b"\0")[0].decode(errors="replace")
            opciones.append([i, OPCIONES.get(texto, texto)])
        return opciones

    def listar(self):
        """Lista para la página: [{clave, nombre, tipo, min, max, paso, defecto, valor, activo, opciones}]."""
        lista = []
        for (cid, tipo, nombre, minimo, maximo, paso, defecto, banderas, _, _) in self._ids():
            if banderas & (APAGADO | SOLO_LEER) or tipo not in (ENTERO, SI_NO, MENU, MENU_NUM):
                continue
            nombre = nombre.split(b"\0")[0].decode(errors="replace")
            k = clave(nombre)
            self.ids[k] = cid
            try:
                valor = self.leer(cid)
            except OSError:
                continue
            c = {"clave": k, "nombre": NOMBRES.get(k, nombre), "tipo": {ENTERO: "numero", SI_NO: "si_no"}.get(tipo, "menu"),
                 "min": minimo, "max": maximo, "paso": max(paso, 1), "defecto": defecto, "valor": valor,
                 "activo": not banderas & INACTIVO}
            if c["tipo"] == "menu":
                c["opciones"] = self._menu(cid, minimo, maximo, tipo)
            lista.append(c)
        return lista

    def poner(self, k, valor):
        if k not in self.ids:
            self.listar()
        if k not in self.ids:
            raise KeyError(f"La cámara no tiene el ajuste {k}")
        buf = bytearray(struct.pack(_FMT_CTRL, self.ids[k], int(valor)))
        fcntl.ioctl(self.fd, VIDIOC_S_CTRL, buf)

    def valores(self):
        return {c["clave"]: c["valor"] for c in self.listar()}


def _orden(k):
    """Primero los automáticos (exposición / balance de blancos), luego lo demás: si no, la cámara ignora
    el tiempo de exposición o la temperatura de color mientras sigan en automático."""
    return 0 if ("auto" in k or "automatic" in k) else 1


# ---------- Lo que usa vista_camara.py ----------
_cam = None


def _abrir(dispositivo):
    global _cam
    if _cam is None or _cam.dispositivo != dispositivo:
        _cam = Camara(dispositivo)
    return _cam


def listar(dispositivo="/dev/video0"):
    return _abrir(dispositivo).listar()


def poner(k, valor, dispositivo="/dev/video0"):
    _abrir(dispositivo).poner(k, valor)


def guardar(dispositivo="/dev/video0"):
    valores = _abrir(dispositivo).valores()
    with open(ARCHIVO, "w", encoding="utf-8") as f:
        json.dump(valores, f, indent=1)
    return valores


def fabrica(dispositivo="/dev/video0"):
    """Regresa todos los ajustes a como venían de fábrica (y borra los guardados)."""
    cam = _abrir(dispositivo)
    lista = sorted(cam.listar(), key=lambda c: _orden(c["clave"]))
    for c in lista:
        try:
            cam.poner(c["clave"], c["defecto"])
        except OSError:
            pass
    if os.path.exists(ARCHIVO):
        os.remove(ARCHIVO)


def aplicar_guardados(dispositivo="/dev/video0"):
    """Pone los ajustes de luz guardados. Devuelve cuántos puso (0 si no hay guardados o falla)."""
    try:
        with open(ARCHIVO, encoding="utf-8") as f:
            guardados = json.load(f)
    except (OSError, ValueError):
        return 0
    try:
        cam = _abrir(dispositivo)
        cam.listar()
    except OSError as e:
        print("Aviso: no pude poner los ajustes de luz guardados:", e)
        return 0
    puestos = 0
    for k in sorted(guardados, key=_orden):
        try:
            cam.poner(k, guardados[k])
            puestos += 1
        except (OSError, KeyError):
            pass                 # ese ajuste está inactivo o esta cámara no lo tiene
    return puestos


if __name__ == "__main__":
    for c in listar():
        extra = f"  opciones: {c['opciones']}" if c.get("opciones") else f"  ({c['min']} a {c['max']})"
        print(f"{c['clave']:32s} = {c['valor']:6d}   {'' if c['activo'] else '[inactivo] '}{c['nombre']}{extra}")
