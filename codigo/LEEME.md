# STRIKER-15 · Programa del robot futbolista

Raspberry Pi 5 + webcam USB + 2 TB6612FNG + 4 motores Pololu 6 V 30:1. Solo procesamiento digital de imágenes (sin redes neuronales).

## Archivos

| Archivo | Qué hace |
|---|---|
| `vision.py` | Detecta la cancha, la pelota (o varias) y la portería. Ver "Cómo ve el robot" abajo |
| `motores.py` | Controla las 4 ruedas (PWM = velocidad, IN1/IN2 = dirección, máximo 70 %) |
| `robot.py` | **Programa completo**: estrategia, botón de inicio, vista en vivo y registro de pruebas |
| `vista_camara.py` | Solo la cámara en vivo en el navegador, para calibrar. El botón **Guardar foto** descarga la imagen tal cual la ve la cámara. Abajo tiene los paneles **Porterías**, **Garra** y **Luz de la cámara** |
| `camara_ajustes.py` | Brillo, exposición, balance de blancos, etc. de la webcam (lo usa la página). Guarda en `camara_config.json` |
| `prueba_motores.py` | Mueve cada rueda por separado (con las ruedas al aire) |
| `calibrar_motores.py` | Calibración **en el piso**: que el robot vaya derecho y gire parejo. Guarda la fuerza de cada lado en `motores_config.json` |
| `instalar_arranque.sh` | Hace que `robot.py` arranque solo al prender la Raspberry (y lo quita con `quitar`) |
| `prueba_camara.py` | Prueba suelta de la cámara |

Todos van juntos en la misma carpeta de la Pi (`~/striker15`).

## Orden de pruebas

1. **Motores, con las ruedas al aire:** `python3 prueba_motores.py`. Va lento: cada rueda arranca poco a poco, gira 4 segundos y frena poco a poco. Después de cada una te pregunta qué hizo: si giró al revés la corrige, si se ve débil le sube la fuerza. Luego compara las de adelante con las de atrás y al final guarda todo en `motores_config.json`, que `robot.py` usa solo (no hay que editar `motores.py`).
1. **Motores, en el piso:** `python3 calibrar_motores.py`. Empieza con **[0]** (todas en 1.0), luego **[1] Adelante**: si se desvía, contesta hacia dónde (**i**/**d** poquito, **ii**/**dd** mucho) y le sube la fuerza al lado que se queda atrás. Repite hasta que vaya derecho. En los giros (**[3]** y **[4]**), si le cuesta girar contesta **c** y le sube la fuerza a ese giro. Guarda con **[g]**.
2. **Visión:** `python3 vista_camara.py` (o `robot.py`) y abre `http://striker15.local:8000`. Revisa que marque la pelota (círculo rojo), la orilla de la cancha (línea verde y amarilla) y la portería (rectángulo morado). Si algo sale mal, presiona **Guardar foto** y manda esa foto para ajustar.
2. **Antes de cada partida, en la misma página (ver "Luz y porterías" abajo):** ajusta la luz, calibra la portería A y la B y elige en cuál meter gol.
3. **Robot completo:** `python3 robot.py` y abre **http://striker15.local:8000** en la laptop o en el celular (conectados a la misma red). Presiona el botón verde **▶ INICIAR (buscar la pelota)**: si no la ve, **gira en su lugar buscándola**; si después de una vuelta no la encontró, avanza a otro lugar (evitando las paredes) y vuelve a girar. El mismo botón (ahora rojo, **⏹ DETENER**) lo detiene. También sirven el **botón de inicio** del robot (GPIO17, pin 11 y GND) y **Enter** en la terminal. Ctrl + C para salir. Si quieres que empiece solo sin presionar nada, pon `ESPERA_INICIO = 3` en `robot.py`.
4. **Arranque automático al prender (para competir sin laptop):** `bash instalar_arranque.sh` (pide la contraseña de la Raspberry). Desde entonces, al prender la Raspberry `robot.py` arranca solo y espera el botón **INICIAR** (de la página o del robot). Para hacer pruebas a mano primero detenlo con `sudo systemctl stop striker15-robot`; para quitarlo, `bash instalar_arranque.sh quitar`.

