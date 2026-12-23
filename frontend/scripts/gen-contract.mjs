// Genera src/core/contract.gen.ts desde contracts/wire.schema.json. Uso: pnpm contract
import { readFile, writeFile } from "node:fs/promises";
import { compile } from "json-schema-to-typescript";

const root = new URL("../../", import.meta.url);
const schema = JSON.parse(await readFile(new URL("contracts/wire.schema.json", root), "utf8"));
// Sin títulos en las propiedades, para no crear un alias por cada campo.
const strip = (o) => {
  if (Array.isArray(o)) return o.forEach(strip);
  if (!o || typeof o !== "object") return;
  // Pydantic describe las tuplas con prefixItems; el generador entiende la forma antigua.
  if (o.prefixItems) { o.items = o.prefixItems; delete o.prefixItems; }
  for (const [k, v] of Object.entries(o)) {
    if (k === "properties") for (const p of Object.values(v)) delete p.title;
    strip(v);
  }
};
strip(schema);
const names = Object.keys(schema.$defs);
const ts = await compile(
  { title: "Wire", type: "object", additionalProperties: false, $defs: schema.$defs,
    properties: Object.fromEntries(names.map((n) => [n, { $ref: `#/$defs/${n}` }])) },
  "Wire",
  { bannerComment: "/* Generado por `pnpm contract`. No lo edites: cambia backend/agent3d/core/models.py */", additionalProperties: false },
);
await writeFile(new URL("frontend/src/core/contract.gen.ts", root), ts.replaceAll("\r\n", "\n"));
