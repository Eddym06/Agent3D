# Llevar juntas de Fusion o SolidWorks a Agent3D

`joints.import` (en la interfaz, banco **Mover** > Importar juntas) admite dos formatos. Las piezas tienen que estar ya
importadas; se emparejan por nombre, sin distinguir mayúsculas, acentos ni guiones.

**URDF.** El que generan los exportadores de Fusion (`fusion2urdf`) y SolidWorks (`sw_urdf_exporter`). Se leen tipo, padre,
hijo, origen, eje, límites, amortiguamiento y fricción. No se leen mallas, masas, transmisiones ni `mimic`.

**JSON de juntas**, en mm y grados, con las piezas en su posición de montaje:

```json
{
  "format": "agent3d.joints",
  "version": 1,
  "joints": [
    {"name": "Giro de la tapa", "type": "revolute", "parent": "Caja", "child": "Tapa",
     "origin": [0, 40, 25], "axis": [1, 0, 0], "limits": {"lower": 0, "upper": 110}, "friction": 0.05},
    {"name": "Caja al suelo", "type": "fixed", "parent": null, "child": "Caja", "origin": [0, 0, 0]}
  ]
}
```

| Campo | Significado |
|---|---|
| `type` | `fixed`, `revolute`, `slider`, `cylindrical`, `ball`, `planar` o `pin_slot` |
| `parent` | Nombre de la pieza base; `null` es el suelo |
| `child` | Nombre de la pieza que se mueve |
| `origin`, `axis` | Punto (mm) y dirección en el mundo. `axis2`: dirección de la ranura en `pin_slot` |
| `limits`, `limits2` | Grados en giros, mm en avances; el cero es la posición de montaje |
| `damping`, `friction` | N·m·s/rad y N·m en giros; N·s/m y N en avances |

`Agent3DJuntas.py` es un script de Fusion que escribe este JSON desde el diseño abierto.
**Está escrito con la documentación de su API y todavía no se ha ejecutado en Fusion.** Tampoco se han probado archivos
salidos de los exportadores de SolidWorks o Fusion reales: las pruebas usan URDF escritos a mano con su misma estructura.
