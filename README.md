# STRIKER-15 · Robot futbolista autónomo con visión

Robot de 15 × 15 cm que encuentra el balón en la cancha, lo atrapa con su garra y lo lleva a la portería elegida, **sin control remoto y sin redes neuronales**: una sola webcam y procesamiento clásico de imágenes con OpenCV en una Raspberry Pi 5.

Proyecto de la materia de Visión Aplicada, Ingeniería Mecatrónica, IPN UPIIH. Diseño mecánico, electrónica y programación propios.

<p align="center">
  <img src="docs/fotos/robot_lateral.jpg" width="32%" alt="STRIKER-15 visto de lado: chasis impreso, Raspberry Pi 5 y webcam en el mástil"/>
  <img src="docs/fotos/robot_frente.jpg" width="32%" alt="STRIKER-15 de frente, con la garra en U"/>
  <img src="docs/fotos/cancha.jpg" width="32%" alt="El robot en la cancha de pasto sintético con el balón al centro"/>
</p>

## Qué hace

1. **Busca el balón** girando a pasos cortos (0.25 s girando, 0.35 s quieto) para que las fotos no salgan barridas, y lo confirma en dos cuadros antes de ir por él.
2. **Se acerca** con control proporcional al centro de la imagen y frena al acercarse.
3. **Lo captura** en la garra y gira despacio buscando la portería sin soltarlo.
4. **Lo conduce y empuja** hasta la portería, retrocede y verifica el gol con la cámara.

Si no ve el balón, explora otra zona de la cancha; si se le escapa, retrocede buscándolo; si choca con una pared lo detecta **sin sensores de contacto**, porque la imagen deja de cambiar mientras manda avanzar.

## Cómo ve el robot

Todo se mide **respecto al color del pasto en cada cuadro**, en el espacio de color **CIE L\*a\*b\***. Así el mismo programa funciona con luz cálida, de día o con sombras, sin recalibrar colores.

| Objeto | Cómo lo detecta |
|---|---|
| **Cancha** | Mide el verde del pasto en la parte baja de la imagen, junta las regiones de pasto (las líneas blancas las parten) y saca su contorno; la orilla superior es donde empiezan las paredes. |
| **Balón** | Mancha blanca, redonda y dentro de la cancha. A cada candidata le da una calificación: manchas negras (una línea o un reflejo no tienen), tamaño coherente con su distancia y aislamiento. Rechaza líneas, cruces y el círculo central, y acepta el balón sobre una línea, en una esquina o pegado a la pared. |
| **Portería** | Tono de la lámina (roja o naranja) en Lab, aceptado solo si su borde inferior toca la orilla de la cancha. Una mochila o una playera detrás de la pared no cuentan. Se calibra desde la página en 1 clic. |

Procesa cada cuadro de 640 × 480 en **20 a 30 ms**.

El [reporte técnico](docs/reporte_striker15.pdf) desarrolla el marco teórico (espacio Lab, morfología, momentos y tracción diferencial), el diseño mecánico y electrónico, y cada etapa del algoritmo.

## Navegación

Una máquina de estados decide qué hacer en cada cuadro:

```
ESPERA → BUSCAR_PELOTA → IR_PELOTA → CAPTURAR → BUSCAR_PORTERIA → CONDUCIR → EMPUJAR → RETROCEDER → VERIFICAR → GOL
             ↘ EXPLORAR      ↘ ACERCAR_CIEGO    ↘ RETROCEDER_BUSCAR        ↘ EVITAR_PARED
```

Una página web en el puerto 8000 muestra la cámara en vivo con lo que detecta, el estado actual y los controles de luz, porterías y garra. Desde ahí se inicia y se detiene el robot, también con el celular.

## Hardware

| Parte | Componente |
|---|---|
| Cómputo | Raspberry Pi 5 con disipador activo |
| Cámara | Webcam USB HD (UVC), exposición y balance de blancos controlados desde el programa |
| Motores | 4 motorreductores Pololu 6 V 30:1, tracción 4WD diferencial |
| Controladores | 2 puentes H TB6612FNG (eje delantero y trasero), PWM a 1 kHz |
| Energía | 2 celdas Li-ion 18650 en serie (7.4 V) para motores |
| Estructura | Chasis, cubierta y mástil impresos en PLA (Bambu Lab A1), con garra en U integrada |

El [diagrama de conexiones](docs/diagrama_conexiones.html) tiene los pines de cada rueda y el botón de inicio (descárgalo y ábrelo en el navegador).

## Diseño mecánico

El modelo completo está en [`cad/`](cad): piezas de SOLIDWORKS, archivos STEP, STL listos para imprimir y la [lista de tornillería y montaje](cad/Tornilleria_y_montaje.md). Las piezas también se pueden regenerar con [`cad_striker15.py`](cad/cad_striker15.py) (CadQuery), que define cada cota del chasis en código.

<p align="center">
  <img src="docs/fotos/armado.jpg" width="40%" alt="Armado de la electrónica sobre el chasis"/>
  <img src="docs/fotos/prueba_motores.jpg" width="30%" alt="Prueba de motores con las ruedas al aire"/>
</p>

## Problemas que resolví en las pruebas

- **El balón lejano desaparecía al girar** por las fotos barridas → giro por pasos y confirmación con dos cuadros quietos.
- **Falsos positivos en líneas blancas y el círculo central** → exigir manchas negras y que el tamaño cuadre con la distancia.
- **Cambios de luz** → umbrales relativos al pasto, exposición manual y filtro de 60 Hz contra el parpadeo.
- **El robot no iba derecho ni giraba en su lugar** → calibración en el piso con un factor por rueda y una "patada" de PWM al iniciar cada giro.
- **La portería se sale de la imagen de cerca** → recuerda su última posición y empuja si ya estaba centrada.
- **Una rueda arrancaba sola** → el freno dejaba el PWM en 1; ahora frena con PWM en 0.

## Cómo ejecutarlo

En la Raspberry Pi 5 (Raspberry Pi OS), con todos los archivos de [`codigo/`](codigo) en `~/striker15`:

```bash
sudo apt install python3-opencv python3-numpy python3-gpiozero
python3 prueba_motores.py      # 1. cada rueda con el robot en el aire
python3 calibrar_motores.py    # 2. en el piso: que vaya derecho y gire parejo
python3 robot.py               # 3. abre http://striker15.local:8000 y presiona INICIAR
```

`bash instalar_arranque.sh` hace que el robot arranque solo al encender la Pi, para competir sin laptop. El [manual completo](codigo/LEEME.md) explica cada ajuste.

## Estructura

```
codigo/   Programa del robot (Python): visión, motores, estrategia y página en vivo
cad/      SOLIDWORKS, STEP, STL para imprimir y tornillería
docs/     Reporte técnico en PDF, diagrama de conexiones y fotos
```
