/** Datos de lo seleccionado. Sin selección, resumen del conjunto: el panel nunca desaparece ni da saltos. */
import { ArrowCounterClockwise, ArrowLineDown, CornersOut, EyeSlash, FolderSimplePlus, Selection as SelectionIcon, Trash } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { run } from "../../core/api";
import type { FaceRef, Part } from "../../core/contract.gen";
import { num, t } from "../../core/i18n";
import { getScene } from "../../core/scene";
import { type Doc, useStore } from "../../core/store";
import { Button, Field, IconButton, NumberInput } from "../../ui";
import { select } from "../viewer/state";
import { between, boxSize, common, densityOf, totals } from "./rows";
import { deleteParts, drop, groupParts, hideParts, isolateParts, showAll } from "./state";

const FALLBACK = "#9aa3ab";
const Data = ({ label, children }: { label: string; children: ReactNode }) => <div className="prop"><dt>{label}</dt><dd>{children}</dd></div>;
const Unit = ({ value, unit, digits = 2 }: { value: number; unit: string; digits?: number }) => <><span className="mono">{num(value, digits)}</span> <small>{unit}</small></>;

const Mass = ({ kg }: { kg: number }) => (kg < 1 ? <Unit value={kg * 1000} unit="g" digits={kg < 0.01 ? 2 : 1} /> : <Unit value={kg} unit="kg" />);
const Volume = ({ mm3 }: { mm3: number }) => (mm3 < 1000 ? <Unit value={mm3} unit="mm³" digits={1} /> : <Unit value={mm3 / 1000} unit="cm³" digits={mm3 < 1e5 ? 2 : 1} />);
const Area = ({ mm2 }: { mm2: number }) => (mm2 < 1000 ? <Unit value={mm2} unit="mm²" digits={1} /> : <Unit value={mm2 / 100} unit="cm²" digits={1} />);
const Size = ({ v }: { v: readonly number[] }) => <><span className="mono">{v.map((x) => num(x, Math.max(...v) < 10 ? 2 : 1)).join(" × ")}</span> <small>mm</small></>;

/** Caja real de varias piezas; se conserva la anterior mientras llega la nueva para que no parpadee. */
function useSize(doc: Doc, ids: string[], skip: boolean): number[] | null {
  const [size, setSize] = useState<number[] | null>(null);
  const key = skip ? "" : ids.join();
  useEffect(() => {
    if (skip) return;
    let live = true;
    const timer = setTimeout(() => void run<{ total: { size: number[] } }>("parts.inspect", { parts: ids }, { quiet: true }).then((r) => { if (live && r) setSize(r.total.size); }), 60);
    return () => { live = false; clearTimeout(timer); };
  }, [key, doc.parts, doc.geometries]);
  return size;
}

function ColorField({ id, color, own, onCommit }: { id: string; color: string | undefined; own: boolean; onCommit: (c: string | null) => void }) {
  const input = useRef<HTMLInputElement>(null);
  const commit = useRef(onCommit);
  commit.current = onCommit;
  // `change` nativo: un solo cambio al cerrar el selector, no uno por cada movimiento.
  useEffect(() => {
    const el = input.current!;
    const done = () => commit.current(el.value);
    el.addEventListener("change", done);
    return () => el.removeEventListener("change", done);
  }, []);
  useEffect(() => { if (input.current) input.current.value = color ?? FALLBACK; }, [color]);
  return (
    <span className="prop-color">
      <input id={id} ref={input} type="color" defaultValue={color ?? FALLBACK} />
      <span className="mono">{color ?? t("tree.mixed")}</span>
      {own && <IconButton icon={ArrowCounterClockwise} label={t("tree.materialColor")} onClick={() => onCommit(null)} />}
    </span>
  );
}

