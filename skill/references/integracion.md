# Integración

## Arrancar
El usuario abre Agent3D (`agent3d serve`, puerto 8100). Sin eso no hay herramientas: el puente MCP responde `offline`. Con el navegador abierto, el usuario ve en vivo lo que haces.

## Llamar por API
```http
POST /api/x/agent/call
{"name": "view", "arguments": {"do": "select", "parts": ["p_base"]}, "wait": 45}
```
Siempre responde 200 con:
```json
{"ok": true, "result": {}, "images": [{"mime": "image/png", "data": "<base64>"}]}
{"ok": true, "result": null, "job": {"id": "job_…", "progress": 0.4}, "note": "Sigue en curso…"}
{"ok": false, "error": {"code": "part_not_found", "message": "…", "hint": "…", "details": {}}, "images": []}
```
`wait` (0 a 120) son los segundos que espera un cálculo antes de devolverte el trabajo. Sigue con `jobs(do="wait")`, que contesta con esta misma forma.

- **Imágenes:** llegan en PNG, o en JPEG si pesan mucho (mira `mime`); entrégalas al modelo como contenido de imagen. Si tu API no las admite en el resultado de herramienta, ponlas en un mensaje de usuario justo después.
- **Permisos:** quita `confirmed` de los argumentos que produzca el modelo. Ante `confirmation_required`, pregunta a la persona y repite tú con `confirmed: true`.
- **Orden:** ejecuta en serie las herramientas que modifican; las consultas pueden ir en paralelo.
- **Resultados grandes:** una respuesta enorme llega resumida, con `ok: true` y en `shortened` lo que se quitó («pieces: sin steps»). La acción se hizo: no la repitas. Si necesitas lo que falta, pide menos cosas a la vez.

Ejemplo completo sin dependencias: `examples/api/agente_minimo.py`. Le da al modelo esta skill como instrucciones y una herramienta para leer las guías.

## MCP
- HTTP: `http://127.0.0.1:8100/mcp/`
- stdio: `agent3d mcp`, que se conecta al Agent3D abierto (`--url` para otro).

## Archivos
`POST /api/files` (multipart, campo `file`) sube un STEP, JSON o .a3d y devuelve su `path`. Lo exportado se descarga en `GET /api/files/<nombre>`. Solo se leen rutas de la carpeta de Agent3D y las de `AGENT3D_ROOTS`.
