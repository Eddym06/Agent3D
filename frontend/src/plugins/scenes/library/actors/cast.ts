import { CanvasTexture, Group, MathUtils, Mesh, MeshBasicMaterial, PlaneGeometry, Vector3 } from "three";
import type { DemoData } from "../../demo/types";
import { gardener } from "./gardener";
import { pet } from "./pets";
import { seed } from "../seed";

const pi = Math.PI, tau = pi * 2;
const wrap = (a: number) => Math.atan2(Math.sin(a), Math.cos(a));

export function cast(group: Group, data: DemoData, onTable: boolean, trash: { dispose(): void }[]) {
  const [cx, cy] = data.center, [w, h] = data.bench;
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 96;
  const ctx = canvas.getContext("2d")!, fade = ctx.createRadialGradient(48, 48, 0, 48, 48, 48);
  fade.addColorStop(0, "#170f05b3");
  fade.addColorStop(0.52, "#170f0555");
  fade.addColorStop(1, "#170f0500");
  ctx.fillStyle = fade;
  ctx.fillRect(0, 0, 96, 96);
  const map = new CanvasTexture(canvas), ao = new MeshBasicMaterial({ map, transparent: true, depthWrite: false });
  const patch = new PlaneGeometry(1, 1);
  trash.push(map, ao, patch);
  const people = (data.actors ?? []).map((a) => {
    const person = a.model === "gardener", dog = a.model === "dog";
    const body = person ? gardener(trash) : pet(dog, trash);
    const start = new Vector3(...a.position);
    const random = seed([...a.id].reduce((n, c) => n * 17 + c.charCodeAt(0), 723));
    body.pose(0, 0, 0, a.behavior === "sit" && !person ? 1 : 0, 0, 0);
    body.group.position.copy(start);
    body.group.rotation.z = a.rotation * pi / 180;
    group.add(body.group);
    const grounding = new Mesh(patch, ao);
    grounding.scale.set(person ? 510 : 720, person ? 630 : 310, 1);
    grounding.position.z = 1.2;
    body.group.add(grounding);
    const scale = body.group.scale.x;
    const stride = person ? 1220 : scale * 272;
    return {
      ...body, a, person, start, stride, random, radius: person ? 346 : dog ? 490 : 310,
      speed: person ? 750 : dog ? 516 : 342, phase: 0, time: 0, waiting: random() * 4 + 3,
      turn: body.group.rotation.z, walk: 0, sit: a.behavior === "sit" ? 1 : 0, gaze: 0, destination: start.clone(),
    };
  });
  // Se reserva el primer plano para la pieza. Comprobar cada paso incluye los obstáculos añadidos.
  const free = (a: typeof people[number], x: number, y: number) => {
    const r = a.radius, half = onTable ? w / 2 : w / 2 - 400;
    if (Math.abs(x - cx) < half + r && y < cy + (onTable ? h * 0.62 + 3 : h * 0.5) + r) return false;
    if (people.some((b) => b !== a && Math.hypot(x - b.group.position.x, y - b.group.position.y) < r + b.radius)) return false;
    return !data.props.some((p) => Math.abs(p.position[2] - a.start.z) < 200 && Math.hypot(x - p.position[0], y - p.position[1]) < r + Math.hypot(p.size[0], p.size[1]) / 2);
  };
  const step = (dt: number, target?: Vector3) => {
    for (const p of people) {
      p.time += dt;
      const { a, random, time, group: node, destination: goal } = p;
      const pos = node.position, [x, y, rx, ry] = a.zone;
      p.waiting -= dt;
      const cycle = ((time + x * 0.003) % 19 + 19) % 19;
      const rest = a.behavior === "sit" || (a.behavior === "wander" && p.waiting > 1.05 && p.waiting < 5.5);
      p.sit = MathUtils.damp(p.sit, !p.person && rest ? 1 : 0, 6, dt);
      if (a.behavior === "wander" && p.waiting < 0 && pos.distanceTo(goal) < 3) {
        for (let i = 0; i < 12; i++) {
          const tx = x + (random() * 2 - 1) * rx, ty = y + (random() * 2 - 1) * ry;
          if (Math.hypot(tx - pos.x, ty - pos.y) > 185 && free(p, tx, ty)) {
            goal.set(tx, ty, pos.z);
            break;
          }
        }
        if (pos.distanceTo(goal) < 3) p.waiting = 2;
      }
      const distance = goal.distanceTo(pos), going = distance > 3;
      if (going) p.turn = Math.atan2(goal.y - pos.y, goal.x - pos.x);
      const delta = wrap(p.turn - node.rotation.z);
      node.rotation.z += MathUtils.clamp(delta, -dt * 2.1, dt * 2.1);
      const moving = going && Math.abs(delta) < 0.12;
      p.walk = MathUtils.damp(p.walk, moving ? Math.min(1, Math.sqrt(distance / 80)) : 0, 9, dt);
      if (moving) {
        const travel = Math.min(distance, p.speed * dt * p.walk), next = pos.clone().lerp(goal, travel / distance);
        if (free(p, next.x, next.y)) {
          pos.copy(next);
          p.phase += tau * travel / p.stride;
        } else goal.copy(pos);
        if (pos.distanceTo(goal) < 3) {
          p.waiting = 7 + random() * 7;
          p.turn = a.rotation * pi / 180;
        }
      }
      const gaze = target ? wrap(Math.atan2(target.y - pos.y, target.x - pos.x) - node.rotation.z) : 0.36 * Math.sin(time * 0.65);
      p.gaze = MathUtils.damp(p.gaze, MathUtils.clamp(gaze, -0.69, 0.69), 4.1, dt);
      const gesture = MathUtils.smoothstep(cycle, 1, 2.2) * (1 - MathUtils.smoothstep(cycle, 4, 5.2)) * (1 - p.walk);
      p.pose(time, p.phase, p.walk, p.sit, p.gaze, gesture);
    }
  };
  return people.length ? step : undefined;
}