function Appearance({ doc, parts }: { doc: Doc; parts: Part[] }) {
  const ids = parts.map((p) => p.id);
  const material = common(parts.map((p) => p.material));
  const materials = Object.values(doc.materials).toSorted((a, b) => a.name.localeCompare(b.name));
  const color = common(parts.map((p) => p.color ?? doc.materials[p.material ?? ""]?.color ?? FALLBACK));
  const density = common(parts.map((p) => densityOf(p, doc.materials)));
  return (
    <>
      <Field label={t("tree.material")}>{(id) => (
        <select id={id} className="ui-input" data-tip={material ? doc.materials[material]?.name : undefined} value={material === undefined ? "?" : material ?? ""} onChange={(e) => void run("parts.set_material", { parts: ids, material: e.target.value || null })}>
          {material === undefined && <option value="?" disabled>{t("tree.mixed")}</option>}
          <option value="">{t("tree.noMaterial")}</option>
          {materials.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
        </select>
      )}</Field>
      <Field label={t("tree.color")}>{(id) => (
        <ColorField id={id} color={color} own={parts.some((p) => p.color !== null && p.material !== null)} onCommit={(c) => void run("parts.set_color", { parts: ids, color: c })} />
      )}</Field>
      {density !== undefined && (density !== null || material !== null) && (
        <Field label={t("tree.density")} hint={t("tree.densityHint")}>{(id) => (
          <span className="prop-color">
            <NumberInput id={id} value={density ?? 0} unit="kg/m³" min={1} max={30000} step={10} digits={0} onCommit={(v) => void run("parts.set_density", { parts: ids, density: v })} />
            {parts.some((p) => p.density !== null) && <IconButton icon={ArrowCounterClockwise} label={t("tree.materialDensity")} onClick={() => void run("parts.set_density", { parts: ids, density: null })} />}
          </span>
        )}</Field>
      )}
    </>
  );
}

function NameField({ part }: { part: Part }) {
  const [draft, setDraft] = useState<string | null>(null);
  const commit = () => {
    const name = draft?.trim();
    if (name && name !== part.name) void run("parts.rename", { part: part.id, name });
    setDraft(null);
  };
  return <input name="part-name" className="ui-input prop-name" aria-label={t("tree.name")} value={draft ?? part.name} maxLength={120} spellCheck={false}
    onChange={(e) => setDraft(e.target.value)} onBlur={commit}
    onKeyDown={(e) => { if (e.key === "Enter") e.currentTarget.blur(); if (e.key === "Escape") { e.stopPropagation(); setDraft(null); } }} />;
}

/** Posar mueve las piezas: solo tiene sentido donde se colocan. */
const usePlacing = () => useStore((s) => s.session?.mode === "assemble");

function Actions({ ids }: { ids: string[] }) {
  const placing = usePlacing();
  return (
    <div className="prop-actions">
      <IconButton icon={CornersOut} label={t("tree.focus")} keys="F" onClick={() => void getScene()?.fit(ids)} />
      <IconButton icon={SelectionIcon} label={t("tree.isolate")} keys="I" onClick={() => isolateParts(ids)} />
      <IconButton icon={EyeSlash} label={t("tree.hide")} keys="H" onClick={() => hideParts(ids)} />
      {placing && <IconButton icon={ArrowLineDown} label={t("tree.drop")} onClick={() => drop(ids)} />}
      <IconButton icon={FolderSimplePlus} label={t("tree.group")} onClick={() => void groupParts(ids)} />
      <span style={{ flex: 1 }} />
      <IconButton icon={Trash} label={t("tree.delete")} keys={t("tree.deleteKey")} onClick={() => void deleteParts(ids)} />
    </div>
  );
}

function PartsInfo({ doc, ids }: { doc: Doc; ids: string[] }) {
  const parts = ids.map((id) => doc.parts[id]!);
  const one = parts.length === 1 ? parts[0]! : null;
  const sum = totals(doc, ids);
  const size = useSize(doc, ids, one !== null);
  const shown = one ? boxSize(doc.geometries[one.geometry]!) : size;
  return (
    <>
      {one ? <NameField key={one.id} part={one} /> : <p className="prop-title">{t("tree.selected", { n: ids.length })}</p>}
      <Actions ids={ids} />
      <Appearance doc={doc} parts={parts} />
      <dl className="props">
        <Data label={t("tree.mass")}>{sum.mass === null ? <span className="muted">{t("tree.needsMaterial")}</span> : <Mass kg={sum.mass} />}</Data>
        {sum.missing > 0 && sum.mass !== null && <p className="prop-warn">{t("tree.missing", { n: sum.missing })}</p>}
        <Data label={t("tree.size")}>{shown && <Size v={shown} />}</Data>
        <Data label={t("tree.volume")}>{sum.volume ? <Volume mm3={sum.volume} /> : <span className="muted">{t("tree.noSolid")}</span>}</Data>
        <Data label={t("tree.area")}><Area mm2={sum.area} /></Data>
        {one && doc.geometries[one.geometry]!.source === "mesh" && <Data label={t("tree.source")}><span data-tip={t("tree.fromMeshHint")}>{t("tree.fromMesh")}</span></Data>}
      </dl>
      {one && doc.geometries[one.geometry]!.issues!.length > 0 && <ul className="tree-notices">{doc.geometries[one.geometry]!.issues!.map((x) => <li key={x}>{x}</li>)}</ul>}
    </>
  );
}

function FacesInfo({ doc, faces }: { doc: Doc; faces: FaceRef[] }) {
  const list = faces.flatMap((f) => {
    const part = doc.parts[f.part], face = part && doc.geometries[part.geometry]?.faces.find((x) => x.id === f.face);
    return part && face ? [{ part, face }] : [];
  });
  const first = list[0];
  if (!first) return null;
  const relation = list.length === 2 ? between(first, list[1]!) : null;
  if (list.length > 1) {
    return (
      <>
        <p className="prop-title">{t("tree.selectedFaces", { n: list.length })}</p>
        <dl className="props">
          {relation && <Data label={t(`tree.rel.${relation.kind}`)}><Unit value={relation.value} unit={relation.kind === "angle" ? "°" : "mm"} digits={3} /></Data>}
          <Data label={t("tree.areaTotal")}><Area mm2={list.reduce((a, x) => a + x.face.area, 0)} /></Data>
        </dl>
        <ul className="prop-faces">{list.slice(0, 12).map(({ part, face }) => (
          <li key={`${part.id}/${face.id}`}><span>{part.name}</span><small>{t(`tree.face.${face.kind}`)}{face.radius ? ` · Ø ${num(face.radius * 2)} mm` : ""}</small></li>
        ))}</ul>
      </>
    );
  }
  const { part, face } = first;
  return (
    <>
      <p className="prop-title">{t(`tree.face.${face.kind}`)}</p>
      <dl className="props">
        <Data label={t("tree.part")}><button type="button" className="prop-link" onClick={() => select([part.id])}>{part.name}</button></Data>
        {face.radius !== null && <>
          <Data label={t("tree.diameter")}><Unit value={face.radius * 2} unit="mm" digits={3} /></Data>
          <Data label={t("tree.radius")}><Unit value={face.radius} unit="mm" digits={3} /></Data>
        </>}
        <Data label={t("tree.area")}><Area mm2={face.area} /></Data>
        <Data label={t("tree.center")}><Coords v={getScene()?.anchor(part.id, face.id) ?? face.center} /></Data>
      </dl>
      <p className="muted prop-hint">{t("tree.faceHint")}</p>
    </>
  );
}

const Coords = ({ v }: { v: readonly number[] }) => <><span className="mono">{v.map((x) => num(x, 1)).join("\u00a0\u00a0")}</span> <small>mm</small></>;

function Overview({ doc }: { doc: Doc }) {
  const ids = Object.keys(doc.parts);
  const sum = totals(doc, ids), placing = usePlacing();
  const size = useSize(doc, ids, false);
  const hidden = Object.values(doc.parts).filter((p) => !p.visible).length;
  const without = Object.values(doc.parts).filter((p) => !p.material).map((p) => p.id);
  return (
    <>
      <dl className="props">
        <Data label={t("tree.parts")}><span className="mono">{ids.length}</span></Data>
        <Data label={t("tree.mass")}>{sum.mass === null ? <span className="muted">{t("tree.needsMaterial")}</span> : <Mass kg={sum.mass} />}</Data>
        <Data label={t("tree.size")}>{size && <Size v={size} />}</Data>
        <Data label={t("tree.volume")}><Volume mm3={sum.volume} /></Data>
      </dl>
      {without.length > 0 && <button type="button" className="prop-warn prop-link" onClick={() => select(without)}>{t("tree.withoutMaterial", { n: without.length })}</button>}
      <div className="prop-buttons">
        {placing && <Button icon={ArrowLineDown} data-tip={t("tree.dropHint")} onClick={() => drop([])}>{t("tree.drop")}</Button>}
        {hidden > 0 && <Button variant="ghost" onClick={showAll}>{t("tree.showHidden", { n: hidden })}</Button>}
      </div>
    </>
  );
}

export function Properties() {
  const doc = useStore((s) => s.document);
  const selection = useStore((s) => s.session?.selection);
  if (!doc) return null;
  const parts = (selection?.parts ?? []).filter((id) => doc.parts[id]);
  if (selection?.faces.length) return <FacesInfo doc={doc} faces={selection.faces} />;
  return parts.length ? <PartsInfo doc={doc} ids={parts} /> : <Overview doc={doc} />;
}
