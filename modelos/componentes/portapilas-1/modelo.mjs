// componentes/portapilas-1/modelo.mjs
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { construirPortapilas } from "./comun.mjs";

await construirPortapilas(dirname(fileURLToPath(import.meta.url)));
