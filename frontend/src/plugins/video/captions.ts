/** Rótulos del video, con los colores y la letra de la interfaz. Se dibujan en píxeles del video. */
import type { Caption } from "./script";

type G = CanvasRenderingContext2D | OffscreenCanvasRenderingContext2D;
export interface Ink { text: string; muted: string; surface: string; track: string; accent: string; font: string }

/** Los colores del tema que se está viendo, ya resueltos: el lienzo no entiende `light-dark()`. */
export function ink(): Ink {
  const probe = document.createElement("span");
  document.body.append(probe);
  const color = (name: string) => { probe.style.color = `var(${name})`; return getComputedStyle(probe).color; };
  const out = { text: color("--text"), muted: color("--text-muted"), surface: color("--surface"), track: color("--border"), accent: color("--accent"), font: getComputedStyle(document.body).fontFamily };
  probe.remove();
  return out;
}

/** Parte un texto en las líneas que quepan; lo que sobra se corta con puntos suspensivos. */
export function wrap(measure: (s: string) => number, text: string, width: number, lines: number): string[] {
  const out: string[] = [];
  let line = "";
  for (const word of text.split(/\s+/)) {
    const next = line ? `${line} ${word}` : word;
    if (!line || measure(next) <= width) line = next;
    else { out.push(line); line = word; }
  }
  out.push(line);
  const kept = out.slice(0, lines);
  return kept.map((l, i) => {
    const cut = i === kept.length - 1 && out.length > lines;
    if (!cut && measure(l) <= width) return l;
    let s = l;
    while (s && measure(`${s}…`) > width) s = s.slice(0, -1);
    return `${s.trimEnd()}…`;
  });
}

export function drawCaption(g: G, c: Caption, w: number, h: number, ink: Ink) {
  const u = (Math.min(w, h) / 720) * (h > w ? 1.25 : 1), pad = 20 * u, edge = 36 * u, room = Math.min(w - 2 * edge, 760 * u) - 2 * pad;
  const font = (size: number, weight: number) => { g.font = `${weight} ${size * u}px ${ink.font}`; };
  const fit = (s: string, size: number, weight: number, width: number, lines = 1) => { font(size, weight); return wrap((x) => g.measureText(x).width, s, width, lines); };
  const write = (s: string, x: number, y: number, size: number, weight: number, color: string, align: "left" | "right" = "left") => { font(size, weight); g.fillStyle = color; g.textAlign = align; g.fillText(s, x, y); };
  const bar = (x: number, y: number, width: number, share: number, size = 6) => {
    g.fillStyle = ink.track; g.beginPath(); g.roundRect(x, y, width, size * u, (size * u) / 2); g.fill();
    if (share > 0.01) { g.fillStyle = ink.accent; g.beginPath(); g.roundRect(x, y, width * Math.min(share, 1), size * u, (size * u) / 2); g.fill(); }
  };
  const card = (x: number, y: number, width: number, height: number) => {
    g.save();
    g.shadowColor = "rgba(10,14,18,.28)"; g.shadowBlur = 18 * u; g.shadowOffsetY = 3 * u;
    g.globalAlpha *= 0.94;
    g.fillStyle = ink.surface; g.beginPath(); g.roundRect(x, y, width, height, 11 * u); g.fill();
    g.restore();
  };
  g.save();
  g.globalAlpha = Math.min(Math.max(c.alpha, 0), 1);
  g.textBaseline = "alphabetic";
  if (c.type === "title" || c.type === "label") {
    const [big, small] = c.type === "title" ? [42, 23] : [27, 20], name = c.type === "title" ? c.title : c.text, line = c.line ? fit(c.line, small, 500, room) : [], head = fit(name, big, 700, room, 2);
    font(small, 500);
    const wide = Math.max(...line.map((x) => g.measureText(x).width), 0);
    font(big, 700);
    const width = Math.max(wide, ...head.map((x) => g.measureText(x).width)) + 2 * pad, height = (head.length * big * 1.15 + (line.length ? small * 1.5 : 0)) * u + 1.7 * pad, top = h - edge - height;
    card(edge, top, width, height);
    head.forEach((x, i) => write(x, edge + pad, top + pad * 0.85 + big * u * (0.9 + i * 1.15), big, 700, ink.text));
    line.forEach((x) => write(x, edge + pad, top + height - pad * 1.05, small, 500, ink.muted));
  } else if (c.type === "step") {
    const count = `${c.index}/${c.count}`;
    font(26, 700);
    const lead = g.measureText(`${c.count}/${c.count}`).width + 18 * u, text = fit(c.title, 24, 600, room - lead, 2), height = text.length * 30 * u + 2 * pad, top = h - edge - 20 * u - height;
    font(24, 600);
    card(edge, top, Math.max(...text.map((x) => g.measureText(x).width)) + lead + 2 * pad, height);
    write(count, edge + pad, top + pad + 22 * u, 26, 700, ink.accent);
    text.forEach((x, i) => write(x, edge + pad + lead, top + pad + (21 + i * 30) * u, 24, 600, ink.text));
    bar(edge, h - edge, w - 2 * edge, c.done);
  } else {
    const width = Math.min(room, 440 * u), head = fit(c.title, 24, 700, width, 2), line = fit(c.line, 18, 500, width, 2), row = 46 * u;
    const height = head.length * 29 * u + line.length * 24 * u + c.rows.length * row + 2 * pad - 4 * u;
    card(edge, edge, width + 2 * pad, height);
    let y = edge + pad;
    head.forEach((x) => { write(x, edge + pad, y + 21 * u, 24, 700, ink.text); y += 29 * u; });
    line.forEach((x) => { write(x, edge + pad, y + 17 * u, 18, 500, ink.muted); y += 24 * u; });
    for (const r of c.rows) {
      font(19, 600);
      const value = g.measureText(r.value).width;
      write(fit(r.name, 19, 600, width - value - 14 * u)[0]!, edge + pad, y + 26 * u, 19, 600, ink.text);
      write(r.value, edge + pad + width, y + 26 * u, 19, 600, ink.text, "right");
      bar(edge + pad, y + 35 * u, width, r.share);
      y += row;
    }
  }
  g.restore();
}
