/** Conjuntos a medias: lo que falló, lo que espera y lo que se corta. Lo guarda el servidor (`forge/unfinished.py`) y aquí vale la misma regla. */
import { Matrix4, Quaternion, Vector3 } from "three";
import type { Part, Pose } from "../../core/contract.gen";
import { designsOf } from "../../core/designs";
import type { Store } from "../../core/store";

export interface Failure { what: string; line: number; error: string; hint?: string }
export interface Omitted { what: string; because: string }
export interface Overlap { pieces: [string, string]; volume_mm3: number; error: string; hint: string }
interface Pending { failed: Failure[]; omitted: Omitted[]; overlaps: Overlap[]; waiting: string[] }
export interface Unfinished { id: string; name: string; failed: Failure[]; omitted: Omitted[]; overlaps: (Overlap & { parts: string[] })[]; waiting: { id: string; name: string }[] }
type Kept = { sets?: Record<string, { group?: string; pending?: Pending }> } | undefined;

const matrix = (p: Pose) => new Matrix4().compose(new Vector3(...p.position), new Quaternion(...p.quat), new Vector3(1, 1, 1));
const between = (a: Pose, b: Pose) => matrix(a).invert().multiply(matrix(b));
/** Alguien separó a mano las dos piezas de un choque: ya no cuenta. Si llevan juntas, manda su sitio de partida: moverse es lo suyo. */
function apart(a: Part, b: Part, jointed: boolean, at: [Pose, Pose]) {
  const now = jointed ? between(a.home, b.home) : between(a.pose, b.pose), said = between(...at);
  return now.elements.some((v, i) => Math.abs(v - said.elements[i]!) > 1e-4);
}

export function unfinished(doc: Store["document"]): Unfinished[] {
  const sets = (doc?.ext?.forge as Kept)?.sets;
  if (!doc || !sets) return [];
  const designs = Object.entries(designsOf(doc.ext) as Record<string, { set?: string; piece?: string; at?: Pose }>), jointed = new Set(Object.values(doc.joints).flatMap((j) => [j.parent, j.child]));
  return Object.entries(sets).flatMap(([id, one]) => {
    if (!one.pending) return [];
    const mine = new Map(designs.filter(([pid, d]) => d.set === id && doc.parts[pid]).map(([pid, d]) => [d.piece!, { part: doc.parts[pid]!, at: d.at! }]));
    const overlaps = one.pending.overlaps.flatMap((x) => {
      const [a, b] = x.pieces.map((n) => mine.get(n));
      return a && b && !apart(a.part, b.part, jointed.has(a.part.id) || jointed.has(b.part.id), [a.at, b.at]) ? [{ ...x, parts: [a.part.id, b.part.id] }] : [];
    });
    const { failed, omitted, waiting } = one.pending;
    if (!failed.length && !overlaps.length) return [];
    return [{ id, name: (one.group && doc.groups[one.group]?.name) || "", failed, omitted, overlaps, waiting: waiting.flatMap((n) => (mine.has(n) ? [{ id: mine.get(n)!.part.id, name: mine.get(n)!.part.name }] : [])) }];
  });
}
