import { useEffect, useMemo, useRef, useState } from "react";
import { t } from "../../core/i18n";
import { reducedMotion } from "../../core/motion";
import { setFollow, useAgent } from "./state";
import { compare, pace, typed } from "./writing";

const LABEL: Record<string, string> = { source: "ForgeDown" };
const REST = 1800;

/** La hoja donde la IA escribe un diseño, un programa o un paso. Se va sola al acabar. */
export function Writer() {
  const queue = useAgent((s) => s.pages), page = queue[0], more = queue.length - 1;
  const lines = useMemo(() => (page ? compare(page.text, page.before) : []), [page]);
  const letters = useMemo(() => lines.reduce((n, l) => n + (l.fresh ? l.text.length : 0), 0), [lines]);
  const [n, setN] = useState(0), box = useRef<HTMLOListElement>(null), busy = useRef(0);
  busy.current = more;
  useEffect(() => {
    if (!page) return;
    setN(0);
    let raf = 0, rest = 0, done = reducedMotion() || document.hidden ? letters : 0, last = performance.now();
    const next = () => useAgent.setState((s) => ({ pages: s.pages.slice(1) }));
    const step = (now: number) => {
      // Con más hojas esperando, escribe más deprisa: la pantalla no debe quedarse atrás.
      done = Math.min(letters, done + ((now - last) / 1000) * pace(letters) * (1 + busy.current));
      last = now;
      setN(done);
      if (done < letters) raf = requestAnimationFrame(step); else rest = window.setTimeout(next, busy.current ? 350 : REST);
    };
    raf = requestAnimationFrame(step);
    // En una ventana que no se ve no hay fotogramas: la cola no se puede quedar parada.
    const lost = window.setInterval(() => { if (document.hidden) next(); }, 1500);
    return () => { cancelAnimationFrame(raf); clearTimeout(rest); clearInterval(lost); };
  }, [page, letters]);
  const { shown, at } = typed(lines, n);
  useEffect(() => { box.current?.children[at]?.scrollIntoView({ block: "center" }); }, [at, page]);
  if (!page) return null;
  return (
    <section className="agent-writer" aria-label={t("agent.writing")}>
      <header><b>{t("agent.writing")}</b><span>{page.title}{page.name && `, ${LABEL[page.name] ?? page.name}`}</span></header>
      <ol ref={box} tabIndex={-1}>{lines.map((l, i) => <li key={i} data-fresh={l.fresh || undefined} data-now={(i === at && n < letters) || undefined}><code>{l.text.slice(0, shown[i])}</code></li>)}</ol>
    </section>
  );
}

const AWAKE = 30_000;
/** Qué hace la IA y si la pantalla va con ella. Solo mientras trabaja. */
export function Following() {
  const last = useAgent((s) => s.last), follow = useAgent((s) => s.follow), [, tick] = useState(0);
  useEffect(() => { const h = window.setTimeout(() => tick((x) => x + 1), AWAKE + 100); return () => clearTimeout(h); }, [last]);
  if (!last || Date.now() - last.at > AWAKE) return null;
  return (
    <div className="agent-follow" role="status">
      <i aria-hidden /><span>{last.title}</span>
      <button type="button" aria-pressed={follow} onClick={() => setFollow(!follow)}>{t(follow ? "agent.unfollow" : "agent.follow")}</button>
    </div>
  );
}
