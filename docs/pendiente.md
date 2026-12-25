# Pendiente y futuro

Actualizado el 25-12-2026. Es la única lista completa de lo que falta. Los detalles están en los documentos enlazados; al terminar algo se quita de aquí y se cuenta en `docs/status.md`.

**Quién:** *DeepSeek*, lo que se comprueba con cuentas. *Sonnet*, lo que hay que mirar, diseñar o usar. *Orquestador*, diseñar los encargos, revisar y unir. *Dueño*, decidir y probar con cosas reales.

## 1. En marcha
| Qué | Quién | Se da por bueno si |
|---|---|---|
| Unir movimiento y resistencia: «mueve el brazo con 500 g y dime qué pieza se rompe» | DeepSeek, rama `movimiento-resistencia` | Cuadra con las cuentas a mano de `scripts/deepseek/tareas/19-fuerzas.md` |

## 2. Para cerrar esta etapa
- [ ] Repetir la prueba a ciegas del brazo con los nueve fallos arreglados y comparar el tiempo (la primera: 65 min). *Sonnet, cuando lo diga el dueño.*
- [ ] Acelerar más la primera construcción de un conjunto de 80 piezas con `clear`: de 92 a 38 s. Y `forge try`, que ahí solo prueba 4 combinaciones por llamada. *Orquestador.*
- [ ] Corregir el brazo: dos choques al plegarse, retención de la torreta y paredes finas. *Sonnet.*
- [ ] Revisar, corregir y unir movimiento y resistencia. *Orquestador; subir a `main` lo aprueba el dueño.*
- [ ] Ver en la aplicación el contacto real en vivo y `joints.reach`: hasta ahora solo tienen pruebas automáticas. *Orquestador.*
- [ ] Calcular la resistencia de los componentes de robótica que cargan. *DeepSeek.*
- [ ] **Imprimir una pieza pequeña y medirla con un calibre.** *Dueño.* Hasta hoy no se ha impreso nada. Hace falta antes de la fatiga y de la deformación de impresión.

## 3. Simulación, en este orden (aprobado)
1. Movimiento y resistencia (en marcha).
2. Vibraciones, pandeo y calor con CalculiX, en tres encargos. *DeepSeek.*
3. Fatiga: cuántos usos aguanta. Los datos del plástico impreso dependen de cada impresora. *DeepSeek el cálculo; dueño las probetas.*
4. Deformación de impresión, plan en `docs/deformacion-impresion.md`. **Aún no: lo hará Sonnet cuando lo diga el dueño.** Se apoya en el calor.
5. Piezas flexibles en movimiento: muelles, clips, mecanismos de una pieza. *Orquestador el prototipo; DeepSeek las partes.*

### Después: aire y líquidos, con simulador propio
- **Para qué:** empuje y freno del aire en una pieza (un alerón), aire dentro de una carcasa, cuánto enfría a los componentes, y lo mismo con líquidos en tubos, canales y depósitos.
- **Propuesta, sin aprobar:** método Lattice Boltzmann en la tarjeta gráfica.
- **Orden propuesto:** aire en carcasas, refrigeración, tubos, aire por fuera, líquidos con superficie libre.
- **Comprobación:** casos publicados y un programa de referencia (OpenFOAM). El error se dice en cada resultado. Antes de usar programas o dependencias nuevas, `docs/LICENSES.md`.
- *Orquestador el diseño; DeepSeek el motor por partes.*

## 4. ForgeDown
Detalle y límites en `docs/forgedown/hoja-de-ruta.md`.
- [ ] Recorridos con curvas libres. *DeepSeek.*
- [ ] Reglas `must` de pared mínima y resistencia. *DeepSeek.*
- [ ] Engranajes helicoidales. *DeepSeek.*
- [ ] SVG y DXF grandes sin pegarlos en el texto del diseño. *DeepSeek.*
- [ ] Imprimir y medir los componentes de la biblioteca. *Dueño.*
- [ ] Más componentes para la biblioteca. *Sonnet los complejos, DeepSeek los sencillos.*
- [ ] Buscar fallos con diseños al azar también en retoques y movimiento. *DeepSeek.*
- [ ] Límites que se pueden mejorar: al mover una medida de un conjunto solo cambia en vivo la pieza elegida; una pieza esculpida no sale a STEP; la chapa solo se dobla en los cuatro cantos de la base; los dientes acoplados no tienen holgura ni rozamiento.