## Cómo decide el robot (máquina de estados)

`ESPERA` → (botón o Enter) → `BUSCAR_PELOTA` (gira a pulsos) → `IR_PELOTA` (control proporcional al centro de la imagen) → `CAPTURAR` (pelota abajo y centrada = dentro de la garra) → `BUSCAR_PORTERIA` (arco lento sin soltar la pelota) → `CONDUCIR` (hacia la portería) → `EMPUJAR` → `RETROCEDER` → `VERIFICAR` (revisión visual) → `GOL`.

**Si no ve la pelota** (por ejemplo, está atrás o en una esquina):
- `BUSCAR_PELOTA` gira una vuelta completa a pulsos para revisar toda la cancha.
- Si no la encontró, pasa a `EXPLORAR`: avanza un poco hacia donde hay pasto libre (si enfrente hay pared, gira un cuarto de vuelta) y vuelve a girar buscando.
- Si la pelota estaba muy cerca y se salió de la vista por abajo, pasa a `ACERCAR_CIEGO`: avanza despacito un momento porque seguramente ya casi está en la garra.

**Si se pasa de la pelota o se le escapa** (no la agarró, o se le salió mientras buscaba la portería), pasa a `RETROCEDER_BUSCAR`: se echa para atrás despacio viendo con la cámara (`RETRO_BUSCAR` segundos). Si la ve, va otra vez por ella; si no, vuelve a girar buscándola.

**Paredes:** el robot no tiene sensores de choque, así que lo ve con la cámara de dos formas:
- **Chocó:** está mandando avanzar pero la imagen no cambia durante `ATORADO_S` segundos (1.5 s). En la vista en vivo aparece `mov`: cuánto cambia la imagen. Si se marca choque cuando no chocó, baja `UMBRAL_QUIETO`; si choca y no reacciona, súbelo.
- **Pared pegada enfrente:** casi no se ve cancha arriba de la garra (en la vista aparece `PARED`). Ajusta con `Y_PARED`.

En los dos casos pasa a `EVITAR_PARED`: se echa para atrás (`RETRO_PARED`), gira hacia donde ve más cancha (`GIRO_PARED`) y sigue buscando la pelota (o la portería, si ya la llevaba). Si choca 3 veces en 20 segundos, gira más y se va a explorar a otro lado. Frente a la portería no cuenta como choque, porque ahí sí tiene que empujar.

## Cómo ve el robot (`vision.py`)

Todo se compara contra el pasto de cada imagen, así funciona con luz cálida, de día o con sombras:

1. **Pasto:** mide el color del pasto en la parte de abajo de la imagen (ahí siempre hay cancha) y busca ese verde en el espacio de color **Lab**. El canal a* dice qué tan verde es algo: las paredes, toallas, la pelota y la portería casi no tienen verde.
2. **Cancha:** junta las piezas de pasto (las líneas blancas lo parten) y saca su contorno. La **orilla** de arriba es donde empiezan las paredes.
3. **Pelota:** mancha que no es pasto, dentro de la cancha, redonda y con parte blanca. Con la luz de arriba la mitad de abajo de la pelota queda oscura y verdosa, así que también acepta la mitad de arriba de un círculo. Detecta la pelota blanca lisa y el balón blanco con negro, aunque esté sobre una línea, cortada en la orilla de la imagen, en la garra o pegada a la pared o en la esquina. Si ve varias, va a la más cercana. Las líneas, los cruces de líneas y el círculo central no cuentan como pelota.
4. **Portería:** es un marco en forma de **Π** (34 cm de ancho x 8 cm de alto) que sobresale de la pared gris. Primero mide, en cada columna, qué tan alta se ve la pared (el primer borde horizontal arriba de la orilla de la cancha): esa es la regla, porque de cerca la pared se ve más alta. Luego busca la **barra**: otro borde horizontal fuerte entre 1.25 y 2.5 veces más alto que la pared, en muchas columnas seguidas. La confirma con los **postes** (bordes verticales en las dos puntas), con su **forma** (al menos 3.3 veces más ancha que alta, porque 34/8 ≈ 4) y con que **resalta** mucho más que lo que hay a sus lados. Con la calibración sabe si es la A o la B (ver abajo). Si ya estaba casi enfrente y la deja de ver (de muy cerca no cabe en la imagen), empuja igual.
5. **Marcador de color (opcional):** si le pegas a la portería un marcador fucsia, pon `USAR_MARCADOR = True` en `vision.py` y se busca antes que la forma.

