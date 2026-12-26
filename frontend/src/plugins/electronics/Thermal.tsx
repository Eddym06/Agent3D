/** Lo que acompaña a la cámara térmica: la escala y el nombre de las piezas más calientes, puesto sobre ellas. */
import { X } from "@phosphor-icons/react";
import { useEffect, useRef } from "react";
import type { Vector3 } from "three";
import { num, t } from "../../core/i18n";
import { withScene } from "../../core/scene";
import { IconButton } from "../../ui";
import { HEAT, hottest, NO_DATA, ROOM } from "./heat";
import { setThermal, useBench, useCircuit } from "./state";

const NAMED = 5;
/** Dónde está cada pieza en el mundo. Lo da el dibujo. */
export type Spot = (id: string) => Vector3 | null;

export function Thermal({ spot, top }: { spot: { current: Spot | null }; top: number }) {
  const bench = useBench(), circuit = useCircuit(), list = hottest(bench), named = list.filter((h) => h.temp >= ROOM + 5).slice(0, NAMED);
  const box = useRef<HTMLDivElement>(null);
  const some = named.length > 0;
  // Seguir la escena cuesta dibujar sin parar: solo si hay algo que nombrar
  useEffect(() => (some ? withScene((scene) => scene.onFrame(() => {
    const taken: { x: number; y: number }[] = [];
    for (const el of box.current?.querySelectorAll<HTMLElement>("[data-id]") ?? []) {
      const at = spot.current?.(el.dataset.id!), s = at && scene.project([at.x, at.y, at.z]);
      el.style.visibility = s?.visible ? "visible" : "hidden";
      if (!s?.visible) continue;
      let y = s.y;
      while (taken.some((o) => Math.abs(o.x - s.x) < 110 && Math.abs(o.y - y) < 24)) y -= 24; // Que no se tapen entre ellas
      taken.push({ x: s.x, y });
      el.style.transform = `translate(${s.x.toFixed(1)}px, ${y.toFixed(1)}px)`;
    }
  })) : undefined), [spot, some]);
  const marks = [ROOM, (ROOM + top) / 2, top];
  return (
    <>
      <div ref={box} className="elec-hots" aria-hidden>
        {named.map((h) => <span key={h.id} data-id={h.id}><b>{circuit.components[h.id]?.name || h.id}</b> {num(h.temp, 0)} °C</span>)}
      </div>
      <section className="elec-heat" aria-label={t("elec.thermal")}>
        <header><strong>{t("elec.thermal")}</strong><IconButton icon={X} size={14} label={t("elec.thermalOff")} onClick={() => setThermal(false)} /></header>
        <i style={{ background: `linear-gradient(to right, ${HEAT.join()})` }} aria-hidden />
        <ol>{marks.map((m) => <li key={m}>{num(m, 0)}{m === top && " °C"}</li>)}</ol>
        {!bench ? <p>{t("elec.thermalPower")}</p> : <p role="status">{list[0] ? t("elec.thermalMost", { name: circuit.components[list[0].id]?.name || list[0].id, n: num(list[0].temp, 0) }) : t("elec.thermalNone")}</p>}
        <p><i style={{ background: NO_DATA }} aria-hidden />{t("elec.thermalNoData")}</p>
        <p>{t("elec.thermalNote")}</p>
      </section>
    </>
  );
}
