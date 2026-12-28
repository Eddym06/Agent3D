# Investigación de un componente: `modelos/componentes/datos-oficiales/TIPO.json`

```json
{
  "tipo": "bmp280",
  "pines": [{"nombre": "VCC", "que_es": "...", "url": "https://...", "cita": "...", "pagina": 12, "origen": "fabricante"}],
  "cifras": [{"campo": "ruta del campo en ficha.json", "valor_ficha": 0, "valor_fuente": 0, "unidad": "mA", "url": "https://...", "cita": "...", "pagina": 1, "origen": "fabricante"}],
  "protocolo": [{"dato": "dirección I2C, registros, órdenes, tiempos...", "url": "https://...", "cita": "...", "pagina": 1}],
  "discrepancias": ["en qué contradice la fuente a la ficha actual"],
  "no_encontrado": ["..."]
}
```
`origen` es "fabricante", "placa" (fabricante principal de la placa) o "tienda".

## Antes de dar un dato por bueno
- La dirección respondió y la `cita` está copiada tal cual, sin traducir ni resumir.
- La cifra es de la misma variante que el modelo (reductora, tensión de la bobina, versión de la placa).
- Si dos fuentes no coinciden, va la prudente y la otra se anota en `discrepancias`.
- El orden físico de los pines sale de la placa que se modela, no del chip ni de una placa parecida.
- No te registres ni inicies sesión en ninguna web, no pases datos personales y no ejecutes nada descargado.
