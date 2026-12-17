#!/bin/bash
# STRIKER-15: hace que robot.py arranque solo al prender la Raspberry (sin laptop ni Wi-Fi).
#   Instalar:   bash instalar_arranque.sh
#   Quitar:     bash instalar_arranque.sh quitar
# Te va a pedir la contraseña de la Raspberry (es para "sudo").
CARPETA="$(cd "$(dirname "$0")" && pwd)"
USUARIO="$(whoami)"
SERVICIO=/etc/systemd/system/striker15-robot.service

if [ "$1" = "quitar" ]; then
    sudo systemctl disable --now striker15-robot.service
    sudo rm -f "$SERVICIO"
    sudo systemctl daemon-reload
    echo "Listo: robot.py ya NO arranca solo al prender la Raspberry."
    exit 0
fi

sudo tee "$SERVICIO" > /dev/null <<SERVICIO_FIN
[Unit]
Description=STRIKER-15: robot futbolista (arranca solo al prender)
After=multi-user.target

[Service]
User=$USUARIO
WorkingDirectory=$CARPETA
ExecStartPre=/bin/sleep 5
ExecStart=/usr/bin/python3 -u $CARPETA/robot.py
Restart=on-failure
RestartSec=3

[Install]
WantedBy=multi-user.target
SERVICIO_FIN

sudo systemctl daemon-reload
sudo systemctl enable --now striker15-robot.service
echo
echo "Listo: robot.py arranca solo cada vez que prendas la Raspberry."
echo "  Ver lo que va haciendo:        journalctl -u striker15-robot -f      (Ctrl + C para dejar de ver)"
echo "  Detenerlo para hacer pruebas:  sudo systemctl stop striker15-robot"
echo "  Volver a arrancarlo:           sudo systemctl start striker15-robot"
echo "  Quitar el arranque automático: bash instalar_arranque.sh quitar"
