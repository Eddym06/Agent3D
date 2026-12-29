/** Tarjeta de la operación y ciclo de vida de la escena de fabricación. */
import { Toolbox } from "@phosphor-icons/react";
import { useEffect } from "react";
import { t } from "../../core/i18n";
import { withScene } from "../../core/scene";
import { useStore } from "../../core/store";
import { Button } from "../../ui";
import { Loading } from "../../ui/brand";
import { Stage as StepsStage } from "../steps/Stage";
import { goTo as goToStep } from "../steps/state";
import { keepView } from "../viewer/state";
import { title } from "./panels";
import { drop, endAssembly, mount, refresh, tick, useMaking } from "./state";
import "./making.css";

/** El ensamblado, con las piezas recién hechas: es el mismo de Armar. */
function Assembly() {
  useEffect(() => {
    if (useMaking.getState().assembling === "run") withScene(() => goToStep(0, 0, "all"));
    return endAssembly;
  }, []);
  return <StepsStage />;
}

export function Stage() {
  const assembling = useMaking((s) => s.assembling);
  return assembling ? <Assembly /> : <Making />;
}

function Making() {
  const revision = useStore((s) => s.revision);
  const piece = useMaking((s) => s.pieces.find((p) => p.part === s.piece)), index = useMaking((s) => s.index), building = useMaking((s) => s.building), failed = useMaking((s) => s.failed);
  useEffect(keepView, []);
  useEffect(() => drop, []);
  useEffect(() => withScene((scene) => scene.onFrame(tick)), []);
  useEffect(() => { void refresh(); }, [revision]);
  // Las mallas llegan después del documento.
  useEffect(() => {
    if (!piece) return;
    const timer = setInterval(() => { if (!useMaking.getState().building && !useMaking.getState().failed) void mount(); }, 600);
    return () => clearInterval(timer);
  }, [piece?.part]);
  const op = piece?.operations[index];
  if (!piece || !op) return null;
  return (
    <section className="making-card" aria-label={t("making.piece")}>
      <p className="making-count">{title(piece)}{piece.quantity > 1 && ` × ${piece.quantity}`} · {t("making.of", { i: index + 1, n: piece.operations.length })}</p>
      <h2 aria-live="polite">{op.title}</h2>
      {op.note && <p className="making-text">{op.note}</p>}
      {op.tool && <p className="making-tool"><Toolbox size={16} aria-hidden />{op.tool}</p>}
      {building && <div className="making-text" role="status"><Loading>{t("making.building")}</Loading></div>}
      {failed && <p className="making-text" role="alert">{t("making.failed")} <Button variant="ghost" onClick={() => void mount(true)}>{t("making.retry")}</Button></p>}
      <p className="making-foot"><span tabIndex={0} data-tip={t("making.illustratedTip")}>{t("making.illustrated")}</span> {t("making.review")}</p>
    </section>
  );
}
