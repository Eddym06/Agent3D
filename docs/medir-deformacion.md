# Medir cuánto se deforman tus impresiones

Para que Agent3D acierte con **tu** impresora. Una tarde de impresión y diez minutos de medir.

## En qué consiste
Cada capa de plástico encoge al enfriarse. La de abajo ya está fría y no la deja, así que la pieza queda tensa. Al soltarla de la cama se curva y las puntas suben.

Agent3D calcula esa curva. Lo que no puede saber es cuánto tira tu plástico en tu máquina: depende de la bobina, el ventilador, la cama y la corriente de aire. Tus medidas le dan ese dato. Imprimes unas barras, mides cuánto se curvaron y Agent3D compara con lo que esperaba. De ahí saca un número de corrección para esa impresora, ese plástico y esa altura de capa. Si lo esperado era 0,57 mm y mides 0,80, el número es 1,4 y lo aplica a las piezas siguientes.

## Qué hace falta
- Un cristal o un espejo plano. Una mesa no vale: casi ninguna es plana.
- Un juego de galgas (láminas de grosor conocido). Es lo mejor y cuesta poco. Un pie de rey no sirve para esto.
- El plástico que uses más, seco.

## Qué imprimir
Barras macizas de 20 mm de ancho y 3 mm de alto. Dos de cada:

| Largo | Hueco esperado en PLA | En PETG | En ABS |
|---|---|---|---|
| 100 mm | 0,30 mm | 0,45 mm | 0,9 mm |
| 140 mm | 0,57 mm | 0,86 mm | 1,7 mm |
| 180 mm | 0,94 mm | 1,41 mm | 2,8 mm |

Son cálculos para capa de 0,2 mm y el aire a 25 °C, **sin comprobar**. Justo para eso son las medidas. No hagas barras de menos de 100 mm en PLA: el hueco es tan pequeño que la medida se equivoca más que el cálculo.

Imprime además **una pieza tuya de verdad**, con la base plana, y no la uses para corregir. Con ella se ve si el cálculo acierta con algo que no conoce.

## Cómo imprimirlas
1. Relleno al 100 %, sin balsa. Si necesitas borde (*brim*), ponlo en todas y quítalo antes de medir.
2. Usa el mismo perfil que en tus piezas: capa, temperaturas, ventilador y velocidad.
3. Pon las barras en el centro de la cama y siempre en la misma dirección.
4. Mide con un termómetro el aire a un palmo de la pieza, no la cama.
5. Deja que la cama se enfríe del todo antes de soltarlas. Sácalas sin doblarlas con una espátula.
6. Si una esquina se despegó mientras imprimía, esa barra no vale: apúntalo y repítela.
7. Espera una hora antes de medir.

## Cómo medir
1. Quita rebabas y restos del borde.
2. Pon la barra **boca abajo** sobre el cristal: la cara que tocaba la cama, hacia arriba. Así se apoya en las dos puntas y queda un arco en el centro.
3. Sin apretar, mete galgas por el centro. La medida es la más gruesa que entra rozando sin levantar la barra.
4. Hazlo por los dos lados y tres veces. Quédate con la media.
5. Si la barra baila sobre el cristal, está torcida en hélice: apúntalo.

Dos barras iguales no dan lo mismo: en el estudio de referencia se diferenciaban un 7 %. Si las tuyas difieren más de un 20 %, algo cambió entre una y otra.

## Qué apuntar

| Barra | Impresora | Plástico y marca | Capa | Boquilla / cama | Aire | Hueco | Notas |
|---|---|---|---|---|---|---|---|
| 100 A | | | 0,2 | / | | | |
| 100 B | | | 0,2 | / | | | |
| 140 A | | | 0,2 | / | | | |
| 140 B | | | 0,2 | / | | | |
| 180 A | | | 0,2 | / | | | |
| 180 B | | | 0,2 | / | | | |
| Pieza de comprobación | | | 0,2 | / | | | No usarla para corregir |

## Cómo dárselo a Agent3D
Pásale la tabla a la IA y dile: «Estas son mis medidas de deformación». Ella crea cada barra, la calcula con `fea.warp` y anota lo medido con `fea.warp_measure`. Queda guardado en `deformacion.json`, dentro de tu carpeta de Agent3D, y no se sube a ningún sitio.

- Con **una o dos** barras ya corrige, pero avisa de que no sabe cuánto se equivoca.
- Con **tres o más** quita cada una por turno, la calcula con las demás y dice el error. Esa es la cifra honesta.
- Al final, que calcule la pieza de comprobación. Si se aparta de tu medida más que ese error, faltan medidas.

Otro plástico, otra impresora u otra altura de capa necesitan sus propias barras.

## Qué no arregla
Las medidas corrigen cuánto tira el plástico, no la forma del cálculo. Sigue sin ver una esquina que se despega a media impresión, un relleno hueco ni una bobina húmeda. El resultado siempre es un borrador.
