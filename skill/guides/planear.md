# Que funcione: preguntar, planear y luego construir

**Cuándo:** antes de dibujar cualquier cosa nueva con más de una pieza, o que se mueva, lleve electrónica o cargue peso. Para una pieza suelta basta con los pasos 1 y 6.

Un diseño que se ve bien y no choca puede no servir: un carrito macizo, sin sitio para las pilas y con las ruedas sueltas pasa todas las comprobaciones de forma. Aquí se decide **para qué sirve** antes de cómo es.

## Pasos

### 1. Pregunta
Pregunta de una vez, en palabras sencillas y con una propuesta en cada una, solo lo que cambie el diseño y no te hayan dicho. Cinco como mucho:
- ¿Qué tiene que hacer, y cómo sabremos que lo hace? ¿Es de adorno o tiene que funcionar?
- ¿Qué piezas compradas tienes ya? Su modelo manda sobre las medidas.
- ¿Cómo lo vas a fabricar y cuánto cabe en tu máquina?
- ¿Tamaño, peso o precio máximo? ¿Dónde y quién lo usará?
- ¿Se tiene que abrir, cargar o reparar?

Si no te contestan o te piden que decidas tú, elige lo normal, apúntalo como **supuesto** y sigue. Si eres ayudante, pregunta a la directora.

### 2. Razona cómo funciona
Contesta por escrito, con números:
- **Movimiento:** qué lo mueve y por dónde pasa la fuerza, pieza a pieza, hasta el suelo o la carga. Si un eslabón es «va pegado» o «entra justo», ahí se rompe.
- **Fuerza y velocidad:** la que hace falta y la que da el motor, con margen de 2 o más. En un vehículo, par por rueda = peso × (rozamiento + pendiente) × radio ÷ ruedas motrices; velocidad = vueltas × perímetro.
- **Energía:** tensión de cada componente, lo que pierde cada paso y la corriente con los motores frenados.
- **Sujeción:** qué impide que cada pieza se mueva en cada dirección, y qué tornillo, tope o encaje lo hace. Una junta `fixed` no sujeta nada: solo dice que otra cosa lo hace. Nómbrala.
- **Sitio:** cada componente con su hueco, sus cables, su enchufe y sus tornillos. Dibuja por dónde irá cada manojo, por lo más escondido, y pon ya los agujeros, túneles y bocas que necesite: [cableado](cableado.md). Lo que se carga o se cambia tiene que poder sacarse.
- **Montaje:** en qué orden entra cada pieza y si llega la llave. Allen y Torx son una ele: necesita sitio para girar. Una tuerca suelta necesita otra llave por detrás. En plástico que se abre y se cierra, mejor un inserto metálico (`hole M3 insert` y `add insert M3`): se pone con el soldador antes de tapar ese lado.
- **Equilibrio:** dónde cae el peso. Un vehículo de dos ruedas motrices necesita un tercer apoyo, y el peso entre los apoyos.

### 3. Escribe el plan
Copia [la plantilla](../references/plantilla-plan.md) en `plan.md`, junto al proyecto, y rellénala. Es lo que leerán las demás IA: si no está ahí, no lo saben. Si no puedes escribir archivos, da el plan en el chat y su resumen en `team(do="plan")`.

Enséñaselo a la persona en pocas líneas (qué hará, con qué piezas, qué has supuesto) y **espera su visto bueno** si vas a tardar o hay dudas de fondo. Si te dijo que siguieras sin preguntar, sigue.

### 4. Construye de dentro afuera
1. **Lo comprado primero.** `forge(do="learn", topic="biblioteca")`: placas, motores, servos, pilas y sensores con sus agujeros, y mecanismos ya resueltos (ruedas, bisagras, reductoras, pinzas, soportes de servo, cajas). No dibujes una rueda o una bisagra desde cero si ya está.
2. **Lo que los une:** base, soportes y ejes, a la medida de lo comprado.
3. **Prueba que funciona** (paso 5) con esa base, aunque sea fea.
4. **La carcasa, al final**, por fuera de lo que ya funciona y dejando salir cables, enchufes, sensores y ruedas.

**En cuanto el plan esté, lanza al taller** para que vaya montando el entorno, y avísale cuando el diseño esté casi cerrado para que haga la fabricación. Si en la biblioteca falta un componente, no lo dibujes tú: lanza a la de componentes. Cómo, en [equipo](equipo.md).

### 5. Prueba que funciona
Que lo haga delante de la persona, no que lo parezca:
- **Se mueve solo:** programa en la placa, `electronics(do="start")` y `electronics(do="read")`. Un vehículo tiene que **cambiar de sitio** por el empuje de sus ruedas: no lo ancles ni lo unas al suelo.
- **Reacciona:** pon delante lo que tenga que notar (una pared para un sensor de distancia) y comprueba que cambia lo que hace.
- **No se deshace:** `motion_live(do="pull")` de lo que podría salirse, y mira qué lo sujeta en el plan.
- **Aguanta y no choca:** [requisitos](requisitos.md), escritos antes de medir.
- **Se puede hacer y montar:** `steps(do="verify")` y la [impresión](impresion.md) de cada pieza.

Los choques se miran una vez al terminar cada parte y otra al final, no tras cada cambio: así se tarda mucho menos.

Si algo falla, arregla el diseño, no la prueba. Vuelve al plan y corrígelo también.

### 6. Entrega
Haz la [prueba final](requisitos.md) y da su respuesta tal cual: sí, no o no se pudo mirar.

Apunta en `plan.md` cada prueba con su cifra, y di qué funciona, qué no y qué no se pudo probar. «Terminado» es que cumple la lista del plan, no que se ve bien.

## Errores comunes
- **Empezar por la carcasa** y descubrir luego que no cabe nada.
- **Cuerpos macizos.** Una carcasa es una pared con hueco: `hollow`, y mira su peso en `parts_inspect`.
- **Unir el conjunto al suelo para que no se caiga:** un carrito así no puede andar. Dale ruedas que lo sostengan.
- **Un eje en un agujero liso.** Hacen falta un tope a cada lado y algo que transmita el giro: un plano, un prisionero o un tornillo.
- **Agujeros enfrentados sin tornillo.** Pon el tornillo, su tuerca o su inserto como piezas.
- **Motor sin reductora** en una rueda: da vueltas, pero no empuja.
- **Hacer el proyecto con un programa aparte** que escribe el `.a3d`: se salta las comprobaciones y la persona no ve nada. Usa las herramientas.
- **Dar por hecho lo que no probaste.** Dilo.

## Comprobar
`plan.md` existe, cada función pedida tiene su prueba con una cifra, cada pieza tiene escrito qué la sujeta, y los supuestos están contados a la persona. Es una simulación: no certifica el aparato real.
