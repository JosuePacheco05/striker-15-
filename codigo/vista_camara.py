# Vista en vivo de la cámara del STRIKER-15 en el navegador de tu laptop
# En la Pi:  python3 vista_camara.py     En la laptop abre:  http://striker15.local:8000
# Da clic sobre la imagen para ver el color de ese punto (sirve para calibrar). Ctrl + C para salir.
# El botón "Guardar foto" descarga la imagen tal cual la ve la cámara (sin dibujos), para mandarla y ajustar.
# Cuando corre robot.py aparece además el botón INICIAR / DETENER para arrancar la búsqueda de la pelota.
# Abajo de la imagen:  "Luz de la cámara" (brillo, exposición, etc., se guardan en camara_config.json)
#                      "Porterías" (guardar el color de la roja y la naranja y elegir en cuál meter gol: porterias.json)
#                      "Garra" (dónde se ve la pelota cuando ya está dentro de la garra: garra.json)
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

import cv2

import camara_ajustes as CA
import vision as V

PUERTO = 8000
CAMARA = 0               # número de la cámara (0 = /dev/video0)
ultimo = {"frame": None, "jpg": {}, "info": {}}
candado = threading.Lock()
al_iniciar = None        # robot.py pone aquí qué hacer cuando presionas INICIAR / DETENER en la página
ARCHIVO_GARRA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "garra.json")


def cargar_garra():
    """Dónde se ve la pelota cuando está en la garra: {"visible": True, "x", "y", "r"} o {"visible": False}.
    Sin calibrar: {"visible": None} (robot.py usa Y_CAPTURA)."""
    try:
        with open(ARCHIVO_GARRA, encoding="utf-8") as f:
            g = json.load(f)
        if isinstance(g, dict) and "visible" in g:
            return g
    except (OSError, ValueError):
        pass
    return {"visible": None}


GARRA = cargar_garra()


def abrir_camara():
    cam = cv2.VideoCapture(CAMARA, cv2.CAP_V4L2)
    cam.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
    cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    cam.set(cv2.CAP_PROP_BUFFERSIZE, 1)              # siempre la foto más nueva (sin fotos viejas en cola)
    if cam.isOpened():
        cam.read()                                  # ya transmitiendo, pone la luz que guardaste en la página
        n = CA.aplicar_guardados(f"/dev/video{CAMARA}")
        if n:
            print(f"Ajustes de luz guardados puestos ({n})")
    return cam


def info_porteria(r):
    """Lo que la página muestra de la portería."""
    vistas = {k: p for k, p in r.get("porterias", {}).items() if p}
    return {"porterias": vistas, "objetivo": r.get("objetivo", "cualquiera"),
            "meta": r.get("porteria_cual") if r["marcador"] is not None else None, "garra": GARRA}


