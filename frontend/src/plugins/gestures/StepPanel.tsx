/** En Armar: qué gesto hace la mano en el paso que se está viendo. */
import { HandPalm } from "@phosphor-icons/react";
import { useEffect, useState } from "react";
import { create } from "zustand";
import { run } from "../../core/api";
import { num, t } from "../../core/i18n";
import { type Doc, useStore } from "../../core/store";
import { Button, Draft, Field, NumberInput, Slider } from "../../ui";
import { useSteps } from "../steps/state";
import { usedIn, useStage } from "./stage";
import type { GestureRow } from "./types";

/** Sube cuando cambia la biblioteca. */
export const useLibrary = create<{ version: number }>(() => ({ version: 0 }));

export function StepPanel() {
  const d = useStore((s) => s.document) as Doc | null, index = useSteps((s) => s.index), step = d?.steps[index], version = useLibrary((s) => s.version), warnings = useStage((s) => s.warnings);
  const [rows, setRows] = useState<GestureRow[]>([]);
  const [told, setTold] = useState<{ step: string; real: number; now: number; warnings: string[] } | null>(null);
  const id = step?.id;
  useEffect(() => { if (id) void run<{ gestures: GestureRow[] }>("gestures.list", { for_step: id }, { quiet: true }).then((r) => setRows(r?.gestures ?? [])); }, [id, version]);
  if (!step) return null;
  const used = usedIn(d), own = used?.steps[step.id], inside = own && used!.library[own.gesture];
  // El que viaja en el proyecto puede no estar en la biblioteca de este PC.
  const all = own && !rows.some((r) => r.id === own.gesture) ? [...rows, { id: own.gesture, name: inside?.name ?? own.gesture }] : rows;
  const assign = async (p: { gesture: string | null; yaw?: number; repeats?: number | null }) => {
    const r = await run<{ real_seconds?: number; duration?: number; warnings?: string[] }>("gestures.assign", { step: step.id, yaw: own?.yaw ?? 0, repeats: own?.repeats ?? null, ...p });
    setTold(r?.real_seconds ? { step: step.id, real: r.real_seconds, now: r.duration ?? 0, warnings: r.warnings ?? [] } : null);
  };
  const note = told?.step === step.id && own ? told : null;
  return (
    <>
      <Field label={t("gestures.stepGesture")} wide>{(fid) => (
        <select id={fid} className="ui-input" value={own?.gesture ?? ""} onChange={(e) => void assign({ gesture: e.target.value || null })}>
          <option value="">{t("gestures.stepAuto")}</option>
          {all.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
        </select>
      )}</Field>
      {own && (
        <>
          <Field label={t("gestures.stepYaw")} wide>{() => <Slider label={t("gestures.stepYaw")} value={own.yaw ?? 0} min={-180} max={180} step={15} format={(v) => `${v}°`} onCommit={(yaw) => void assign({ gesture: own.gesture, yaw })} />}</Field>
          <Field label={t("gestures.stepRepeats")}>{(fid) => <NumberInput id={fid} value={own.repeats ?? null} empty={t("gestures.stepRepeatsAuto")} digits={0} min={0} max={200} onCommit={(v) => void assign({ gesture: own.gesture, repeats: v || null })} />}</Field>
          {note && note.now > 0 && note.real > note.now * 1.3 && <p className="muted">{t("gestures.stepTime", { real: num(note.real, 1), now: num(note.now, 1) })}</p>}
          {[...(note?.warnings ?? []), ...warnings].map((w) => <p key={w} className="steps-warn">{w}</p>)}
          <p className="muted"><Draft /> {t("gestures.stepNote")}</p>
        </>
      )}
      <Button icon={HandPalm} onClick={() => void run("gestures.open", {})}>{t("gestures.stepRecord")}</Button>
    </>
  );
}
