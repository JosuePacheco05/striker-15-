# STRIKER-15 · Tornillería y montaje (CAD v4)

Ejes del ensamble: X = ancho, Y = largo (+Y = frente, donde está la garra), Z = altura desde el piso. Medidas en mm.

## Piezas impresas (PLA, Bambu Lab A1)

| # | Pieza | Medidas | Cómo imprimir |
|---|---|---|---|
| 01 | Chasis inferior (cunas de motor + garra en U integradas) | 104 × 143.1 × 24.1 | Boca abajo (placa sobre la cama), sin soportes. 3 paredes, 25 % relleno |
| 02 | Cubierta superior (torretas de la Pi integradas) | 104 × 100 × 8 | Placa sobre la cama, sin soportes |
| 03 | Mástil de cámara (repisa a 30°) | 60 × 33.9 × 79.7 | De pie (base sobre la cama), soportes tipo árbol solo bajo la repisa |

## Tornillería que se compra

| Cant. | Pieza | Dónde va |
|---|---|---|
| 4 | Separador hexagonal de latón **M3 × 30 hembra-hembra** | Entre chasis y cubierta, en (±47, ±20) |
| 8 | Tornillo Allen **M3 × 8** (ISO 4762) | 4 por debajo del chasis y 4 por encima de la cubierta, dentro de cada separador (5 mm de rosca) |
| 2 | Tornillo Allen **M3 × 10** | Mástil: entra por debajo de la cubierta, en (±16, −44) |
| 2 | Tuerca **M3** (ISO 4032) | Alojamiento hexagonal en la base del mástil (queda escondida) |
| 4 | Tornillo **M2.5 × 8** (autorroscante para plástico o métrico) | Raspberry Pi 5 sobre las torretas integradas (barreno Ø2.2) |
| 4 | Cincho de **2.5 mm** × 100 mm | Uno por motor, abraza la caja de engranes |
| 6 | Cincho de **2.5 mm** × 100 mm | Drivers TB6612 / DRV8833 y el buck (barrenos Ø3) |
| 1 | Correa de velcro de **20 mm** | Batería, por las ranuras de 22 × 3.5 en x = ±41 |
| 2 | Cincho o velcro | Cámara sobre la repisa (ranuras 4 × 14) |

## Alturas clave

- Parte baja de la garra: 5.0 · fondo de las cunas: 13.875 · eje de motores: 21.0
- Chasis: 26.125 a 29.125 · cubierta: 59.125 a 62.125 · tope del mástil: 141.8
- Huella con ruedas Ø42 × 19: **146.0 × 146.6** (límite 150 × 150)

## Orden de armado

1. Mete cada motor por el costado del chasis hasta el tope interior (terminales hacia la ventana) y apriétalo con un cincho por la ranura de la placa y el hueco de la cuna.
2. Atornilla los 4 separadores al chasis con M3 × 8 por debajo.
3. Fija drivers, buck y batería sobre el chasis (cinchos y velcro) y pasa los cables por los pasacables Ø11 y Ø7.
4. Pon la tuerca M3 en cada alojamiento del mástil y atorníllalo a la cubierta con M3 × 10 por debajo.
5. Atornilla la Pi 5 a las torretas con M2.5 × 8 y monta el interruptor KCD1 (hueco 19.2 × 13.2) y el botón de 12 mm.
6. Cierra la cubierta sobre los separadores con M3 × 8 por encima.

## Barrenos y huecos

| Pieza | Elemento | Medida | Posición (x, y) |
|---|---|---|---|
| Chasis | Paso M3 de separadores | Ø3.4 | (±47, ±20) |
| Chasis | Ranura de batería | 22 × 3.5 | (±41, 0) |
| Chasis | Pasacables centrales | Ø11 | (0, ±28) |
| Chasis | Pasacables de motor | Ø7 | (±20, ±40) |
| Chasis | Cinchos de drivers / buck | Ø3 | (±14, ±35), (8, −46), (36, −46) |
| Chasis | Túnel de motor | 12.25 × 10.25 | x 28 a 52, y = ±40 |
| Cubierta | Paso M3 de separadores | Ø3.4 | (±47, ±20) |
| Cubierta | Torretas Pi 5 (Ø6.5 × 5) | Ø2.2 | (−39, −32.5), (19, −32.5), (−39, 16.5), (19, 16.5) |
| Cubierta | Paso M3 del mástil | Ø3.4 | (±16, −44) |
| Cubierta | Botón de inicio | Ø12.4 | (30, 34) |
| Cubierta | Interruptor KCD1 | 19.2 × 13.2 | (−28, 34) |
| Cubierta | Ranura de cables | 30 × 8 | (0, 30) |
| Cubierta | Paso del cable USB | 18 × 10 | (44, −8) |
