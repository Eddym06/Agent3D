// Corre un circuito suelto en el motor rápido y escribe sus curvas: sirve para compararlo con ngspice y para medir la velocidad.
import { readFileSync } from "node:fs";
import { Engine, TICK } from "./solver.mjs";

const { spec, probes, duration, step, bench } = JSON.parse(readFileSync(0, "utf8"));
const read = (engine, p) => (typeof p === "number" ? engine.volts(p) : engine.amps(p.slice(2)));
const begun = performance.now();
const engine = new Engine(spec);
const prepare = performance.now() - begun, time = [], signals = probes.map(() => []);
const first = performance.now();
for (let k = 0; k * step <= duration * (1 + 1e-9); k++) {
  if (k) engine.advance(Math.round((k * step) / TICK));
  time.push(k * step);
  probes.forEach((p, i) => signals[i].push(read(engine, p)));
}
const out = { time, signals, sizes: engine.sizes, stats: { ...engine.stats }, prepare_ms: prepare, first_ms: performance.now() - first };
if (bench) { // Ya caliente: tramos de 5 ms, como los pide la física
  const start = performance.now(), from = engine.now, before = { ...engine.stats };
  while (performance.now() - start < bench * 1000) engine.advance(engine.now + Math.round(5e-3 / TICK));
  const real = (performance.now() - start) / 1000, simulated = (engine.now - from) * TICK;
  Object.assign(out, { speed: simulated / real, per_second: Object.fromEntries(Object.entries(engine.stats).map(([k, v]) => [k, Math.round((v - before[k]) / simulated)])) });
}
process.stdout.write(JSON.stringify(out));
