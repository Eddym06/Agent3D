/** Atornillar sin haberlo grabado: la mano coge el mango, gira la muñeca, afloja los dedos, vuelve y repite. */
import { Matrix4, Quaternion, Vector3 } from "three";
import { smooth } from "../hands/motion";
import { HOLDS, lerpPosture, OPEN, seatWith, wrap } from "./grip";
import type { Motion } from "./play";
import type { Handle, Tool } from "./types";

/** Lo que gira la muñeca en cada apretón, grados. La llave fija tiene menos sitio. */
const TURN = { spin: 105, swing: 60 } as const;
/** Parte del vaivén que aprieta; el resto es volver. */
const WORK = 0.62;
const CYCLE = 1, FROM = 0.6;

export function autoMotion(tool: Tool, handle: Handle): Motion {
  const fit = { position: [0, 0, 0] as [number, number, number], rotation: [0, 0, 0] as [number, number, number] }, start = OPEN[tool.grip];
  const grip = seatWith(tool.grip, handle, tool.motion, start, 1, fit, "right"), closed = wrap(start, handle, grip, 1, HOLDS[tool.grip]).posture;
  const spins = tool.motion === "spin", turn = ((spins ? TURN.spin : TURN.swing) * Math.PI) / 180, loose = lerpPosture(closed, start, 0.45);
  const n = 40, keys: Motion["keys"] = [];
  const key = (t: number, z: number, twist: number, posture: typeof closed) => keys.push({
    t, tip: new Vector3(0, 0, z), tilt: new Quaternion(), twist, posture, carried: posture, open: 0, conf: 1, other: null,
  });
  key(0, 90, turn / 2, closed);
  for (let i = 0; i <= n; i++) {
    const u = i / n, back = u > WORK, k = back ? (u - WORK) / (1 - WORK) : u / WORK;
    // Al volver, los dedos resbalan por el mango: si no, desharían lo apretado.
    key(FROM + u * CYCLE, 0, turn * (back ? smooth(0, 1, k) - 0.5 : 0.5 - smooth(0, 1, k)), spins && back ? lerpPosture(closed, loose, Math.sin(Math.PI * k)) : closed);
  }
  key(FROM + CYCLE + 0.6, 90, turn / 2, closed);
  return {
    keys, trim: [0, FROM + CYCLE + 0.6], phases: { grasp: 0, act: FROM, release: FROM + CYCLE, back: FROM + CYCLE + 0.3, source: "auto", confidence: 1 },
    side: "right", tool, size: 1, grip, loop: [FROM, FROM + CYCLE], drive: (turn * 180) / Math.PI, peak: WORK, way: 1, zero: 0,
    work: new Matrix4(), toWork: (f) => f, upInWork: (v) => v,
  };
}
