/** Los textos de la guía que acaba de poner la IA se escriben a la vista, de arriba abajo y de uno en uno. */
import { type RefObject, useEffect, useLayoutEffect, useRef, useState } from "react";
import { reducedMotion } from "../../core/motion";
import { writingGuide } from "../agent/state";
import { pace } from "../agent/writing";

interface Job { el: () => HTMLElement | null; from: number; to: number; done: number; put: (n: number, now: boolean) => void }
let jobs: Job[] = [], raf = 0, last = 0, current: Job | null = null;

const upper = (a: Job, b: Job) => { const x = a.el(), y = b.el(); return x && y && x.compareDocumentPosition(y) & Node.DOCUMENT_POSITION_PRECEDING ? 1 : -1; };

function step(now: number) {
  jobs = jobs.filter((j) => j.el());
  if (!current || !jobs.includes(current)) {
    current = jobs.length ? jobs.reduce((a, b) => (upper(a, b) > 0 ? b : a)) : null;
    current?.el()?.scrollIntoView({ block: "center", behavior: "smooth" });
  }
  const left = jobs.reduce((n, j) => n + j.to - j.done, 0);
  if (current) {
    current.done = Math.min(current.to, current.done + (Math.min(now - last, 100) / 1000) * pace(left, 14));
    const over = current.done >= current.to;
    current.put(Math.floor(current.done), !over);
    if (over) { jobs = jobs.filter((j) => j !== current); current = null; }
  }
  last = now;
  raf = jobs.length ? requestAnimationFrame(step) : 0;
}

/** Cuántas letras se ven ya, y si es aquí donde se está escribiendo. */
export function useInk(text: string, ref: RefObject<HTMLElement | null>): { n: number; now: boolean } {
  const old = useRef<string | null>(null), [state, setState] = useState({ n: Infinity, now: false });
  useLayoutEffect(() => {
    const was = old.current ?? "";
    old.current = text;
    if (was === text || !writingGuide() || reducedMotion() || document.hidden) { setState({ n: Infinity, now: false }); return; }
    let from = 0;
    while (from < was.length && was[from] === text[from]) from++;
    const job: Job = { el: () => ref.current, from, to: text.length, done: from, put: (n, now) => setState({ n: now ? n : Infinity, now }) };
    setState({ n: from, now: false });
    jobs.push(job);
    if (!raf) { last = performance.now(); raf = requestAnimationFrame(step); }
    return () => { jobs = jobs.filter((j) => j !== job); };
  }, [text, ref]);
  return state;
}

export function Ink({ text }: { text: string }) {
  const ref = useRef<HTMLSpanElement>(null), { n, now } = useInk(text, ref);
  // Lo que falta ya ocupa su sitio: la hoja no da saltos mientras se escribe, y en papel sale entera.
  return <span ref={ref} className="guide-ink" data-now={now || undefined}>{text.slice(0, n)}{n < text.length && <span className="guide-ink-rest">{text.slice(n)}</span>}</span>;
}

/** Mientras haya algo escribiéndose, quien imprime espera. */
export const useStill = () => { useEffect(() => () => { jobs = []; current = null; }, []); };
