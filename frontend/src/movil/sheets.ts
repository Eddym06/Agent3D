/** Las tres hojas de abajo: qué es cada pieza, cómo se arma y qué se está haciendo. */
import { num, t } from "../core/i18n";
import type { Model, Process } from "./model";
import { jointOf, rangeOf } from "./move";

export function el<K extends keyof HTMLElementTagNameMap>(tag: K, cls: string, text = "", act?: () => void) {
  const e = document.createElement(tag);
  e.className = cls; e.textContent = text;
  if (act) e.addEventListener("click", act);
  return e;
}

export function pieceSheet(model: Model, id: string | null, move: { at(joint: string): number | undefined; to(joint: string, value: number): void }) {
  const p = id ? model.plan?.parts[id] : undefined, box = el("section", "sheet");
  if (!p) { box.append(el("p", "soft", t("m.touch"))); return box; }
  const facts = [p.material, p.mass_g === null ? null : p.mass_g < 1000 ? `${num(p.mass_g, 1)} g` : `${num(p.mass_g / 1000, 2)} kg`, p.supply && t(`m.supply.${p.supply}`)].filter(Boolean);
  box.append(el("h2", "", p.name), el("p", "soft", facts.join(" · ")));
  const key = jointOf(model.plan!.joints, id!), j = key ? model.plan!.joints[key] : undefined;
  // Con la física en marcha manda el ordenador: aquí no se toca.
  if (key && j && !model.live) {
    const { min, max, unit } = rangeOf(j), now = move.at(key) ?? j.value, label = el("label", "slide", t("m.move")), slider = el("input", ""), out = el("output", "mono", `${num(now, 0)} ${unit}`);
    Object.assign(slider, { type: "range", min: String(min), max: String(max), step: "0.5", value: String(now) });
    slider.addEventListener("input", () => { move.to(key, Number(slider.value)); out.textContent = `${num(Number(slider.value), 0)} ${unit}`; });
    label.append(slider, out);
    box.append(label);
  }
  return box;
}

export function buildSheet(model: Model, now: { step: number; playing: boolean; goal: number }, act: { go(step: number): void; spread(to: number): void; play(): void }) {
  const box = el("section", "sheet"), steps = model.plan?.steps ?? [], step = steps[now.step];
  if (step) {
    box.append(el("p", "soft", t("m.step", { n: String(now.step + 1), of: steps.length })), el("h2", "", step.title));
    if (step.description) box.append(el("p", "", step.description));
    if (step.tool) box.append(el("p", "soft", t("m.tool", { x: step.tool })));
  }
  if (steps.length) {
    const row = el("div", "row"), back = el("button", "quiet", t("m.prev"), () => act.go(now.step - 1));
    back.disabled = now.step <= 0;
    const next = el("button", "quiet", t(step ? "m.next" : "m.start"), () => act.go(now.step + 1));
    next.disabled = now.step === steps.length - 1;
    row.append(back, el("button", "quiet", t(now.playing ? "m.pause" : "m.play"), act.play), next);
    box.append(row);
  } else box.append(el("p", "soft", t("m.noSteps")));
  const label = el("label", "slide", t("m.apart")), slider = el("input", "");
  Object.assign(slider, { type: "range", min: "0", max: "1", step: "0.01", value: String(step ? 0 : now.goal) });
  slider.addEventListener("input", () => act.spread(Number(slider.value)));
  label.append(slider);
  box.append(label);
  return box;
}

export const ago = (s: number) => (s < 60 ? t("m.ago.now") : s < 3600 ? t("m.ago.min", { n: String(Math.floor(s / 60)) }) : t("m.ago.h", { n: String(Math.floor(s / 3600)) }));

function who(actor: string, by: string | null) {
  const e = el("b", "who", by ?? t(actor === "agent" ? "m.ai" : "m.you"));
  e.dataset.actor = actor;
  return e;
}

export function processSheet(p: Process) {
  const box = el("section", "sheet log");
  box.append(el("h2", "", t("m.working")));
  if (p.live_s !== null) box.append(el("p", "", t("m.physics", { n: String(Math.floor(p.live_s)) })));
  for (const j of p.running) {
    const bar = el("progress", ""), line = el("p", "");
    if (j.progress !== null) bar.value = j.progress;
    line.append(who(j.actor, j.by), ` ${j.title}`);
    box.append(line, bar);
    if (j.message) box.append(el("p", "soft", j.message));
  }
  if (!p.running.length && p.live_s === null) box.append(el("p", "soft", t("m.idle")));
  box.append(el("h2", "", t("m.before")));
  if (!p.log.length) { box.append(el("p", "soft", t("m.none"))); return box; }
  const list = el("ul", "");
  for (const r of p.log) {
    const item = el("li", ""), text = el("span", "");
    text.append(who(r.actor, r.by), ` ${r.title}${r.times ? ` ×${r.times}` : ""}${r.ok ? "" : ` (${t("m.failedJob")})`}`);
    item.append(text, el("time", "soft", ago(p.now - r.time)));
    list.append(item);
  }
  box.append(list);
  return box;
}
