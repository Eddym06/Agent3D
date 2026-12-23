import { Hand } from "@phosphor-icons/react";
import { t } from "../../core/i18n";
import { useStore } from "../../core/store";
import { Field, IconButton, Switch } from "../../ui";
import { setVisible, shown, useHands } from "./state";

export function HandsTool() {
  const on = useStore(shown), any = useStore((s) => (s.document?.steps.length ?? 0) > 0);
  return any ? <IconButton icon={Hand} size={18} label={t(on ? "hands.hide" : "hands.show")} keys="⇧ M" pressed={on} onClick={() => setVisible(!on)} /> : null;
}

/** Dice qué son las manos y avisa si en este paso les falta sitio. */
export function HandsPanel() {
  const on = useStore(shown), plan = useHands((s) => s.plan);
  return (
    <>
      <Field label={t("hands.visible")}>{(id) => <Switch id={id} checked={on} onChange={setVisible} />}</Field>
      <p className="muted">{t("hands.what")}</p>
      {on && plan && plan.scale < 0.99 && <p className="muted">{t("hands.scale", { n: Math.round(plan.scale * 100) })}</p>}
      {on && plan?.warnings.map((w) => <p key={w} className="steps-warn">{w}</p>)}
    </>
  );
}
