# Modelos de máquinas y componentes

Código que construye las impresoras del simulador (banco Producir) y el torno y la fresadora de Fabricación. Todo sale del código: nada descargado, sin marcas ni logotipos. Son máquinas inspiradas en las reales, con sus medidas de trabajo, no copias.

```
cd modelos; npm install
node bambu-a1/modelo.mjs                        # construye modelo.glb
node ver.mjs bambu-a1/modelo.glb                # impresoras: comprueba medidas y recorridos y saca vistas.jpg y detalle.jpg
node ver-maquina.mjs torno/modelo.glb           # torno, fresadora y láser: además, choques entre partes en cada pose de la ficha
node empaquetar.mjs bambu-a1/modelo.glb ../frontend/src/plugins/print/models/bambu-a1.glb
```

- `ficha.json` son los datos de partida; `estimado` dice cuáles no vienen del perfil del fabricante.
- Los comprobadores abren Chrome en segundo plano con un perfil vacío.
- Una impresora nueva se hace con la skill `.agents/skills/modelos-impresoras` (la escribió Antigravity y la lee al trabajar en esta carpeta) y se da de alta en `frontend/src/plugins/print/catalog.ts` con el nombre exacto de `printer_model`.
- Los componentes electrónicos van en `componentes/<nombre>/`, con la skill `.agents/skills/componentes-electronicos` y su comprobador: `node ver-componente.mjs componentes/hc-sr04/modelo.glb`. Cómo se usan después está en `docs/componentes.md`.
