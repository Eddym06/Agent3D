/** Isla de descargas: abierta pide permiso y enseña cada paquete; al continuar queda una pastilla en el rincón. No tapa ni bloquea el trabajo. */
import { ArrowClockwise, Check, DownloadSimple, Warning } from "@phosphor-icons/react";
import { AnimatePresence, motion } from "motion/react";
import { useEffect, useId, useRef } from "react";
import { run } from "../core/api";
import type { JobInfo } from "../core/contract.gen";
import { accept, close, fallbackOf, mb, quiet, retry, type Row, shownOf, speedText, sumOf, useIsland } from "../core/downloads";
import { num, t } from "../core/i18n";
import { useStore } from "../core/store";
import { Button } from "../ui";

const R = 11, TURN = 2 * Math.PI * R;
/** Círculo de avance. Sin tamaño conocido, da vueltas. */
export function Ring({ value, state }: { value: number | null; state: string }) {
  const spin = state === "installing" || (state === "downloading" && value === null), full = state === "done";
  return (
    <span className="ring" data-state={state} data-spin={spin || undefined} aria-hidden>
      <svg width="28" height="28" viewBox="0 0 28 28">
        <circle cx="14" cy="14" r={R} />
        <circle cx="14" cy="14" r={R} strokeDasharray={TURN} strokeDashoffset={TURN * (1 - (full ? 1 : spin ? 0.3 : value ?? 0))} />
      </svg>
      {full ? <Check size={13} weight="bold" /> : state === "failed" ? <Warning size={13} weight="bold" /> : null}
    </span>
  );
}

const useShown = () => { const jobs = useStore((s) => s.jobs), { closed, starting } = useIsland(); return shownOf(jobs, closed, starting); };
const actorOf = (jobs: JobInfo[]) => (jobs.length && jobs.every((j) => j.actor === "agent") ? "agent" : "human");
const labelOf = (r: Row, speed: number | null) => (r.state === "downloading" ? speedText(speed) : t(`down.${r.state}`));

function Item({ row, speed }: { row: Row; speed: number | null }) {
  const part = row.size ? row.done / row.size : null;
  return (
    <li data-state={row.state}>
      <Ring value={part} state={row.state} />
      <span><strong>{row.name}</strong>
        {row.size !== null && <small>{row.state === "downloading" || row.state === "failed" ? t("down.of", { a: mb(row.done), b: mb(row.size) }) : `${mb(row.size)} MB`}</small>}</span>
      <output>{labelOf(row, speed)}</output>
    </li>
  );
}

function Failed({ job }: { job: JobInfo }) {
  const other = fallbackOf(job), error = job.error as { message: string; hint?: string | null };
  if (!other) return <p className="isla-error" role="alert">{error.message} {error.hint}</p>;
  return (
    <div className="isla-other" role="alert">
      <p>{t("down.officialWhy")}</p>
      <dl><dt>{t("down.trimmed")}</dt><dd>{num(other.usual_mb, 0)} MB</dd><dt>{t("down.official")}</dt><dd><strong>{num(other.mb, 0)} MB</strong></dd></dl>
      <p>{t("down.officialTrim", { disk: num(other.disk_mb, 0) })}</p>
    </div>
  );
}

