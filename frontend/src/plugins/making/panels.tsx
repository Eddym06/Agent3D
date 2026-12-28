/** Paneles del banco Fabricación: lista de piezas, cómo se hace la elegida y lo que se compra. */
import { Cube, Cylinder, Eye, Hand, type Icon, ListNumbers, Play, Printer, Scissors, ShoppingCart, SquareSplitHorizontal, Warning as WarningIcon } from "@phosphor-icons/react";
import { useEffect, useRef } from "react";
import { run } from "../../core/api";
import { num, t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { getScene } from "../../core/scene";
import { Button, Empty, Field, IconButton } from "../../ui";
import type { Piece } from "./show";
import { assemble, choose, drop, goTo, made, refresh, useMaking, whole } from "./state";
import "./making.css";

const ICONS: Record<string, Icon> = { print: Printer, mill: Cube, turn: Cylinder, laser: Scissors, saw: SquareSplitHorizontal, buy: ShoppingCart, hand: Hand };
const usePiece = () => useMaking((s) => s.pieces.find((p) => p.part === s.piece));
export const title = (p: Piece) => (p.quantity > 1 ? p.name.replace(/\s*\(\d+\)$/, "") : p.name);

export function ListPanel() {
  const { pieces, piece, list: state, assembling } = useMaking(), steps = useStore((s) => s.document?.steps.length ?? 0), list = made(pieces), ref = useRef<HTMLUListElement>(null);
  useEffect(() => { ref.current?.querySelector("[aria-current]")?.scrollIntoView({ block: "nearest" }); }, [piece]);
  if (state === "loading") return <p className="muted" role="status">{t("making.reading")}</p>;
  if (state === "failed") return <Empty title={t("making.unread")}><Button onClick={() => void refresh()}>{t("shell.retry")}</Button></Empty>;
  if (!list.length) return <Empty title={t("making.empty")}>{t("making.emptyHint")}</Empty>;
  return (<>
    <Button variant="primary" icon={Play} onClick={() => void whole()}>{t(steps ? "making.whole" : "making.allPieces")}</Button>
    <ul className="making-list" ref={ref}>
      {list.map((p) => {
        const Icon = ICONS[p.process]!;
        return (
          <li key={p.part}>
            <button type="button" aria-current={(!assembling && p.part === piece) || undefined} onClick={() => void choose(p.part)}>
              <Icon size={16} aria-hidden /><span title={title(p)}>{title(p)}</span>
              {p.quantity > 1 && <b>× {p.quantity}</b>}
              {p.warnings.length > 0 && <span className="making-warned" role="img" aria-label={p.warnings.map((w) => w.text).join(" ")} data-tip={p.warnings.map((w) => w.text).join(" ")}><WarningIcon size={14} weight="fill" aria-hidden /></span>}
              <small>{t(`making.p.${p.process}`)}</small>
            </button>
          </li>
        );
      })}
    </ul>
    <ul className="making-list making-last"><li>
        <button type="button" disabled={!steps} aria-current={assembling ? true : undefined} data-tip={steps ? undefined : t("making.noSteps")} onClick={() => assemble()}>
          <ListNumbers size={16} aria-hidden /><span>{t("making.join")}</span><small>{t("making.steps", { n: steps })}</small>
        </button>
    </li></ul>
  </>);
}

const setProcess = (p: Piece, process: string) => run(process === "buy" ? "guide.assign" : "making.set_process", process === "buy" ? { parts: p.parts, supply: "buy" } : { parts: p.parts, process });

function stock(p: Piece): string {
  const s = p.stock!, mm = (v: number) => num(v, 1), size = s.size.map(mm).join(" × ");
  if (s.shape === "sheet") return t("making.sheet", { s: size });
  if (s.shape === "rod") return t("making.roundBar", { d: mm(Math.min(...s.size)), l: mm(Math.max(...s.size)) });
  if (s.shape === "bar") return t("making.bar", { s: size });
  return t("making.block", { s: size });
}

export function PiecePanel() {
  const p = usePiece(), index = useMaking((s) => s.index);
  if (!p) return null;
  const show = (faces: string[]) => { void run("view.select", { faces: faces.map((face) => ({ part: p.part, face })) }, { quiet: true }); getScene()?.invalidate(); };
  return (
    <div className="making-piece">
      <Field label={t("making.process")}>{(id) => (
        <select id={id} className="ui-input" value={p.process} onChange={(e) => void setProcess(p, e.target.value)}>
          {p.options.map((o) => <option key={o.process} value={o.process} disabled={!o.fits} title={o.why}>{o.fits ? t(`making.p.${o.process}`) : t("making.unfit", { p: t(`making.p.${o.process}`) })}</option>)}
          <option value="buy">{t("making.p.buy")}</option>
        </select>
      )}</Field>
      <p className="muted">{p.proposal && <b>{t("making.proposal")}. </b>}{p.why}</p>
      <dl>
        <dt>{t("making.material")}</dt><dd>{p.material ?? t("making.none")}</dd>
        {p.stock && p.stock.shape !== "none" && <><dt>{t("making.stock")}</dt><dd className="mono">{stock(p)}</dd></>}
        {p.wasted_percent != null && <><dt>{t("making.waste")}</dt><dd className="mono">{num(p.wasted_percent, 0)} %</dd></>}
      </dl>
      <ol className="making-ops">
        {p.operations.map((o, i) => (
          <li key={o.n}>
            <button type="button" aria-current={i === index ? "step" : undefined} onClick={() => goTo(i, 0, "one")}><span className="mono">{o.n}</span><span>{o.title}</span></button>
          </li>
        ))}
      </ol>
      {p.warnings.map((w) => (
        <div className="making-warning" key={w.text}>
          <WarningIcon size={16} weight="fill" aria-hidden /><p>{w.text}</p>
          {w.faces.length > 0 && <IconButton icon={Eye} label={t("making.showFaces")} onClick={() => show(w.faces)} />}
        </div>
      ))}
      <div className="making-actions">
        {p.process === "print" && <Button variant="primary" icon={Printer} onClick={() => { drop(); void run("view.set", { mode: "produce" }).then(() => run("view.select", { parts: p.parts })); }}>{t("making.produce")}</Button>}
        {p.proposal && <Button onClick={() => void setProcess(p, p.process)}>{t("making.accept")}</Button>}
        {p.edited && <Button variant="ghost" data-tip={t("making.edited")} onClick={() => void run("making.set_operations", { parts: p.parts, operations: [] })}>{t("making.reset")}</Button>}
      </div>
    </div>
  );
}

export function BuyPanel() {
  const pieces = useMaking((s) => s.pieces), list = pieces.filter((p) => p.process === "buy");
  return (
    <div className="making-piece">
      {list.length > 0 && <ul className="making-buy">
        {list.map((p) => (
          <li key={p.part}>
            <span title={title(p)}>{title(p)}</span>{p.quantity > 1 && <b>× {p.quantity}</b>}
            <select className="ui-input" aria-label={`${t("making.how")}: ${title(p)}`} value="buy" onChange={(e) => void setProcess(p, e.target.value)}>
              <option value="buy">{t("making.p.buy")}</option>
              {p.options.filter((o) => o.fits).map((o) => <option key={o.process} value={o.process}>{t(`making.p.${o.process}`)}</option>)}
            </select>
          </li>
        ))}
      </ul>}
      <Button icon={ListNumbers} onClick={() => { drop(); void run("view.set", { mode: "steps" }); }}>{t("making.assemble")}</Button>
    </div>
  );
}
