import { useEffect, useRef, useState } from "react";
import { t } from "../core/i18n";
import { Button } from "../ui";
import { calm } from "../ui/brand";
import { BLOCKS, easeInOut, grid, mark, moment, project, scene, SCATTER, SHAPE, shadows } from "../ui/brand/mark";
import { enter, GROW, useEntry } from "./arrival";
import "./entry.css";

const SMALL = grid(-3, 5), WIDE = grid(-24, 26), AXES = ([[[4.6, 0, 0], "#c8413b"], [[0, 4.6, 0], "#4d8f3a"], [[0, 0, 3.5], "#5f9fe6"]] as const).map(([to, color]) => {
  const [a, b] = [project([0, 0, 0]), project([...to])];
  return <line key={color} data-up={to[2] > 0 || undefined} x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} stroke={color} />;
});
/** El logo ya está pintado en index.html, en este mismo sitio: aquí solo sigue. */
const STILL = mark();

export function Entry() {
  const phase = useEntry((s) => s.phase);
  return phase === "off" ? null : <Stage />;
}

function Stage() {
  const { phase, text, late } = useEntry();
  const world = useRef<SVGGElement>(null), cubes = useRef<SVGGElement>(null), dark = useRef<SVGGElement>(null);
  const [second, setSecond] = useState(false);
  // De la espera al plano hace falta seguir la misma cuenta: los cubos se van desde donde estén.
  const since = useRef(0), grown = useRef(0);
  useEffect(() => {
    if (phase !== "wait") return;
    const id = setTimeout(() => setSecond(true), 5000);
    return () => clearTimeout(id);
  }, [phase]);
  useEffect(() => {
    if (phase !== "wait" && phase !== "grow") return;
    const now = performance.now(), still = calm();
    since.current ||= now;
    if (phase === "grow") grown.current = now;
    let id = 0;
    const draw = (at: number) => {
      const m = still ? { cubes: BLOCKS.map((b) => b.home), sweep: 1 } : moment(Math.max(0, at - since.current));
      const k = phase === "grow" && !still ? easeInOut((at - grown.current) / GROW) : 0;
      if (cubes.current) cubes.current.innerHTML = scene(m);
      if (dark.current) dark.current.innerHTML = shadows(m.cubes);
      // Al crecer se inclina hasta que sus ejes caen sobre los del editor con su cámara de partida: así no se ven dobles.
      const s = 19.5 * (1 + 1.6 * k);
      world.current?.setAttribute("transform", `matrix(${[s, -0.11 * k * s, 0, (1 - 0.1 * k) * s, 0, 18 * k].map((v) => v.toFixed(3)).join(" ")})`);
      if (!still) id = requestAnimationFrame(draw);
    };
    draw(now);
    return () => cancelAnimationFrame(id);
  }, [phase]);

  return (
    <div className="entry" data-phase={phase} style={{ "--grow": `${GROW}ms`, "--scatter": `${SCATTER}ms` } as React.CSSProperties}>
      <div className="entry-box">
        <svg viewBox="-180 -155 360 310" aria-hidden>
          <clipPath id="entry-shape"><polygon points={SHAPE} /></clipPath>
          <g ref={world} transform="scale(19.5)">
            <path className="entry-wide" d={WIDE} />
            <g className="entry-plane"><path d={SMALL} />{AXES}</g>
            <g className="entry-dark" ref={dark} />
            <g className="entry-cubes" ref={cubes} dangerouslySetInnerHTML={{ __html: STILL }} />
          </g>
        </svg>
        <p className="entry-name">Agent3D</p>
        <div className="entry-say">
          <p role="status">{phase === "wait" && (text || t(second ? "entry.idea" : "entry.place"))}</p>
          {late && <Button variant="ghost" onClick={enter}>{t("entry.enter")}</Button>}
        </div>
      </div>
    </div>
  );
}
