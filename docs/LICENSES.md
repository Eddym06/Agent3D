# Licencias de dependencias

Comprobadas el 23-12-2026 en PyPI, npm, GitHub y Anaconda. Quien añade una dependencia añade su fila.
El repositorio aún no declara licencia propia: la decide su dueño.

## Se distribuyen o se importan
| Dependencia | Licencia | Uso |
|---|---|---|
| build123d | Apache-2.0 | Geometría B-Rep |
| nanocct (OpenCascade) | Apache-2.0 el binding; incluye OCCT (LGPL-2.1 con excepción) y bibliotecas permisivas | Núcleo CAD, enlazado como biblioteca aparte |
| mujoco | Apache-2.0 | Dinámica |
| coacd | MIT | Descomposición convexa |
| python-fcl | BSD | Detección de choques |
| trimesh | MIT | Mallas |
| manifold3d | Apache-2.0 (PyPI no la declara) | Booleanas de mallas |
| fastapi, mcp, pydantic | MIT | API y herramientas |
| httpx | BSD-3-Clause | Descarga verificada de OrcaSlicer |
| uvicorn, numpy, scipy, networkx | BSD-3-Clause | Servidor y cálculo |
| pillow | MIT-CMU | Imágenes |
| three, three-mesh-bvh, react, zustand, motion, uplot, vite, vitest | MIT | Interfaz |
| typescript | Apache-2.0 | Compilación |
| @phosphor-icons/react | MIT | Iconos |
| Archivo, Spline Sans Mono | OFL-1.1 | Tipografías |

## Programas externos (nunca se importan ni se incluyen en el repo)
| Programa | Licencia | Cómo se usa |
|---|---|---|
| Gmsh 4.15.0 | GPL-2.0-or-later (conda-forge) | Proceso aparte, intercambio por archivos |
| CalculiX 2.24 | GPL-2.0-or-later (conda-forge) | Proceso aparte, intercambio por archivos |
| zstd 1.5.2 | BSD-3-Clause (conda-forge) | Proceso aparte; solo descomprime los paquetes anteriores |
| OrcaSlicer 2.5.4 | AGPL-3.0 | Proceso aparte; se detecta el instalado antes de ofrecer descargarlo |

Las bibliotecas que acompañan a Gmsh y CalculiX, con su versión, licencia y sha256, están en `backend/agent3d/plugins/fea/tools.lock.json`; al instalarlos se copian sus textos de licencia y un `ORIGEN.txt`.

Mantenerlos como procesos separados reduce el alcance de sus licencias, pero esto no es asesoría legal: si Agent3D se distribuye o se ofrece como servicio, conviene que lo revise un profesional.
