# Tarea 25: usar ngspice

`backend/agent3d/plugins/electronics/spice.py`: recibe un circuito de texto y devuelve las curvas de los nudos y corrientes pedidos, con tiempos y unidades.
- `find()`: busca la biblioteca en `AGENT3D_NGSPICE` y después donde la deja KiCad en Windows, Linux y macOS. Sin ella, un error claro.
- `run(netlist, probes, timeout)`: análisis `op`, `tran`, `dc` y `ac`. Un circuito que no converge o está mal escrito da el mensaje de ngspice, no un cierre. Rechaza `.control`, `.include`, `.lib` y órdenes.
- ngspice guarda estado y puede cerrar el proceso entero si falla: en la aplicación se ejecuta en un proceso aparte (`python -m agent3d.plugins.electronics.spice`), con límite de tiempo y de memoria devuelta. Aquí no puedes lanzar procesos: prueba la función por dentro y el lanzador con uno de mentira.
- Reduce las curvas a un máximo de puntos sin perder los picos.
- Un comando `electronics.spice` que reciba el texto del circuito o, más adelante, el del proyecto; el cálculo va como trabajo (`job=True`).
Pruebas contra cuentas a mano: divisor, carga de un condensador (tau), RLC (frecuencia y amortiguación), diodo, y un filtro en `ac`. Apunta la versión de ngspice en `docs/LICENSES.md` como «programa externo, no incluido», sin inventar su licencia: di que hay que confirmarla.
