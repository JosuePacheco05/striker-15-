# STRIKER-15 · Robot futbolista autónomo con visión

Robot de 15 × 15 cm que busca el balón en la cancha, lo atrapa con su garra y lo lleva a la portería elegida, sin control remoto ni redes neuronales: una webcam y procesamiento clásico de imágenes con OpenCV en una Raspberry Pi 5.

Proyecto de Sistemas de Visión Artificial, Ingeniería Mecatrónica, IPN UPIIH. Proyecto individual: diseño mecánico, electrónica y programación.

<p align="center">
  <img src="docs/fotos/robot_lateral.jpg" width="32%" alt="STRIKER-15 visto de lado: chasis impreso, Raspberry Pi 5 y webcam en el mástil"/>
  <img src="docs/fotos/robot_frente.jpg" width="32%" alt="STRIKER-15 de frente, con la garra en U"/>
  <img src="docs/fotos/cancha.jpg" width="32%" alt="El robot en la cancha de pasto sintético con el balón al centro"/>
</p>

<p align="center">
  <a href="docs/video.mp4"><img src="docs/video_portada.jpg" width="35%" alt="STRIKER-15 llevando el balón"/></a>
  <br><sub>▶ Video en funcionamiento</sub>
</p>

## Requisitos

**Hardware**

| Parte | Componente |
|---|---|
| Cómputo | Raspberry Pi 5 con disipador activo |
| Cámara | Webcam USB HD (UVC) |
| Motores | 4 motorreductores Pololu 6 V 30:1, tracción 4WD diferencial |
| Drivers | 2 puentes H TB6612FNG (eje delantero y trasero) |
| Energía | 2 celdas Li-ion 18650 en serie para los motores |
| Botón de inicio | Push button entre GPIO17 (pin 11) y GND (opcional) |
| Estructura | Piezas de [`cad/`](cad) impresas en PLA |

**Software**

- Raspberry Pi OS (Bookworm) con nombre de equipo `striker15`, para abrir `http://striker15.local:8000`
- Python 3 con OpenCV, NumPy y gpiozero:
  ```bash
  sudo apt install python3-opencv python3-numpy python3-gpiozero
  ```
- Para regenerar el CAD (opcional): CadQuery en la computadora

## Conexiones

Cada rueda usa IN1, IN2 y PWM de un canal de un TB6612FNG (numeración GPIO/BCM). STBY y VCC de los drivers van a 3.3 V.

| Rueda | Driver | IN1 | IN2 | PWM |
|---|---|---|---|---|
| Delantera izquierda | Delantero, canal A | GPIO5 (pin 29) | GPIO6 (pin 31) | GPIO12 (pin 32) |
| Delantera derecha | Delantero, canal B | GPIO20 (pin 38) | GPIO21 (pin 40) | GPIO13 (pin 33) |
| Trasera izquierda | Trasero, canal A | GPIO23 (pin 16) | GPIO24 (pin 18) | GPIO18 (pin 12) |
| Trasera derecha | Trasero, canal B | GPIO16 (pin 36) | GPIO26 (pin 37) | GPIO19 (pin 35) |

El [diagrama de conexiones](docs/diagrama_conexiones.html) tiene el cableado completo (descárgalo y ábrelo en el navegador).

## Cómo correrlo

Copia todo [`codigo/`](codigo) a `~/striker15` en la Pi y sigue este orden:

```bash
cd ~/striker15
python3 prueba_motores.py      # 1. con las ruedas al aire: sentido y fuerza de cada rueda
python3 calibrar_motores.py    # 2. en el piso: que vaya derecho y gire parejo
python3 vista_camara.py        # 3. revisar la visión en http://striker15.local:8000
python3 robot.py               # 4. el robot completo
```

1. `prueba_motores.py` y `calibrar_motores.py` hacen preguntas en la terminal y guardan la fuerza de cada rueda en `motores_config.json`. `robot.py` la usa sola.
2. En la página (`vista_camara.py` o `robot.py`), antes de cada partida:
   - **Luz de la cámara:** ajusta la exposición y guarda (`camara_config.json`);
   - **Porterías:** guarda el color de la roja y la naranja y elige en cuál meter gol (`porterias.json`);
   - **Garra:** una sola vez, marca dónde se ve el balón cuando ya está dentro de la garra (`garra.json`).