Tarda unos 20-30 ms por imagen.

## Luz, porterías y garra (página http://striker15.local:8000)

Funciona igual con `robot.py` que con `vista_camara.py`. Hazlo con el robot dentro de la cancha, antes de presionar INICIAR.

**Luz de la cámara:** con sol o contraluz pon **Exposición = Manual** y mueve el **Tiempo de exposición** hasta que la pelota se vea blanca con sus manchas negras. **Frecuencia de la luz = 60 Hz**. **Guardar luz** la deja guardada.

**Porterías (fondo ROJO y fondo NARANJA):** ya se reconocen con los colores de fábrica. Para ajustarlas a la luz del momento: pon el robot viendo la roja (40 cm – 1 m) y presiona **Guardar ROJA**; lo mismo con la naranja (**Guardar NARANJA**). Si no la marca, **✏️ Dibujar recuadro** sobre la lámina de color y luego guardar. En **Meter gol en** elige **ROJA**, **NARANJA** o **Cualquiera**. En la imagen la meta sale en morado ("= META") y la otra en gris.

**Garra (una sola vez):** pon la pelota dentro de la garra y presiona **Pelota en la garra**. Si en la garra no se ve en la cámara, presiona igual: el robot la da por capturada cuando se le mete por abajo de la imagen.

**La prueba:** el robot empieza frente a una portería. Al presionar INICIAR gira a pasitos (gira 0.25 s, se detiene 0.35 s a tomar fotos nítidas). En cuanto ve algo que parece la pelota se detiene y la confirma con 2 fotos quietas; si es, va por ella. Si da la vuelta completa (`GIRO_VUELTA_S`) sin verla, se orienta hacia donde ve más cancha, avanza y vuelve a girar. Con la pelota en la garra gira hasta ver la portería elegida, la lleva, empuja, se echa para atrás y verifica el gol.

**Cómo ve la pelota:** solo hay UNA y es blanca con manchas negras. Cada mancha candidata (redonda, blanca, dentro de la cancha) recibe calificación y se queda la mejor. De cerca y a media distancia debe tener manchas negras (una línea o un reflejo no tienen); de lejos, si no se alcanza a ver el negro, debe estar sola en el pasto y ser muy blanca. Además su tamaño debe cuadrar con su distancia (más abajo en la imagen = más cerca = más grande).

**Cómo ve las porterías:** busca el color de la lámina (rojo o naranja, por su tono en Lab) y solo acepta una mancha de color cuyo borde de abajo toca la orilla de la cancha (la boca de la portería). Una mochila roja o una playera atrás de la pared no cuentan.

## Ajustes (al inicio de `robot.py`)

- `Y_CAPTURA`: fila donde se ve la pelota cuando ya está dentro de la garra. Mírala en la vista en vivo: es la línea roja.
- `Y_CERCA`: fila donde empieza a frenar (línea amarilla).
- `Y_META`: cuando la orilla de abajo de la portería pasa esta fila (línea morada), ya está enfrente y empuja.
- `ANCHO_META`: lo mismo pero para el marcador de color: qué tan ancho se ve cuando ya está enfrente.
- `VELOCIDAD`: perilla general de todo el robot. Si va muy rápido o se le escapa la pelota, bájala (0.5 = mitad).
- `TIEMPO_VUELTA`: segundos que tarda en dar una vuelta completa buscando. Mídelo viendo al robot y ajústalo.
- `AVANCE`, `GIRO_BUSQUEDA`, `KP_GIRO`: velocidades y qué tan fuerte corrige.

## Registro para el reporte

Cada prueba se guarda en `registro_pruebas.csv`, con el tiempo de cada etapa: en cuánto detectó, capturó y anotó. Sirve para las métricas que pide el proyecto.
