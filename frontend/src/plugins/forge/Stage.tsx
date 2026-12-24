/** En la escena: la forma que se está probando, en lugar de la pieza, y las caras del paso elegido. */
import { useEffect } from "react";
import { DoubleSide, Group, LineBasicMaterial, LineSegments, Mesh, MeshBasicMaterial } from "three";
import { withScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { themedHex, useSettledTheme } from "../motion/theme";
import { mesh, only } from "../retouch/Stage";
import { facesOf, subject, useForge } from "./state";

export function ForgeStage() {
  const { design, live, lit, saving } = useForge(), part = useStore(subject), theme = useSettledTheme(), moving = !!live, mine = design && design.part === part ? design : null;
  const geometry = useStore((s) => (part ? s.document?.parts[part]?.geometry : undefined));
  useEffect(() => {
    if (!live || !part) return;
    return withScene((scene) => {
      const node = scene.partObject(part), surface = node?.children.find((c): c is Mesh => c instanceof Mesh);
      if (!node || !surface) return;
      const lines = new LineBasicMaterial({ color: themedHex("--text"), transparent: true, opacity: 0.45 }), group = new Group();
      node.updateWorldMatrix(true, false);
      group.applyMatrix4(node.matrixWorld);
      group.add(new LineSegments(live.mesh.edges, lines));
      const off = scene.addLayer("forge.live", group);
      scene.setPartOverlay(part, { geometry: live.mesh.surface, material: Array.isArray(surface.material) ? surface.material[0]! : surface.material });
      return () => {
        off();
        // Si el visor ya puso la pieza nueva, no hay nada que devolver.
        if (scene.partObject(part) === node) scene.setPartOverlay(part, null);
        lines.dispose();
      };
    });
  }, [live, part, theme]);
  useEffect(() => {
    const ids = mine && lit && !moving && !saving ? facesOf(mine, lit) : [];
    if (!ids.length || !geometry || !part) return;
    return withScene((scene) => {
      let undo = () => {}, alive = true;
      void mesh(geometry).then((m) => {
        const node = scene.partObject(part);
        if (!alive || !m || !node) return;
        // El resto se apaga: así se distingue también en una pieza azul o ya marcada.
        const group = new Group(), others = m.faces.map((f) => f[0]).filter((id) => !ids.includes(id)), films = ([[ids, "--accent", 0.85], [others, "--surface", 0.72]] as const).map(([faces, color, opacity]) => {
          const film = new Mesh(only(m, [...faces]), new MeshBasicMaterial({ color: themedHex(color), transparent: true, opacity, side: DoubleSide, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }));
          group.add(film);
          return film;
        });
        node.updateWorldMatrix(true, false);
        group.applyMatrix4(node.matrixWorld);
        const off = scene.addLayer("forge.lit", group);
        scene.invalidate();
        undo = () => { off(); films.forEach((f) => { f.geometry.dispose(); f.material.dispose(); }); };
      });
      return () => { alive = false; undo(); };
    });
  }, [mine, lit, moving, saving, geometry, part, theme]);
  return null;
}