def capturar(cam):
    cuadros, inicio = 0, time.time()
    while True:
        ok, frame = cam.read()
        if not ok:
            time.sleep(0.05)
            continue
        r = V.analizar(frame)
        vistas = {"normal": V.dibujar(frame, r), "blanco": r["blanco"], "verde": r["verde"], "marcador": r["m_marcador"]}
        jpgs = {k: cv2.imencode(".jpg", v, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes() for k, v in vistas.items()}
        cuadros += 1
        fps = cuadros / max(time.time() - inicio, 1e-3)
        with candado:
            ultimo["frame"], ultimo["jpg"] = frame, jpgs
            ultimo["info"] = {"pelota": r["pelota"], "pelotas": len(r["pelotas"]), "marcador": r["marcador"],
                              "fps": round(fps, 1), **info_porteria(r)}


PAGINA = """<!doctype html><html lang="es"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>STRIKER-15 · cámara</title>
<style>body{font-family:system-ui;background:#111;color:#eee;margin:16px}
#marco{position:relative;display:inline-block;width:640px;max-width:100%;line-height:0}
#v{width:100%;cursor:crosshair;border-radius:8px}#marco.dibujar #v{cursor:cell;touch-action:none}
#caja{position:absolute;border:2px dashed #ffd166;background:rgba(255,209,102,.15);display:none;pointer-events:none}
button{margin:4px;padding:6px 12px;border-radius:6px;border:0;background:#333;color:#eee;cursor:pointer;font-size:14px}
button.on{background:#2e8b57}button:disabled{opacity:.5}
#datos{font:15px monospace;margin:8px 0}#hsv{font:15px monospace;color:#ffd166}
#inicio{display:none;font-size:22px;font-weight:700;padding:14px 28px;margin:6px 0 12px;border-radius:10px}
.panel{background:#1c1c1c;border-radius:10px;padding:12px 14px;margin:14px 0;max-width:640px}
.panel h3{margin:0 0 8px}.nota{color:#aaa;font-size:13px;line-height:1.4}
.ctl{display:grid;grid-template-columns:200px 1fr 60px;gap:8px;align-items:center;margin:5px 0;font-size:14px}
.ctl input[type=range]{width:100%}.ctl.off{opacity:.45}select{background:#333;color:#eee;border:0;border-radius:4px;padding:3px}
#msgP,#msgL{font:14px monospace;color:#ffd166;margin-top:6px;min-height:18px}
.estado{font:15px monospace;margin:6px 0}</style>
<h2>STRIKER-15 · vista de la cámara</h2>
<button id="inicio" onclick="iniciar()">▶ INICIAR</button>
<div><button class="vista on" onclick="ver('normal',this)">Normal</button><button class="vista" onclick="ver('blanco',this)">Objetos (no pasto)</button>
<button class="vista" onclick="ver('verde',this)">Verde (cancha)</button><button class="vista" onclick="ver('marcador',this)">Marcador</button>
<a href="/foto" download><button style="background:#7a4fd6">Guardar foto</button></a></div>
<div id="marco"><img id="v" src="/video?vista=normal" draggable="false"><div id="caja"></div></div>
<div id="datos">...</div><div id="hsv">Da clic en la imagen para ver el color de ese punto</div>

<div class="panel"><h3>Porterías (fondo rojo y fondo naranja)</h3>
<div class="nota">Ya las reconoce con los colores de fábrica. Para ajustarlas a la luz de ese momento: 1) pon el robot viendo
la portería roja (de frente, a 40 cm – 1 m) y presiona <b>Guardar ROJA</b>. Si no la marca, presiona <b>Dibujar recuadro</b>,
arrastra sobre la lámina roja y luego <b>Guardar ROJA</b>. 2) Lo mismo con la naranja. 3) Elige en cuál meter gol.</div>
<div class="estado" id="estP">...</div>
<button id="dib" onclick="modoDibujar()">✏️ Dibujar recuadro</button>
<button onclick="guardarP('roja')" style="background:#b3122e">Guardar ROJA</button>
<button onclick="guardarP('naranja')" style="background:#e8590c">Guardar NARANJA</button>
<button onclick="borrarP()">Colores de fábrica</button>
<div style="margin-top:6px">Meter gol en: <button class="obj" data-o="roja" onclick="objetivo('roja')">Portería ROJA</button>
<button class="obj" data-o="naranja" onclick="objetivo('naranja')">Portería NARANJA</button>
<button class="obj" data-o="cualquiera" onclick="objetivo('cualquiera')">Cualquiera</button></div>
<div id="msgP"></div></div>

<div class="panel"><h3>Garra</h3>
<div class="nota">Una sola vez: pon la pelota dentro de la garra, revisa que salga el círculo rojo sobre ella y presiona
<b>Pelota en la garra</b>. Si la pelota en la garra no se alcanza a ver en la cámara, presiona igual: el robot lo sabrá.</div>
<div class="estado" id="estG">...</div>
<button onclick="garra('guardar')" style="background:#2e8b57">Pelota en la garra</button>
<button onclick="garra('borrar')">Borrar</button>
<div id="msgG" style="font:14px monospace;color:#ffd166;margin-top:6px"></div></div>

<div class="panel"><h3>Luz de la cámara</h3>
<div class="nota">Los cambios se ven al momento. Con sol o contraluz: pon <b>Exposición = Manual</b> y mueve el
<b>Tiempo de exposición</b> hasta que la pelota se vea blanca (no gris ni quemada) y la portería se distinga.
Frecuencia de la luz = 60 Hz quita el parpadeo de los focos. Al final presiona <b>Guardar luz</b>: se queda así aunque reinicies.</div>
<div id="ctls">Cargando ajustes de la cámara...</div>
<button onclick="guardarL()" style="background:#2e8b57">Guardar luz</button>
<button onclick="fabricaL()">Valores de fábrica</button>
<div id="msgL"></div></div>
<script>
const $=id=>document.getElementById(id);let rect=null,dibujar=false,ini=null;
function ver(n,b){$('v').src='/video?vista='+n+'&t='+Date.now();
 document.querySelectorAll('button.vista').forEach(x=>x.classList.remove('on'));b.classList.add('on')}
function iniciar(){fetch('/iniciar',{method:'POST'})}
function post(u,d){return fetch(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d||{})}).then(r=>r.json())}
function botonInicio(estado){const b=$('inicio');if(!estado){b.style.display='none';return}
 b.style.display='inline-block';const parado=(estado=='ESPERA'||estado=='GOL');
 b.textContent=parado?'▶ INICIAR (buscar la pelota)':'⏹ DETENER';b.style.background=parado?'#2e8b57':'#c0392b'}
// --- clic = color del punto;  en modo dibujar: arrastrar = recuadro de la portería ---
function punto(e){const r=$('v').getBoundingClientRect();return [Math.max(0,Math.min(639,Math.round((e.clientX-r.left)*640/r.width))),
 Math.max(0,Math.min(479,Math.round((e.clientY-r.top)*480/r.height)))]}
function pintarCaja(){const c=$('caja');if(!rect){c.style.display='none';return}const r=$('v').getBoundingClientRect(),k=r.width/640;
 c.style.display='block';c.style.left=rect[0]*k+'px';c.style.top=rect[1]*k+'px';c.style.width=rect[2]*k+'px';c.style.height=rect[3]*k+'px'}
function modoDibujar(){dibujar=!dibujar;$('marco').classList.toggle('dibujar',dibujar);$('dib').classList.toggle('on',dibujar);
 if(!dibujar){rect=null;pintarCaja()}$('msgP').textContent=dibujar?'Arrastra sobre la lámina de color de la portería':''}
$('v').addEventListener('pointerdown',e=>{if(!dibujar)return;e.preventDefault();ini=punto(e);$('v').setPointerCapture(e.pointerId)});
$('v').addEventListener('pointermove',e=>{if(!dibujar||!ini)return;const p=punto(e);
 rect=[Math.min(ini[0],p[0]),Math.min(ini[1],p[1]),Math.abs(p[0]-ini[0]),Math.abs(p[1]-ini[1])];pintarCaja()});
$('v').addEventListener('pointerup',e=>{if(!dibujar||!ini)return;ini=null;
 if(!rect||rect[2]<15||rect[3]<5){rect=null;pintarCaja();return}$('msgP').textContent='Recuadro listo: ahora presiona Guardar ROJA o Guardar NARANJA'});
$('v').addEventListener('click',e=>{if(dibujar)return;const [x,y]=punto(e);
 fetch('/hsv?x='+x+'&y='+y).then(r=>r.json()).then(d=>$('hsv').textContent='Punto ('+x+','+y+')   HSV: H='+d.h+' S='+d.s+' V='+d.v+'   Lab: L='+d.L+' a='+d.a+' b='+d.b)});
// --- porterías ---
function verP(d){$('estP').textContent='Roja: '+(d.roja?'calibrada ✓':'colores de fábrica')+'   |   Naranja: '+(d.naranja?'calibrada ✓':'colores de fábrica')+'   |   Meta: '+d.objetivo.toUpperCase();
 document.querySelectorAll('button.obj').forEach(b=>b.classList.toggle('on',b.dataset.o==d.objetivo))}
function guardarP(n){$('msgP').textContent='Guardando...';post('/porterias',{accion:'guardar',nombre:n,rect:(dibujar?rect:null)}).then(d=>{
 $('msgP').textContent=d.mensaje;if(d.ok&&dibujar)modoDibujar();if(d.ok)$('msgP').textContent=d.mensaje;verP(d.estado)})}
function borrarP(){if(confirm('¿Regresar a los colores de fábrica de las dos porterías?'))post('/porterias',{accion:'borrar'}).then(d=>{$('msgP').textContent='Colores de fábrica';verP(d.estado)})}
function verG(g){$('estG').textContent=g.visible===true?('Calibrada ✓: en la garra la pelota se ve en x='+g.x+' y='+g.y+' (radio '+g.r+')'):
 (g.visible===false?'Calibrada ✓: la pelota en la garra NO se ve en la cámara':'Sin calibrar (usa la línea roja de Y_CAPTURA)')}
function garra(a){post('/garra',{accion:a}).then(d=>{$('msgG').textContent=d.mensaje||'';verG(d.garra)})}
fetch('/garra').then(r=>r.json()).then(verG);
function objetivo(o){post('/porterias',{accion:'objetivo',objetivo:o}).then(d=>verP(d.estado))}
fetch('/porterias').then(r=>r.json()).then(verP);
// --- luz de la cámara ---
function verL(d){const c=$('ctls');if(d.error){c.textContent='No pude leer los ajustes de la cámara: '+d.error;return}c.innerHTML='';
 d.lista.forEach(k=>{const f=document.createElement('div');f.className='ctl'+(k.activo?'':' off');
  const t=document.createElement('span');t.textContent=k.nombre+(k.activo?'':' (inactivo)');t.title=k.clave;f.appendChild(t);
  let inp,val=document.createElement('span');val.textContent=k.valor;
  if(k.tipo=='menu'){inp=document.createElement('select');k.opciones.forEach(([v,n])=>{const o=document.createElement('option');o.value=v;o.textContent=n;if(v==k.valor)o.selected=true;inp.appendChild(o)});val.textContent=''}
  else if(k.tipo=='si_no'){inp=document.createElement('input');inp.type='checkbox';inp.checked=!!k.valor;val.textContent=''}
  else{inp=document.createElement('input');inp.type='range';inp.min=k.min;inp.max=k.max;inp.step=k.paso;inp.value=k.valor;inp.oninput=()=>val.textContent=inp.value}
  inp.disabled=!k.activo;inp.onchange=()=>post('/camara',{clave:k.clave,valor:(k.tipo=='si_no'?(inp.checked?1:0):Number(inp.value))}).then(r=>{$('msgL').textContent=r.mensaje||'';verL(r)});
  f.appendChild(inp);f.appendChild(val);c.appendChild(f)})}
function guardarL(){post('/camara/guardar').then(r=>{$('msgL').textContent=r.mensaje;verL(r)})}
function fabricaL(){post('/camara/fabrica').then(r=>{$('msgL').textContent=r.mensaje;verL(r)})}
fetch('/camara').then(r=>r.json()).then(verL);
// --- datos en vivo ---
setInterval(()=>fetch('/info').then(r=>r.json()).then(d=>{botonInicio(d.estado);let p=[];
 for(const k in (d.porterias||{})){p.push(k+(d.meta==k?' = META ✓':''))}p=p.length?p.join(', '):'no se ve';
 $('datos').textContent='Pelota: '+(d.pelota?('x='+d.pelota[0]+' y='+d.pelota[1]+' radio='+d.pelota[2]):'no se ve')
 +'   |   Portería: '+p+'   |   '+d.fps+' cuadros/s'+(d.estado?'   |   Estado: '+d.estado:'')}),400);
window.addEventListener('resize',pintarCaja);
</script></html>"""


class Manejador(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def responder(self, cuerpo, tipo):
        self.send_response(200)
        self.send_header("Content-Type", tipo)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(cuerpo)

    def json(self, datos):
        self.responder(json.dumps(datos).encode(), "application/json")

    def leer_json(self):
        n = int(self.headers.get("Content-Length") or 0)
        try:
            return json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            return {}

    def do_POST(self):
        global GARRA
        ruta = urlparse(self.path).path
        if ruta == "/iniciar":                        # botón INICIAR / DETENER de la página
            ok = al_iniciar is not None
            if ok:
                al_iniciar()
            self.json({"ok": ok})
        elif ruta == "/garra":                        # dónde se ve la pelota cuando está en la garra
            d = self.leer_json()
            if d.get("accion") == "borrar":
                GARRA = {"visible": None}
                mensaje = "Garra sin calibrar"
            else:
                with candado:
                    frame = ultimo["frame"]
                if frame is None:
                    return self.json({"mensaje": "Aún no hay imagen de la cámara", "garra": GARRA})
                p = V.analizar(frame)["pelota"]
                if p is not None:
                    GARRA = {"visible": True, "x": int(p[0]), "y": int(p[1]), "r": int(p[2])}
                    mensaje = f"Listo: en la garra la pelota se ve en x={p[0]} y={p[1]}"
                else:
                    GARRA = {"visible": False}
                    mensaje = "No veo la pelota: guardé que en la garra no se ve (el robot la da por capturada al perderla abajo)"
            with open(ARCHIVO_GARRA, "w", encoding="utf-8") as f:
                json.dump(GARRA, f)
            self.json({"mensaje": mensaje, "garra": GARRA})
        elif ruta == "/porterias":                    # color de las porterías roja / naranja y a cuál tirar
            d = self.leer_json()
            accion, res = d.get("accion"), {"ok": True, "mensaje": ""}
            if accion == "guardar" and d.get("nombre") in ("roja", "naranja"):
                with candado:
                    frame = ultimo["frame"]
                if frame is None:
                    res = {"ok": False, "mensaje": "Aún no hay imagen de la cámara"}
                else:
                    rect = d.get("rect")
                    ok, mensaje, _ = V.calibrar_porteria(frame.copy(), d["nombre"], tuple(rect) if rect else None)
                    res = {"ok": ok, "mensaje": mensaje}
            elif accion == "borrar":
                V.borrar_porterias()
            elif accion == "objetivo":
                V.poner_objetivo(d.get("objetivo"))
            res["estado"] = V.estado_porterias()
            self.json(res)
        elif ruta in ("/camara", "/camara/guardar", "/camara/fabrica"):    # luz de la cámara
            dispositivo = f"/dev/video{CAMARA}"
            try:
                mensaje = ""
                if ruta == "/camara":
                    d = self.leer_json()
                    CA.poner(d["clave"], d["valor"], dispositivo)
                elif ruta == "/camara/guardar":
                    CA.guardar(dispositivo)
                    mensaje = "Luz guardada: se pone sola cada vez que arranca la cámara"
                else:
                    CA.fabrica(dispositivo)
                    mensaje = "Ajustes de fábrica puestos (y borrados los guardados)"
                self.json({"lista": CA.listar(dispositivo), "mensaje": mensaje})
            except (OSError, KeyError) as e:
                try:
                    lista = CA.listar(dispositivo)
                except OSError:
                    lista = []
                self.json({"lista": lista, "mensaje": f"La cámara no aceptó ese cambio ({e}). "
                                                      "Si está inactivo, primero pon la Exposición en Manual."})
        else:
            self.send_error(404)

    def do_GET(self):
        url = urlparse(self.path)
        q = parse_qs(url.query)
        if url.path == "/":
            self.responder(PAGINA.encode(), "text/html; charset=utf-8")
        elif url.path == "/favicon.ico":
            self.send_response(204)
            self.end_headers()
        elif url.path == "/camara":
            try:
                self.json({"lista": CA.listar(f"/dev/video{CAMARA}")})
            except OSError as e:
                self.json({"error": str(e)})
        elif url.path == "/porterias":
            self.json(V.estado_porterias())
        elif url.path == "/garra":
            self.json(GARRA)
        elif url.path == "/info":
            with candado:
                info = ultimo["info"]
            self.responder(json.dumps(info).encode(), "application/json")
        elif url.path == "/hsv":
            x = min(max(int(q.get("x", [0])[0]), 0), 639)
            y = min(max(int(q.get("y", [0])[0]), 0), 479)
            with candado:
                frame = ultimo["frame"]
            if frame is None:
                return self.responder(b'{"h":0,"s":0,"v":0}', "application/json")
            parche = frame[max(y - 3, 0):y + 4, max(x - 3, 0):x + 4]
            h, s, v = cv2.cvtColor(parche, cv2.COLOR_BGR2HSV).reshape(-1, 3).mean(0)
            L, a, b = cv2.cvtColor(parche, cv2.COLOR_BGR2LAB).reshape(-1, 3).mean(0)
            self.responder(json.dumps({"h": int(h), "s": int(s), "v": int(v), "L": int(L), "a": int(a) - 128,
                                       "b": int(b) - 128}).encode(), "application/json")
        elif url.path == "/foto":                     # la imagen cruda de la cámara: se descarga y se guarda en fotos/
            with candado:
                frame = ultimo["frame"]
            if frame is None:
                return self.send_error(503, "Aun no hay imagen")
            nombre = time.strftime("foto_%Y%m%d_%H%M%S.png")
            png = cv2.imencode(".png", frame)[1].tobytes()
            carpeta = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fotos")
            os.makedirs(carpeta, exist_ok=True)
            with open(os.path.join(carpeta, nombre), "wb") as f:
                f.write(png)
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Disposition", f'attachment; filename="{nombre}"')
            self.end_headers()
            self.wfile.write(png)
        elif url.path == "/video":
            vista = q.get("vista", ["normal"])[0]
            self.send_response(200)
            self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=cuadro")
            self.end_headers()
            try:
                while True:
                    with candado:
                        jpg = ultimo["jpg"].get(vista)
                    if jpg:
                        self.wfile.write(b"--cuadro\r\nContent-Type: image/jpeg\r\nContent-Length: " +
                                         str(len(jpg)).encode() + b"\r\n\r\n" + jpg + b"\r\n")
                    time.sleep(0.07)
            except (BrokenPipeError, ConnectionResetError):
                pass
        else:
            self.send_error(404)


def publicar(frame, vistas, info):
    """Otro programa (robot.py) manda aquí sus imágenes para verlas en el navegador."""
    jpgs = {k: cv2.imencode(".jpg", v, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes() for k, v in vistas.items()}
    with candado:
        ultimo["frame"], ultimo["jpg"], ultimo["info"] = frame, jpgs, info


def servir():
    servidor = ThreadingHTTPServer(("0.0.0.0", PUERTO), Manejador)
    servidor.daemon_threads = True
    print(f"Vista en vivo:  http://striker15.local:{PUERTO}")
    servidor.serve_forever()


def main(cam=None):
    cam = cam or abrir_camara()
    threading.Thread(target=capturar, args=(cam,), daemon=True).start()
    print("Ctrl + C para salir")
    try:
        servir()
    except KeyboardInterrupt:
        print("\nListo")
    finally:
        cam.release()


if __name__ == "__main__":
    main()
