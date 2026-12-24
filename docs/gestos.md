# Taller de gestos

La persona graba sus manos con la cámara del PC haciendo un movimiento de ensamblaje (atornillar, apretar, golpear…), la ve a la vez en 3D, la recorta, la etiqueta y la guarda. El simulador repite ese movimiento en los pasos de armado, y las tomas se pueden exportar para entrenar más adelante una red propia.

Es una guía visual. Con una sola cámara la profundidad es estimada y no se calcula fuerza ni par.

## Privacidad

- La cámara solo la enciende la persona, con un clic en el taller. Ningún comando la enciende ni graba, y la IA no puede guardar gestos (`gestures.save` la rechaza).
- La imagen se procesa en el navegador con un modelo local. No sale del PC.
- El vídeo no se guarda salvo que se active «Guardar también el vídeo», que vuelve a estar apagado cada vez que se abre el taller. Se escribe en `~/Agent3D/gestos/videos/` y nunca entra en un proyecto ni en un gesto exportado.

## Usarlo

1. Abrir el taller: icono de la mano arriba a la derecha, o Ctrl+K «Abrir el taller de gestos».
2. La primera vez, «Descargar el modelo» (MediaPipe Hand Landmarker, 7,8 MB). Después funciona sin conexión.
3. «Encender la cámara» y aceptar el permiso del navegador.
4. En «Tu puesto»: largo de la mano, si la cámara está delante o detrás y, con la mano plana en la mesa, «Medir la mesa».
5. Elegir herramienta, mano que trabaja y sentido.
6. «Grabar» (tecla R). Hay tres segundos de cuenta atrás; acercar la mano, hacer el movimiento y retirarla; «Parar» (R otra vez).
7. Revisar la toma: la línea de tiempo trae el recorte y las cinco fases propuestas (acercar, agarrar, actuar, soltar, volver), que se corrigen arrastrando las marcas o con las flechas. Actuar es la fase que se repite.
8. Acción, nombre, descripción y «Guardar» (Ctrl+S). Cada gesto admite varias tomas; una es la elegida.
9. En el banco **Armar**, sección «Gesto de la mano»: asignarlo al paso. Se puede girar el lado por el que entra la mano y fijar los vaivenes.

## Cómo funciona

| Parte | Dónde |
|---|---|
| Cámara y detector (21 puntos por mano) en un proceso aparte del navegador | `frontend/src/plugins/gestures/camera.ts`, `detector.worker.ts` |
| En directo: ángulos de la mano por fotograma, con suavizado | `landmarks.ts`, `filter.ts`, `track.ts` |
| Al parar: la toma entera se ajusta otra vez a la imagen (17 ángulos y muñeca a la vez) | `track.ts` (`bake`), `fit.ts` |
| Fases, giro de la muñeca y vaivenes | `signals.ts` |
| Reproducir sobre la herramienta y en el paso | `grip.ts`, `play.ts`, `stage.ts` |
| Comandos, archivos, punto de trabajo y conjunto de datos | `backend/agent3d/plugins/gestures/` |

El movimiento de la muñeca se guarda respecto a la punta de la herramienta: por eso el mismo gesto vale para cualquier tornillo, en cualquier sitio y orientación. Las herramientas son paramétricas (`tools.json` y `tools.ts`); no hay modelos descargados.

## Archivos

`~/Agent3D/gestos/<id>.gesto.json`, formato `agent3d.gesture`, versión 1 (definido y validado en `store.py`). Cada toma lleva los instantes reales de cada fotograma y, por mano, canales de enteros en base64 (`valor = entero × scale`): puntos de la imagen y del modelo, confianza, visibilidad de cada dedo, 17 ángulos y muñeca (posición y cuaternión).

Un proyecto que usa un gesto guarda su propia copia de la toma elegida en `ext.gestures`, sin los puntos de la cámara ni el vídeo, así que se ve igual en otro PC.

## Conjunto de datos para una red

`gestures.export_dataset` (o «Exportar datos de entrenamiento») escribe en `~/Agent3D/exportes/gestos-datos-…/`:

- `index.json`: formato `agent3d.gesture-dataset`, una entrada por toma con etiqueta, herramienta, descripción, mano, sentido, fases, estadísticas, cómo se grabó y archivos.
- `tomas/<gesto>_<toma>.npz`: tiempos, fase de cada fotograma y, por mano, puntos, confianza, visibilidad, ángulos y muñeca. La tabla con formas y unidades va en el `LEEME.md` de la propia carpeta.
- `video/`: solo las tomas en que la persona guardó el vídeo.

## Límites y lo medido

- Comparado con la verdad conocida sobre **vídeo sintético** (manos dibujadas, cuatro casos de 300 fotogramas, con el detector real): error medio de flexión de 9° a 15° (el 90 % por debajo de 20° a 39°), yemas de 20 a 28 mm y giro de muñeca de 12° a 25°. Con una mano real y una cámara real no se ha medido todavía.
- El giro de cada vaivén es poco fiable: en esas pruebas, con 70° reales, salió entre 23° y 199° según la vista. El número de vaivenes salió bien en tres casos (5) y con uno de más en la mano izquierda (6). Antes de fiarse de «vaivenes reales» en un paso, mirarlo en la toma.
- Los dedos que la herramienta o la propia mano tapan se estiman; la toma dice qué parte.
- Las fases y la acción propuestas son reglas sencillas, no una red: se corrigen a mano.
- `clash_mm` de `gestures.plan` es aproximado y no sustituye mirar si cabe la mano.
- El vídeo no se puede volver a ver dentro del taller; queda en disco para el conjunto de datos.
