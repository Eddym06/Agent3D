/** Al soltar un STL o 3MF: qué unidad tiene, cuánto mide y qué defectos trae, antes de importarlo. */
import { create } from "zustand";
import { call, CommandError, runJob, upload } from "../../core/api";
import { num, t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button, Dialog, Field, Segmented, Switch } from "../../ui";

type Unit = "mm" | "cm" | "m" | "in" | "um";
const MM: Record<Unit, number> = { mm: 1, cm: 10, m: 1000, in: 25.4, um: 0.001 };
interface Info {
  size: number[]; file_unit: Unit | null; suggested: Unit; sure: boolean; triangles: number;
  files: { path: string; name: string; bodies: number; objects: number; triangles: number; issues: string[] }[];
}
export const useMesh = create<{ info: Info | null; unit: Unit | null; split: boolean; fresh: boolean; reading: boolean }>(() => ({ info: null, unit: null, split: false, fresh: false, reading: false }));
const set = useMesh.setState;

export async function openMeshes(files: File[]) {
  set({ reading: true, info: null });
  try {
    await inspectMeshes(await Promise.all(files.map(upload)));
  } catch (e) {
    if (!(e instanceof CommandError)) useStore.getState().toast({ kind: "error", message: t("core.uploadFailed") });
  } finally {
    set({ reading: false });
  }
}

export async function inspectMeshes(paths: string[]) {
  set({ reading: true, info: null });
  try {
    const { result } = await call<Info>("import.mesh_info", { paths });
    // Si el tamaño encaja con varias unidades no se elige ninguna: que lo diga la persona.
    set({ info: result, unit: result.sure ? result.suggested : null, split: false, fresh: false });
  } catch (e) {
    if (!(e instanceof CommandError)) throw e;
  } finally {
    set({ reading: false });
  }
}

/** Una referencia de tamaño que cualquiera reconoce: los números con la unidad cambiada también parecen razonables. */
export function likeness(mm: number): string {
  return t(`tree.mesh.like.${mm < 6 ? "grain" : mm < 35 ? "coin" : mm < 200 ? "hand" : mm < 600 ? "box" : mm < 2500 ? "table" : "house"}`);
}

export function MeshImport() {
  const { info, unit, split, fresh, reading } = useMesh();
  const parts = useStore((s) => Object.keys(s.document?.parts ?? {}).length), dirty = useStore((s) => s.dirty);
  const close = () => set({ info: null });
  const size = info && unit ? info.size.map((v) => v * MM[unit]) : null, most = size ? Math.max(...size) : 0;
  const loose = info ? info.files.reduce((a, f) => a + f.bodies - f.objects, 0) : 0, bodies = info?.files.reduce((a, f) => a + f.bodies, 0) ?? 0;
  const issues = info?.files.flatMap((f) => f.issues) ?? [];
  const lose = fresh && dirty;
  const go = () => {
    const paths = info!.files.map((f) => f.path);
    close();
    void runJob<{ part_ids: string[] }>("import.mesh", { paths, unit, split, mode: fresh ? "replace" : "merge", discard: lose }).then((r) => { setTimeout(() => void getScene()?.fit(fresh ? undefined : r.part_ids), 150); }, () => undefined);
  };
  const units: Unit[] = ["mm", "cm", "m", "in", ...(info?.suggested === "um" ? ["um" as const] : [])];
  return (
    <Dialog open={info !== null || reading} onClose={close} title={reading ? t("tree.mesh.reading") : info ? (info.files.length > 1 ? t("tree.mesh.titleMany", { n: info.files.length }) : t("tree.mesh.title", { name: info.files[0]!.name })) : ""} actions={<>
      <Button onClick={close}>{t("ui.cancel")}</Button>
      <Button variant={lose ? "danger" : "primary"} disabled={!unit || !info || reading} onClick={go}>{t(lose ? "tree.mesh.goLose" : "tree.mesh.go")}</Button>
    </>}>
      {reading && <p className="muted" role="status">{t("tree.mesh.readingHint")}</p>}
      {info && !reading && (
        <div className="mesh-import">
          <p>{info.file_unit ? t("tree.mesh.saysUnit") : info.sure ? t("tree.mesh.guess", { unit: t(`tree.mesh.unit.${info.suggested}`) }) : t("tree.mesh.unsure")}</p>
          <Segmented<Unit> label={t("tree.mesh.which")} value={unit as Unit} onChange={(u) => set({ unit: u })} options={units.map((u) => ({ value: u, label: t(`tree.mesh.unit.${u}`) }))} />
          <p className="mesh-size" aria-live="polite">
            {size ? <><strong className="mono">{size.map((v) => num(v, most < 10 ? 2 : most < 1000 ? 1 : 0)).join(" × ")}</strong> mm<small>{likeness(most)}</small></>
              : <span className="muted">{t("tree.mesh.choose")}</span>}
          </p>
          {loose > 0 && <Field label={t("tree.mesh.split", { n: bodies })} hint={t("tree.mesh.splitHint")}>{(id) => <Switch id={id} checked={split} onChange={(v) => set({ split: v })} />}</Field>}
          {parts > 0 && <Field label={t("tree.mesh.where")}>{() => (
            <Segmented label={t("tree.mesh.where")} value={fresh ? "new" : "here"} onChange={(v) => set({ fresh: v === "new" })} options={[{ value: "here", label: t("tree.mesh.here") }, { value: "new", label: t("tree.mesh.new") }]} />
          )}</Field>}
          {lose && <p className="prop-warn">{t("tree.mesh.lose")}</p>}
          {issues.length > 0 && <ul className="tree-notices">{issues.map((x, i) => <li key={i}>{x}</li>)}</ul>}
          <p className="muted mesh-foot">{t("tree.mesh.foot", { n: num(info.triangles, 0) })}</p>
        </div>
      )}
    </Dialog>
  );
}