## 5. Entornos, objetos y personajes (en pausa)
Notas en `docs/entornos.md`. **Acordado:** primero la biblioteca y después los lugares. **Propuesto el 25-12-2026, sin confirmar:** suelo, paredes y muebles grandes fijos; herramientas y objetos pequeños, libres; los cambios se piden a la IA, sin editor.
1. Decidir qué se aprovecha del jardín (gato, perro, jardinera, catálogo). Está en dos borradores sin revisar: Eddym06/Agent3D#6 y Eddym06/Agent3D#7. *Dueño y orquestador.*
2. Ficha común de cada objeto: medidas, material, peso, apoyo, agarre y licencia. *DeepSeek los datos.*
3. Pasar a la biblioteca los objetos del taller y del jardín. *Sonnet.*
4. Lugares como archivos de datos, con «este lugar, pero sin la lámpara». *Orquestador el formato; Sonnet los lugares.*
5. Lugares: jardín, escritorio, cocina, sala, parque y calle. Hoy solo está el taller.
6. Órdenes comunes para personajes: ir, sentarse, mirar, saludar, coger. *Sonnet.*
7. Más personajes: persona adulta, pájaro, conejo, gallina, pato y caballo.

## 6. Varias IA a la vez (plan sin aprobar)
Un orquestador reparte; cada IA modifica solo su módulo; los cambios se unen con un control. Falta diseñar cómo se reserva una pieza, qué pasa si dos cambios chocan y cómo lo ve la persona. *Orquestador.*

## 7. Fabricación
- [ ] Reparar STL: lo que queda además de cortar y agujerear.
- [ ] Torno y láser con simulador del archivo final, como la fresadora.
- [ ] Comparar dos resultados de resistencia lado a lado.
- La búsqueda en catálogos de piezas compradas (McMaster y similares) se comentó, pero **no se ha pedido**.

## 8. Electrónica
Encargo en `docs/duet.md`. E-1 está hecho: Arduino Uno, servo y pantalla emulados. Quedan, en este orden: E-2 más componentes (`docs/componentes.md`; hay un borrador del circuito sin probar ni conectar), E-3 ESP32, E-4 energía, avisos y fallos, E-5 montaje y soldadura, y E-6 cierre. La PCB la lleva un colaborador.

## 9. Interfaz y gestos
- [ ] Traducir los avisos del servidor: hoy salen solo en español. *DeepSeek.*
- [ ] Probar los gestos con una cámara real y grabar los primeros. *Dueño.* Después, manejar la demo con la mano, practicar gestos y gafas de realidad virtual.
- [ ] Antes de eso: que un objeto llevado con la mano no se hunda en otro.
- [ ] Arrastrar las cargas y las juntas sobre la pieza; hoy se usan botones y deslizadores.
- [ ] Probar pantalla táctil, teclado completo, lector de pantalla y otros navegadores.

## 10. Falta probar con cosas reales
- Impresión: tiempos, medidas, resistencia y encajes.
- Fresadora: una pieza cortada, y un CAM que no sea FreeCAD.
- Electrónica: una placa, un servo y una pantalla de verdad.
- Archivos para taller: abrirlos en una máquina o en el programa de un taller.
- CAD: juntas desde Fusion, y STEP, STL y 3MF de otros programas.
- Bambu Studio, PrusaSlicer y Cura, que no están en este equipo.

La lista completa, con sus motivos, está en «Sin comprobar» y «Límites conocidos» de `docs/status.md`.

## 11. Decisiones del dueño
1. Confirmar cómo serán los lugares (punto 5).
2. Qué se aprovecha del jardín.
3. Aprobar o cambiar el plan de varias IA a la vez.
4. Cuándo empieza Sonnet con la deformación de impresión.