3. Con `robot.py` corriendo, presiona **INICIAR** en la página (sirve desde el celular en la misma red), el botón de inicio o Enter en la terminal. Lo mismo lo detiene. Ctrl + C sale.

Para competir sin laptop: `bash instalar_arranque.sh` instala un servicio de systemd que corre `robot.py` al encender la Pi. Para probar a mano, primero `sudo systemctl stop striker15-robot`; para quitarlo, `bash instalar_arranque.sh quitar`.

El [manual del código](codigo/LEEME.md) explica cada ajuste y cada estado con más detalle.

## Configuración

Las constantes del inicio de `robot.py` se calibran en la cancha con la vista en vivo; las más usadas:

| Constante | Para qué |
|---|---|
| `VELOCIDAD` | Perilla general de velocidad (0.5 = mitad) |
| `ESPERA_INICIO` | 0 = espera INICIAR; 3 = arranca solo a los 3 s |
| `META_CONTRARIA` | Al iniciar, si ve una portería enfrente, mete gol en la otra |
| `GIRO_VUELTA_S` | Segundos girando que tarda en dar una vuelta completa; hay que medirlo |
| `KP_GIRO`, `KP_META` | Ganancia proporcional hacia el balón y hacia la portería |
| `Y_CERCA`, `Y_CAPTURA`, `Y_META`, `Y_PARED` | Filas de la imagen que marcan cerca, dentro de la garra, frente a la portería y pared enfrente |

En `motores.py`: `MAX` (PWM máximo, 0.7 por usar motores de 6 V con 8.4 V), `ARRANQUE`, `GIRO_FUERZA` y `PATADA` para vencer la fricción en los giros.

## Cómo decide

```
ESPERA → BUSCAR_PELOTA → IR_PELOTA → CAPTURAR → BUSCAR_PORTERIA → CONDUCIR → EMPUJAR → RETROCEDER → VERIFICAR → GOL
             ↘ EXPLORAR      ↘ ACERCAR_CIEGO    ↘ RETROCEDER_BUSCAR        ↘ EVITAR_PARED
```

- **Visión** (`vision.py`): todo se mide contra el color del pasto de cada cuadro, en CIE L\*a\*b\*. El balón es una mancha blanca, redonda, con manchas negras y de un tamaño que cuadra con su distancia. La portería es la lámina roja o naranja cuyo borde de abajo toca la orilla de la cancha. Cada cuadro de 640 × 480 se procesa en 20 a 30 ms.
- **Búsqueda:** gira a pasos (0.25 s girando, 0.35 s quieto) para que las fotos no salgan barridas, y confirma el balón en dos cuadros antes de ir por él.
- **Choques sin sensores:** si manda avanzar y la imagen no cambia en 1.5 s, chocó y se echa para atrás.
- Cada cambio de estado se guarda en `registro_pruebas.csv` con su tiempo.

## Si algo no funciona

- **`No se pudo abrir la cámara` o `GPIO busy`:** otro programa ya la usa (`vista_camara.py`, otro `robot.py` o el servicio de arranque): `sudo systemctl stop striker15-robot`.
- **No abre `striker15.local`:** el nombre de la Pi no es `striker15` o la laptop no está en la misma red; usa la IP de la Pi.
- **El robot no va derecho o no gira en su lugar:** repite `calibrar_motores.py` en el piso de la cancha.
- **Ve balones donde no hay o no ve la portería:** recalibra la luz y los colores de las porterías en la página con la luz de ese momento.

## Estructura

```
codigo/   programa del robot: visión, motores, estrategia, página en vivo y calibración
cad/      SOLIDWORKS, STEP, STL para imprimir, tornillería y cad_striker15.py (CadQuery)
docs/     reporte técnico, diagrama de conexiones y fotos
```

## Documentación

El [reporte técnico](docs/reporte_striker15.pdf) explica el espacio Lab, la morfología, los momentos, la tracción diferencial, el diseño mecánico y electrónico y cada etapa del algoritmo. El montaje está en [Tornillería y montaje](cad/Tornilleria_y_montaje.md).
