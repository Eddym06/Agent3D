/** Rincón de abajo a la izquierda: los trabajos en marcha se apilan hacia arriba hasta donde quede sitio. */
import { X } from "@phosphor-icons/react";
import { AnimatePresence, motion } from "motion/react";
import { type ReactNode, useEffect, useLayoutEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { run } from "../core/api";
import { t } from "../core/i18n";
import { useStore } from "../core/store";
import { IconButton, Progress } from "../ui";
import { Island, Pill } from "./Island";

const GAP = 8, JOB = 66, MORE = 28;
/** Lo que puede ocupar la parte de arriba de ese lado. */
const ABOVE = ".team-island, .steps-card, .tree-focus, [data-corner] nav > :last-child";
/** Una ventana a pantalla completa, como la guía, tapa todo lo demás: el rincón se muda dentro para que se siga viendo. */
const HOST = "dialog[open][data-corner]";

interface Box { left: number; right: number; top: number; bottom: number }
/** Alto libre entre el suelo del rincón y lo más bajo que haya encima. */
export function room(corner: Box, view: Box, above: readonly Box[]): number {
  const top = above.filter((b) => b.bottom > b.top && b.right > corner.left && b.left < corner.right && b.top < corner.bottom - JOB).reduce((y, b) => Math.max(y, b.bottom), view.top);
  return Math.max(JOB, corner.bottom - top - 12);
}
/** Cuántos trabajos caben enteros; si no caben todos, deja sitio para decir cuántos faltan. */
export function fits(count: number, height: number): number {
  const n = Math.floor((height + GAP) / (JOB + GAP));
  return count <= n ? count : Math.max(1, Math.floor((height - MORE) / (JOB + GAP)));
}

export function Corner({ children }: { children?: ReactNode }) {
  const jobs = useStore((s) => s.jobs), working = Object.values(jobs).filter((j) => !j.finished), active = working.filter((j) => !j.download);
  const ref = useRef<HTMLDivElement>(null), rest = useRef<HTMLDivElement>(null), [height, setHeight] = useState({ all: 600, jobs: 600 }), [host, setHost] = useState<Element | null>(null);
  useEffect(() => {
    const base = "Agent3D", j = working[0];
    document.title = j ? `${j.progress == null ? "" : `${Math.round(j.progress * 100)} % · `}${j.title} · ${base}` : base;
  });
  const busy = working.length > 0;
  useLayoutEffect(() => {
    const measure = () => {
      const el = ref.current, view = el?.closest(`.view, ${HOST}`);
      setHost(document.querySelector(HOST));
      if (!el || !view) return;
      const all = room(el.getBoundingClientRect(), view.getBoundingClientRect(), [...view.querySelectorAll(ABOVE)].map((x) => x.getBoundingClientRect()));
      const mine = rest.current?.offsetHeight ?? 0, jobs = Math.max(JOB, all - (mine ? mine + GAP : 0));
      setHeight((h) => (Math.abs(h.all - all) < 1 && Math.abs(h.jobs - jobs) < 1 ? h : { all, jobs }));
    };
    measure();
    // La isla del equipo crece y se pliega sola: mientras haya algo que apilar, se vuelve a medir.
    const h = window.setInterval(measure, busy || host ? 250 : 1000);
    return () => clearInterval(h);
  }, [busy, host]);
  const shown = active.slice(0, fits(active.length, height.jobs)), more = active.length - shown.length;
  const corner = (
    <div ref={ref} className="corner" style={{ maxHeight: height.all }}>
      <div className="corner-rest" ref={rest}>{children}</div>
      <Pill />
      <div className="jobs" aria-live="polite">
        <AnimatePresence>
          {shown.map((j) => (
            <motion.div key={j.id} layout="position" className="job" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.2, delay: 0.25 }}>
              <p>{j.title}</p>
              <p>{j.message || t(j.status === "queued" ? "shell.queued" : "shell.working")}</p>
              <IconButton icon={X} label={t("shell.cancelJob", { what: j.title })} onClick={() => void run("jobs.cancel", { job: j.id })} />
              <Progress value={j.progress ?? null} label={j.title} actor={j.actor} />
            </motion.div>
          ))}
        </AnimatePresence>
        {more > 0 && <p className="jobs-more">{t("shell.moreJobs", { n: more })}</p>}
      </div>
    </div>
  );
  const all = <>{corner}<Island /></>;
  return host?.isConnected ? createPortal(all, host) : all;
}
