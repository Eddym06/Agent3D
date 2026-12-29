/** La guía como hoja: se lee en pantalla y se imprime tal cual. */
import { ArrowLeft, ArrowSquareOut, ImageSquare, Printer, WarningCircle } from "@phosphor-icons/react";
import { type ReactNode, useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { run } from "../../core/api";
import { num, t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, Progress } from "../../ui";
import { Mark } from "../../ui/brand";
import { closeGuide, type Done, type Guide, type GuideCable, type GuideStep, illustrate, later, refresh, type Row, stalePictures, SUPPLIES, useGuide } from "./state";
import { Ink, useInk, useStill } from "./ink";
import { changeText, day, missingText, supplyName } from "./words";
import "./guide.css";

const mark = (p: object) => void run("guide.mark", p);
const mm = (v: readonly number[]) => v.map((x) => num(x, 1)).join(" × ");
const list = (n: number[]) => (n.length === 1 ? t("guide.toolStep", { i: n[0]! }) : t("guide.toolSteps", { n: n.join(", ") }));

function Tick({ done, what, onChange }: { done: Done; what: string; onChange: (done: boolean) => void }) {
  const ref = useRef<HTMLInputElement>(null);
  useEffect(() => { if (ref.current) ref.current.indeterminate = done === "some" || done === "changed"; }, [done]);
  const name = t("guide.markDone", { what });
  return <input ref={ref} type="checkbox" className="guide-tick" name="done" aria-label={done === "changed" ? `${name}. ${t("guide.changed")}` : name} data-done={done} checked={done === "all"} onChange={() => onChange(done !== "all")} />;
}

const Old = ({ done }: { done: Done }) => (done === "changed" ? <small className="guide-warn">{t("guide.changed")}</small> : done === "some" ? <small>{t("guide.some")}</small> : null);

function Rows({ rows }: { rows: Row[] }) {
  return (
    <div className="guide-scroll"><table>
      <thead><tr><th scope="col"><span className="sr-only">{t("guide.col.done")}</span></th><th scope="col">{t("guide.col.qty")}</th><th scope="col">{t("guide.col.part")}</th><th scope="col">{t("guide.col.material")}</th><th scope="col">{t("guide.col.size")}</th><th scope="col">{t("guide.col.step")}</th></tr></thead>
      <tbody>{rows.map((r) => (
        <tr key={r.parts[0]} data-done={r.done}>
          <td><Tick done={r.done} what={r.name} onChange={(done) => mark({ parts: r.parts, done })} /></td>
          <td className="mono">{r.quantity}</td>
          <th scope="row"><Ink text={r.name} />
            {r.supply === "buy" && r.purchase?.spec && <small><Ink text={r.purchase.spec} /></small>}
            {r.supply === "buy" && r.purchase && (r.purchase.supplier || r.purchase.reference || r.purchase.url) && (
              <small>{[r.purchase.supplier, r.purchase.reference].filter(Boolean).join(", ")}{r.purchase.url && <> <a href={r.purchase.url} target="_blank" rel="noreferrer">{t("guide.url")}<ArrowSquareOut size={11} aria-hidden /></a></>}</small>
            )}
            {r.proposal && <small data-proposal>{t("guide.proposed", { what: supplyName(r.proposal.supply).toLowerCase() })}</small>}
            {r.supply === "print" && r.oriented && <small>{t("guide.oriented")}</small>}
            {r.missing.filter((m) => m === "spec" || m === "closed").map((m) => <small key={m} className="guide-warn">{t(`guide.rowMissing.${m}`)}</small>)}
            {r.issues.map((x) => <small key={x} className="guide-warn">{x}</small>)}
            <Old done={r.done} />
          </th>
          <td>{r.material ?? <span className="guide-warn">{t("guide.rowMissing.material")}</span>}</td>
          <td className="mono">{mm(r.size_mm)}</td>
          <td className="mono">{r.steps.join(", ")}</td>
        </tr>
      ))}</tbody>
    </table></div>
  );
}

function Cables({ rows }: { rows: GuideCable[] }) {
  return (
    <div className="guide-scroll guide-cables"><table>
      <thead><tr><th scope="col"><span className="sr-only">{t("guide.col.done")}</span></th><th scope="col">{t("guide.col.part")}</th><th scope="col">{t("guide.col.diameter")} (mm)</th><th scope="col">{t("guide.col.cut")} (mm)</th><th scope="col">{t("guide.col.step")}</th></tr></thead>
      <tbody>{rows.map((c) => (
        <tr key={c.id} data-done={c.done}>
          <td><Tick done={c.done} what={c.name} onChange={(done) => mark({ cables: [c.id], done })} /></td>
          <th scope="row">{c.name}{c.spec && <small>{c.spec}</small>}{c.warnings.map((w) => <small key={w} className="guide-warn">{w}</small>)}<Old done={c.done} /></th>
          <td className="mono">{num(c.diameter, 2)}</td><td className="mono">{c.cut_mm === null ? "" : num(c.cut_mm, 0)}</td><td className="mono">{c.steps.join(", ")}</td>
        </tr>
      ))}</tbody>
    </table></div>
  );
}

function StepCard({ s }: { s: GuideStep }) {
  return (
    <li className="guide-step" data-done={s.done}>
      <figure>{s.image.url ? <img src={s.image.url} alt={t("guide.pictureAlt", { i: s.number, title: s.title })} width={1080} height={720} loading="eager" /> : <span className="guide-blank">{t("guide.noPicture")}</span>}
        {s.image.stale && <figcaption className="guide-warn">{t("guide.pictureOld")}</figcaption>}</figure>
      <div>
        <h3><span className="mono">{s.number}</span><Ink text={s.title} /><Tick done={s.done} what={s.title} onChange={(done) => mark({ steps: [s.id], done })} /></h3>
        {s.description && <p><Ink text={s.description} /></p>}
        <ul className="guide-parts">{s.parts.map((p) => <li key={p.parts[0]}><b className="mono">{p.quantity}</b>{p.name}</li>)}{s.cables.map((c) => <li key={c.id}><b className="mono">1</b>{t("guide.cable", { name: c.name })}</li>)}</ul>
        {(s.tool || s.turns > 0) && <p className="muted">{[s.tool, s.turns > 0 && t("guide.turns", { n: s.turns })].filter(Boolean).join(", ")}</p>}
        {[...s.warnings, ...s.collisions].map((w) => <p key={w} className="guide-warn"><WarningCircle size={14} weight="fill" aria-hidden />{w}</p>)}
        <Old done={s.done} />
      </div>
    </li>
  );
}

function Intro({ text }: { text: string }) {
  const [draft, setDraft] = useState<string | null>(null), area = useRef<HTMLTextAreaElement>(null), { n } = useInk(text, area);
  const done = () => { if (draft !== null && draft.trim() !== text) void run("guide.set_intro", { text: draft.trim() }); setDraft(null); };
  return (
    <section data-empty={!text || undefined} className="guide-intro">
      <h2>{t("guide.introTitle")}</h2>
      <textarea ref={area} name="intro" aria-label={t("guide.introTitle")} placeholder={t("guide.introHint")} maxLength={4000} rows={2} value={draft ?? text.slice(0, n)} onChange={(e) => setDraft(e.target.value)} onBlur={done}
        onKeyDown={(e) => { if (e.key === "Escape") { e.preventDefault(); e.stopPropagation(); setDraft(null); } }} />
      <p className="guide-print-only">{text}</p>
    </section>
  );
}

const Part = ({ id, title, children }: { id: string; title: string; children: ReactNode }) => <section id={`guide-${id}`}><h2>{title}</h2>{children}</section>;

function Sheet({ g }: { g: Guide }) {
  const { summary: s, edition: e } = g;
  return (
    <article className="guide-sheet">
      <header>
        <p><Mark size={28} />{t("guide.title")}</p>
        <h1>{g.name}</h1>
        <p>{t("guide.summary", { pieces: s.pieces, kinds: s.kinds, steps: s.steps })}, {s.mass_assumed && "≈ "}{num(s.mass_kg, 2)} kg</p>
        <p><span className="mono">{t("guide.edition", { code: e.code })}</span>, {day(g.written)}</p>
      </header>
      {e.stale && e.issued && (
        <aside className="guide-stale guide-screen-only" role="status"><h2><WarningCircle size={16} weight="fill" aria-hidden />{t("guide.stale")}</h2><p>{t("guide.staleHint", { code: e.issued.code, when: day(e.issued.when) })}</p><ul>{e.changes.map((c) => <li key={c.what + c.how}>{changeText(c)}</li>)}</ul></aside>
      )}
      <Intro text={g.intro} />
      {g.missing.length > 0 && <Part id="missing" title={t("guide.missing")}><ul className="guide-list">{g.missing.map((m) => <li key={m.code}>{missingText(m)}</li>)}</ul></Part>}
      {([...SUPPLIES, "undecided"] as const).map((k) => g.groups[k].length > 0 && <Part key={k} id={k} title={t(`guide.sec.${k}`)}><Rows rows={g.groups[k]} /></Part>)}
      {g.cables.length > 0 && <Part id="cables" title={t("guide.cables")}><Cables rows={g.cables} /></Part>}
      {g.tools.length > 0 && <Part id="tools" title={t("guide.tools")}><ul className="guide-list">{g.tools.map((x) => <li key={x.name}>{x.name} <small className="muted">{list(x.steps)}</small></li>)}</ul></Part>}
      <Part id="steps" title={t("guide.assembly")}>{g.steps.length ? <ol className="guide-steps">{g.steps.map((x) => <StepCard key={x.id} s={x} />)}</ol> : <p className="muted">{t("guide.noSteps")}</p>}</Part>
      {g.fits.length > 0 && <Part id="fits" title={t("guide.fits")}><ul className="guide-list">{g.fits.map((f, i) => <li key={i}>{t(`guide.fit.${f.kind}`)}: {t("guide.fitText", { mm: num(f.clearance, 3), printer: f.printer || t("guide.noPrinter"), material: f.material.toUpperCase(), layer: num(f.layer_height, 2) })}</li>)}</ul></Part>}
      {g.findings && g.findings.items.length > 0 && (
        <Part id="findings" title={t("guide.findings")}>
          {g.findings.stale && <p className="guide-warn">{t("guide.findingsStale")}</p>}
          <ul className="guide-list">{g.findings.items.map((f, i) => <li key={i}>{f.message}{f.count > 1 && <> <small className="muted">{t("guide.times", { n: f.count })}</small></>}{f.accepted && <small className="muted"> {t("guide.accepted")}{f.reason && `: ${f.reason}`}</small>}</li>)}</ul>
        </Part>
      )}
      {g.notes.length > 0 && <Part id="notes" title={t("guide.notes")}><ul className="guide-list">{g.notes.map((n) => <li key={n.id}>{n.text}{n.part && <small className="muted"> {n.part}</small>}</li>)}</ul></Part>}
      <footer className="muted">{t("guide.foot")}</footer>
    </article>
  );
}

function sections(g: Guide): [string, string][] {
  return [
    ...(g.missing.length ? [["missing", t("guide.missing")] as [string, string]] : []),
    ...([...SUPPLIES, "undecided"] as const).filter((k) => g.groups[k].length).map((k): [string, string] => [k, t(`guide.sec.${k}`)]),
    ...(g.cables.length ? [["cables", t("guide.cables")] as [string, string]] : []), ...(g.tools.length ? [["tools", t("guide.tools")] as [string, string]] : []),
    ["steps", t("guide.assembly")], ...(g.fits.length ? [["fits", t("guide.fits")] as [string, string]] : []),
    ...(g.findings?.items.length ? [["findings", t("guide.findings")] as [string, string]] : []), ...(g.notes.length ? [["notes", t("guide.notes")] as [string, string]] : []),
  ];
}

export function Reader() {
  const open = useGuide((s) => s.open);
  return open ? createPortal(<Page />, document.body) : null;
}

function Page() {
  const { data: g, drawing } = useGuide(), doc = useStore((s) => s.document), ref = useRef<HTMLDialogElement>(null);
  // La hoja tapa los procesos del visor: el suyo se enseña aquí.
  const job = useStore((s) => Object.values(s.jobs).find((j) => !j.finished && j.command === "guide.illustrate"));
  useStill();
  // El foco empieza en la hoja: se puede leer con las flechas y no se abre la ayuda de ningún botón.
  useEffect(() => { ref.current?.showModal(); ref.current?.querySelector<HTMLElement>(".guide-body")?.focus({ preventScroll: true }); }, []);
  useEffect(later, [doc?.parts, doc?.steps, doc?.cables, doc?.joints, doc?.annotations, doc?.ext, doc?.name]);
  const old = stalePictures(g), none = g?.steps.every((s) => !s.image.url);
  const print = async () => { if (await run("guide.issue")) { await refresh(); requestAnimationFrame(() => window.print()); } };
  return (
    <dialog ref={ref} className="guide-reader" data-corner aria-label={t("guide.title")} onClose={closeGuide} onKeyDown={(e) => { if (!(e.ctrlKey || e.metaKey) || e.key !== "p") e.stopPropagation(); else { e.preventDefault(); void print(); } }}>
      <div className="guide-bar">
        <Button icon={ArrowLeft} data-tip-keys="Esc" onClick={() => ref.current?.close()}>{t("guide.back")}</Button>
        <strong>{t("guide.title")}</strong>
        {g?.edition.issued && !g.edition.stale && <small className="muted">{t("guide.printedAs", { code: g.edition.issued.code, when: day(g.edition.issued.when) })}</small>}
        <span />
        {old > 0 && <Button icon={ImageSquare} busy={drawing} onClick={() => void illustrate()}>{none ? t("guide.pictures") : t("guide.picturesSome", { n: old })}</Button>}
        <Button variant="primary" icon={Printer} data-tip={t("guide.printHint")} disabled={!g || drawing} onClick={() => void print()}>{t("guide.print")}</Button>
        {job && <Progress value={job.progress ?? null} label={job.title} actor={job.actor} />}
      </div>
      <div className="guide-body" tabIndex={-1}>
        {g && <nav aria-label={t("guide.contents")}><ul>{sections(g).map(([id, title]) => <li key={id}><button type="button" onClick={() => document.getElementById(`guide-${id}`)?.scrollIntoView({ block: "start", behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth" })}>{title}</button></li>)}</ul></nav>}
        {g ? <Sheet g={g} /> : <p className="muted">{t("shell.working")}</p>}
      </div>
    </dialog>
  );
}