export function Island() {
  const jobs = useShown(), { ask, open } = useIsland(), id = useId(), main = useRef<HTMLDivElement>(null);
  const sum = sumOf(jobs), failed = jobs.find((j) => j.status === "failed"), other = failed && fallbackOf(failed);
  const visible = !!ask || (open && jobs.length > 0), state = ask ? "ask" : sum.state;
  // Un fallo necesita una decisión: si estaba minimizada, se abre
  useEffect(() => { if (failed && !quiet(failed)) useIsland.setState({ open: true }); }, [failed?.id]); // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => { if (visible) main.current?.querySelector<HTMLElement>("[data-variant=primary], .ui-btn:last-child")?.focus({ preventScroll: true }); }, [visible, state]);
  const later = () => (ask ? useIsland.setState({ ask: null, open: false }) : sum.state === "working" ? useIsland.setState({ open: false }) : close(...jobs));
  const cancel = () => { const mine = new Set(jobs.map((j) => j.command)); for (const j of Object.values(useStore.getState().jobs)) if (!j.finished && mine.has(j.command)) void run("jobs.cancel", { job: j.id }); };
  const title = ask ? ask.title : other ? t("down.trimmedFailed") : t(state === "failed" ? "down.failedTitle" : state === "done" ? "down.doneTitle" : "down.title");
  return (
    <AnimatePresence>
      {visible && (
        <motion.section ref={main} className="isla" role="dialog" aria-labelledby={id} data-actor={actorOf(jobs)} data-state={state}
          initial={{ opacity: 0, y: -12, scale: 0.97 }} animate={{ opacity: 1, y: 0, scale: 1 }} exit={{ opacity: 0, y: 24, scale: 0.94 }} transition={{ duration: 0.2, ease: [0.2, 0.8, 0.2, 1] }}
          onKeyDown={(e) => { e.stopPropagation(); if (e.key === "Escape") later(); }}>
          <h2 id={id}>{title}</h2>
          {ask && <p className="muted">{ask.note}</p>}
          {failed && <Failed job={failed} />}
          {!other && <ul>
            {ask ? ask.items.map((i) => <li key={i.name}><DownloadSimple size={20} aria-hidden /><span><strong>{i.name}</strong></span><output>{num(i.mb, i.mb < 10 ? 1 : 0)} MB</output></li>)
              : sum.rows.map((r) => <Item key={r.name} row={r} speed={sum.speed} />)}
          </ul>}
          <footer>
            {ask ? <><Button onClick={later}>{t("down.notNow")}</Button><Button variant="primary" onClick={accept}>{t("down.get")}</Button></>
              : failed ? <>
                <Button onClick={later}>{t("down.notNow")}</Button>
                <Button icon={ArrowClockwise} variant={other ? undefined : "primary"} onClick={() => retry(failed)}>{t("down.retry")}</Button>
                {other && <Button variant="primary" onClick={() => retry(failed, other.retry_with)}>{t("down.getOfficial")}</Button>}</>
              : state === "done" ? <Button variant="primary" onClick={later}>{t("down.close")}</Button>
              : <><Button onClick={cancel}>{t("ui.cancel")}</Button><Button variant="primary" onClick={later}>{t("down.continue")}</Button></>}
          </footer>
        </motion.section>
      )}
    </AnimatePresence>
  );
}

/** La isla minimizada: círculo, qué paquete baja ahora y a qué velocidad. */
export function Pill() {
  const jobs = useShown(), open = useIsland((s) => s.open), sum = sumOf(jobs), key = jobs.map((j) => j.id).join();
  const done = sum.state === "done" && jobs.length > 0 && !open;
  useEffect(() => {
    if (!done) return undefined;
    const id = window.setTimeout(() => close(...jobs), 10_000);
    return () => clearTimeout(id);
  }, [done, key]); // eslint-disable-line react-hooks/exhaustive-deps
  if (!jobs.length || open) return null;
  const now = sum.current!, text = done ? t("down.done") : labelOf(now, sum.speed);
  return (
    <motion.button type="button" className="isla-pill" data-actor={actorOf(jobs)} data-state={sum.state} aria-label={t("down.open", { what: now.name, state: text })}
      initial={{ opacity: 0, scale: 0.9 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.2 }} onClick={() => useIsland.setState({ open: true })}>
      <Ring value={sum.fraction} state={done ? "done" : now.state === "waiting" ? "downloading" : now.state} />
      <span>{done && sum.rows.length > 1 ? t("down.all", { n: sum.rows.length }) : now.name}</span><output>{text}</output>
    </motion.button>
  );
}
