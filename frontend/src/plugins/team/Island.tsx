/** La isla del equipo: cerrada, una línea con quién trabaja y en qué; abierta, el equipo entero y cómo pararlo o guiarlo. */
import { ArrowCounterClockwise, ArrowUUpLeft, CaretDown, ArrowSquareOut, ChatTeardropText, CheckCircle, Circle, CircleHalf, HandPalm, PaperPlaneTilt, Pause, Play, X } from "@phosphor-icons/react";
import { type CSSProperties, type FormEvent, useEffect, useId, useRef, useState } from "react";
import { run } from "../../core/api";
import { t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Button, IconButton, type IconType } from "../../ui";
import { ago, cssColor, goTo, type Member, type Message, type Module, partsOf, PERSON, planOf, speaker, type Status, useTeam } from "./state";
import "./team.css";

const ICONS: Record<Status, IconType> = { todo: Circle, working: CircleHalf, delivered: PaperPlaneTilt, returned: ArrowUUpLeft, accepted: CheckCircle };
const paint = (color: number) => ({ "--ai": cssColor(color) }) as CSSProperties;

/** La misma flecha que su cursor en el modelo. */
const Arrow = ({ color, still }: { color: number; still?: boolean }) => (
  <svg className="team-arrow" data-still={still || undefined} style={paint(color)} width="16" height="18" viewBox="0 0 20 22" aria-hidden><path d="M2 1.5v16.2l4.4-4.1 2.900 6.600 3-1.300-2.900-6.500h6.100z" /></svg>
);

function useNow(every: number) {
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    const id = window.setInterval(() => setNow(Date.now() / 1000), every);
    return () => clearInterval(id);
  }, [every]);
  return now;
}

/** Un módulo por tramo: el color dice de quién es y el relleno, cuánto le falta. */
function Strip({ modules, members }: { modules: Module[]; members: Member[] }) {
  return (
    <span className="team-strip" aria-hidden>
      {modules.map((m) => <i key={m.name} data-status={m.status} style={paint(members.find((x) => x.name === m.who)?.color ?? 0)} data-free={!m.who || undefined} />)}
    </span>
  );
}

function Say({ label, action, onSend, onClose }: { label: string; action: string; onSend: (text: string) => Promise<unknown>; onClose?: () => void }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const field = useRef<HTMLInputElement>(null);
  useEffect(() => { if (onClose) field.current?.focus(); }, [onClose]);
  const send = async (e: FormEvent) => {
    e.preventDefault();
    if (!text.trim() || busy) return;
    setBusy(true);
    const ok = await onSend(text.trim());
    setBusy(false);
    if (ok !== undefined) { setText(""); onClose?.(); }
  };
  return (
    <form className="team-say" onSubmit={(e) => void send(e)} onKeyDown={(e) => { if (e.key === "Escape" && onClose) { e.stopPropagation(); onClose(); } }}>
      <input ref={field} className="ui-input" aria-label={label} placeholder={t("team.tellPlaceholder")} maxLength={1000} value={text} onChange={(e) => setText(e.target.value)} />
      <Button type="submit" variant="primary" busy={busy} disabled={!text.trim()}>{action}</Button>
    </form>
  );
}

function ModuleLine({ module: m }: { module: Module }) {
  const [returning, setReturning] = useState(false);
  const Icon = ICONS[m.status];
  const [first, ...rest] = m.problems;
  return (
    <div className="team-module" data-status={m.status}>
      <Icon size={14} weight={m.status === "accepted" ? "fill" : "regular"} aria-hidden />
      <span>{m.name}</span><small>{t(`team.${m.status}`)}</small>
      {m.status === "delivered" && (
        <span className="team-judge">
          <Button onClick={() => void run("team.review", { module: m.name, accept: true })}>{t("team.accept")}</Button>
          <Button variant="ghost" aria-expanded={returning} onClick={() => setReturning(!returning)}>{t("team.return")}</Button>
        </span>
      )}
      {m.status === "delivered" && returning && <Say label={t("team.returnField", { name: m.name })} action={t("team.return")} onSend={(why) => run("team.review", { module: m.name, accept: false, why })} onClose={() => setReturning(false)} />}
      {m.status === "returned" && first && <p data-tip={rest.map((x) => x.text).join("\n") || undefined}>{first.text}{rest.length > 0 && <small> {t("team.reasons", { n: rest.length })}</small>}</p>}
    </div>
  );
}

