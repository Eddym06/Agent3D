/** Los cables en el celular: siguen a sus piezas al separarlas, armarlas o moverlas, igual que en el ordenador. */
import { Group, Mesh, MeshStandardMaterial, type Object3D, Vector3 } from "three";
import type { Cable } from "../core/contract.gen";
import type { Vec3 } from "../core/scene";
import { curve } from "../plugins/cables/path";
import { Tube } from "../plugins/cables/tube";

export class Cables {
  readonly group = new Group();
  private all: { cable: Cable; tube: Tube; mesh: Mesh; drawn: string }[] = [];

  set(cables: Cable[]) {
    this.dispose();
    this.all = cables.map((cable) => {
      const tube = new Tube(), mesh = new Mesh(tube.geometry, new MeshStandardMaterial({ color: cable.color, roughness: 0.55 }));
      mesh.castShadow = mesh.receiveShadow = true;
      mesh.raycast = () => {}; // Se elige la pieza, no el cable que pasa por delante
      this.group.add(mesh);
      return { cable, tube, mesh, drawn: "" };
    });
  }

  /** `shares`: cuánto se ve de cada uno; sin él, enteros. */
  refresh(object: (id: string) => Object3D | undefined, shares?: Map<string, number>) {
    for (const c of this.all) {
      const share = shares?.get(c.cable.id) ?? 1;
      c.mesh.visible = share > 0;
      if (!share) continue;
      const spots = c.cable.points.map((p): Vec3 | null => {
        const at = new Vector3(...((p.anchor.point ?? [0, 0, 0]) as Vec3)), o = p.anchor.part ? object(p.anchor.part) : null;
        return o ? (at.applyQuaternion(o.quaternion).add(o.position).toArray() as Vec3) : p.anchor.part ? null : (at.toArray() as Vec3);
      });
      const key = spots.map((p) => p?.map((v) => v.toFixed(2)).join() ?? "x").join(";");
      if (key !== c.drawn) { c.drawn = key; const line = curve(spots); if (!line) { c.mesh.visible = false; c.drawn = ""; continue; } c.tube.write(line, c.cable.diameter / 2); }
      c.tube.show(share);
    }
  }

  dispose() { for (const c of this.all) { c.mesh.removeFromParent(); c.tube.dispose(); (c.mesh.material as MeshStandardMaterial).dispose(); } this.all = []; }
}
