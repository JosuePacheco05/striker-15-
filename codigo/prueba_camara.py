# Prueba de la webcam en la Raspberry Pi 5 (STRIKER-15)
# Corre: python3 prueba_camara.py   -> guarda foto_prueba.jpg
import cv2, time

cam = cv2.VideoCapture(0, cv2.CAP_V4L2)
cam.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
cam.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
cam.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
if not cam.isOpened():
    raise SystemExit("No se abrió la cámara: revisa ls /dev/video*")

for _ in range(10):              # deja que la cámara ajuste la luz
    cam.read()
inicio = time.time()
for _ in range(60):
    ok, foto = cam.read()
fps = 60 / (time.time() - inicio)

print(f"Resolución {foto.shape[1]} x {foto.shape[0]}, {fps:.1f} cuadros por segundo")
cv2.imwrite("foto_prueba.jpg", foto)
print("Foto guardada: ábrela en el panel de archivos de VS Code")
cam.release()
