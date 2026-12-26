// Circuito tipo placa: N nudos, ~1,5 ramas por nudo, matriz simétrica. Orden de grado mínimo, LDL' una vez; compara volver a factorizar y resolver, en bucle y desenrollado.
const rnd = (() => { let s = 7; return () => (s = (s * 16807) % 2147483647) / 2147483647; })();
function net(N) { const e = []; for (let i = 1; i < N; i++) e.push([i, Math.max(0, i - 1 - Math.floor(rnd() * 6)), 0.01 + rnd()]); for (let i = 0; i < N / 2; i++) { const a = Math.floor(rnd() * N), b = Math.min(N - 1, a + 1 + Math.floor(rnd() * 12)); if (a !== b) e.push([a, b, 0.01 + rnd()]); } return e; }
function plan(N, e) { const adj = Array.from({ length: N }, () => new Set()); e.forEach(([a, b]) => { adj[a].add(b); adj[b].add(a); }); const left = new Set(adj.keys()), order = [], cols = []; while (left.size) { let best = -1, d = 1e9; for (const i of left) if (adj[i].size < d) { d = adj[i].size; best = i; } const n = [...adj[best]]; order.push(best); cols.push(n); left.delete(best); for (const a of n) { adj[a].delete(best); for (const b of n) if (a !== b) adj[a].add(b); } } return { order, cols }; }
function gen(N, e) {
  const { order, cols } = plan(N, e), pos = new Map(), id = (i, j) => { const k = i < j ? i * N + j : j * N + i; if (!pos.has(k)) pos.set(k, pos.size); return pos.get(k); };
  for (let i = 0; i < N; i++) id(i, i); const f = [], s = [], back = [];
  order.forEach((p, k) => { const d = id(p, p); let q = `d=1/L[${d}];L[${d}]=d;`; for (const a of cols[k]) for (const b of cols[k]) if (a <= b) q += (`L[${id(a, b)}]-=L[${id(p, a)}]*L[${id(p, b)}]*d;`); f.push(q); let u = `t=x[${p}]*L[${d}];`; for (const a of cols[k]) u += `x[${a}]-=L[${id(p, a)}]*t;`; s.push(u); });
  for (let k = N - 1; k >= 0; k--) { const p = order[k]; back.push(`x[${p}]=(x[${p}]${cols[k].map((a) => `-L[${id(p, a)}]*x[${a}]`).join("")})*L[${id(p, p)}];`); }
  const cut = (lines, head) => { const fs = []; for (let i = 0; i < lines.length; i += 60) fs.push(new Function("L", "x", `let ${head};` + lines.slice(i, i + 60).join(""))); return (L, x) => { for (const g of fs) g(L, x); }; };
  const A = new Float64Array(pos.size); for (let i = 0; i < N; i++) A[id(i, i)] += 0.02; for (const [a, b, g] of e) { A[id(a, a)] += g; A[id(b, b)] += g; A[id(a, b)] -= g; }
  return { A, factor: cut(f, "d"), solve: cut([...s, ...back], "t"), ops: f.length };
}
for (const N of [40, 200, 1000, 2000]) {
  const e = net(N), t0 = performance.now(), c = gen(N, e), made = performance.now() - t0, L = new Float64Array(c.A), x = new Float64Array(N), b = Float64Array.from({ length: N }, () => rnd());
  const time = (fn, ms) => { const w = performance.now(); while (performance.now() - w < ms) fn(); let n = 0; const t = performance.now(); while (performance.now() - t < ms) { fn(); n++; } return ((performance.now() - t) / n) * 1000; };
  L.set(c.A); c.factor(L); x.set(b); c.solve(L, x); let err = 0; const r = new Float64Array(N); for (let i = 0; i < N; i++) r[i] = 0.02 * x[i] - b[i]; for (const [p, q, g] of e) { r[p] += g * (x[p] - x[q]); r[q] += g * (x[q] - x[p]); } for (const v of r) err = Math.max(err, Math.abs(v));
  const s = time(() => { x.set(b); c.solve(L, x); }, 800), f = time(() => { L.set(c.A); c.factor(L); }, 800);
  console.log(`${N} nudos: preparar ${made.toFixed(0)} ms; resolver ${s.toFixed(2)} µs; rehacer matriz ${f.toFixed(2)} µs; error ${err.toExponential(1)}; con paso de 10 µs y 2 vueltas de Newton: ${(10 / (2 * (s + f))).toFixed(2)}x tiempo real; solo resolver: ${(10 / s).toFixed(1)}x`);
}