function Row({ member: m, modules, now, stopped }: { member: Member; modules: Module[]; now: number; stopped: boolean }) {
  const [telling, setTelling] = useState(false);
  const plan = useStore(planOf);
  const silent = !m.waiting && now - m.called > 120;
  const state = m.paused ? t("team.isPaused") : m.waiting ? t(m.role === "workshop" ? "team.isReady" : "team.isWaiting") : silent ? t("team.isSilent", { n: Math.round((now - m.called) / 60) }) : m.doing || t("team.isWorking");
  const when = m.last && ago(m.last.at, now);
  const mine = partsOf(plan, m.name);
  const tell = async (text: string) => {
    const out = await run("team.tell", { to: m.name, text });
    if (out) useStore.getState().toast({ kind: "ok", message: t("team.sent", { name: m.name }) });
    return out;
  };
  return (
    <li className="team-row" style={paint(m.color)} data-still={m.paused || m.waiting || silent || undefined}>
      <button type="button" className="team-who" disabled={!mine.length} aria-label={t("team.goTo", { name: m.name })} onClick={() => goTo(mine, m.color)}>
        <Arrow color={m.color} still={m.paused || m.waiting || silent} />
        <b className="ai-name">{m.name}</b>{m.director && m.name !== t("team.director") && <small>{t("team.director")}</small>}{m.role && m.role !== "design" && <small>{t(`team.role.${m.role}`)}</small>}
        <span className="team-doing">{state}</span>
      </button>
      <span className="team-acts">
        {m.bench && <IconButton icon={ArrowSquareOut} label={t("team.bench", { name: m.name })} onClick={() => window.open(m.bench!, "_blank", "noopener")} />}
        <IconButton icon={ArrowCounterClockwise} disabled={!m.last} label={m.last ? t("team.undo", { name: m.name, what: m.last.label }) : t("team.undoNone", { name: m.name })} onClick={() => void run("project.undo", { of: m.name })} />
        <IconButton icon={ChatTeardropText} pressed={telling} label={t("team.tell", { name: m.name })} onClick={() => setTelling(!telling)} />
        {silent && !m.paused
          ? <IconButton icon={X} label={t("team.dismiss", { name: m.name })} onClick={() => void run("team.dismiss", { who: m.name })} />
          : <IconButton icon={m.paused ? Play : Pause} disabled={stopped} label={t(m.paused ? "team.resume" : "team.pause", { name: m.name })} onClick={() => void run("team.pause", { who: m.name, on: !m.paused })} />}
      </span>
      <p className="team-last">{m.last && when ? <>{m.last.label} <time>{t(when.key, { n: when.n })}</time></> : t("team.noChange")}</p>
      {modules.map((x) => <ModuleLine key={x.name} module={x} />)}
      {telling && <Say label={t("team.tellField", { name: m.name })} action={t("team.send")} onSend={tell} onClose={() => setTelling(false)} />}
    </li>
  );
}

function Question({ message: m, color }: { message: Message; color: number }) {
  return (
    <li className="team-ask" style={paint(color)}>
      <p><b className="ai-name">{t("team.asks", { name: m.from })}</b> {m.text}</p>
      <Say label={t("team.answerField", { name: m.from })} action={t("team.answer")} onSend={(text) => run("team.answer", { message: m.id, text })} />
    </li>
  );
}

function Body({ id }: { id: string }) {
  const { members, stopped } = useTeam((s) => s.team);
  const plan = useStore(planOf);
  const now = useNow(1000);
  const modules = Object.values(plan.modules);
  const questions = plan.messages.filter((m) => m.to === PERSON && m.kind === "ask" && !m.done);
  const free = modules.filter((m) => !m.who || !members.some((x) => x.name === m.who));
  const ready = modules.filter((m) => m.status === "accepted").length;
  return (
    <div id={id} className="team-body">
      {plan.goal && <p className="team-goal">{plan.goal}</p>}
      <ul>
        {questions.map((m) => <Question key={m.id} message={m} color={members.find((x) => x.name === m.from)?.color ?? 0} />)}
        {members.map((m) => <Row key={m.name} member={m} stopped={stopped} now={now} modules={modules.filter((x) => x.who === m.name)} />)}
      </ul>
      {free.length > 0 && <p className="team-goal">{t("team.free", { names: free.map((m) => m.name).join(", ") })}</p>}
      <footer>
        <span data-tip={t("team.draft")}>{modules.length > 0 && t("team.ready", { n: ready, all: modules.length })}</span>
        <Button icon={stopped ? Play : HandPalm} variant={stopped ? "primary" : "danger"} onClick={() => void run("team.stop", { on: !stopped })}>{t(stopped ? "team.resumeAll" : "team.stopAll")}</Button>
      </footer>
    </div>
  );
}

export function Island() {
  const team = useTeam((s) => s.team);
  const open = useTeam((s) => s.open);
  const online = useStore((s) => s.status === "online");
  const advanced = useStore((s) => s.ui.advanced);
  const plan = useStore(planOf);
  const id = useId();
  if (!team.active || !online) return null;
  const modules = Object.values(plan.modules);
  const who = speaker(team)!;
  const asked = plan.messages.filter((m) => m.to === PERSON && m.kind === "ask" && !m.done).length;
  const text = team.stopped ? t("team.stopped") : who.paused ? t("team.isPaused") : who.waiting ? t("team.isWaiting") : who.doing || who.last?.label || t("team.isWorking");
  const toggle = () => useTeam.setState({ open: !open });
  return (
    <section className="team-island" data-open={open || undefined} data-advanced={advanced || undefined} aria-label={t("team.title")}
      onKeyDown={(e) => { if (e.key === "Escape" && open) { e.stopPropagation(); toggle(); } }}>
      <button type="button" className="team-pill" aria-expanded={open} aria-controls={open ? id : undefined} onClick={toggle}
        aria-label={`${open ? "" : `${team.stopped ? "" : `${who.name} `}${text}. `}${t("team.count", { n: team.members.length })}. ${modules.length ? `${t("team.ready", { n: modules.filter((m) => m.status === "accepted").length, all: modules.length })}. ` : ""}${t(open ? "team.close" : "team.open")}`}>
        <span className="team-arrows">{team.members.map((m) => <Arrow key={m.name} color={m.color} still={m.paused || m.waiting} />)}</span>
        {open ? <b className="team-now">{t("team.title")}</b> : (
          <span className="team-now" key={`${who.name}${text}`}>{!team.stopped && <b className="ai-name" style={paint(who.color)}>{who.name}</b>} <span>{text}</span></span>
        )}
        {asked > 0 && <span className="team-asked" data-tip={t("team.questions", { n: asked })}>{asked}</span>}
        <CaretDown size={12} aria-hidden />
        {modules.length > 0 && <Strip modules={modules} members={team.members} />}
      </button>
      {open && <Body id={id} />}
    </section>
  );
}
