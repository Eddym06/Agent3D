/** Cubo de orientación: dice desde dónde miras y lleva a las vistas estándar. */
import { t } from "../../core/i18n";
import type { ViewCamera, ViewName } from "./cameras";
import { mounted } from "./state";

/** Ejes locales de cada cara (derecha, abajo, hacia fuera) en coordenadas del mundo. */
const FACES: { view: ViewName; right: number[]; down: number[]; out: number[] }[] = [
  { view: "front", right: [1, 0, 0], down: [0, 0, -1], out: [0, -1, 0] },
  { view: "back", right: [-1, 0, 0], down: [0, 0, -1], out: [0, 1, 0] },
  { view: "right", right: [0, 1, 0], down: [0, 0, -1], out: [1, 0, 0] },
  { view: "left", right: [0, -1, 0], down: [0, 0, -1], out: [-1, 0, 0] },
  { view: "top", right: [1, 0, 0], down: [0, -1, 0], out: [0, 0, 1] },
  { view: "bottom", right: [1, 0, 0], down: [0, 1, 0], out: [0, 0, -1] },
];
const HALF = 23;
const parts: { cube: HTMLElement | null; step: HTMLElement | null } = { cube: null, step: null };

/** El visor lo llama en cada fotograma: se escribe directamente en el DOM, sin pasar por React. */
export function showView(camera: ViewCamera, step: number) {
  if (parts.cube) {
    const m = camera.matrixWorldInverse.elements.map((v) => +v.toFixed(5));
    // CSS tiene la Y hacia abajo: se invierte la segunda fila de la rotación de la cámara.
    parts.cube.style.transform = `matrix3d(${m[0]},${-m[1]!},${m[2]},0,${m[4]},${-m[5]!},${m[6]},0,${m[8]},${-m[9]!},${m[10]},0,0,0,0,1)`;
  }
  const label = step >= 1000 ? `${step / 1000} m` : `${+step.toPrecision(1)} mm`;
  if (parts.step && parts.step.textContent !== label) parts.step.textContent = label;
}

const refresh = () => mounted.stage?.invalidate();

export function Cube() {
  return (
    <div className="viewer-cube">
      <div className="viewer-cube-box" aria-hidden>
        <div className="viewer-cube-body" ref={(el) => { parts.cube = el; refresh(); }}>
          {FACES.map(({ view, right, down, out }) => (
            <button key={view} type="button" tabIndex={-1} onClick={() => void mounted.stage?.view(view)}
              style={{ transform: `matrix3d(${[...right, 0, ...down, 0, ...out, 0, ...out.map((v) => v * HALF), 1].join()})` }}>
              {t(`viewer.cube.${view}`)}
            </button>
          ))}
        </div>
      </div>
      <span className="viewer-scale" data-tip={t("viewer.gridStep")}><i aria-hidden /><span className="mono" ref={(el) => { parts.step = el; refresh(); }} /></span>
    </div>
  );
}
