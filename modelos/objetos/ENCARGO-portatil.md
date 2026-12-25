# Encargo: portátil moderno

Diseña con código un portátil de 14 pulgadas, abierto y encendido, para el escritorio de Agent3D. Se verá a medio metro, junto a modelos fotográficos reales: tiene que parecer una foto de producto, no un juguete.

**Trabaja rápido y bien: 25 minutos como mucho y de 3 a 4 vueltas.** No escribas planes largos. Modela, mira las imágenes, corrige.

## Dónde
Solo dentro de `modelos/objetos/portatil/`. No toques `ficha.json`, otras carpetas ni otros programas. No instales ni descargues nada. No hagas commit. No uses subagentes. Cierra solo lo que abras.

Entrega: `modelo.mjs` (lo genera todo), `modelo.glb`, `vistas.jpg`, `detalle.jpg` y `NOTAS.md` (media página: medidas, vueltas y qué quedó flojo).

## Con qué
- Node y three, ya instalados. Desde `modelos/`: `node objetos/portatil/modelo.mjs` y `node ver-componente.mjs objetos/portatil/modelo.glb`. Debe decir CUMPLE.
- Kit: `.agents/skills/modelos-impresoras/scripts/kit-impresora.mjs` (`exportarGLB`, `crearColector`, `extruirZ`, `rectRedondeado`, `huecoRectRedondeado`, texturas). Mira cómo lo usa `componentes/hc-sr04/modelo.mjs`.
- Medidas, origen y límites: `ficha.json`. Milímetros, Z arriba. Todo bajo el nodo `body`.

## Cómo debe ser
- **Cuerpo** de aluminio gris arenado: esquinas de radio grande, cantos finos y suaves, tapa de unos 4,5 mm. Rugosidad con grano muy leve, no un gris plano.
- **Teclado** hundido en su bandeja: unas 78 teclas separadas, con canto matado y cima apenas cóncava, tamaños reales (espacio, intro, mayúsculas, flechas pequeñas), en filas alineadas. Letras legibles y al derecho, distribución española con Ñ.
- **Panel táctil** grande, de vidrio mate, con su junta fina. Rejillas de altavoz con agujeros pequeños a los lados.
- **Pantalla** con marco negro fino, cristal con reflejo y cámara diminuta. Material llamado `pantalla`, encendido: un escritorio original y sobrio (fondo de montañas o degradado suave y una ventana con un editor). Nada de barras de colores ni texto ilegible.
- **Bisagra** cilíndrica creíble, sin hueco a la vista. **Puertos** a los lados con profundidad. **Patas** de goma y tornillos debajo.
- **Sin marcas, logotipos ni nombres comerciales.**

## Errores que no se aceptan
Teclas flotando o fundidas con la base; letras al revés, borrosas o fuera de sitio; pantalla del revés o desde detrás; caras invertidas; superficies que parpadean por estar en el mismo plano; bordes afilados; negro absoluto; pantalla que atraviesa la base.

En cada vuelta **abre y mira** `vistas.jpg` y `detalle.jpg` y anota los tres peores defectos antes de corregir. Al acabar, di en tres líneas qué hiciste y qué quedó flojo.
