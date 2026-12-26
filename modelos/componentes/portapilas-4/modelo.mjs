// componentes/portapilas-4/modelo.mjs
import { dirname } from "node:path";
import { fileURLToPath } from "node:url";
import { construirPortapilas } from "../portapilas-1/comun.mjs";

await construirPortapilas(dirname(fileURLToPath(import.meta.url)));
