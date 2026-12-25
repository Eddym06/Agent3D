/** Los objetos que mueve la física, con el calzo del conjunto. */
import { CylinderGeometry, Euler, type Group, Mesh, MeshStandardMaterial, SphereGeometry, Vector3 } from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";
import type { DemoData, DemoProp } from "../demo/types";
import type { Library } from "../library";
import { grain } from "../library/wood";

const LOOKS: Record<string, () => MeshStandardMaterial> = {
  steel: () => new MeshStandardMaterial({ color: "#c9ccd0", metalness: 1, roughness: 0.16 }),
  brass: () => new MeshStandardMaterial({ color: "#c99a4b", metalness: 1, roughness: 0.28 }),
  rubber: () => new MeshStandardMaterial({ color: "#26282a", roughness: 0.86 }),
  plastic: () => new MeshStandardMaterial({ color: "#8c3b2e", roughness: 0.42 }),
};

export interface Placed { prop: DemoProp; mesh: Mesh }

export function furnish(lib: Library, wood: string, d: DemoData, group: Group, trash: { dispose(): void }[]) {
  const pale = lib.material(wood);
  const own = <T extends { dispose(): void }>(x: T) => { trash.push(x); return x; };
  const RAD = Math.PI / 180;
  let block: Mesh | null = null;
  if (d.block) {
    const [w, t, h] = d.block.size, size = new Vector3(w, t, h), oak = own(pale.clone());
    oak.color.set("#8f8b82"); oak.vertexColors = true; oak.roughness = 0.62;
    block = new Mesh(own(grain(new RoundedBoxGeometry(w, t, h, 3, Math.min(2.4, h * 0.1)), size, 7)), oak);
    block.position.set(...d.block.position);
    block.position.z += h / 2;
    block.castShadow = block.receiveShadow = true;
    group.add(block);
  }

  const props = new Map<string, Placed>(), light = own(pale.clone());
  light.vertexColors = true;
  light.color.set("#f3dcba");
  d.props.forEach((p, i) => {
    const [x, w, h] = p.size;
    let mesh = lib.model(p.model);
    if (!mesh) {
      const shape = p.model === "box" ? new RoundedBoxGeometry(x, w, h, 4, Math.min(1.6, Math.min(x, w, h) * 0.08)).translate(0, 0, h / 2)
        : p.model === "sphere" ? new SphereGeometry(x / 2, 48, 32).translate(0, 0, x / 2) : new CylinderGeometry(x / 2, x / 2, h, 56).rotateX(Math.PI / 2).translate(0, 0, h / 2);
      mesh = new Mesh(own(p.look === "wood" ? grain(shape, new Vector3(x, w, h), 11 + i * 7, 1 / 330) : shape), p.look === "wood" ? light : own((LOOKS[p.look] ?? LOOKS.steel)!()));
    }
    mesh.castShadow = mesh.receiveShadow = true;
    mesh.position.set(...p.position);
    mesh.quaternion.setFromEuler(new Euler(...(p.rotation.map((v) => v * RAD) as [number, number, number]), "ZYX"));
    mesh.userData.prop = p.id;
    group.add(mesh);
    props.set(p.id, { prop: p, mesh });
  });

  return { props, block };
}
